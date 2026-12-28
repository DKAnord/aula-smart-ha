"""On-demand rich data assembly for WebSocket API (zero HA Recorder bloat)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import html
import logging
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .aula_collector import (
    _GENERELT_OM_UGEN_RE, _clean_attr_str, _clean_lesson_subject,
    _consolidate_day_lessons, _parse_event_dt,
)
from .const import (
    CONF_CHILD_CALENDAR, CONF_CHILD_INSTITUTION_TYPE,
    CONF_CHILD_NAME, CONF_CHILD_SENSOR, MAX_LESSONS_PER_DAY,
)
from .sensor_helpers import compact_post, safe_iso_date as _safe_iso_date
from .slug_helpers import (
    action_known_phones,
    is_phone_mobilepay_value,
    mask_phone_numbers,
    match_child_name,
    match_configured_child,
    slugify_child,
    validate_sms_href,
)

_LOGGER = logging.getLogger(__name__)
_EMPTY = frozenset({"", "n/a", "none", "null", "unknown", "unavailable", "not available"})
_GENERIC_CAL_TOKENS = frozenset(
    {"aula", "fodselsdag", "fodselsdage", "foedselsdag", "foedselsdage", "samtale", "samtaler", "kalender", "calendar"}
)
_STRIP_BLOCKS = re.compile(r"<(script|style|iframe|object|embed|noscript)\b[^>]*>.*?</\1>", re.I | re.S)
_EVENT_ATTR = re.compile(r"""\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.I)
_HTML_REPL = (
    (re.compile(r"<hr\b[^>]*/?>", re.I), "\n---\n"),
    (re.compile(r"<br\s*/?>", re.I), "\n"),
    (re.compile(r"<h[1-6]\b[^>]*>", re.I), "\n\n"),
    (re.compile(r"</h[1-6]>", re.I), "\n"),
    (re.compile(r"<li\b[^>]*>", re.I), "\n• "),
    (re.compile(r"</(?:p|div|li|tr|section|article|header|footer|ul|ol|table|blockquote)>", re.I), "\n"),
    (re.compile(r"<[^>]+>"), ""),
)
_JS_URI = re.compile(r"javascript\s*:", re.I)
_HTML_TAG_STRIP = re.compile(r"<[^>]+>")
_BARE_TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")
_BDAY_PREFIX = re.compile(r"^(?:[🎂🎈🎉🎁]+\s*|fødselsdag\s*:?\s*)+", re.I)
_WEEKDAYS = ("Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag")
_SHORT_DAYS = ("Man", "Tir", "Ons", "Tor", "Fre")


def clean_weekplan_html(raw: Any) -> str:
    """Strip unsafe HTML and convert a weekly letter into clean readable text."""
    if not isinstance(raw, str) or raw.strip().lower() in _EMPTY:
        return ""
    text = _JS_URI.sub("", _EVENT_ATTR.sub("", _STRIP_BLOCKS.sub("", raw.strip())))
    for pat, repl in _HTML_REPL:
        text = pat.sub(repl, text)
    text = html.unescape(text).replace("\xa0", " ")
    text = _HTML_TAG_STRIP.sub("", _JS_URI.sub("", _EVENT_ATTR.sub("", _STRIP_BLOCKS.sub("", text))))
    lines: list[str] = []
    prev_blank = True
    for line in text.splitlines():
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if not cleaned:
            if not prev_blank:
                lines.append("")
                prev_blank = True
        else:
            lines.append(cleaned)
            prev_blank = False
    while lines and not lines[-1]:
        lines.pop()
    out = "\n".join(lines)
    return "" if out.lower() in _EMPTY else out


def build_week_plans(
    hass: HomeAssistant, children_cfg: list[dict[str, Any]], today_date: date
) -> dict[str, dict[str, str]]:
    """Build sanitized current and next week plans per child."""
    cur_lbl, nxt_lbl = f"Uge {today_date.isocalendar().week}", f"Uge {(today_date + timedelta(days=7)).isocalendar().week}"
    plans: dict[str, dict[str, str]] = {}
    for cfg in children_cfg:
        name, sid = str(cfg.get(CONF_CHILD_NAME) or "").strip(), str(cfg.get(CONF_CHILD_SENSOR) or "").strip()
        if not name or not sid or not (st := hass.states.get(sid)):
            continue
        attrs = st.attributes or {}
        cur, nxt = clean_weekplan_html(attrs.get("ugeplan")), clean_weekplan_html(attrs.get("ugeplan_next"))
        if cur or nxt:
            plans[name] = {"current_html_clean": cur, "next_html_clean": nxt, "current_week_label": cur_lbl, "next_week_label": nxt_lbl}
    return plans


def _parse_hhmm(raw: Any) -> tuple[str | None, str | None]:
    d_iso, hhmm = _parse_event_dt(raw)
    if d_iso or hhmm:
        return d_iso, hhmm
    if isinstance(raw, str) and (m := _BARE_TIME.match(raw.strip())):
        return None, f"{int(m.group(1)):02d}:{m.group(2)}"
    return None, None


def _minutes_diff(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    try:
        sh, sm, eh, em = (*(int(p) for p in start.split(":", 1)), *(int(p) for p in end.split(":", 1)))
    except ValueError:
        return None
    diff = (eh * 60 + em) - (sh * 60 + sm)
    return diff if diff >= 0 else None


def extract_sleep_by_child(
    hass: HomeAssistant, children_cfg: list[dict[str, Any]], today_iso: str
) -> dict[str, list[dict[str, Any]]]:
    """Extract today-validated daycare sleepIntervals per child."""
    result: dict[str, list[dict[str, Any]]] = {}
    for cfg in children_cfg:
        name, sid = str(cfg.get(CONF_CHILD_NAME) or "").strip(), str(cfg.get(CONF_CHILD_SENSOR) or "").strip()
        if not name or not sid or not (st := hass.states.get(sid)):
            continue
        attrs = st.attributes or {}
        if not isinstance((raw_list := attrs.get("sleepIntervals")), list) or not raw_list:
            continue
        sensor_date = str(attrs.get("date") or attrs.get("sleepDate") or "").strip()[:10]
        cleaned: list[dict[str, Any]] = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            raw_s = item.get("startTime") or item.get("start") or item.get("startDateTime") or item.get("from")
            raw_e = item.get("endTime") or item.get("end") or item.get("endDateTime") or item.get("to")
            exp_date = str(item.get("date") or item.get("sleepDate") or item.get("day") or "").strip()[:10]
            s_date, s_hhmm = _parse_hhmm(raw_s)
            if not s_hhmm or (s_date or exp_date or sensor_date) != today_iso or (exp_date and exp_date != today_iso):
                continue
            e_date, e_hhmm = _parse_hhmm(raw_e) if raw_e else (None, None)
            if not (e_date and e_date < today_iso):
                cleaned.append({"start": s_hhmm, "end": e_hhmm, "duration_min": _minutes_diff(s_hhmm, e_hhmm)})
        if cleaned:
            result[name] = sorted(cleaned, key=lambda x: x["start"])
    return result


def format_sleep_summary(intervals: list[dict[str, Any]] | None) -> str | None:
    """Format validated today sleep intervals into a compact Danish string."""
    parts: list[str] = []
    for iv in intervals or []:
        start, end, dur = iv.get("start"), iv.get("end"), iv.get("duration_min")
        if not start:
            continue
        if not end:
            parts.append(f"{start}–nu")
        elif isinstance(dur, int) and dur > 0:
            h, m = divmod(dur, 60)
            parts.append(f"{start}–{end} ({f'{h}t {m}m' if h and m else (f'{h}t' if h else f'{m}m')})")
        else:
            parts.append(f"{start}–{end}")
    return ", ".join(parts) if parts else None


def _match_child(hint: str, configured: list[str], fallback: str = "") -> str:
    return match_child_name(hint, configured, fallback)


def _infer_cal_child(eid: str, friendly: str, configured: list[str]) -> str:
    slug = eid.split(".")[-1]
    slug_part = slug.split("_", 1)[-1] if "_" in slug else slug
    if (matched := match_configured_child(slug_part, configured)) is not None:
        return matched
    if friendly.strip() and (matched := match_configured_child(friendly, configured)) is not None:
        return matched
    slug_tokens = [
        tok for tok in slugify_child(slug).split("_")
        if tok and tok not in _GENERIC_CAL_TOKENS
    ]
    if slug_tokens:
        return " ".join(t.capitalize() for t in slug_tokens)
    friendly_tokens = [
        tok for tok in friendly.strip().split()
        if (folded := slugify_child(tok)) and folded not in _GENERIC_CAL_TOKENS
    ]
    return friendly_tokens[-1].capitalize() if friendly_tokens else ""


def _split_prefix(summary: str, default_child: str, configured: list[str]) -> tuple[str, str]:
    if ":" in summary:
        pre, rest = summary.split(":", 1)
        p = pre.strip()
        if p and rest.strip():
            matched = match_configured_child(p, configured)
            if matched is not None:
                return matched, rest.strip()
            if default_child and p.lower() == default_child.lower():
                return default_child, rest.strip()
    return default_child, summary.strip()


async def _async_get_cal_events(hass: HomeAssistant, eid: str, start_dt: datetime, end_dt: datetime) -> list[dict[str, Any]]:
    try:
        resp = await hass.services.async_call(
            "calendar", "get_events",
            {"entity_id": eid, "start_date_time": start_dt.isoformat(), "end_date_time": end_dt.isoformat()},
            blocking=True, return_response=True,
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Skipping calendar %s: %s", eid, err)
        return []
    cal = resp.get(eid) if isinstance(resp, dict) else {}
    return [ev for ev in (cal.get("events") if isinstance(cal, dict) else []) or [] if isinstance(ev, dict)]


async def _async_scan_calendars(
    hass: HomeAssistant, keywords: tuple[str, ...], children_cfg: list[dict[str, Any]],
    now_local: datetime, days_ahead: int,
) -> tuple[list[str], list[tuple[str, dict[str, Any], str, int]]]:
    configured = [str(c.get(CONF_CHILD_NAME) or "").strip() for c in children_cfg if c.get(CONF_CHILD_NAME)]
    today_d, start_dt = now_local.date(), now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    end_dt, rows = start_dt + timedelta(days=days_ahead + 1), []
    for st in hass.states.async_all("calendar"):
        if not any(kw in st.entity_id.lower() for kw in keywords):
            continue
        cal_child = _infer_cal_child(st.entity_id, str((st.attributes or {}).get("friendly_name") or ""), configured)
        for ev in await _async_get_cal_events(hass, st.entity_id, start_dt, end_dt):
            ev_date, _ = _parse_event_dt(ev.get("start"))
            parsed_d = _safe_iso_date(ev_date)
            if parsed_d is not None and str(ev.get("summary") or "").strip() and 0 <= (days := (parsed_d - today_d).days) <= days_ahead:
                rows.append((cal_child, ev, parsed_d.isoformat(), days))
    return configured, rows


async def async_fetch_birthdays(
    hass: HomeAssistant, children_cfg: list[dict[str, Any]], now_local: datetime, days_ahead: int = 35
) -> list[dict[str, Any]]:
    """Auto-discover calendar.fodselsdage_* events for the next 35 days."""
    configured, rows = await _async_scan_calendars(hass, ("fodselsdag", "fødselsdag", "foedselsdag"), children_cfg, now_local, days_ahead)
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for cal_child, ev, ev_date, days in rows:
        child, rest = _split_prefix(str(ev["summary"]).strip(), cal_child, configured)
        name = _BDAY_PREFIX.sub("", rest).strip() or rest.strip()
        if (key := (ev_date, name.lower(), child.lower())) not in seen:
            seen.add(key)
            out.append({"date": ev_date, "name": name, "child": child, "days_until": days})
    return sorted(out, key=lambda x: (x["date"], x["child"].lower(), x["name"].lower()))


async def async_fetch_meetings(
    hass: HomeAssistant, children_cfg: list[dict[str, Any]], now_local: datetime, days_ahead: int = 60
) -> list[dict[str, Any]]:
    """Auto-discover calendar.samtaler_* events for the next 60 days."""
    configured, rows = await _async_scan_calendars(hass, ("samtaler", "samtale"), children_cfg, now_local, days_ahead)
    seen: set[tuple[str, str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for cal_child, ev, ev_date, days in rows:
        _, s_hhmm = _parse_event_dt(ev.get("start"))
        _, e_hhmm = _parse_event_dt(ev.get("end"))
        child, summary = _split_prefix(str(ev["summary"]).strip(), cal_child, configured)
        if (key := (ev_date, s_hhmm or "", summary.lower(), child.lower())) not in seen:
            seen.add(key)
            out.append({
                "date": ev_date, "start": s_hhmm, "end": e_hhmm, "summary": summary,
                "location": _clean_attr_str(ev.get("location")), "child": child, "days_until": days,
            })
    return sorted(out, key=lambda x: (x["date"], x["start"] or "99:99", x["child"].lower()))


async def async_build_week_schedules(
    hass: HomeAssistant, children_cfg: list[dict[str, Any]], now_local: datetime, active_day_iso: str
) -> dict[str, list[dict[str, Any]]]:
    """Build cleaned Mon..Fri timetables per child for the active school week."""
    active_d = _safe_iso_date(active_day_iso, now_local.date()) or now_local.date()
    monday = active_d - timedelta(days=active_d.weekday())
    week_dates = [monday + timedelta(days=i) for i in range(5)]
    start_dt = datetime(monday.year, monday.month, monday.day, tzinfo=now_local.tzinfo)
    end_dt = start_dt + timedelta(days=5)
    schedules: dict[str, list[dict[str, Any]]] = {}
    for cfg in children_cfg:
        name, cal_id = str(cfg.get(CONF_CHILD_NAME) or "").strip(), str(cfg.get(CONF_CHILD_CALENDAR) or "").strip()
        if not name or not cal_id or not hass.states.get(cal_id):
            continue
        raw_by_date: dict[str, list[dict[str, Any]]] = {}
        for ev in await _async_get_cal_events(hass, cal_id, start_dt, end_dt):
            summary = str(ev.get("summary") or "").strip()
            if not summary or _GENERELT_OM_UGEN_RE.match(summary):
                continue
            ev_date, s_hhmm = _parse_event_dt(ev.get("start"))
            if not ev_date:
                continue
            _, e_hhmm = _parse_event_dt(ev.get("end"))
            loc = str(ev.get("location") or "").strip()
            raw_by_date.setdefault(ev_date, []).append({
                "subject": _clean_lesson_subject(summary)[:60], "start": s_hhmm,
                "end": e_hhmm, "note": loc[:60] if loc else None,
            })
        days, any_lessons = [], False
        for idx, d in enumerate(week_dates):
            lessons = _consolidate_day_lessons(raw_by_date.get(d.isoformat(), []))[:MAX_LESSONS_PER_DAY]
            any_lessons = any_lessons or bool(lessons)
            days.append({"date": d.isoformat(), "weekday": _WEEKDAYS[idx], "short_day": _SHORT_DAYS[idx], "lessons": lessons})
        if any_lessons or str(cfg.get(CONF_CHILD_INSTITUTION_TYPE, "school")) == "school":
            schedules[name] = days
    return schedules


async def async_collect_rich_data(hass: HomeAssistant, coordinator: Any) -> dict[str, Any]:
    """Assemble full rich WebSocket payload without touching HA Recorder state."""
    from .sensor_helpers import resolve_family_active_window

    now_local = dt_util.now()
    data = coordinator.data or {}
    today_iso, _, active_day, active_day_label, _ = resolve_family_active_window(data)
    today_date = _safe_iso_date(today_iso, now_local.date()) or now_local.date()
    dismissed_map = getattr(coordinator, "dismissed_ids", {}) or {}
    rsvp_contacts: dict[str, dict[str, str]] = {}
    mobilepay_contacts: dict[str, str] = {}
    for a in data.get("actions") or []:
        if not isinstance(a, dict):
            continue
        aid = str(a.get("id") or "")
        if not aid or aid in dismissed_map:
            continue
        rsvp_phone = _clean_attr_str(a.get("rsvpPhone") or a.get("rsvp_phone"), 40)
        sms_href = validate_sms_href(a.get("smsRsvpHref") or a.get("sms_rsvp_href"))
        if rsvp_phone or sms_href:
            contact: dict[str, str] = {}
            if rsvp_phone:
                contact["rsvp_phone"] = rsvp_phone
            if sms_href:
                contact["sms_rsvp_href"] = sms_href
            rsvp_contacts[aid] = contact
        raw_mp = _clean_attr_str(a.get("mobilePayBox") or a.get("mobilepay_box"), 40)
        if raw_mp and is_phone_mobilepay_value(raw_mp):
            mobilepay_contacts[aid] = raw_mp
    dismissed_items = []
    for a in data.get("actions") or []:
        if not isinstance(a, dict) or not (aid := str(a.get("id") or "")) or aid not in dismissed_map:
            continue
        known = action_known_phones(a)
        dismissed_items.append({
            "id": aid, "child": a.get("child") or "", "date": a.get("date"), "deadline": a.get("deadline"),
            "type": a.get("type") or "husk", "stream": a.get("stream") or "kid_packing",
            "completion_kind": a.get("completionKind") or "pakket",
            "title": mask_phone_numbers(a.get("title") or "", known_phone=known)[:140],
            "time_place": mask_phone_numbers(a["timePlace"], known_phone=known) if a.get("timePlace") else None,
            "quote": mask_phone_numbers(a.get("quote") or "", known_phone=known)[:200],
            "source": a.get("source") or "prose",
            "dismissed_at": dismissed_map[aid],
        })
    return {
        "today": today_iso, "active_day": active_day,
        "active_day_label": active_day_label,
        "week_plans": build_week_plans(hass, coordinator.children_cfg, today_date),
        "week_schedules": await async_build_week_schedules(hass, coordinator.children_cfg, now_local, active_day),
        "birthdays": await async_fetch_birthdays(hass, coordinator.children_cfg, now_local),
        "meetings": await async_fetch_meetings(hass, coordinator.children_cfg, now_local),
        "sleep_by_child": extract_sleep_by_child(hass, coordinator.children_cfg, today_iso),
        "rsvp_contacts": rsvp_contacts,
        "mobilepay_contacts": mobilepay_contacts,
        "dismissed_items": dismissed_items,
        "posts": [compact_post(p) for p in (data.get("postSummaries") or [])[:20] if isinstance(p, dict)],
    }

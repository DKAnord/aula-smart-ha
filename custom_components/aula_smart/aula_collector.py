"""Read-only collector for Aula integration entities, calendars, and optional posts/messages."""

from __future__ import annotations

from datetime import datetime, timedelta
import html
import logging
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CHILD_CALENDAR, CONF_CHILD_INSTITUTION_TYPE, CONF_CHILD_NAME,
    CONF_CHILD_SENSOR, INST_PROFILE_IDS_KEY, MAX_COMMENT_LENGTH, MAX_LESSONS_PER_DAY,
)
from .slug_helpers import PHONE_MASK, is_phone_mobilepay_value, mask_phone_numbers, match_calendar_for_child

_LOGGER = logging.getLogger(__name__)
_AULA_ATTR_MARKERS = frozenset({"ugeplan", "ugeplan_next", "checkInTime", "checkOutTime", "entryTime", "exitTime"})
_EMPTY_ATTR_VALUES = frozenset({"", "n/a", "none", "null", "unknown", "unavailable"})
_GENERELT_OM_UGEN_RE = re.compile(r"^\s*generelt\s+om\s+ugen\s*$", re.IGNORECASE)
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HHMM_RE = re.compile(r"T(\d{2}:\d{2})")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_PAREN_ROLE_RE = re.compile(r"\(([^()]+)\)")
_OVERLAY_SUBJECTS = frozenset({"pæd", "støt", "støtte", "tima"})
_SUBJECT_ABBREV_MAP: dict[str, str] = {
    "dan": "Dansk", "mat": "Matematik", "idr": "Idræt", "eng": "Engelsk",
    "bil": "Billedkunst", "mus": "Musik", "n/t": "Natur/Tek", "nt": "Natur/Tek",
    "kri": "Kristendom", "hds": "Håndværk", "h&d": "Håndværk", "svø": "Svømning",
    "bib": "Bibliotek", "usu": "Understøttende", "bhk": "Børnehaveklasse", "mini sfo": "SFO",
}


def _has_substantive_ugeplan(attrs: dict[str, Any]) -> bool:
    """Return True when ugeplan or ugeplan_next has >40 chars of stripped text."""
    for key in ("ugeplan", "ugeplan_next"):
        if isinstance((raw := attrs.get(key)), str):
            plain = re.sub(r"\s+", " ", _HTML_TAG_RE.sub(" ", html.unescape(raw))).strip()
            if plain.lower() not in _EMPTY_ATTR_VALUES and len(plain) > 40:
                return True
    return False


def discover_aula_children(hass: HomeAssistant) -> list[dict[str, str]]:
    """Auto-discover Aula integration child sensors and matching schedule calendars."""
    calendars = [
        st.entity_id for st in hass.states.async_all("calendar")
        if "samtaler" not in st.entity_id and "fodselsdag" not in st.entity_id
    ]
    discovered: list[dict[str, str]] = []
    for state in hass.states.async_all("sensor"):
        attrs = state.attributes or {}
        if not any(k in attrs for k in _AULA_ATTR_MARKERS):
            continue
        if "source" in attrs and "ugeplan" not in attrs and "checkInTime" not in attrs:
            continue
        short_name = _infer_child_short_name(str(attrs.get("friendly_name") or state.entity_id), state.entity_id)
        discovered.append({
            CONF_CHILD_NAME: short_name, CONF_CHILD_SENSOR: state.entity_id,
            CONF_CHILD_CALENDAR: _match_calendar_for_child(short_name, calendars),
            CONF_CHILD_INSTITUTION_TYPE: "school" if _has_substantive_ugeplan(attrs) else "kindergarten",
        })
    discovered.sort(key=lambda c: c[CONF_CHILD_NAME].lower())
    return discovered


def _infer_child_short_name(friendly: str, entity_id: str) -> str:
    """Extract a clean child first name from a Aula integration sensor friendly name."""
    cleaned = friendly.strip()
    if " - " in cleaned:
        cleaned = cleaned.split(" - ")[-1].strip()
    elif " " in cleaned:
        cleaned = cleaned.split()[-1]
    return cleaned or entity_id.split(".")[-1].split("_")[-1].capitalize()


def _match_calendar_for_child(short_name: str, calendars: list[str]) -> str:
    """Find best matching Aula integration timetable calendar entity for a child."""
    return match_calendar_for_child(short_name, calendars)


def _normalize_presence_state(raw_state: Any) -> str | None:
    """Normalize Aula integration presence state (including numeric code '7' -> 'SFO')."""
    if raw_state is None:
        return None
    text = str(raw_state).strip()
    return "SFO" if text == "7" else (None if text.lower() in _EMPTY_ATTR_VALUES else text)


def _clean_attr_str(val: Any, max_len: int | None = None) -> str | None:
    """Clean optional string attribute and truncate to max_len if requested."""
    if val is None or (text := str(val).strip()).lower() in _EMPTY_ATTR_VALUES:
        return None
    return text[: max_len - 1].rstrip() + "…" if max_len is not None and len(text) > max_len else text


def _parse_event_dt(raw: Any) -> tuple[str | None, str | None]:
    """Parse calendar start/end into HA-local (YYYY-MM-DD, HH:MM or None for all-day)."""
    if isinstance(raw, datetime):
        local_dt = dt_util.as_local(raw) if raw.tzinfo is not None else raw
        return local_dt.date().isoformat(), local_dt.strftime("%H:%M")
    if raw is None or not (text := str(raw).strip()):
        return None, None
    if _DATE_ONLY_RE.fullmatch(text):
        return text, None
    if (parsed := dt_util.parse_datetime(text)) is not None:
        local_dt = dt_util.as_local(parsed) if parsed.tzinfo is not None else parsed
        return local_dt.date().isoformat(), local_dt.strftime("%H:%M")
    if _DATE_ONLY_RE.fullmatch(text[:10]):
        match = _HHMM_RE.search(text)
        return text[:10], match.group(1) if match else None
    return None, None


def _clean_lesson_subject(raw_summary: str) -> str:
    """Strip Aula teacher names after ',' and expand common Danish school abbreviations."""
    base = raw_summary.split(",", 1)[0].strip() or raw_summary.strip()
    norm = re.sub(r"\s+", " ", base).strip()
    return _SUBJECT_ABBREV_MAP.get(norm.rstrip(".").lower(), norm)


def _is_overlay_subject(subject: str) -> bool:
    """Return True for co-teacher/support overlay subjects (PÆD, Støt, Støtte, TIMA)."""
    return subject.rstrip(".").lower() in _OVERLAY_SUBJECTS


def _hhmm_to_min(hhmm: Any) -> int | None:
    """Parse HH:MM into minutes since midnight, or None when absent/invalid."""
    if not isinstance(hhmm, str) or ":" not in hhmm:
        return None
    h_s, m_s = hhmm.strip().split(":", 1)
    if not (h_s.isdigit() and m_s.isdigit()):
        return None
    h, m = int(h_s), int(m_s)
    return h * 60 + m if 0 <= h <= 23 and 0 <= m <= 59 else None


def _coalesce_main_intervals(raw_items: list[dict[str, Any]]) -> list[tuple[int, int]]:
    """Return sorted, merged [start_min, end_min] intervals occupied by non-overlay lessons."""
    spans = sorted(
        (s, e)
        for i in raw_items
        if not _is_overlay_subject(i["subject"])
        and (s := _hhmm_to_min(i.get("start"))) is not None
        and (e := _hhmm_to_min(i.get("end"))) is not None
        and e >= s
    )
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def _is_suppressed_overlay(
    item: dict[str, Any], main_starts: set[Any], main_spans: list[tuple[int, int]]
) -> bool:
    """Return True when a co-teacher overlay falls inside an occupied main lesson interval."""
    if not _is_overlay_subject(item["subject"]):
        return False
    ov_s, ov_e = _hhmm_to_min(item.get("start")), _hhmm_to_min(item.get("end"))
    if ov_s is not None and ov_e is not None and ov_e > ov_s:
        return any(ms <= ov_s and ov_e <= me for ms, me in main_spans)
    if ov_s is not None:
        return item.get("start") in main_starts or any(ms <= ov_s < me for ms, me in main_spans)
    return item.get("start") in main_starts


def _consolidate_day_lessons(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop support overlays inside occupied intervals, deduplicate, and merge adjacent blocks."""
    main_starts = {i.get("start") for i in raw_items if not _is_overlay_subject(i["subject"])}
    main_spans = _coalesce_main_intervals(raw_items)
    deduped: dict[tuple[str | None, str], dict[str, Any]] = {}
    for item in raw_items:
        if _is_suppressed_overlay(item, main_starts, main_spans):
            continue
        key = (item["start"], item["subject"].lower())
        if (ex := deduped.get(key)) is None:
            deduped[key] = dict(item)
            continue
        if item["end"] and (not ex["end"] or item["end"] > ex["end"]):
            ex["end"] = item["end"]
        ex["note"] = ex["note"] or item["note"]
    merged: list[dict[str, Any]] = []
    last_by_subj: dict[str, dict[str, Any]] = {}
    for item in sorted(deduped.values(), key=lambda x: (x["start"] or "99:99", x["subject"].lower())):
        subj_key = item["subject"].lower()
        prev = last_by_subj.get(subj_key)
        prev_note = (prev.get("note") or "").strip() if prev is not None else ""
        item_note = (item.get("note") or "").strip()
        notes_compatible = (
            prev_note == item_note
            or (not prev_note and "aflyst" not in item_note.lower())
            or (not item_note and "aflyst" not in prev_note.lower())
        )
        if (
            prev is not None
            and prev["end"]
            and item["start"]
            and prev["end"] == item["start"]
            and notes_compatible
        ):
            if item["end"] and item["end"] > prev["end"]:
                prev["end"] = item["end"]
            prev["note"] = prev["note"] or item["note"]
            continue
        entry = dict(item)
        merged.append(entry)
        last_by_subj[subj_key] = entry
    return merged


def format_picked_up_short(raw: Any) -> str | None:
    """Shorten Aula exitWith like 'Anders Jensen (Far)' -> 'Far' or 'Sofie Hansen' -> 'Sofie'."""
    if not (text := _clean_attr_str(raw)):
        return None
    for match in reversed(_PAREN_ROLE_RE.findall(text)):
        role = match.strip()
        if role and len(role) <= 14 and not is_phone_mobilepay_value(role) and mask_phone_numbers(role) == role:
            return role
    cleaned = mask_phone_numbers(text)
    for token in cleaned.split():
        cand = token.strip(" ,;:-()")
        if not cand or PHONE_MASK in cand or is_phone_mobilepay_value(cand) or mask_phone_numbers(cand) != cand:
            continue
        return cand[:15].rstrip() + "…" if len(cand) > 16 else cand
    return None


def _is_state_available(state: Any) -> bool:
    return state is not None and str(state.state or "").lower() not in ("unavailable", "unknown")


def collect_children_status(
    hass: HomeAssistant, children_cfg: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Collect a compact live status snapshot per configured child."""
    statuses: list[dict[str, Any]] = []
    for cfg in children_cfg:
        sensor_id, cal_id = str(cfg.get(CONF_CHILD_SENSOR, "")).strip(), str(cfg.get(CONF_CHILD_CALENDAR, "")).strip()
        state = hass.states.get(sensor_id) if sensor_id else None
        attrs = dict(state.attributes) if state else {}
        inst_type = str(cfg.get(CONF_CHILD_INSTITUTION_TYPE, "school"))
        if _is_state_available(state):
            if inst_type == "kindergarten" and _has_substantive_ugeplan(attrs):
                inst_type = "school"
            elif inst_type == "school" and not cal_id and not _has_substantive_ugeplan(attrs):
                inst_type = "kindergarten"
        picked_up_short = format_picked_up_short(_clean_attr_str(attrs.get("exitWith")))
        raw_comment = _clean_attr_str(attrs.get("comment"))
        statuses.append({
            "name": str(cfg.get(CONF_CHILD_NAME, "")).strip(),
            "institution_type": inst_type,
            "presence_state": _normalize_presence_state(state.state if state else None),
            "check_in": _clean_attr_str(attrs.get("checkInTime")), "check_out": _clean_attr_str(attrs.get("checkOutTime")),
            "expected_in": _clean_attr_str(attrs.get("entryTime")), "expected_out": _clean_attr_str(attrs.get("exitTime")),
            "picked_up_short": picked_up_short,
            "location": mask_phone_numbers(_clean_attr_str(attrs.get("location"))) if attrs.get("location") else None,
            "comment": _clean_attr_str(mask_phone_numbers(raw_comment), MAX_COMMENT_LENGTH) if raw_comment else None,
        })
    return statuses


async def async_collect_reconcile_and_snapshot(
    hass: HomeAssistant, *, children_cfg: list[dict[str, Any]], enabled_gear_rules: list[str],
    evening_flip_hour: int, enable_posts_messages: bool, use_onnx_gate: bool,
    notes: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Collect /v1/reconcile payload plus live status and compact day timetables."""
    now_local = dt_util.now()
    today_date = now_local.date()
    today_iso, tomorrow_date = today_date.isoformat(), today_date + timedelta(days=1)
    tomorrow_iso = tomorrow_date.isoformat()
    next_school_iso = (
        tomorrow_date + timedelta(days=2 if tomorrow_date.weekday() == 5 else (1 if tomorrow_date.weekday() == 6 else 0))
    ).isoformat()
    children_status = collect_children_status(hass, children_cfg)
    children_payload: list[dict[str, Any]] = []
    today_map, tomorrow_map, next_school_map = {}, {}, {}
    configured_sensors, available_sensors = 0, 0

    for cfg, status in zip(children_cfg, children_status):
        name = status["name"]
        sensor_id, cal_id = str(cfg.get(CONF_CHILD_SENSOR, "")).strip(), str(cfg.get(CONF_CHILD_CALENDAR, "")).strip()
        state = hass.states.get(sensor_id) if sensor_id else None
        if sensor_id:
            configured_sensors += 1
            if _is_state_available(state):
                available_sensors += 1
        attrs = dict(state.attributes) if _is_state_available(state) else {}
        week_plans = [
            {"weekKey": wk, "provider": "Aula", "html": raw_html}
            for ak, wk in (("ugeplan", "denne_uge"), ("ugeplan_next", "naeste_uge"))
            if isinstance((raw_html := attrs.get(ak)), str) and len(raw_html.strip()) > 20
        ]
        lessons, by_date = (
            await _async_fetch_timetable_bundle(hass, cal_id, now_local, (today_iso, tomorrow_iso, next_school_iso))
            if cal_id else ([], {})
        )
        if status["institution_type"] == "school" and _is_state_available(state) and not _has_substantive_ugeplan(attrs) and not lessons:
            status["institution_type"] = "kindergarten"
        if name:
            today_map[name], tomorrow_map[name], next_school_map[name] = (
                by_date.get(today_iso, []), by_date.get(tomorrow_iso, []), by_date.get(next_school_iso, []),
            )
        children_payload.append({
            "name": name, "institutionType": status["institution_type"],
            "presenceState": status["presence_state"], "pickedUpBy": status["picked_up_short"],
            "weekPlans": week_plans, "timetableLessons": lessons,
            "enabledGearRules": enabled_gear_rules,
        })

    posts = await _async_fetch_aula_posts_readonly(hass) if enable_posts_messages else []
    messages = await _async_fetch_aula_messages_readonly(hass) if enable_posts_messages else []
    payload = {
        "today": today_iso, "isEveningWindow": now_local.hour >= evening_flip_hour,
        "useOnnxGate": use_onnx_gate, "children": children_payload,
        "posts": posts, "messages": messages, "notes": notes,
    }
    snapshot = {
        "children_status": children_status, "today_lessons": today_map,
        "tomorrow_lessons": tomorrow_map, "next_school_day_lessons": next_school_map,
        "lessons_by_date": {today_iso: today_map, tomorrow_iso: tomorrow_map, next_school_iso: next_school_map},
        "all_children_unavailable": configured_sensors > 0 and available_sensors == 0,
        "any_child_unavailable": configured_sensors > 0 and available_sensors < configured_sensors,
    }
    return payload, snapshot


async def async_collect_reconcile_payload(hass: HomeAssistant, **kwargs: Any) -> dict[str, Any]:
    """Assemble a complete /v1/reconcile payload from live HA Aula entities."""
    payload, _ = await async_collect_reconcile_and_snapshot(hass, **kwargs)
    return payload


async def _async_fetch_timetable_bundle(
    hass: HomeAssistant, calendar_entity_id: str, now_local: datetime, wanted_dates: tuple[str, ...],
) -> tuple[list[dict[str, str]], dict[str, list[dict[str, Any]]]]:
    """Read next 14 days of lessons plus compact schedules for wanted_dates."""
    if not hass.states.get(calendar_entity_id):
        return [], {}
    start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        resp = await hass.services.async_call(
            "calendar", "get_events",
            {"entity_id": calendar_entity_id, "start_date_time": start.isoformat(),
             "end_date_time": (start + timedelta(days=14)).isoformat()},
            blocking=True, return_response=True,
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Skipping calendar %s: %s", calendar_entity_id, err)
        return [], {}

    cal_data = resp.get(calendar_entity_id) if isinstance(resp, dict) else {}
    events = cal_data.get("events") if isinstance(cal_data, dict) else []
    raw_by_date: dict[str, list[dict[str, Any]]] = {}
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        summary = str(ev.get("summary") or "").strip()
        if not summary or _GENERELT_OM_UGEN_RE.match(summary):
            continue
        date_iso, start_hhmm = _parse_event_dt(ev.get("start"))
        if not date_iso:
            continue
        _, end_hhmm = _parse_event_dt(ev.get("end"))
        loc = mask_phone_numbers(str(ev.get("location") or "").strip()).strip()
        raw_by_date.setdefault(date_iso, []).append({
            "subject": _clean_lesson_subject(summary)[:60], "start": start_hhmm,
            "end": end_hhmm, "note": loc[:60] if loc else None,
        })

    lessons: list[dict[str, str]] = []
    buckets: dict[str, list[dict[str, Any]]] = {d: [] for d in set(wanted_dates)}
    for date_iso in sorted(raw_by_date):
        consolidated = _consolidate_day_lessons(raw_by_date[date_iso])
        lessons.extend(
            {"date": date_iso, "subject": item["subject"],
             **({"start": item["start"]} if item.get("start") else {}),
             **({"end": item["end"]} if item.get("end") else {}),
             **({"note": item["note"]} if item.get("note") else {})}
            for item in consolidated
        )
        if date_iso in buckets:
            buckets[date_iso] = consolidated[:MAX_LESSONS_PER_DAY]
    return lessons, buckets


async def _async_aula_api_get(hass: HomeAssistant, uri: str, label: str) -> Any:
    """Invoke Aula integration read-only GET api_call safely."""
    try:
        return await hass.services.async_call("aula", "api_call", {"uri": uri}, blocking=True, return_response=True)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Read-only Aula %s skipped: %s", label, err)
        return None


async def _async_get_institution_profile_ids(hass: HomeAssistant) -> list[str]:
    """Discover the logged-in parent's Aula institutionProfileIds read-only (cached)."""
    cache_key = INST_PROFILE_IDS_KEY
    if isinstance((cached := hass.data.get(cache_key)), list) and cached:
        return cached
    resp = await _async_aula_api_get(hass, "?method=profiles.getProfilesByLogin", "profiles lookup")
    ids = list(dict.fromkeys(
        str(item["id"])
        for prof in _unwrap_aula_list(resp, "profiles") if isinstance(prof, dict)
        for key in ("institutionProfiles", "children")
        for item in (prof.get(key) or []) if isinstance(item, dict) and item.get("id") is not None
    ))
    if ids:
        hass.data[cache_key] = ids
    return ids


def _bound_post_title_and_html(
    title: str, body_html: str, max_len: int = 256
) -> tuple[str, str]:
    """Bound post/message titles to engine limits while keeping full text in html."""
    if len(title) <= max_len:
        return title, body_html
    escaped = f"<p>{html.escape(title)}</p>"
    combined = f"{escaped}\n{body_html}" if body_html else escaped
    return title[:max_len], combined


async def _async_fetch_aula_posts_readonly(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Fetch recent Aula posts strictly read-only (GET) via aula.api_call."""
    if not hass.services.has_service("aula", "api_call"):
        return []
    id_query = "".join(f"&institutionProfileIds[]={i}" for i in await _async_get_institution_profile_ids(hass))
    resp = await _async_aula_api_get(hass, f"?method=posts.getAllPosts&parent=profile&index=0&limit=10{id_query}", "posts fetch")
    out: list[dict[str, Any]] = []
    for p in _unwrap_aula_list(resp, "posts")[:10]:
        if isinstance(p, dict) and (pid := str(p.get("id") or "").strip()):
            title, content = str(p.get("title") or "").strip(), p.get("content")
            body = str(content.get("html") or "") if isinstance(content, dict) else str(content or "")
            if title or body:
                bounded_title, bounded_body = _bound_post_title_and_html(title, body)
                out.append({
                    "id": pid[:256],
                    "kind": "post",
                    "publishedAt": str(p.get("publishAt") or p.get("timestamp") or "")[:256],
                    "title": bounded_title,
                    "html": bounded_body,
                })
    return out


async def _async_fetch_aula_messages_readonly(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Fetch recent Aula inbox threads strictly read-only (never marks read)."""
    if not hass.services.has_service("aula", "api_call"):
        return []
    resp = await _async_aula_api_get(hass, "?method=messaging.getThreads&sortOn=date&orderDirection=desc&page=0", "threads fetch")
    out: list[dict[str, Any]] = []
    for th in _unwrap_aula_list(resp, "threads")[:6]:
        if isinstance(th, dict) and (tid := str(th.get("id") or "").strip()):
            subject, latest, pub, body_html = str(th.get("subject") or "").strip(), th.get("latestMessage"), str(th.get("startedTime") or ""), ""
            if isinstance(latest, dict):
                pub, txt = str(latest.get("sendDateTime") or pub), latest.get("text")
                body_html = str(txt.get("html") or txt.get("text") or "") if isinstance(txt, dict) else str(txt or "")
            if subject or body_html:
                bounded_subj, bounded_body = _bound_post_title_and_html(subject, body_html)
                out.append({
                    "id": tid[:256],
                    "kind": "message",
                    "publishedAt": pub[:256],
                    "title": bounded_subj,
                    "html": bounded_body,
                })
    return out


def _unwrap_aula_list(resp: Any, key: str) -> list[Any]:
    """Unwrap Aula integration api_call response shapes safely."""
    if not isinstance(resp, dict) or not isinstance((data := resp.get("data", resp)), dict):
        return []
    inner = data.get("data", data)
    return inner[key] if isinstance(inner, dict) and isinstance(inner.get(key), list) else (data[key] if isinstance(data.get(key), list) else [])

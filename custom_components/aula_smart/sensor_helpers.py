"""Pure formatting, budget, and active-day helpers for Aula Smart entities."""

from __future__ import annotations

from datetime import date, timedelta
import json
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.util import dt as dt_util

from .aula_collector import format_picked_up_short
from .const import DOMAIN, MAX_SENSOR_ATTR_BYTES, VERSION
from .slug_helpers import validate_sms_href

_DANISH_WEEKDAYS = ("Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag", "Søndag")
_ITEM_LIST_KEYS = ("items", "today_items", "tomorrow_items", "active_day_items", "active_items")
_LESSON_KEYS = ("today_lessons", "tomorrow_lessons", "active_lessons")


def device_info(entry: ConfigEntry) -> DeviceInfo:
    """Shared HA DeviceInfo for all Aula Smart (Local) entities."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Aula Smart (Local)",
        manufacturer="DKAnord / skole-parser",
        model="Local Engine",
        sw_version=VERSION,
        entry_type=DeviceEntryType.SERVICE,
    )


def safe_iso_date(raw: Any, fallback: date | None = None) -> date | None:
    """Parse an ISO YYYY-MM-DD (or YYYY-MM-DD[T ]...) prefix safely."""
    if not isinstance(raw, str):
        return fallback
    text = raw.strip()
    if len(text) < 10 or (len(text) > 10 and text[10] not in ("T", "t", " ")):
        return fallback
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return fallback


def get_active_date_iso(today_iso: str, show_tomorrow: bool) -> str:
    """Return next school day ISO date, rolling Saturday/Sunday forward to Monday."""
    base = safe_iso_date(today_iso) or dt_util.now().date()
    target = base + timedelta(days=1) if show_tomorrow else base
    if target.weekday() >= 5:
        target += timedelta(days=7 - target.weekday())
    return target.isoformat()


def is_weekend_rollover(today_iso: str, show_tomorrow: bool) -> bool:
    """Return True when active_day rolls past a weekend onto Monday."""
    base = safe_iso_date(today_iso) or dt_util.now().date()
    return base.weekday() >= 5 or (base + timedelta(days=1) if show_tomorrow else base).weekday() >= 5


def format_active_day_label(today_iso: str, active_day_iso: str) -> str:
    """Return Danish active day label ('I dag', 'I morgen', or 'Mandag 14/12')."""
    base = safe_iso_date(today_iso) or dt_util.now().date()
    target = safe_iso_date(active_day_iso)
    if target is None:
        return str(active_day_iso or "").strip() or "I dag"
    if target == base:
        return "I dag"
    if base.weekday() < 5 and target == base + timedelta(days=1):
        return "I morgen"
    return f"{_DANISH_WEEKDAYS[target.weekday()]} {target.day}/{target.month}"


def merge_children_status(
    live_statuses: list[dict[str, Any]], engine_children: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge live Aula integration status dicts with engine show_tomorrow/flip_reason."""
    engine_by_name = {
        str(c.get("name") or "").lower(): c for c in engine_children if isinstance(c, dict) and c.get("name")
    }
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for status in live_statuses:
        if not isinstance(status, dict):
            continue
        key = str(status.get("name") or "").lower()
        seen.add(key)
        view = engine_by_name.get(key, {})
        base_status = {k: v for k, v in status.items() if k != "picked_up_by"}
        merged.append({
            **base_status,
            "picked_up_short": view.get("pickedUpShort") or status.get("picked_up_short") or format_picked_up_short(status.get("picked_up_by")),
            "sleep_today": status.get("sleep_today"),
            "show_tomorrow": bool(view.get("showTomorrow", status.get("show_tomorrow", False))),
            "flip_reason": str(view.get("flipReason") or status.get("flip_reason") or "today"),
            "active_day": view.get("activeDay") or status.get("active_day"),
            "active_day_label": view.get("activeDayLabel") or status.get("active_day_label"),
        })
    for key, view in engine_by_name.items():
        if key not in seen:
            merged.append({
                "name": str(view.get("name") or ""), "institution_type": "school", "presence_state": None,
                "check_in": None, "check_out": None, "expected_in": None, "expected_out": None,
                "picked_up_short": view.get("pickedUpShort"), "location": None,
                "comment": None, "sleep_today": None, "show_tomorrow": bool(view.get("showTomorrow", False)),
                "flip_reason": str(view.get("flipReason") or "today"), "active_day": view.get("activeDay"),
                "active_day_label": view.get("activeDayLabel"),
            })
    return merged


def resolve_lessons_for_date(
    data: dict[str, Any], target_date: str, today_iso: str, tomorrow_iso: str
) -> dict[str, list[dict[str, Any]]]:
    """Resolve child -> lessons map for target_date, supporting weekend rollover."""
    by_date = data.get("lessons_by_date")
    if isinstance(by_date, dict) and isinstance(by_date.get(target_date), dict):
        return by_date[target_date]
    if target_date == today_iso:
        return data.get("today_lessons") or {}
    if target_date == tomorrow_iso:
        return data.get("tomorrow_lessons") or {}
    next_school = data.get("next_school_day_lessons")
    if isinstance(next_school, dict) and target_date == get_active_date_iso(today_iso, True):
        return next_school
    return data.get("active_lessons") or {}


def compact_item(action: dict[str, Any], completed_ids: dict[str, str]) -> dict[str, Any]:
    """Build a Recorder-friendly (<16 KB total) structured dict for dashboards."""
    aid = str(action.get("id") or "")
    return {
        "id": aid,
        "child": action.get("child") or "",
        "date": action.get("date"),
        "deadline": action.get("deadline"),
        "type": action.get("type") or "husk",
        "stream": action.get("stream") or "kid_packing",
        "completion_kind": action.get("completionKind") or "pakket",
        "title": str(action.get("title") or "")[:140],
        "time_place": action.get("timePlace"),
        "rsvp_phone": action.get("rsvpPhone"),
        "mobilepay_box": action.get("mobilePayBox"),
        "amount_dkk": action.get("amountDkk"),
        "sms_rsvp_href": validate_sms_href(action.get("smsRsvpHref") or action.get("sms_rsvp_href")),
        "quote": str(action.get("quote") or "")[:200],
        "source": action.get("source") or "prose",
        "completed": aid in completed_ids,
    }


def compact_post(post: dict[str, Any]) -> dict[str, Any]:
    """Build a bounded post summary dict safe for HA Recorder attributes."""
    out: dict[str, Any] = {
        "id": str(post.get("id") or "")[:128],
        "kind": str(post.get("kind") or "post")[:24],
        "title": str(post.get("title") or "")[:140],
        "summary": str(post.get("summary") or "")[:240],
        "relevant": bool(post.get("relevant", False)),
    }
    if post.get("publishedAt"):
        out["publishedAt"] = str(post["publishedAt"])[:40]
    if post.get("child"):
        out["child"] = str(post["child"])[:60]
    if post.get("reason"):
        out["reason"] = str(post["reason"])[:120]
    if "actionCount" in post:
        out["actionCount"] = int(post.get("actionCount") or 0)
    return out


def resolve_children_status(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return merged children_status, synthesizing fallback entries if absent."""
    raw_status = data.get("children_status")
    engine_children = data.get("children") or []
    if isinstance(raw_status, list) and raw_status:
        return merge_children_status(raw_status, engine_children)
    return merge_children_status([], engine_children)


def resolve_family_active_window(data: dict[str, Any]) -> tuple[str, str, str, str, bool]:
    """Return (today, tomorrow, active_day, active_day_label, is_weekend_rollover)."""
    today_date = safe_iso_date(data.get("today")) or dt_util.now().date()
    today = today_date.isoformat()
    tomorrow = (today_date + timedelta(days=1)).isoformat()
    child_views = data.get("children") or []
    children_status = resolve_children_status(data)
    any_tomorrow = any(bool(c.get("show_tomorrow")) for c in children_status) or any(
        isinstance(c, dict) and bool(c.get("showTomorrow")) for c in child_views
    )
    raw_active = data.get("activeDay")
    parsed_active = safe_iso_date(raw_active)
    active_day = (
        parsed_active.isoformat()
        if parsed_active is not None
        else get_active_date_iso(today, any_tomorrow)
    )
    raw_label = str(data.get("activeDayLabel") or "").strip()
    active_day_label = (
        raw_label
        if raw_label and (parsed_active is not None or not raw_active)
        else format_active_day_label(today, active_day)
    )
    weekend_roll = (
        bool(data["isWeekendRollover"])
        if "isWeekendRollover" in data
        else is_weekend_rollover(today, any_tomorrow)
    )
    return today, tomorrow, active_day, active_day_label, weekend_roll


def resolve_child_active_window(
    data: dict[str, Any], view: dict[str, Any], *, show_tomorrow: bool
) -> tuple[str, str, str, str, bool]:
    """Return (today, tomorrow, active_day, active_day_label, is_weekend_rollover) for a child."""
    today_date = safe_iso_date(data.get("today")) or dt_util.now().date()
    today = today_date.isoformat()
    tomorrow = (today_date + timedelta(days=1)).isoformat()
    raw_active = view.get("activeDay")
    parsed_active = safe_iso_date(raw_active)
    active_day = (
        parsed_active.isoformat()
        if parsed_active is not None
        else get_active_date_iso(today, show_tomorrow)
    )
    raw_label = str(view.get("activeDayLabel") or "").strip()
    active_day_label = (
        raw_label
        if raw_label and (parsed_active is not None or not raw_active)
        else format_active_day_label(today, active_day)
    )
    weekend_roll = (
        bool(view["isWeekendRollover"])
        if "isWeekendRollover" in view
        else is_weekend_rollover(today, show_tomorrow)
    )
    return today, tomorrow, active_day, active_day_label, weekend_roll


def lookup_child_lessons(lessons_map: Any, child_name: str) -> list[dict[str, Any]]:
    """Case-insensitive lookup of a single child's day lessons."""
    if not isinstance(lessons_map, dict):
        return []
    if child_name in lessons_map and isinstance(lessons_map[child_name], list):
        return list(lessons_map[child_name])
    needle = child_name.lower()
    for key, val in lessons_map.items():
        if str(key).lower() == needle and isinstance(val, list):
            return list(val)
    return []


def prefix_child_title(child: str, title: str) -> str:
    """Prefix title with 'Child: ' unless title already begins with 'child:' or 'child '."""
    if not child:
        return title
    low_title, low_child = title.lower(), child.lower()
    if low_title.startswith(f"{low_child}:") or low_title.startswith(f"{low_child} "):
        return title
    return f"{child}: {title}"


def format_items_summary(
    items: list[dict[str, Any]],
    *,
    include_child: bool = True,
    only_open: bool = True,
    empty_text: str = "Intet at pakke",
    done_text: str = "Alt er pakket ✓",
    max_len: int = 220,
) -> str:
    """Build a short DIY-friendly 1-line summary for Tile, Markdown, or TTS."""
    source = [i for i in items if not i.get("completed")] if only_open else list(items)
    if not source:
        return done_text if (only_open and items) else empty_text
    parts: list[str] = []
    for item in source[:6]:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        child = str(item.get("child") or "").strip()
        parts.append(prefix_child_title(child, title) if include_child else title)
    text = " · ".join(parts) if parts else empty_text
    return text if len(text) <= max_len else f"{text[: max_len - 1].rstrip()}…"


def format_lessons_summary(lessons: list[dict[str, Any]]) -> str | None:
    """Build a compact 1-line lesson summary (e.g. '08:00–13:15 · Dansk, Idræt')."""
    if not lessons:
        return None
    starts = sorted(str(x.get("start") or "") for x in lessons if x.get("start"))
    ends = sorted(str(x.get("end") or "") for x in lessons if x.get("end"))
    span = f"{starts[0]}–{ends[-1]}" if starts and ends else (starts[0] if starts else "")
    subjects: list[str] = []
    seen: set[str] = set()
    for lesson in lessons:
        subj = str(lesson.get("subject") or "").strip()
        if subj and subj.lower() not in seen:
            seen.add(subj.lower())
            subjects.append(subj)
    subj_str = ", ".join(subjects[:5])
    if span and subj_str:
        return f"{span} · {subj_str}"
    return subj_str or span or None


def _attr_byte_size(attrs: dict[str, Any]) -> int:
    return len(json.dumps(attrs, ensure_ascii=False).encode("utf-8"))


def _trim_lessons(lessons: Any, limit: int, note_len: int = 30) -> Any:
    def _cap(seq: list[Any]) -> list[dict[str, Any]]:
        return [
            {
                "subject": str(x.get("subject") or "")[:40],
                "start": x.get("start"),
                "end": x.get("end"),
                "note": (str(x["note"])[:note_len] if x.get("note") else None),
            }
            for x in seq[:limit]
            if isinstance(x, dict)
        ]

    if isinstance(lessons, list):
        return _cap(lessons)
    if isinstance(lessons, dict):
        return {k: _cap(v) for k, v in lessons.items() if isinstance(v, list)}
    return lessons


def _shrink_item(item: dict[str, Any], quote_len: int, aggressive: bool = False) -> dict[str, Any]:
    shrunk = {k: v for k, v in item.items() if v is not None}
    if quote_len <= 0:
        shrunk.pop("quote", None)
    elif "quote" in shrunk:
        shrunk["quote"] = str(shrunk["quote"])[:quote_len]
    if aggressive:
        for drop_k in ("sms_rsvp_href", "time_place", "reason", "quote"):
            shrunk.pop(drop_k, None)
        if "title" in shrunk:
            shrunk["title"] = str(shrunk["title"])[:80]
        if "summary" in shrunk:
            shrunk["summary"] = str(shrunk["summary"])[:120]
    return shrunk


def fit_recorder_budget(
    attrs: dict[str, Any], max_bytes: int = MAX_SENSOR_ATTR_BYTES
) -> dict[str, Any]:
    """Guarantee sensor attributes stay safely under HA Recorder's 16 KB limit."""
    if _attr_byte_size(attrs) <= max_bytes:
        return attrs
    out = dict(attrs)
    # 1) Drop redundant duplicate keys before shrinking active_lessons or items.
    for dup_key, primary in (
        ("children", "children_status"),
        ("today_items", "items"),
        ("tomorrow_items", "items"),
        ("today_lessons", "active_lessons"),
        ("tomorrow_lessons", "active_lessons"),
    ):
        if dup_key in out and primary in out:
            out.pop(dup_key, None)
            if _attr_byte_size(out) <= max_bytes:
                return out
    # 2) Shorten/strip quote and None fields before trimming lessons or capping items.
    for quote_len in (80, 0):
        for key in _ITEM_LIST_KEYS:
            if isinstance(out.get(key), list):
                out[key] = [_shrink_item(it, quote_len) for it in out[key] if isinstance(it, dict)]
        if _attr_byte_size(out) <= max_bytes:
            return out
    # 3) Drop redundant active-day copies when canonical items list exists.
    if "items" in out:
        for dup_key in ("active_day_items", "active_items"):
            if dup_key in out:
                out.pop(dup_key, None)
                if _attr_byte_size(out) <= max_bytes:
                    return out
    # 4) Trim lessons and cap items only when still over budget.
    for limit in (6, 4, 2):
        for lkey in _LESSON_KEYS:
            if lkey in out:
                out[lkey] = _trim_lessons(out[lkey], limit)
        if _attr_byte_size(out) <= max_bytes:
            return out
    for cap in (20, 12, 8):
        for key in _ITEM_LIST_KEYS:
            if isinstance(out.get(key), list):
                out[key] = [_shrink_item(it, 0) for it in out[key][:cap]]
        if _attr_byte_size(out) <= max_bytes:
            return out

    # Hard-cap escalation: trim verbose fields, drop lessons, shrink lists to fit.
    for key in _ITEM_LIST_KEYS:
        if isinstance(out.get(key), list):
            out[key] = [_shrink_item(it, 0, aggressive=True) for it in out[key]]
    if _attr_byte_size(out) <= max_bytes:
        return out

    for lkey in _LESSON_KEYS:
        if lkey in out:
            out[lkey] = [] if isinstance(out[lkey], list) else {}
    if isinstance(out.get("children_status"), list):
        out["children_status"] = [
            {k: v for k, v in cs.items() if k not in ("comment", "picked_up_by") and v is not None}
            for cs in out["children_status"]
            if isinstance(cs, dict)
        ]

    while _attr_byte_size(out) > max_bytes:
        longest_key = max(
            (k for k in _ITEM_LIST_KEYS if isinstance(out.get(k), list) and out[k]),
            key=lambda k: len(out[k]),
            default=None,
        )
        if longest_key is None:
            break
        out[longest_key] = out[longest_key][:-1]

    if _attr_byte_size(out) > max_bytes:
        for key, val in list(out.items()):
            if isinstance(val, str) and len(val) > 100:
                out[key] = val[:99] + "…"
            if _attr_byte_size(out) <= max_bytes:
                return out
        for key in ("children_status", "children", *_LESSON_KEYS):
            out.pop(key, None)
            if _attr_byte_size(out) <= max_bytes:
                return out
    return out

"""Pure formatting, budget, and active-day helpers for Aula Smart entities."""

from __future__ import annotations

import json
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .active_window import (
    format_active_day_label as format_active_day_label,
    get_active_date_iso as get_active_date_iso,
    is_weekend_rollover as is_weekend_rollover,
    lookup_child_lessons as lookup_child_lessons,
    merge_children_status as merge_children_status,
    resolve_child_active_window as resolve_child_active_window,
    resolve_child_view_and_status as resolve_child_view_and_status,
    resolve_children_status as resolve_children_status,
    resolve_family_active_window as resolve_family_active_window,
    resolve_lessons_for_date as resolve_lessons_for_date,
    safe_iso_date as safe_iso_date,
)
from .const import DOMAIN, MAX_SENSOR_ATTR_BYTES, VERSION
from .slug_helpers import action_known_phones, mask_phone_numbers, public_mobilepay_box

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


def compact_item(action: dict[str, Any], completed_ids: dict[str, str]) -> dict[str, Any]:
    """Build a Recorder-friendly (<16 KB total), phone-free dict for dashboards."""
    aid = str(action.get("id") or "")
    known = action_known_phones(action)
    raw_time_place = action.get("timePlace")
    return {
        "id": aid,
        "child": action.get("child") or "",
        "date": action.get("date"),
        "deadline": action.get("deadline"),
        "type": action.get("type") or "husk",
        "stream": action.get("stream") or "kid_packing",
        "completion_kind": action.get("completionKind") or "pakket",
        "title": mask_phone_numbers(action.get("title") or "", known_phone=known)[:140],
        "time_place": (
            mask_phone_numbers(raw_time_place, known_phone=known)
            if raw_time_place
            else None
        ),
        "mobilepay_box": public_mobilepay_box(
            action.get("mobilePayBox") or action.get("mobilepay_box")
        ),
        "amount_dkk": action.get("amountDkk"),
        "quote": mask_phone_numbers(action.get("quote") or "", known_phone=known)[:200],
        "source": action.get("source") or "prose",
        "completed": aid in completed_ids,
    }


def compact_post(post: dict[str, Any]) -> dict[str, Any]:
    """Build a bounded post summary dict safe for HA Recorder attributes."""
    out: dict[str, Any] = {
        "id": str(post.get("id") or "")[:128],
        "kind": str(post.get("kind") or "post")[:24],
        "title": mask_phone_numbers(post.get("title") or "")[:140],
        "summary": mask_phone_numbers(post.get("summary") or "")[:240],
        "relevant": bool(post.get("relevant", False)),
    }
    if post.get("publishedAt"):
        out["publishedAt"] = str(post["publishedAt"])[:40]
    if post.get("child"):
        out["child"] = str(post["child"])[:60]
    if post.get("reason"):
        out["reason"] = mask_phone_numbers(post["reason"])[:120]
    if "actionCount" in post:
        out["actionCount"] = int(post.get("actionCount") or 0)
    return out


def prefix_child_title(child: str, title: str) -> str:
    """Prefix title with 'Child: ' unless title already begins with 'child:' or 'child '."""
    if not child:
        return title
    low_title, low_child = title.lower(), child.lower()
    if low_title.startswith(f"{low_child}:") or low_title.startswith(f"{low_child} "):
        return title
    return f"{child}: {title}"


def format_next_parent_task(open_items: list[dict[str, Any]]) -> str | None:
    """Format the first open parent task with child prefix and optional due date."""
    if not open_items:
        return None
    first = open_items[0]
    child = str(first.get("child") or "").strip()
    title = str(first.get("title") or "").strip()
    due = str(first.get("deadline") or first.get("date") or "").strip()
    base = prefix_child_title(child, title)
    return f"{base} ({due})" if due else base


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
        for drop_k in ("time_place", "reason", "quote"):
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

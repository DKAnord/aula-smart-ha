"""Pure draft normalization, action overlay, and storage cap helpers."""

from __future__ import annotations

import hashlib
import math
from typing import Any

from .aula_collector import _clean_attr_str
from .const import MAX_ACTION_ID_LENGTH, MAX_DISMISSED_IDS, MAX_DRAFT_ITEMS
from .sensor_helpers import merge_children_status
from .slug_helpers import validate_sms_href

_PARENT_TYPES = frozenset({"betaling", "svarfrist", "samtale", "moede", "tilmelding"})


def _norm_dedupe_title(raw: Any) -> str:
    return " ".join(str(raw or "").strip().lower().rstrip(".…!").split())


def dedupe_childless_duplicates(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop childless (child='') duplicates that match a child-specific item on the same date & title."""
    if len(items) < 2:
        return items
    child_keys: set[tuple[str, str]] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        if str(item.get("child") or "").strip():
            due = str(item.get("date") or item.get("deadline") or "").strip()[:10]
            title = _norm_dedupe_title(item.get("title"))
            if due and title:
                child_keys.add((due, title))
    if not child_keys:
        return items
    out: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict) and not str(item.get("child") or "").strip():
            due = str(item.get("date") or item.get("deadline") or "").strip()[:10]
            title = _norm_dedupe_title(item.get("title"))
            if (due, title) in child_keys:
                continue
        out.append(item)
    return out


def merge_manual_actions(
    base_data: dict[str, Any], manual_actions: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """Overlay user-confirmed slip actions onto actions, husk, and parentTasks."""
    if not manual_actions:
        return base_data
    by_id: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for src in (base_data.get("actions") or [], manual_actions):
        for item in src:
            if isinstance(item, dict) and (aid := str(item.get("id") or "")):
                if aid not in by_id:
                    ordered_ids.append(aid)
                by_id[aid] = item
    all_actions = [by_id[aid] for aid in ordered_ids]
    return {
        **base_data,
        "actions": all_actions,
        "husk": [a for a in all_actions if (a.get("stream") or "kid_packing") != "parent_task"],
        "parentTasks": [a for a in all_actions if a.get("stream") == "parent_task"],
    }


def with_live_snapshot(
    base_data: dict[str, Any],
    snapshot: dict[str, Any],
    manual_actions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Attach fresh live child status, day lessons, and confirmed slip actions."""
    merged = merge_manual_actions(base_data, manual_actions)
    lessons_by_date = {
        **dict(snapshot.get("lessons_by_date") or {}),
        **{
            d: cm
            for d, cm in (base_data.get("lessonsByDate") or {}).items()
            if isinstance(cm, dict) and cm
        },
    }
    return {
        **merged,
        "actions": dedupe_childless_duplicates(list(merged.get("actions") or [])),
        "husk": dedupe_childless_duplicates(list(merged.get("husk") or [])),
        "parentTasks": dedupe_childless_duplicates(list(merged.get("parentTasks") or [])),
        "children_status": merge_children_status(
            snapshot.get("children_status") or [], base_data.get("children") or []
        ),
        "today_lessons": snapshot.get("today_lessons") or {},
        "tomorrow_lessons": snapshot.get("tomorrow_lessons") or {},
        "next_school_day_lessons": snapshot.get("next_school_day_lessons") or {},
        "lessons_by_date": lessons_by_date,
    }


def parse_amount_dkk(raw: Any) -> int | float | None:
    """Validate optional amountDkk as a finite non-negative number."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = float(raw) if isinstance(raw, (int, float, str)) else math.nan
    except ValueError:
        return None
    if not math.isfinite(val) or val < 0 or val > 100000:
        return None
    return int(val) if val.is_integer() else round(val, 2)


def cap_id_map(
    mapping: dict[str, str], max_entries: int = MAX_DISMISSED_IDS
) -> dict[str, str]:
    """Enforce ID length and maximum count, keeping newest entries by date/order."""
    cleaned = {
        k_s: str(v)[:32]
        for k, v in mapping.items()
        if (k_s := str(k).strip()) and len(k_s) <= MAX_ACTION_ID_LENGTH
    }
    if len(cleaned) <= max_entries:
        return cleaned
    ordered = sorted(cleaned.items(), key=lambda kv: kv[1])
    return dict(ordered[-max_entries:])


def normalize_confirmed_draft_items(
    items: list[Any],
    *,
    title: str | None = None,
    child: str | None = None,
    is_ocr: bool = False,
    today_iso: str,
) -> list[dict[str, Any]]:
    """Normalize user-confirmed slip items into bounded deterministic action dicts."""
    out: list[dict[str, Any]] = []
    default_source = "photo" if is_ocr else "manual"
    fallback_title = str(title or "").strip()[:140]
    fallback_child = str(child or "").strip()[:80]
    for idx, raw in enumerate(items[:MAX_DRAFT_ITEMS]):
        if not isinstance(raw, dict) or not (
            item_title := str(raw.get("title") or fallback_title).strip()[:140]
        ):
            continue
        item_child = str(raw.get("child") or fallback_child).strip()[:80]
        item_date = _clean_attr_str(raw.get("date"), 32)
        deadline = _clean_attr_str(raw.get("deadline"), 32)
        atype = (str(raw.get("type") or "husk").strip() or "husk")[:32]
        stream = (
            str(raw.get("stream") or "").strip()
            or ("parent_task" if atype in _PARENT_TYPES else "kid_packing")
        )[:32]
        comp_kind = (
            str(raw.get("completionKind") or raw.get("completion_kind") or "").strip()
            or ("udfoert" if stream == "parent_task" else "pakket")
        )[:32]
        seed = f"{item_child}|{item_date or deadline or ''}|{atype}|{item_title}|{idx}"
        raw_id = (
            str(raw.get("id") or "").strip()
            or f"draft_{hashlib.sha256(seed.encode()).hexdigest()[:12]}"
        )[:MAX_ACTION_ID_LENGTH]
        amount_raw = (
            raw.get("amountDkk")
            if raw.get("amountDkk") is not None
            else raw.get("amount_dkk")
        )
        out.append(
            {
                "id": raw_id,
                "child": item_child,
                "date": item_date,
                "deadline": deadline,
                "type": atype,
                "stream": stream,
                "completionKind": comp_kind,
                "title": item_title,
                "timePlace": _clean_attr_str(raw.get("timePlace") or raw.get("time_place"), 120),
                "rsvpPhone": _clean_attr_str(raw.get("rsvpPhone") or raw.get("rsvp_phone"), 40),
                "mobilePayBox": _clean_attr_str(raw.get("mobilePayBox") or raw.get("mobilepay_box"), 40),
                "amountDkk": parse_amount_dkk(amount_raw),
                "smsRsvpHref": validate_sms_href(raw.get("smsRsvpHref") or raw.get("sms_rsvp_href")),
                "quote": str(raw.get("quote") or fallback_title or item_title).strip()[:200],
                "source": str(raw.get("source") or default_source).strip()[:32] or default_source,
                "saved_at": today_iso,
            }
        )
    return out

"""Active school-day window, child status merging, and lesson lookup helpers."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .aula_collector import format_picked_up_short

_DANISH_WEEKDAYS = ("Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag", "Søndag")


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
        str(c.get("name") or "").lower(): c
        for c in engine_children
        if isinstance(c, dict) and c.get("name")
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
            "picked_up_short": (
                format_picked_up_short(view.get("pickedUpShort"))
                or format_picked_up_short(status.get("picked_up_short"))
                or format_picked_up_short(status.get("picked_up_by"))
            ),
            "sleep_today": status.get("sleep_today"),
            "show_tomorrow": bool(view.get("showTomorrow", status.get("show_tomorrow", False))),
            "flip_reason": str(view.get("flipReason") or status.get("flip_reason") or "today"),
            "active_day": view.get("activeDay") or status.get("active_day"),
            "active_day_label": view.get("activeDayLabel") or status.get("active_day_label"),
        })
    for key, view in engine_by_name.items():
        if key not in seen:
            merged.append({
                "name": str(view.get("name") or ""),
                "institution_type": "school",
                "presence_state": None,
                "check_in": None,
                "check_out": None,
                "expected_in": None,
                "expected_out": None,
                "picked_up_short": format_picked_up_short(view.get("pickedUpShort")),
                "location": None,
                "comment": None,
                "sleep_today": None,
                "show_tomorrow": bool(view.get("showTomorrow", False)),
                "flip_reason": str(view.get("flipReason") or "today"),
                "active_day": view.get("activeDay"),
                "active_day_label": view.get("activeDayLabel"),
            })
    return merged


def resolve_children_status(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return merged children_status, synthesizing fallback entries if absent."""
    raw_status = data.get("children_status")
    engine_children = data.get("children") or []
    if isinstance(raw_status, list) and raw_status:
        return merge_children_status(raw_status, engine_children)
    return merge_children_status([], engine_children)


def resolve_child_view_and_status(
    data: dict[str, Any], child_name: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve ``(engine_view, merged_child_status)`` for a specific child name."""
    needle = child_name.lower()
    view: dict[str, Any] | None = None
    for candidate in data.get("children") or []:
        if isinstance(candidate, dict) and str(candidate.get("name") or "").lower() == needle:
            view = candidate
            break
    if view is None:
        view = {"name": child_name, "showTomorrow": False, "flipReason": "today"}
    for status in resolve_children_status(data):
        if str(status.get("name") or "").lower() == needle:
            return view, status
    return view, merge_children_status([], [view])[0]


def _resolve_active_window_core(
    today_date: date,
    source: Mapping[str, Any],
    *,
    show_tomorrow: bool,
) -> tuple[str, str, str, str, bool]:
    """Shared active-day window tuple resolution from family or child dict."""
    today = today_date.isoformat()
    tomorrow = (today_date + timedelta(days=1)).isoformat()
    raw_active = source.get("activeDay")
    parsed_active = safe_iso_date(raw_active)
    active_day = (
        parsed_active.isoformat()
        if parsed_active is not None
        else get_active_date_iso(today, show_tomorrow)
    )
    raw_label = str(source.get("activeDayLabel") or "").strip()
    active_day_label = (
        raw_label
        if raw_label and (parsed_active is not None or not raw_active)
        else format_active_day_label(today, active_day)
    )
    weekend_roll = (
        bool(source["isWeekendRollover"])
        if "isWeekendRollover" in source
        else is_weekend_rollover(today, show_tomorrow)
    )
    return today, tomorrow, active_day, active_day_label, weekend_roll


def resolve_family_active_window(data: dict[str, Any]) -> tuple[str, str, str, str, bool]:
    """Return (today, tomorrow, active_day, active_day_label, is_weekend_rollover)."""
    today_date = safe_iso_date(data.get("today")) or dt_util.now().date()
    child_views = data.get("children") or []
    children_status = resolve_children_status(data)
    any_tomorrow = any(bool(c.get("show_tomorrow")) for c in children_status) or any(
        isinstance(c, dict) and bool(c.get("showTomorrow")) for c in child_views
    )
    return _resolve_active_window_core(today_date, data, show_tomorrow=any_tomorrow)


def resolve_child_active_window(
    data: dict[str, Any], view: dict[str, Any], *, show_tomorrow: bool
) -> tuple[str, str, str, str, bool]:
    """Return (today, tomorrow, active_day, active_day_label, is_weekend_rollover) for a child."""
    today_date = safe_iso_date(data.get("today")) or dt_util.now().date()
    return _resolve_active_window_core(today_date, view, show_tomorrow=show_tomorrow)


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

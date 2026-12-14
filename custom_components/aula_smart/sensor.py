"""Sensor platform for Aula Smart (Local)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_ENABLE_POSTS, DOMAIN
from .coordinator import AulaSmartCoordinator
from .diagnostics import sanitize_last_error
from .sensor_helpers import (
    compact_item,
    compact_post,
    device_info,
    fit_recorder_budget,
    format_active_day_label,
    format_items_summary,
    format_lessons_summary,
    get_active_date_iso,
    is_weekend_rollover,
    lookup_child_lessons,
    merge_children_status,
    prefix_child_title,
    resolve_children_status,
    resolve_family_active_window as _resolve_family_active_window,
    resolve_lessons_for_date,
)
from .slug_helpers import iter_unique_child_names


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aula Smart sensors."""
    coordinator: AulaSmartCoordinator = hass.data[DOMAIN][entry.entry_id]
    if not coordinator.children_cfg:
        async_add_entities([AulaEngineStatusSensor(coordinator, entry)])
        return
    entities: list[SensorEntity] = [
        AulaFamilyHuskSensor(coordinator, entry),
        AulaNextSchoolDaySensor(coordinator, entry),
        AulaParentTasksSensor(coordinator, entry),
        AulaPostsSummarySensor(coordinator, entry),
        AulaEngineStatusSensor(coordinator, entry),
    ]
    for name in iter_unique_child_names(coordinator.children_cfg):
        entities.append(AulaChildHuskSensor(coordinator, entry, name))
    async_add_entities(entities)


def _active_list(coordinator: AulaSmartCoordinator, key: str) -> list[dict[str, Any]]:
    """Return actions for key excluding persistently dismissed action IDs."""
    dismissed = getattr(coordinator, "dismissed_ids", {}) or {}
    return [
        a for a in ((coordinator.data or {}).get(key) or [])
        if str(a.get("id") or "") not in dismissed
    ]


class _BaseAulaSensor(CoordinatorEntity[AulaSmartCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset(
        {
            "updated",
            "elapsed_ms",
            "items",
            "today_items",
            "tomorrow_items",
            "active_day_items",
            "active_items",
            "children",
            "children_status",
            "today_lessons",
            "tomorrow_lessons",
            "active_lessons",
            "active_summary",
            "summary",
            "next_task",
            "lessons_summary",
            "child",
            "presence_state",
            "location",
            "check_in",
            "check_out",
            "picked_up_short",
            "sleep_today",
            "engine_url",
        }
    )

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = device_info(entry)


class AulaFamilyHuskSensor(_BaseAulaSensor):
    """Family-wide kid packing & reminder list with live status and schedules."""

    _attr_icon = "mdi:bag-personal"
    _attr_name = "Husk"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_husk"

    @property
    def native_value(self) -> int:
        return len(_active_list(self.coordinator, "husk"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        today, tomorrow, active_day, active_day_label, weekend_roll = _resolve_family_active_window(data)
        completed = self.coordinator.completed_ids
        items = [compact_item(a, completed) for a in _active_list(self.coordinator, "husk")[:40]]
        active_items = [i for i in items if i["date"] == active_day]
        attrs = {
            "items": items,
            "today": today,
            "tomorrow": tomorrow,
            "active_day": active_day,
            "active_day_label": active_day_label,
            "is_weekend_rollover": weekend_roll,
            "today_items": [i for i in items if i["date"] == today],
            "tomorrow_items": [i for i in items if i["date"] == tomorrow],
            "active_day_items": active_items,
            "active_day_count": len(active_items),
            "remaining_active": sum(1 for i in active_items if not i["completed"]),
            "active_summary": format_items_summary(active_items, include_child=True),
            "children": data.get("children") or [],
            "children_status": resolve_children_status(data),
            "today_lessons": data.get("today_lessons") or {},
            "tomorrow_lessons": data.get("tomorrow_lessons") or {},
            "active_lessons": resolve_lessons_for_date(data, active_day, today, tomorrow),
            "source_unavailable": bool(data.get("source_unavailable", False)),
            "engine_degraded": bool(data.get("engine_degraded", False)),
            "parser_version": data.get("parserVersion"),
            "updated": data.get("updated"),
        }
        return fit_recorder_budget(attrs)


class AulaNextSchoolDaySensor(_BaseAulaSensor):
    """Focused active/next school day sensor ideal for DIY Tile, Badge, and TTS cards."""

    _attr_icon = "mdi:calendar-today"
    _attr_name = "Næste skoledag"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_naeste_skoledag"

    def _active_items(self) -> tuple[str, str, bool, list[dict[str, Any]]]:
        data = self.coordinator.data or {}
        _, _, active_day, active_day_label, weekend_roll = _resolve_family_active_window(data)
        completed = self.coordinator.completed_ids
        items = [
            compact_item(a, completed)
            for a in _active_list(self.coordinator, "husk")
            if a.get("date") == active_day
        ][:25]
        return active_day, active_day_label, weekend_roll, items

    @property
    def native_value(self) -> int:
        _, _, _, items = self._active_items()
        return sum(1 for i in items if not i["completed"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        active_day, active_day_label, weekend_roll, items = self._active_items()
        total = len(items)
        completed = sum(1 for i in items if i["completed"])
        return fit_recorder_budget({
            "active_day": active_day,
            "active_day_label": active_day_label,
            "is_weekend_rollover": weekend_roll,
            "total_count": total,
            "completed_count": completed,
            "remaining_count": total - completed,
            "percent_ready": 100 if total == 0 else round((completed / total) * 100),
            "summary": format_items_summary(items, include_child=True),
            "items": items,
            "source_unavailable": bool(data.get("source_unavailable", False)),
            "updated": data.get("updated"),
        })


class AulaChildHuskSensor(_BaseAulaSensor):
    """Per-child packing & reminder list with flat DIY status and schedule attributes."""

    _attr_icon = "mdi:backpack"

    def __init__(
        self, coordinator: AulaSmartCoordinator, entry: ConfigEntry, child_name: str
    ) -> None:
        super().__init__(coordinator, entry)
        self._child_name = child_name
        slug = child_name.lower().replace(" ", "_")
        self._attr_name = f"Husk {child_name}"
        self._attr_unique_id = f"{entry.entry_id}_husk_{slug}"

    def _child_items(self) -> list[dict[str, Any]]:
        completed = self.coordinator.completed_ids
        needle = self._child_name.lower()
        return [
            compact_item(a, completed)
            for a in _active_list(self.coordinator, "husk")
            if str(a.get("child") or "").lower() in (needle, "")
        ][:25]

    def _view_state(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        needle = self._child_name.lower()
        for c in data.get("children") or []:
            if str(c.get("name") or "").lower() == needle:
                return c
        return {"name": self._child_name, "showTomorrow": False, "flipReason": "today"}

    def _child_status(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        needle = self._child_name.lower()
        for st in resolve_children_status(data):
            if str(st.get("name") or "").lower() == needle:
                return st
        return merge_children_status([], [self._view_state()])[0]

    @property
    def native_value(self) -> int:
        return len(self._child_items())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        today = str(data.get("today") or dt_util.now().date().isoformat())
        tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
        view = self._view_state()
        child_status = self._child_status()
        show_tomorrow = bool(child_status.get("show_tomorrow", view.get("showTomorrow", False)))
        active_date = str(view.get("activeDay") or get_active_date_iso(today, show_tomorrow))
        active_label = str(view.get("activeDayLabel") or format_active_day_label(today, active_date))
        weekend_roll = (
            bool(view["isWeekendRollover"])
            if "isWeekendRollover" in view
            else is_weekend_rollover(today, show_tomorrow)
        )
        active_lessons_map = resolve_lessons_for_date(data, active_date, today, tomorrow)
        active_lessons = lookup_child_lessons(active_lessons_map, self._child_name)
        items = self._child_items()
        active_items = [i for i in items if i["date"] == active_date]
        attrs = {
            "child": self._child_name,
            "institution_type": child_status.get("institution_type"),
            "presence_state": child_status.get("presence_state"),
            "location": child_status.get("location"),
            "check_in": child_status.get("check_in"),
            "check_out": child_status.get("check_out"),
            "picked_up_short": child_status.get("picked_up_short"),
            "sleep_today": child_status.get("sleep_today"),
            "show_tomorrow": show_tomorrow,
            "flip_reason": child_status.get("flip_reason", view.get("flipReason", "today")),
            "active_date": active_date,
            "active_day": active_date,
            "active_day_label": active_label,
            "is_weekend_rollover": weekend_roll,
            "active_day_count": len(active_items),
            "remaining_active": sum(1 for i in active_items if not i["completed"]),
            "active_summary": format_items_summary(active_items, include_child=False),
            "lessons_summary": format_lessons_summary(active_lessons),
            "children_status": [child_status],
            "today_lessons": lookup_child_lessons(data.get("today_lessons"), self._child_name),
            "tomorrow_lessons": lookup_child_lessons(data.get("tomorrow_lessons"), self._child_name),
            "active_lessons": active_lessons,
            "items": items,
            "today_items": [i for i in items if i["date"] == today],
            "tomorrow_items": [i for i in items if i["date"] == tomorrow],
            "active_items": active_items,
            "source_unavailable": bool(data.get("source_unavailable", False)),
            "updated": data.get("updated"),
        }
        return fit_recorder_budget(attrs)


class AulaParentTasksSensor(_BaseAulaSensor):
    """Parent-facing tasks (deadlines, payments, RSVPs, forms, meetings)."""

    _attr_icon = "mdi:clipboard-check-outline"
    _attr_name = "Forældreopgaver"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_foraeldreopgaver"

    @property
    def native_value(self) -> int:
        completed = self.coordinator.completed_ids
        return sum(
            1
            for a in _active_list(self.coordinator, "parentTasks")
            if str(a.get("id") or "") not in completed
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        completed = self.coordinator.completed_ids
        items = [
            compact_item(a, completed) for a in _active_list(self.coordinator, "parentTasks")[:30]
        ]
        open_items = [i for i in items if not i["completed"]]
        next_task: str | None = None
        if open_items:
            first = open_items[0]
            child = str(first.get("child") or "").strip()
            title = str(first.get("title") or "").strip()
            due = str(first.get("deadline") or first.get("date") or "").strip()
            base = prefix_child_title(child, title)
            next_task = f"{base} ({due})" if due else base
        return fit_recorder_budget({
            "items": items,
            "open_count": len(open_items),
            "next_task": next_task,
            "summary": format_items_summary(
                items,
                include_child=True,
                empty_text="Ingen åbne forældreopgaver",
                done_text="Alle opgaver udført ✓",
            ),
            "source_unavailable": bool(data.get("source_unavailable", False)),
            "updated": data.get("updated"),
        })


class AulaPostsSummarySensor(_BaseAulaSensor):
    """Silent-inbox triage summary of recent Aula posts and messages."""

    _attr_icon = "mdi:bulletin-board"
    _attr_name = "Opslag"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_opslag"

    @property
    def native_value(self) -> int:
        data = self.coordinator.data or {}
        return sum(1 for p in (data.get("postSummaries") or []) if p.get("relevant"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        summaries = [
            compact_post(p)
            for p in (data.get("postSummaries") or [])[:20]
            if isinstance(p, dict)
        ]
        return fit_recorder_budget({
            "items": summaries,
            "total": len(summaries),
            "posts_enabled": bool(self.coordinator._opt(CONF_ENABLE_POSTS, False)),
            "updated": data.get("updated"),
        })


class AulaEngineStatusSensor(_BaseAulaSensor):
    """Diagnostic status sensor for the local skole-parser engine."""

    _attr_icon = "mdi:chip"
    _attr_name = "Motorstatus"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_status"

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data is None:
            return None
        data = self.coordinator.data
        if data.get("engine_degraded"):
            return "degraded"
        if data.get("source_unavailable"):
            return "source_unavailable"
        return "ok"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        return {
            "parser_version": data.get("parserVersion"),
            "elapsed_ms": data.get("elapsedMs"),
            "onnx_applied": data.get("onnxGateApplied", False),
            "onnx_available": data.get("onnx_available", False),
            "onnx_suppressed": data.get("onnxSuppressedCount", 0),
            "onnx_rescued": data.get("onnxRescuedCount", 0),
            "ocr_available": data.get("ocr_available", False),
            "source_unavailable": bool(data.get("source_unavailable", False)),
            "engine_url": self.coordinator.client.base_url,
            "last_error": sanitize_last_error(data.get("last_error")),
            "updated": data.get("updated"),
        }

"""Binary sensor platform for Aula Smart (Local)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import AulaSmartCoordinator
from .sensor_helpers import (
    compact_item,
    device_info,
    format_active_day_label,
    format_items_summary,
    get_active_date_iso,
    is_weekend_rollover,
)
from .slug_helpers import iter_unique_child_names


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up family-wide and per-child school bag readiness binary sensors."""
    coordinator: AulaSmartCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[BinarySensorEntity] = [AulaSchoolBagReadyBinarySensor(coordinator, entry)]
    for name in iter_unique_child_names(coordinator.children_cfg):
        entities.append(AulaChildSchoolBagReadyBinarySensor(coordinator, entry, name))
    async_add_entities(entities)


class AulaSchoolBagReadyBinarySensor(
    CoordinatorEntity[AulaSmartCoordinator], BinarySensorEntity
):
    """Indicates whether all active-day school bag packing items are completed."""

    _attr_has_entity_name = True
    _attr_name = "Klar til skole"
    _attr_icon = "mdi:bag-checked"
    _unrecorded_attributes = frozenset({"summary", "items", "child"})

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_klar_til_skole"
        self._attr_device_info = device_info(entry)

    def _active_stats(self) -> tuple[str, str, bool, int, int, int, int, str]:
        data = self.coordinator.data or {}
        today = str(data.get("today") or dt_util.now().date().isoformat())
        child_views = data.get("children") or data.get("children_status") or []
        any_tomorrow = any(
            bool(c.get("showTomorrow") or c.get("show_tomorrow"))
            for c in child_views
            if isinstance(c, dict)
        )
        active_day = str(data.get("activeDay") or get_active_date_iso(today, any_tomorrow))
        active_day_label = str(data.get("activeDayLabel") or format_active_day_label(today, active_day))
        weekend_rollover = (
            bool(data["isWeekendRollover"])
            if "isWeekendRollover" in data
            else is_weekend_rollover(today, any_tomorrow)
        )

        dismissed_ids = getattr(self.coordinator, "dismissed_ids", {}) or {}
        completed_ids = self.coordinator.completed_ids
        active_items = [
            compact_item(a, completed_ids)
            for a in (data.get("husk") or [])
            if a.get("date") == active_day and str(a.get("id") or "") not in dismissed_ids
        ]
        total_active = len(active_items)
        completed_active = sum(1 for a in active_items if a["completed"])
        remaining_active = total_active - completed_active
        percent_ready = 100 if total_active == 0 else round((completed_active / total_active) * 100)
        summary = format_items_summary(active_items, include_child=True)
        return (
            active_day,
            active_day_label,
            weekend_rollover,
            total_active,
            completed_active,
            remaining_active,
            percent_ready,
            summary,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True when all active-day items are completed (None before first data)."""
        if self.coordinator.data is None:
            return None
        return self._active_stats()[5] == 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        (
            active_day,
            active_day_label,
            weekend_rollover,
            total,
            completed,
            remaining,
            percent,
            summary,
        ) = self._active_stats()
        return {
            "active_day": active_day,
            "active_day_label": active_day_label,
            "is_weekend_rollover": weekend_rollover,
            "total_active": total,
            "completed_active": completed,
            "remaining_active": remaining,
            "percent_ready": percent,
            "summary": summary,
            "source_unavailable": bool(data.get("source_unavailable", False)),
        }


class AulaChildSchoolBagReadyBinarySensor(
    CoordinatorEntity[AulaSmartCoordinator], BinarySensorEntity
):
    """Per-child school bag readiness binary sensor for DIY Tile / Mushroom cards."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:bag-checked"
    _unrecorded_attributes = frozenset({"summary", "items", "child"})

    def __init__(
        self, coordinator: AulaSmartCoordinator, entry: ConfigEntry, child_name: str
    ) -> None:
        super().__init__(coordinator)
        self._child_name = child_name
        slug = child_name.lower().replace(" ", "_")
        self._attr_name = f"Klar til skole {child_name}"
        self._attr_unique_id = f"{entry.entry_id}_klar_til_skole_{slug}"
        self._attr_device_info = device_info(entry)

    def _active_stats(self) -> tuple[str, str, bool, int, int, int, int, str]:
        data = self.coordinator.data or {}
        today = str(data.get("today") or dt_util.now().date().isoformat())
        needle = self._child_name.lower()
        view: dict[str, Any] = {}
        for c in data.get("children") or data.get("children_status") or []:
            if isinstance(c, dict) and str(c.get("name") or "").lower() == needle:
                view = c
                break
        show_tomorrow = bool(view.get("showTomorrow", view.get("show_tomorrow", False)))
        active_day = str(view.get("activeDay") or get_active_date_iso(today, show_tomorrow))
        active_day_label = str(view.get("activeDayLabel") or format_active_day_label(today, active_day))
        weekend_rollover = (
            bool(view["isWeekendRollover"])
            if "isWeekendRollover" in view
            else is_weekend_rollover(today, show_tomorrow)
        )

        dismissed_ids = getattr(self.coordinator, "dismissed_ids", {}) or {}
        completed_ids = self.coordinator.completed_ids
        active_items = [
            compact_item(a, completed_ids)
            for a in (data.get("husk") or [])
            if a.get("date") == active_day
            and str(a.get("id") or "") not in dismissed_ids
            and str(a.get("child") or "").lower() in (needle, "")
        ]
        total_active = len(active_items)
        completed_active = sum(1 for a in active_items if a["completed"])
        remaining_active = total_active - completed_active
        percent_ready = 100 if total_active == 0 else round((completed_active / total_active) * 100)
        summary = format_items_summary(active_items, include_child=False)
        return (
            active_day,
            active_day_label,
            weekend_rollover,
            total_active,
            completed_active,
            remaining_active,
            percent_ready,
            summary,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True when all active-day items for this child are completed."""
        if self.coordinator.data is None:
            return None
        return self._active_stats()[5] == 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        (
            active_day,
            active_day_label,
            weekend_rollover,
            total,
            completed,
            remaining,
            percent,
            summary,
        ) = self._active_stats()
        return {
            "child": self._child_name,
            "active_day": active_day,
            "active_day_label": active_day_label,
            "is_weekend_rollover": weekend_rollover,
            "total_active": total,
            "completed_active": completed,
            "remaining_active": remaining,
            "percent_ready": percent,
            "summary": summary,
            "source_unavailable": bool(data.get("source_unavailable", False)),
        }

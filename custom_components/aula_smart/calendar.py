"""Native read-only Calendar entity for Aula Smart (Local) — zero sync scripts."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import AulaSmartCoordinator
from .sensor_helpers import device_info
from .slug_helpers import action_known_phones, mask_phone_numbers, public_mobilepay_box

_TYPE_ICON = {
    "tur": "🚌",
    "foedselsdag": "🎂",
    "betaling": "💳",
    "svarfrist": "📝",
    "aendring": "⚠️",
    "husk": "🎒",
}


def _to_local_dt(value: date | datetime) -> datetime:
    """Convert a CalendarEvent date or datetime into a local-timezone datetime."""
    if isinstance(value, datetime):
        return dt_util.as_local(value)
    if hasattr(dt_util, "start_of_local_day"):
        return dt_util.start_of_local_day(value)
    return dt_util.as_local(datetime.combine(value, time.min))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the native Aula Smart calendar entity."""
    coordinator: AulaSmartCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([AulaSmartCalendar(coordinator, entry)])


class AulaSmartCalendar(CoordinatorEntity[AulaSmartCoordinator], CalendarEntity):
    """Exposes extracted school events, deadlines, trips, and changes natively."""

    _attr_has_entity_name = True
    _attr_name = "Skolekalender"
    _attr_icon = "mdi:calendar-school"
    _unrecorded_attributes = frozenset({"message", "location", "description"})

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_calendar"
        self._attr_device_info = device_info(entry)

    def _build_events(self) -> list[CalendarEvent]:
        data = self.coordinator.data or {}
        dismissed = getattr(self.coordinator, "dismissed_ids", {}) or {}
        events: list[CalendarEvent] = []
        for a in data.get("actions") or []:
            if str(a.get("id") or "") in dismissed:
                continue
            ev = _action_to_calendar_event(a)
            if ev is not None:
                events.append(ev)
        events.sort(key=lambda e: str(e.start))
        return events

    @property
    def event(self) -> CalendarEvent | None:
        today = dt_util.now().date()
        for ev in self._build_events():
            if isinstance(ev.start, date) and ev.end > today:
                return ev
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        start_local = dt_util.as_local(start_date)
        end_local = dt_util.as_local(end_date)
        matched: list[CalendarEvent] = []
        for ev in self._build_events():
            if not isinstance(ev.start, date) or not isinstance(ev.end, date):
                continue
            ev_start = _to_local_dt(ev.start)
            ev_end = _to_local_dt(ev.end)
            if ev_start < end_local and ev_end > start_local:
                matched.append(ev)
        return matched


def _action_to_calendar_event(action: dict[str, Any]) -> CalendarEvent | None:
    raw_date = action.get("date") or action.get("deadline")
    if not isinstance(raw_date, str) or len(raw_date) < 10:
        return None
    try:
        ev_date = date.fromisoformat(raw_date[:10])
    except ValueError:
        return None

    atype = str(action.get("type") or "husk")
    icon = _TYPE_ICON.get(atype, "📌")
    child = str(action.get("child") or "").strip()
    known = action_known_phones(action)
    title = mask_phone_numbers(action.get("title") or "", known_phone=known).strip()
    prefix = f"{icon} {child}: " if child else f"{icon} "
    summary = f"{prefix}{title}"[:160]

    desc_lines: list[str] = []
    if action.get("deadline") and action.get("date") and action["deadline"] != action["date"]:
        desc_lines.append(f"Frist: {action['deadline']}")
    time_place = (
        mask_phone_numbers(action["timePlace"], known_phone=known).strip()
        if action.get("timePlace")
        else ""
    )
    if time_place:
        desc_lines.append(f"Tid/sted: {time_place}")
    public_box = public_mobilepay_box(action.get("mobilePayBox") or action.get("mobilepay_box"))
    if public_box:
        desc_lines.append(f"MobilePay Box: {public_box}")
    elif action.get("amountDkk"):
        desc_lines.append(f"Beløb: {action['amountDkk']} kr.")
    quote = (
        mask_phone_numbers(action["quote"], known_phone=known).strip()
        if action.get("quote")
        else ""
    )
    if quote:
        desc_lines.append(quote)

    return CalendarEvent(
        uid=str(action.get("id") or ""),
        summary=summary,
        start=ev_date,
        end=ev_date + timedelta(days=1),
        description="\n".join(desc_lines) if desc_lines else None,
        location=time_place or None,
    )

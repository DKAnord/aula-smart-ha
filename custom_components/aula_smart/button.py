"""Button platform for Aula Smart (Local)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import AulaSmartCoordinator
from .sensor_helpers import device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Aula Smart buttons."""
    coordinator: AulaSmartCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([AulaRefreshButton(coordinator, entry)])


class AulaRefreshButton(ButtonEntity):
    """One-click button to trigger an immediate local Aula analysis refresh."""

    _attr_has_entity_name = True
    _attr_name = "Opdater nu"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_opdater_nu"
        self._attr_device_info = device_info(entry)

    async def async_press(self) -> None:
        """Bypass input-hash cache and force a refresh on the coordinator."""
        await self._coordinator.async_force_refresh()

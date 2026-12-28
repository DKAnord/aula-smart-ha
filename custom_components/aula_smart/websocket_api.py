"""WebSocket API commands for Aula Smart (Local) — zero HA Recorder bloat."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .aula_collector import _clean_attr_str
from .const import DOMAIN, MAX_ACTION_ID_LENGTH, MAX_DRAFT_ITEMS
from .rich_data import async_collect_rich_data
from .upload_view import (
    _draft_action_view as _draft_action_view,
    _resolve_coordinator,
    clear_upload_throttle as clear_upload_throttle,
)

_LOGGER = logging.getLogger(__name__)
_WS_REGISTERED_KEY = f"{DOMAIN}_ws_registered"


@websocket_api.websocket_command({vol.Required("type"): "aula_smart/get_rich_data", vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_get_rich_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return on-demand week plans, Mon-Fri schedules, birthdays, meetings, sleep, RSVP contacts, dismissed."""
    coordinator = _resolve_coordinator(hass, msg.get("entry_id"))
    if coordinator is None:
        connection.send_error(msg["id"], "not_configured", "Aula Smart (Local) is not configured.")
        return
    try:
        payload = await async_collect_rich_data(hass, coordinator)
    except Exception as err:  # noqa: BLE001
        _LOGGER.exception("Failed collecting rich data: %s", err)
        connection.send_error(
            msg["id"], "rich_data_error", "Failed to collect rich Aula data."
        )
        return
    connection.send_result(msg["id"], payload)


@websocket_api.websocket_command({
    vol.Required("type"): "aula_smart/save_draft",
    vol.Optional("title"): vol.Any(str, None),
    vol.Optional("child"): vol.Any(str, None),
    vol.Optional("is_ocr", default=False): bool,
    vol.Required("items"): [dict],
    vol.Optional("entry_id"): str,
})
@websocket_api.async_response
async def ws_save_draft(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Persist user-confirmed slip draft items and refresh entities immediately.

    Intentionally available to non-admin authenticated household users/tablets.
    """
    coordinator = _resolve_coordinator(hass, msg.get("entry_id"))
    if coordinator is None:
        connection.send_error(msg["id"], "not_configured", "Aula Smart (Local) is not configured.")
        return
    items = list(msg.get("items") or [])
    if len(items) > MAX_DRAFT_ITEMS:
        connection.send_error(
            msg["id"], "too_many_items", f"Maximum {MAX_DRAFT_ITEMS} items allowed per draft."
        )
        return
    saved_count = await coordinator.async_save_confirmed_draft(
        title=_clean_attr_str(msg.get("title"), 140),
        child=_clean_attr_str(msg.get("child"), 80),
        is_ocr=bool(msg.get("is_ocr", False)),
        items=items,
    )
    connection.send_result(msg["id"], {"ok": True, "saved_count": saved_count})


@websocket_api.websocket_command({
    vol.Required("type"): "aula_smart/dismiss_action",
    vol.Required("action_id"): str,
    vol.Required("dismissed"): bool,
    vol.Optional("entry_id"): str,
})
@websocket_api.async_response
async def ws_dismiss_action(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Dismiss or restore an extracted action ID persistently.

    Intentionally available to non-admin authenticated household users/tablets
    (matching ws_save_draft and the HTTP parse_upload endpoint).
    """
    coordinator = _resolve_coordinator(hass, msg.get("entry_id"))
    if coordinator is None:
        connection.send_error(msg["id"], "not_configured", "Aula Smart (Local) is not configured.")
        return
    action_id = str(msg["action_id"]).strip()
    if not action_id or len(action_id) > MAX_ACTION_ID_LENGTH:
        connection.send_error(
            msg["id"],
            "invalid_action_id",
            f"action_id must be 1..{MAX_ACTION_ID_LENGTH} characters.",
        )
        return
    await coordinator.async_set_dismissed(action_id, bool(msg["dismissed"]))
    connection.send_result(msg["id"], {"ok": True, "dismissed_count": len(coordinator.dismissed_ids)})


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register all Aula Smart WebSocket commands once per HA instance."""
    if hass.data.get(_WS_REGISTERED_KEY):
        return
    websocket_api.async_register_command(hass, ws_get_rich_data)
    websocket_api.async_register_command(hass, ws_save_draft)
    websocket_api.async_register_command(hass, ws_dismiss_action)
    hass.data[_WS_REGISTERED_KEY] = True

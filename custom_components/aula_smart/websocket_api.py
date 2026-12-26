"""WebSocket API commands for Aula Smart (Local) — zero HA Recorder bloat."""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import time
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .aula_collector import _clean_attr_str
from .const import CONF_USE_ONNX_GATE, DOMAIN, MAX_ACTION_ID_LENGTH, MAX_DRAFT_ITEMS
from .coordinator import AulaSmartCoordinator
from .diagnostics import sanitize_last_error
from .engine_client import EngineConnectionError
from .rich_data import async_collect_rich_data
from .slug_helpers import validate_sms_href

_LOGGER = logging.getLogger(__name__)
_WS_REGISTERED_KEY = f"{DOMAIN}_ws_registered"
_UPLOAD_SEMAPHORES_KEY = f"{DOMAIN}_upload_semaphores"
_UPLOAD_COOLDOWN_KEY = f"{DOMAIN}_upload_last_ts"
MAX_UPLOAD_BASE64_BYTES = 10 * 1024 * 1024  # 10 MB base64 ceiling
UPLOAD_COOLDOWN_SECONDS = 2.0


def _resolve_coordinator(hass: HomeAssistant, entry_id: str | None = None) -> AulaSmartCoordinator | None:
    domain_data = hass.data.get(DOMAIN, {})
    if entry_id:
        val = domain_data.get(entry_id)
        return val if isinstance(val, AulaSmartCoordinator) else None
    for val in domain_data.values():
        if isinstance(val, AulaSmartCoordinator):
            return val
    return None


def _strip_data_url_prefix(raw_b64: str) -> str:
    text = raw_b64.strip()
    return text.split(",", 1)[1].strip() if text.startswith("data:") and "," in text[:120] else text


def _validate_base64_nonempty(raw_b64: str) -> str:
    """Validate base64 payload on an executor thread and return cleaned base64."""
    cleaned = "".join(raw_b64.split())
    decoded = base64.b64decode(cleaned, validate=True)
    return cleaned if decoded else ""


def _draft_action_view(action: dict[str, Any]) -> dict[str, Any]:
    """Normalize an engine-parsed action into the slip-review modal draft schema."""
    return {
        "id": str(action.get("id") or "")[:MAX_ACTION_ID_LENGTH],
        "title": str(action.get("title") or "")[:140],
        "child": str(action.get("child") or "")[:80],
        "date": action.get("date"),
        "deadline": action.get("deadline"),
        "type": str(action.get("type") or "husk")[:32],
        "stream": str(action.get("stream") or "kid_packing")[:32],
        "completion_kind": str(action.get("completionKind") or "pakket")[:32],
        "time_place": _clean_attr_str(action.get("timePlace"), 120),
        "rsvp_phone": _clean_attr_str(action.get("rsvpPhone"), 40),
        "mobilepay_box": _clean_attr_str(action.get("mobilePayBox"), 40),
        "amount_dkk": action.get("amountDkk"),
        "sms_rsvp_href": validate_sms_href(action.get("smsRsvpHref") or action.get("sms_rsvp_href")),
        "quote": str(action.get("quote") or "")[:200],
    }


@websocket_api.websocket_command({vol.Required("type"): "aula_smart/get_rich_data", vol.Optional("entry_id"): str})
@websocket_api.async_response
async def ws_get_rich_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return on-demand week plans, Mon-Fri schedules, birthdays, meetings, sleep, dismissed."""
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
    vol.Required("type"): "aula_smart/parse_upload",
    vol.Required("filename"): str,
    vol.Required("mime_type"): str,
    vol.Required("content_base64"): str,
    vol.Optional("child"): vol.Any(str, None),
    vol.Optional("title"): vol.Any(str, None),
    vol.Optional("entry_id"): str,
})
@websocket_api.async_response
async def ws_parse_upload(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Parse an uploaded paper slip photo or PDF locally WITHOUT saving yet.

    Intentionally available to non-admin authenticated household users/tablets.
    """
    coordinator = _resolve_coordinator(hass, msg.get("entry_id"))
    if coordinator is None:
        connection.send_error(msg["id"], "not_configured", "Aula Smart (Local) is not configured.")
        return
    raw_b64 = _strip_data_url_prefix(str(msg["content_base64"]))
    if len(raw_b64) > MAX_UPLOAD_BASE64_BYTES:
        connection.send_error(msg["id"], "payload_too_large", "Uploaded file exceeds the 10 MB limit.")
        return

    entry_key = getattr(getattr(coordinator, "entry", None), "entry_id", "__default__")
    sem_map: dict[str, asyncio.Semaphore] = hass.data.setdefault(_UPLOAD_SEMAPHORES_KEY, {})
    sem = sem_map.setdefault(entry_key, asyncio.Semaphore(1))
    if sem.locked():
        connection.send_error(
            msg["id"],
            "upload_in_progress",
            "Another document upload is already being processed. Please wait.",
        )
        return

    user_id = str(getattr(getattr(connection, "user", None), "id", None) or "__default__")
    cooldown_key = f"{entry_key}:{user_id}"
    last_ts_map: dict[str, float] = hass.data.setdefault(_UPLOAD_COOLDOWN_KEY, {})
    now = time.monotonic()
    last_ts = last_ts_map.get(cooldown_key)
    if last_ts is not None and (now - last_ts) < UPLOAD_COOLDOWN_SECONDS:
        connection.send_error(
            msg["id"],
            "rate_limited",
            "Please wait a moment before uploading another document.",
        )
        return

    async with sem:
        try:
            validated_b64 = await hass.async_add_executor_job(_validate_base64_nonempty, raw_b64)
        except (binascii.Error, ValueError):
            connection.send_error(msg["id"], "invalid_base64", "Invalid base64 upload content.")
            return
        if not validated_b64:
            connection.send_error(msg["id"], "empty_file", "Uploaded file is empty.")
            return
        last_ts_map[cooldown_key] = time.monotonic()
        opt_fn = getattr(coordinator, "_opt", None)
        use_onnx = bool(opt_fn(CONF_USE_ONNX_GATE, False)) if callable(opt_fn) else False
        try:
            result = await coordinator.client.async_parse_document(
                filename=(str(msg["filename"]).strip() or "upload")[:120],
                mime_type=(str(msg["mime_type"]).strip() or "application/octet-stream")[:100],
                content_base64=validated_b64,
                today=dt_util.now().date().isoformat(),
                child=_clean_attr_str(msg.get("child"), 80),
                subject_hint=_clean_attr_str(msg.get("title"), 140),
                use_onnx_gate=use_onnx,
            )
        except EngineConnectionError as err:
            reason = sanitize_last_error(err) or "engine_error"
            _LOGGER.warning("Local engine error during upload parse: %s", reason)
            connection.send_error(
                msg["id"], "engine_error", f"Aula Local Engine unavailable ({reason})."
            )
            return
    draft_actions = [_draft_action_view(a) for a in (result.get("actions") or [])[:MAX_DRAFT_ITEMS] if isinstance(a, dict)]
    connection.send_result(msg["id"], {"ok": True, "extraction": result.get("extraction") or {}, "draft_actions": draft_actions})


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
    (matching ws_parse_upload and ws_save_draft).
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


def clear_upload_throttle(hass: HomeAssistant, entry_id: str) -> None:
    """Drop per-entry OCR semaphore and cooldown timestamps on unload/removal."""
    sem_map = hass.data.get(_UPLOAD_SEMAPHORES_KEY)
    if isinstance(sem_map, dict):
        sem_map.pop(entry_id, None)
    last_ts_map = hass.data.get(_UPLOAD_COOLDOWN_KEY)
    if isinstance(last_ts_map, dict):
        prefix = f"{entry_id}:"
        for key in [k for k in last_ts_map if k.startswith(prefix)]:
            last_ts_map.pop(key, None)


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register all Aula Smart WebSocket commands once per HA instance."""
    if hass.data.get(_WS_REGISTERED_KEY):
        return
    websocket_api.async_register_command(hass, ws_get_rich_data)
    websocket_api.async_register_command(hass, ws_parse_upload)
    websocket_api.async_register_command(hass, ws_save_draft)
    websocket_api.async_register_command(hass, ws_dismiss_action)
    hass.data[_WS_REGISTERED_KEY] = True

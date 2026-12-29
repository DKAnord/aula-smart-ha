"""The Aula Smart (Local) Home Assistant integration."""

from __future__ import annotations

import hashlib
import logging
import mimetypes
from pathlib import Path
import sys
from typing import Any

import voluptuous as vol

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CARD_URL_PATH,
    CONF_ENGINE_URL,
    CONF_USE_ONNX_GATE,
    DOMAIN,
    INST_PROFILE_IDS_KEY,
    MAX_MEDIA_FILE_BYTES,
    MAX_PARSE_TEXT_CHARS,
    PLATFORMS,
    STORAGE_VERSION,
    VERSION,
)
from .coordinator import AulaSmartCoordinator
from .diagnostics import sanitize_last_error
from .engine_client import AulaLocalEngineClient, EngineConnectionError
from .upload_view import async_register_upload_view, clear_upload_throttle
from .websocket_api import async_register_websocket_commands

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_REFRESH = "refresh"
SERVICE_PARSE_TEXT = "parse_text"
SERVICE_PARSE_MEDIA = "parse_media"

_CARD_REGISTERED_KEY = f"{DOMAIN}_card_registered"


def _active_platforms(*, engine_only: bool = False) -> list[str]:
    """Return supported HA platforms, adding ai_task when available (HA 2025.8+)."""
    platforms = ["sensor"] if engine_only else list(PLATFORMS)
    if "homeassistant.components.ai_task" in sys.modules or hasattr(Platform, "AI_TASK"):
        platforms.append("ai_task")
    return platforms


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Register bundled Lovelace card static path, HTTP upload view, WS API, and services."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend_card(hass)
    _register_services(hass)
    async_register_upload_view(hass)
    async_register_websocket_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Aula Smart (Local) from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend_card(hass)
    _register_services(hass)
    async_register_upload_view(hass)
    async_register_websocket_commands(hass)

    engine_url = str(entry.data[CONF_ENGINE_URL]).rstrip("/")
    session = async_get_clientsession(hass)
    client = AulaLocalEngineClient(session, engine_url)

    coordinator = AulaSmartCoordinator(hass, entry, client)
    await coordinator.async_load_storage()
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    platforms = _active_platforms(engine_only=not coordinator.children_cfg)
    coordinator.active_platforms = platforms
    await hass.config_entries.async_forward_entry_setups(entry, platforms)
    coordinator.setup_listeners()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and clean up services/caches when last entry unloads."""
    domain_data = hass.data.get(DOMAIN, {})
    existing_coord: AulaSmartCoordinator | None = domain_data.get(entry.entry_id)
    platforms = (
        existing_coord.active_platforms
        if existing_coord and existing_coord.active_platforms
        else _active_platforms()
    )
    unload_ok = await hass.config_entries.async_unload_platforms(entry, platforms)
    if unload_ok:
        coordinator: AulaSmartCoordinator | None = domain_data.pop(entry.entry_id, None)
        if coordinator:
            coordinator.teardown_listeners()
        clear_upload_throttle(hass, entry.entry_id)
        if not any(isinstance(v, AulaSmartCoordinator) for v in domain_data.values()):
            for service in (SERVICE_REFRESH, SERVICE_PARSE_TEXT, SERVICE_PARSE_MEDIA):
                if hass.services.has_service(DOMAIN, service):
                    hass.services.async_remove(DOMAIN, service)
            hass.data.pop(INST_PROFILE_IDS_KEY, None)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove persisted integration storage when a config entry is deleted."""
    clear_upload_throttle(hass, entry.entry_id)
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_register_frontend_card(hass: HomeAssistant) -> None:
    """Serve bundled custom:aula-smart-card and auto-register Lovelace resource."""
    if hass.data.get(_CARD_REGISTERED_KEY):
        return
    card_path = Path(__file__).parent / "frontend" / "aula-smart-card.js"
    if not await hass.async_add_executor_job(card_path.is_file):
        return
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL_PATH, str(card_path), cache_headers=False)]
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Static card path registration skipped: %s", err)
        return

    # Auto-add or version-bump Lovelace storage resource using static path
    try:
        lovelace = hass.data.get("lovelace")
        res_col = (
            lovelace.get("resources")
            if isinstance(lovelace, dict)
            else getattr(lovelace, "resources", None)
        )
        if res_col is not None and hasattr(res_col, "async_items"):
            if not getattr(res_col, "loaded", True) and hasattr(res_col, "async_load"):
                await res_col.async_load()
            target_url = f"{CARD_URL_PATH}?v={VERSION}"
            existing = list(res_col.async_items())
            matching = [
                r for r in existing if str(r.get("url", "")).startswith(CARD_URL_PATH)
            ]
            if not matching:
                if hasattr(res_col, "async_create_item"):
                    await res_col.async_create_item(
                        {"res_type": "module", "url": target_url}
                    )
            elif (
                matching[0].get("url") != target_url
                and matching[0].get("id")
                and hasattr(res_col, "async_update_item")
            ):
                await res_col.async_update_item(
                    matching[0]["id"], {"res_type": "module", "url": target_url}
                )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Lovelace auto-resource skipped (YAML mode?): %s", err)

    hass.data[_CARD_REGISTERED_KEY] = True


def _read_allowed_media_file(
    hass: HomeAssistant, raw_path: str
) -> tuple[str, str, str, bytes]:
    """Resolve, check size, detect MIME, and read an allowlisted media file off-loop."""
    resolved = Path(raw_path).resolve()
    if not hass.config.is_allowed_path(str(resolved)):
        raise HomeAssistantError(
            f"Resolved path is not allowlisted in Home Assistant: {raw_path}"
        )
    if not resolved.is_file():
        raise HomeAssistantError(f"File not found: {raw_path}")
    if resolved.stat().st_size > MAX_MEDIA_FILE_BYTES:
        raise HomeAssistantError(
            f"File exceeds the {MAX_MEDIA_FILE_BYTES // (1024 * 1024)} MB limit: {raw_path}"
        )
    guessed_mime = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
    return resolved.name, resolved.stem, guessed_mime, resolved.read_bytes()


def _get_first_coordinator(hass: HomeAssistant) -> AulaSmartCoordinator:
    for val in hass.data.get(DOMAIN, {}).values():
        if isinstance(val, AulaSmartCoordinator):
            return val
    raise HomeAssistantError("Aula Smart (Local) is not configured yet.")


def _default_note_id(content: bytes, child: str | None) -> str:
    """Keep automatic note replacements local to the intended child."""
    digest = hashlib.sha256(content)
    if child and child.strip():
        digest.update(b"\x00child\x00" + child.strip().casefold().encode("utf-8"))
    return digest.hexdigest()[:16]


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_REFRESH):
        return

    async def handle_refresh(_call: ServiceCall) -> None:
        for val in hass.data.get(DOMAIN, {}).values():
            if isinstance(val, AulaSmartCoordinator):
                await val.async_force_refresh()

    async def handle_parse_text(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_first_coordinator(hass)
        text = str(call.data["text"])
        if len(text) > MAX_PARSE_TEXT_CHARS:
            raise HomeAssistantError(
                f"Text exceeds maximum length of {MAX_PARSE_TEXT_CHARS} characters."
            )
        child = call.data.get("child")
        title = call.data.get("title")
        source = str(call.data.get("source", "prose"))
        save_as_note = bool(call.data.get("save_as_note", False))
        today_iso = dt_util.now().date().isoformat()
        opt_fn = getattr(coordinator, "_opt", None)
        use_onnx = bool(opt_fn(CONF_USE_ONNX_GATE, False)) if callable(opt_fn) else False
        try:
            result = await coordinator.client.async_parse_text(
                {
                    "text": text,
                    "today": today_iso,
                    **({"child": child} if child else {}),
                    **({"subjectHint": title} if title else {}),
                    "source": source,
                    "useOnnxGate": use_onnx,
                }
            )
        except EngineConnectionError as err:
            reason = sanitize_last_error(err) or "engine_error"
            raise HomeAssistantError(
                f"Aula Local Engine unavailable ({reason})."
            ) from None

        if save_as_note:
            note_id = call.data.get("note_id") or _default_note_id(text.encode("utf-8"), child)
            await coordinator.async_add_note(
                note_id=str(note_id),
                text=text,
                title=str(title) if title else None,
                child=str(child) if child else None,
                is_ocr=(source == "photo"),
            )
        return result

    async def handle_parse_media(call: ServiceCall) -> dict[str, Any]:
        coordinator = _get_first_coordinator(hass)
        raw_path = str(call.data["file_path"]).strip()
        filename, file_stem, guessed_mime, content_bytes = (
            await hass.async_add_executor_job(_read_allowed_media_file, hass, raw_path)
        )
        mime_type = str(call.data.get("mime_type") or "").strip() or guessed_mime
        child = call.data.get("child")
        title = call.data.get("title") or file_stem
        save_as_note = bool(call.data.get("save_as_note", False))
        today_iso = dt_util.now().date().isoformat()
        opt_fn = getattr(coordinator, "_opt", None)
        use_onnx = bool(opt_fn(CONF_USE_ONNX_GATE, False)) if callable(opt_fn) else False

        try:
            result = await coordinator.client.async_parse_document(
                filename=filename,
                mime_type=mime_type,
                content_bytes=content_bytes,
                today=today_iso,
                child=str(child) if child else None,
                subject_hint=str(title) if title else None,
                use_onnx_gate=use_onnx,
            )
        except EngineConnectionError as err:
            reason = sanitize_last_error(err) or "engine_error"
            raise HomeAssistantError(
                f"Aula Local Engine unavailable ({reason})."
            ) from None

        if save_as_note and result.get("actions"):
            note_id = str(
                call.data.get("note_id")
                or _default_note_id(content_bytes, child)
            )
            extracted_summary = "\n".join(
                str(a.get("quote") or a.get("title") or "")
                for a in result.get("actions") or []
            )
            await coordinator.async_add_note(
                note_id=note_id,
                text=extracted_summary,
                title=str(title),
                child=str(child) if child else None,
                is_ocr=bool((result.get("extraction") or {}).get("ocrUsed")),
            )
        return result

    hass.services.async_register(
        DOMAIN, SERVICE_REFRESH, handle_refresh, schema=vol.Schema({})
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PARSE_TEXT,
        handle_parse_text,
        schema=vol.Schema(
            {
                vol.Required("text"): vol.All(
                    cv.string, vol.Length(max=MAX_PARSE_TEXT_CHARS)
                ),
                vol.Optional("child"): cv.string,
                vol.Optional("title"): cv.string,
                vol.Optional("source", default="prose"): vol.In(
                    ["prose", "post", "photo", "calendar"]
                ),
                vol.Optional("save_as_note", default=False): cv.boolean,
                vol.Optional("note_id"): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PARSE_MEDIA,
        handle_parse_media,
        schema=vol.Schema(
            {
                vol.Required("file_path"): cv.string,
                vol.Optional("mime_type"): cv.string,
                vol.Optional("child"): cv.string,
                vol.Optional("title"): cv.string,
                vol.Optional("save_as_note", default=False): cv.boolean,
                vol.Optional("note_id"): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )

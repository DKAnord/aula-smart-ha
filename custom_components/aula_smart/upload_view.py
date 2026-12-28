"""Authenticated HTTP multipart upload view for Aula Smart (Local)."""

from __future__ import annotations

import asyncio
import base64
from http import HTTPStatus
import logging
import mimetypes
from pathlib import Path
import time
from typing import Any

import aiohttp
from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .aula_collector import _clean_attr_str
from .const import (
    CONF_USE_ONNX_GATE,
    DOMAIN,
    MAX_ACTION_ID_LENGTH,
    MAX_DRAFT_ITEMS,
    MAX_MEDIA_FILE_BYTES,
    UPLOAD_API_PATH,
)
from .coordinator import AulaSmartCoordinator
from .diagnostics import sanitize_last_error
from .engine_client import EngineConnectionError
from .slug_helpers import validate_sms_href

_LOGGER = logging.getLogger(__name__)
_UPLOAD_VIEW_REGISTERED_KEY = f"{DOMAIN}_upload_view_registered"
_UPLOAD_SEMAPHORES_KEY = f"{DOMAIN}_upload_semaphores"
_UPLOAD_COOLDOWN_KEY = f"{DOMAIN}_upload_last_ts"
_MULTIPART_OVERHEAD_BYTES = 256 * 1024
_MAX_MULTIPART_PARTS = 16
_MAX_TEXT_FIELD_BYTES = 4096
_READ_CHUNK_BYTES = 64 * 1024
_ALLOWED_TEXT_FIELDS = frozenset({"entry_id", "child", "title", "filename", "mime_type"})
UPLOAD_COOLDOWN_SECONDS = 2.0


def _resolve_coordinator(
    hass: HomeAssistant, entry_id: str | None = None
) -> AulaSmartCoordinator | None:
    domain_data = hass.data.get(DOMAIN, {})
    if entry_id:
        val = domain_data.get(entry_id)
        return val if isinstance(val, AulaSmartCoordinator) else None
    for val in domain_data.values():
        if isinstance(val, AulaSmartCoordinator):
            return val
    return None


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


def _sanitize_filename(raw_name: str | None) -> str:
    cleaned = "".join(ch for ch in str(raw_name or "") if ord(ch) >= 32 and ord(ch) != 127)
    return Path(cleaned).name.strip()[:120] or "upload"


def _encode_and_detect_mime(
    raw_bytes: bytes, filename: str, preferred_mime: str
) -> tuple[str, str]:
    """Base64-encode upload bytes and resolve MIME off the event loop."""
    mime = preferred_mime or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return base64.b64encode(raw_bytes).decode("ascii"), mime[:100]


def _pick_preferred_mime(form_mime: str, header_mime: str) -> str:
    for cand in (form_mime, header_mime):
        clean = cand.split(";", 1)[0].strip()
        if clean and clean.lower() != "application/octet-stream":
            return clean[:100]
    return ""


async def _read_bounded_text(part: Any) -> str:
    buf = bytearray()
    while len(buf) <= _MAX_TEXT_FIELD_BYTES:
        chunk = await part.read_chunk(_MAX_TEXT_FIELD_BYTES + 1)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > _MAX_TEXT_FIELD_BYTES:
            return bytes(buf[:_MAX_TEXT_FIELD_BYTES]).decode("utf-8", errors="replace")
    return bytes(buf).decode("utf-8", errors="replace")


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


class AulaSmartParseUploadView(HomeAssistantView):
    """Authenticated multipart HTTP endpoint for paper-slip photo and PDF parsing."""

    url = UPLOAD_API_PATH
    name = "api:aula_smart:parse_upload"
    requires_auth = True
    max_body_size = MAX_MEDIA_FILE_BYTES + _MULTIPART_OVERHEAD_BYTES

    def __init__(self, hass: HomeAssistant | None = None) -> None:
        self._hass = hass

    def _error(self, code: str, message: str, status: HTTPStatus) -> web.Response:
        return self.json({"ok": False, "code": code, "error": message}, status_code=status)

    def _resolve_hass(self, request: web.Request) -> HomeAssistant | None:
        if self._hass is not None:
            return self._hass
        return request.app.get(KEY_HASS) or request.app.get("hass")

    async def post(self, request: web.Request) -> web.Response:
        """Parse an uploaded photo or PDF locally WITHOUT saving yet.

        Requires HA authentication; intentionally available to non-admin
        authenticated household users and wall tablets.
        """
        hass = self._resolve_hass(request)
        if hass is None or _resolve_coordinator(hass) is None:
            return self._error(
                "not_configured",
                "Aula Smart (Local) is not configured.",
                HTTPStatus.SERVICE_UNAVAILABLE,
            )

        content_type = (request.headers.get("Content-Type") or "").strip().lower()
        if not content_type.startswith("multipart/"):
            return self._error(
                "invalid_content_type",
                "Expected multipart/form-data upload.",
                HTTPStatus.BAD_REQUEST,
            )

        limit_mb = MAX_MEDIA_FILE_BYTES // (1024 * 1024)
        raw_cl = request.headers.get("Content-Length")
        if raw_cl:
            try:
                if int(raw_cl) > self.max_body_size:
                    return self._error(
                        "payload_too_large",
                        f"Uploaded file exceeds the {limit_mb} MB limit.",
                        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    )
            except ValueError:
                pass

        fields: dict[str, str] = {}
        file_buf = bytearray()
        part_filename: str | None = None
        part_mime = ""
        seen_file = False

        try:
            reader = await request.multipart()
            for _ in range(_MAX_MULTIPART_PARTS):
                part = await reader.next()
                if part is None:
                    break
                if not hasattr(part, "read_chunk"):
                    continue
                name = getattr(part, "name", None)
                if name in _ALLOWED_TEXT_FIELDS:
                    fields[name] = (await _read_bounded_text(part)).strip()
                elif name == "file" and not seen_file:
                    seen_file = True
                    part_filename = getattr(part, "filename", None)
                    part_headers = getattr(part, "headers", None)
                    if part_headers:
                        part_mime = str(part_headers.get("Content-Type") or "")
                    while True:
                        chunk = await part.read_chunk(_READ_CHUNK_BYTES)
                        if not chunk:
                            break
                        if len(file_buf) + len(chunk) > MAX_MEDIA_FILE_BYTES:
                            return self._error(
                                "payload_too_large",
                                f"Uploaded file exceeds the {limit_mb} MB limit.",
                                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                            )
                        file_buf.extend(chunk)
        except (AssertionError, ValueError, aiohttp.ClientError):
            return self._error(
                "invalid_multipart",
                "Invalid multipart upload payload.",
                HTTPStatus.BAD_REQUEST,
            )

        coordinator = _resolve_coordinator(hass, fields.get("entry_id") or None)
        if coordinator is None:
            return self._error(
                "not_configured",
                "Aula Smart (Local) is not configured.",
                HTTPStatus.SERVICE_UNAVAILABLE,
            )

        if not file_buf:
            return self._error("empty_file", "Uploaded file is empty.", HTTPStatus.BAD_REQUEST)

        entry_key = getattr(getattr(coordinator, "entry", None), "entry_id", "__default__")
        sem_map: dict[str, asyncio.Semaphore] = hass.data.setdefault(_UPLOAD_SEMAPHORES_KEY, {})
        sem = sem_map.setdefault(entry_key, asyncio.Semaphore(1))
        if sem.locked():
            return self._error(
                "upload_in_progress",
                "Another document upload is already being processed. Please wait.",
                HTTPStatus.TOO_MANY_REQUESTS,
            )

        user_id = str(getattr(request.get("hass_user"), "id", None) or "__default__")
        cooldown_key = f"{entry_key}:{user_id}"
        last_ts_map: dict[str, float] = hass.data.setdefault(_UPLOAD_COOLDOWN_KEY, {})
        now = time.monotonic()
        last_ts = last_ts_map.get(cooldown_key)
        if last_ts is not None and (now - last_ts) < UPLOAD_COOLDOWN_SECONDS:
            return self._error(
                "rate_limited",
                "Please wait a moment before uploading another document.",
                HTTPStatus.TOO_MANY_REQUESTS,
            )

        async with sem:
            last_ts_map[cooldown_key] = time.monotonic()
            filename = _sanitize_filename(fields.get("filename") or part_filename)
            preferred_mime = _pick_preferred_mime(fields.get("mime_type", ""), part_mime)
            encoded_b64, mime_type = await hass.async_add_executor_job(
                _encode_and_detect_mime, bytes(file_buf), filename, preferred_mime
            )
            opt_fn = getattr(coordinator, "_opt", None)
            use_onnx = bool(opt_fn(CONF_USE_ONNX_GATE, False)) if callable(opt_fn) else False
            try:
                result = await coordinator.client.async_parse_document(
                    filename=filename,
                    mime_type=mime_type,
                    content_base64=encoded_b64,
                    today=dt_util.now().date().isoformat(),
                    child=_clean_attr_str(fields.get("child"), 80),
                    subject_hint=_clean_attr_str(fields.get("title"), 140),
                    use_onnx_gate=use_onnx,
                )
            except EngineConnectionError as err:
                reason = sanitize_last_error(err) or "engine_error"
                _LOGGER.warning("Local engine error during upload parse: %s", reason)
                return self._error(
                    "engine_error",
                    f"Aula Local Engine unavailable ({reason}).",
                    HTTPStatus.BAD_GATEWAY,
                )

        draft_actions = [
            _draft_action_view(a)
            for a in (result.get("actions") or [])[:MAX_DRAFT_ITEMS]
            if isinstance(a, dict)
        ]
        return self.json(
            {
                "ok": True,
                "extraction": result.get("extraction") or {},
                "draft_actions": draft_actions,
            }
        )


def async_register_upload_view(hass: HomeAssistant) -> None:
    """Register the authenticated multipart upload HTTP view once per HA instance."""
    if hass.data.get(_UPLOAD_VIEW_REGISTERED_KEY):
        return
    http = getattr(hass, "http", None)
    if http is None or not hasattr(http, "register_view"):
        return
    http.register_view(AulaSmartParseUploadView(hass))
    hass.data[_UPLOAD_VIEW_REGISTERED_KEY] = True

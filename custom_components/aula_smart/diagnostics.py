"""Privacy-safe diagnostics for Aula Smart (Local) — zero student/parent PII."""

from __future__ import annotations

from collections.abc import Mapping
import math
import re
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    ALL_GEAR_RULES,
    CONF_CHILDREN,
    CONF_ENABLE_POSTS,
    CONF_ENABLED_GEAR_RULES,
    CONF_EVENING_FLIP_HOUR,
    CONF_SCAN_INTERVAL,
    CONF_USE_ONNX_GATE,
    DOMAIN,
    VERSION,
)

if TYPE_CHECKING:
    from .coordinator import AulaSmartCoordinator

_HTTP_STATUS_RE = re.compile(r"\bHTTP\s+(\d{3})\b", re.IGNORECASE)
_PARSER_VERSION_RE = re.compile(
    r"^\d{1,5}\.\d{1,5}\.\d{1,5}(?:[-+][A-Za-z0-9.-]{1,32})?$"
)
_ALLOWED_INSTITUTION_TYPES = frozenset(
    {"school", "kindergarten", "daycare", "nursery", "sfo", "club", "unknown"}
)
_REDACTED = "**REDACTED**"
TO_REDACT: frozenset[str] = frozenset(
    {
        "cookie",
        "set-cookie",
        "authorization",
        "bearer",
        "jwt",
        "token",
        "access_token",
        "refresh_token",
        "id_token",
        "client_secret",
        "api_key",
        "secret",
        "password",
        "session",
        "session_id",
        "otp",
        "email",
        "phone",
        "address",
        "cpr",
        "name",
        "username",
        "url",
        "engine_url",
        "error",
        "body",
    }
)


def _normalize_key(key: Any) -> str:
    return str(key).lower().replace("_", "").replace("-", "")


_NORMALIZED_TO_REDACT: frozenset[str] = frozenset(_normalize_key(k) for k in TO_REDACT)


def _redact_case_insensitive(obj: Any) -> Any:
    """Recursively redact sensitive keys case-insensitively across mappings/sequences."""
    if isinstance(obj, Mapping):
        return {
            k: (_REDACTED if _normalize_key(k) in _NORMALIZED_TO_REDACT else _redact_case_insensitive(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_redact_case_insensitive(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_redact_case_insensitive(v) for v in obj)
    if isinstance(obj, set):
        return {_redact_case_insensitive(v) for v in obj}
    return obj


def _sanitize_institution_type(raw: Any) -> str:
    if not isinstance(raw, str):
        return "unknown"
    norm = raw.strip().lower()
    return norm if norm in _ALLOWED_INSTITUTION_TYPES else "unknown"


def _sanitize_parser_version(raw: Any) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return "unknown"
    text = raw.strip()
    if not text or len(text) > 48:
        return "unknown"
    return text if _PARSER_VERSION_RE.fullmatch(text) else "unknown"


def _sanitize_gear_rules(raw: Any) -> list[str] | None:
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple, set)):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in raw:
        if isinstance(item, str) and item in ALL_GEAR_RULES and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _sanitize_int(raw: Any) -> int | None:
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    return None


def _sanitize_number(raw: Any) -> int | float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw):
        return raw
    return None


def sanitize_last_error(raw: Any) -> str | None:
    """Redact internal URLs and response snippets; emit error type/code only."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if match := _HTTP_STATUS_RE.search(text):
        return f"http_{match.group(1)}"
    low = text.lower()
    if "timeout" in low or "timed out" in low:
        return "timeout"
    if any(tok in low for tok in ("cannot connect", "connection", "failed calling", "refused", "client")):
        return "connection_error"
    return "engine_error"


_sanitize_last_error = sanitize_last_error


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return anonymized diagnostics suitable for GitHub bug reports."""
    coordinator: AulaSmartCoordinator | None = hass.data.get(DOMAIN, {}).get(
        entry.entry_id
    )
    data = (coordinator.data or {}) if coordinator else {}
    opt_children = entry.options.get(CONF_CHILDREN)
    fallback_children = (
        opt_children if opt_children is not None else entry.data.get(CONF_CHILDREN)
    )
    children = (
        coordinator.children_cfg
        if coordinator is not None and hasattr(coordinator, "children_cfg")
        else (fallback_children or [])
    )
    inst_types = [
        _sanitize_institution_type(c.get("institution_type", "school"))
        for c in children
        if isinstance(c, dict)
    ]

    payload = {
        "integration_version": VERSION,
        "options": {
            CONF_EVENING_FLIP_HOUR: _sanitize_int(entry.options.get(CONF_EVENING_FLIP_HOUR)),
            CONF_SCAN_INTERVAL: _sanitize_int(entry.options.get(CONF_SCAN_INTERVAL)),
            CONF_ENABLE_POSTS: bool(entry.options.get(CONF_ENABLE_POSTS, False)),
            CONF_USE_ONNX_GATE: bool(entry.options.get(CONF_USE_ONNX_GATE, False)),
            CONF_ENABLED_GEAR_RULES: _sanitize_gear_rules(
                entry.options.get(CONF_ENABLED_GEAR_RULES)
            ),
        },
        "children_summary": {
            "count": len(inst_types),
            "institution_types": inst_types,
            "with_timetable_calendar": sum(
                1
                for c in children
                if isinstance(c, dict) and bool(c.get("calendar_entity_id"))
            ),
        },
        "engine_status": {
            "parser_version": _sanitize_parser_version(data.get("parserVersion")),
            "engine_degraded": bool(data.get("engine_degraded", False)),
            "elapsed_ms": _sanitize_number(data.get("elapsedMs")),
            "ocr_available": bool(data.get("ocr_available", False)),
            "onnx_available": bool(data.get("onnx_available", False)),
            "onnx_applied": bool(data.get("onnxGateApplied", False)),
            "onnx_suppressed_count": _sanitize_int(data.get("onnxSuppressedCount", 0)) or 0,
            "onnx_rescued_count": _sanitize_int(data.get("onnxRescuedCount", 0)) or 0,
            "last_error": _sanitize_last_error(data.get("last_error")),
        },
        "counts": {
            "actions_total": len(data.get("actions") or []),
            "husk_count": len(data.get("husk") or []),
            "parent_tasks_count": len(data.get("parentTasks") or []),
            "posts_total": len(data.get("postSummaries") or []),
            "posts_relevant": sum(
                1
                for p in (data.get("postSummaries") or [])
                if isinstance(p, dict) and p.get("relevant")
            ),
            "completed_ids_tracked": (
                len(coordinator.completed_ids) if coordinator else 0
            ),
        },
    }
    return _redact_case_insensitive(payload)

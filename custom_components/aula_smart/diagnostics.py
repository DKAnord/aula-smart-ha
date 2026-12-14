"""Privacy-safe diagnostics for Aula Smart (Local) — zero student/parent PII."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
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
    children = (
        coordinator.children_cfg
        if coordinator is not None and hasattr(coordinator, "children_cfg")
        else (entry.options.get(CONF_CHILDREN) or entry.data.get(CONF_CHILDREN) or [])
    )
    inst_types = [
        str(c.get("institution_type", "school"))
        for c in children
        if isinstance(c, dict)
    ]

    return {
        "integration_version": VERSION,
        "options": {
            CONF_EVENING_FLIP_HOUR: entry.options.get(CONF_EVENING_FLIP_HOUR),
            CONF_SCAN_INTERVAL: entry.options.get(CONF_SCAN_INTERVAL),
            CONF_ENABLE_POSTS: entry.options.get(CONF_ENABLE_POSTS, False),
            CONF_USE_ONNX_GATE: entry.options.get(CONF_USE_ONNX_GATE, False),
            CONF_ENABLED_GEAR_RULES: entry.options.get(CONF_ENABLED_GEAR_RULES),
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
            "parser_version": data.get("parserVersion"),
            "engine_degraded": data.get("engine_degraded", False),
            "elapsed_ms": data.get("elapsedMs"),
            "ocr_available": data.get("ocr_available", False),
            "onnx_available": data.get("onnx_available", False),
            "onnx_applied": data.get("onnxGateApplied", False),
            "onnx_suppressed_count": data.get("onnxSuppressedCount", 0),
            "onnx_rescued_count": data.get("onnxRescuedCount", 0),
            "last_error": _sanitize_last_error(data.get("last_error")),
        },
        "counts": {
            "actions_total": len(data.get("actions") or []),
            "husk_count": len(data.get("husk") or []),
            "parent_tasks_count": len(data.get("parentTasks") or []),
            "posts_total": len(data.get("postSummaries") or []),
            "posts_relevant": sum(
                1 for p in (data.get("postSummaries") or []) if p.get("relevant")
            ),
            "completed_ids_tracked": (
                len(coordinator.completed_ids) if coordinator else 0
            ),
        },
    }

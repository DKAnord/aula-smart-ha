"""Schema inspection and structured response shaping for Aula Smart AI Task."""

from __future__ import annotations

from datetime import date, timedelta
import json
from typing import Any

from .ai_task_helpers import (
    _build_event_list,
    _format_handling_line,
    _format_plain_summary,
)


def _inspect_structure(structure: Any) -> dict[str, dict[str, Any]]:
    """Extract field metadata from a Voluptuous, Probatio, or dict schema."""
    fields: dict[str, dict[str, Any]] = {}
    if structure is None:
        return fields

    to_json_schema = getattr(structure, "to_json_schema", None)
    if callable(to_json_schema):
        try:
            js = to_json_schema()
        except Exception:  # noqa: BLE001
            js = None
        if isinstance(js, dict) and isinstance(js.get("properties"), dict):
            req_set = set(js.get("required") or [])
            for name, prop in js["properties"].items():
                prop_dict = prop if isinstance(prop, dict) else {}
                fields[str(name)] = {
                    "type": str(prop_dict.get("type") or "string").lower(),
                    "required": name in req_set,
                }
            if fields:
                return fields

    schema_dict = getattr(structure, "schema", structure)
    if isinstance(schema_dict, dict):
        for raw_key, raw_val in schema_dict.items():
            name = str(getattr(raw_key, "schema", raw_key))
            is_required = type(raw_key).__name__ == "Required" or (
                isinstance(raw_val, dict) and bool(raw_val.get("required"))
            )
            selector_val = raw_val.get("selector", raw_val) if isinstance(raw_val, dict) else raw_val
            fields[name] = {"type": _infer_field_type(selector_val), "required": is_required}
    return fields


def _infer_field_type(validator: Any) -> str:
    """Infer a coarse JSON type name from a Voluptuous/Probatio/HA selector validator."""
    if validator is bool:
        return "boolean"
    if validator in (int, float):
        return "number"
    if validator is list or isinstance(validator, list):
        return "array"
    sub_validators = getattr(validator, "validators", None)
    if isinstance(sub_validators, (list, tuple)):
        for sub in sub_validators:
            sub_type = _infer_field_type(sub)
            if sub_type != "string":
                return sub_type
    selector_type = getattr(validator, "selector_type", None)
    if isinstance(selector_type, str):
        config = getattr(validator, "config", None)
        config_dict = config if isinstance(config, dict) else {}
        if selector_type == "boolean":
            return "boolean"
        if selector_type == "number":
            return "number"
        if selector_type == "select":
            return "array" if config_dict.get("multiple") else "string"
        if selector_type == "object":
            return "array" if config_dict.get("multiple") else "object"
        return "array" if config_dict.get("multiple") else "string"
    if isinstance(validator, dict):
        if "boolean" in validator:
            return "boolean"
        if "number" in validator:
            return "number"
        if isinstance(validator.get("select"), dict) and validator["select"].get("multiple"):
            return "array"
        if "object" in validator:
            if isinstance(validator["object"], dict) and validator["object"].get("multiple"):
                return "array"
            return "object"
    return "string"


def shape_structured_response(
    structure: Any,
    *,
    actions: list[dict[str, Any]],
    husk: list[dict[str, Any]],
    parent_tasks: list[dict[str, Any]],
    today_iso: str,
    source_excerpt: str = "",
) -> dict[str, Any]:
    """Map deterministic skole-parser results onto the requested task schema."""
    fields = _inspect_structure(structure)
    is_relevant = len(actions) > 0
    try:
        tomorrow_iso = (date.fromisoformat(today_iso) + timedelta(days=1)).isoformat()
    except ValueError:
        tomorrow_iso = today_iso
    is_urgent = any(
        str(action.get(key) or "")[:10] in (today_iso, tomorrow_iso)
        for action in actions
        for key in ("date", "deadline")
    )

    has_relevance_field = any(
        k.lower() in ("relevant", "is_relevant", "actionable") for k in fields
    )
    if is_relevant:
        summary_text = _format_plain_summary(actions)
    elif not has_relevance_field:
        summary_text = (
            source_excerpt[:220]
            if source_excerpt
            else "Der er ingen nye opslag eller konkrete punkter i dag."
        )
    else:
        summary_text = ""
    handling_text = _format_handling_line(actions, husk, parent_tasks)
    events = _build_event_list(actions)

    if not fields:
        return {
            "relevant": is_relevant,
            "urgent": is_urgent,
            "summary": summary_text,
            "handling": handling_text,
            "actions": actions,
            "events": events,
        }

    out: dict[str, Any] = {}
    for name, meta in fields.items():
        low = name.lower()
        ftype = meta.get("type", "string")
        if low in ("relevant", "is_relevant", "actionable"):
            out[name] = is_relevant if ftype == "boolean" else ("ja" if is_relevant else "nej")
        elif low in ("haster", "urgent", "is_urgent"):
            out[name] = is_urgent if ftype == "boolean" else ("ja" if is_urgent else "nej")
        elif low in ("resume", "summary", "beskrivelse", "overblik", "tekst", "text"):
            out[name] = summary_text
        elif low in ("handling", "action", "medbring", "pak", "huskeliste", "packing"):
            out[name] = handling_text
        elif low in ("events_json", "kalender_json", "aftaler_json"):
            out[name] = json.dumps(events, ensure_ascii=False)
        elif low == "husk_json":
            out[name] = json.dumps(husk, ensure_ascii=False)
        elif low in ("actions_json", "items_json"):
            out[name] = json.dumps(actions, ensure_ascii=False)
        elif low in ("parent_tasks_json", "foraeldreopgaver_json"):
            out[name] = json.dumps(parent_tasks, ensure_ascii=False)
        elif low in ("events", "aftaler"):
            out[name] = events if ftype != "string" else json.dumps(events, ensure_ascii=False)
        elif low in ("actions", "items"):
            out[name] = actions if ftype != "string" else json.dumps(actions, ensure_ascii=False)
        elif low == "husk":
            out[name] = husk if ftype == "array" else handling_text
        elif low in ("parent_tasks", "foraeldreopgaver"):
            out[name] = (
                parent_tasks if ftype != "string" else json.dumps(parent_tasks, ensure_ascii=False)
            )
        elif low in ("count", "antal", "action_count"):
            out[name] = len(actions)
        elif meta.get("required"):
            out[name] = False if ftype == "boolean" else (0 if ftype == "number" else "")
    return out

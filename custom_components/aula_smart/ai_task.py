"""Local AI Task entity powered by aula-local-engine (skole-parser).

Exposes a 100 % local, zero-cloud Home Assistant ``ai_task`` entity on HA
versions that provide ``homeassistant.components.ai_task``. Any Home Assistant
automation, script, or companion integration can point ``ai_task.generate_data``
at this entity to analyze Danish school and daycare text (or attached PDF/image
slips) without sending children's data to cloud AI providers.
"""

from __future__ import annotations

from datetime import date, timedelta
import json
import logging
import mimetypes
from pathlib import Path
import re
from typing import Any

from homeassistant.components import ai_task, conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ENABLED_GEAR_RULES,
    CONF_USE_ONNX_GATE,
    DEFAULT_GEAR_RULES,
    DOMAIN,
    MAX_MEDIA_FILE_BYTES,
)
from .coordinator import AulaSmartCoordinator
from .diagnostics import sanitize_last_error
from .engine_client import EngineConnectionError
from .sensor_helpers import device_info

_LOGGER = logging.getLogger(__name__)

_TRIPLE_QUOTED_RE = re.compile(r'"""(.*?)"""', re.DOTALL)
_DELIMITED_BLOCK_RE = re.compile(
    r"<<<([A-Z0-9_-]{2,20})\s*(.*?)\s*\1>>>",
    re.DOTALL,
)
_DELIMITED_LABELED_RE = re.compile(
    r"(?im)\b(afsender|sender|emne|subject|titel)\s*:\s*<<<([A-Z0-9_-]{2,20})\s*(.*?)\s*\2>>>",
    re.DOTALL,
)
_SUBJECT_LINE_RE = re.compile(r"(?im)\b(?:emne|subject|titel)\s*:\s*([^\n\"]+)")
_CHILD_SECTION_RE = re.compile(r"(?m)^===\s*([^=\n]{1,60}?)\s*===\s*$")
_FLAT_WEEKDAY_BREAK_RE = re.compile(
    r"(?<!\n)[ \t]+(?=(?:Mandag|Tirsdag|Onsdag|Torsdag|Fredag|Lørdag|Søndag)(?:\s+\d{1,2}/\d{1,2}\b|\s*:))"
)
_FLAT_HEADING_BREAK_RE = re.compile(
    r"(?<!\n)[ \t]+(?=(?:Generelt\s+om\s+ugen|Til\s+kalenderen|Samlet\s+for\s+ugen|Uge\s+\d{1,2}\b))"
)
_FLAT_DATE_BULLET_BREAK_RE = re.compile(r"(?<!\n)[ \t]+(?=\d{1,2}/\d{1,2}\s*:)")
_FLAT_TIMESLOT_BREAK_RE = re.compile(
    r"(?<!\n)[ \t]+(?=\d{2}[:.]\d{2}\s*[-–]\s*\d{2}[:.]\d{2}\b)"
)
_TIME_RANGE_RE = re.compile(r"\b(\d{1,2}[:.]\d{2})\s*[-–]\s*(\d{1,2}[:.]\d{2})\b")
_SINGLE_TIME_RE = re.compile(r"\b(\d{1,2}[:.]\d{2})\b")
_WEEKPLAN_LABEL_RE = re.compile(r"(?im)(?:^|\n)\s*(?:ugeplan|weekly\s+plan)\s*:")
_WEEKPLAN_OVERVIEW_RE = re.compile(r"\b(?:ugeoverblik|weekly\s+overview)\b", re.I)
_WEEKPLAN_SUBJECT_RE = re.compile(r"\b(?:ugeplan|weekly\s+plan)\b", re.I)
_WEEKPLAN_BODY_RE = re.compile(
    r"(?:\buge\s+\d{1,2}\b|\bgenerelt\s+om\s+ugen\b|\bmandag\b.*\b(?:tirsdag|onsdag|torsdag|fredag)\b)",
    re.I | re.S,
)

_PACKING_TYPES = frozenset({"pak", "madpakke", "tøj", "udstyr", "bibliotek", "tur"})


def restore_flattened_linebreaks(text: str) -> str:
    """Restore structural line breaks when a caller flattened HTML into one line.

    Some companion integrations strip HTML tags and collapse whitespace before
    calling ``ai_task.generate_data``, turning Danish weekplans into a single
    line. Re-inserting newlines before weekday headings, dated bullets, and
    lesson time ranges restores clean sentence boundaries for ``skole-parser``.
    """
    raw = (text or "").strip()
    if len(raw) <= 120 or raw.count("\n") >= max(2, len(raw) // 300):
        return raw
    out = _FLAT_HEADING_BREAK_RE.sub("\n", raw)
    out = _FLAT_WEEKDAY_BREAK_RE.sub("\n", out)
    out = _FLAT_DATE_BULLET_BREAK_RE.sub("\n", out)
    out = _FLAT_TIMESLOT_BREAK_RE.sub("\n", out)
    return out


def extract_child_sections(instructions: str) -> list[tuple[str | None, str, str | None]]:
    """Split multi-child ``=== Name ===`` prompts into per-child source blocks."""
    raw = (instructions or "").strip()
    if not raw:
        return []
    matches = list(_CHILD_SECTION_RE.finditer(raw))
    if not matches:
        text, subj = extract_source_text(raw)
        return [(None, text, subj)] if text else []

    sections: list[tuple[str | None, str, str | None]] = []
    for idx, match in enumerate(matches):
        child_name = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        chunk = raw[start:end].strip()
        if not chunk:
            continue
        text, subj = extract_source_text(chunk)
        if text:
            sections.append((child_name or None, text, subj))
    return sections


def extract_source_text(instructions: str) -> tuple[str, str | None]:
    """Extract the actual Danish source text and optional subject hint.

    When callers wrap raw school/daycare text inside delimited data blocks
    (``<<<TAG ... TAG>>>`` or ``\"\"\"...\"\"\"``), only those content blocks
    are parsed so surrounding prompt instructions never trigger false positives
    in ``skole-parser``.
    """
    raw = (instructions or "").strip()
    if not raw:
        return "", None

    subject_hint: str | None = None

    # 1. Delimited data blocks (e.g. <<<DATA ... DATA>>>)
    delim_matches = list(_DELIMITED_BLOCK_RE.finditer(raw))
    if delim_matches:
        skip_spans: set[tuple[int, int]] = set()
        for labeled in _DELIMITED_LABELED_RE.finditer(raw):
            label = labeled.group(1).lower()
            val = labeled.group(3).strip()
            # Find the inner <<<...>>> span inside this labeled match
            inner = _DELIMITED_BLOCK_RE.search(raw, labeled.start(), labeled.end())
            if label in ("afsender", "sender"):
                if inner:
                    skip_spans.add((inner.start(), inner.end()))
            elif label in ("emne", "subject", "titel") and val and not subject_hint:
                subject_hint = val[:160]
                if inner:
                    skip_spans.add((inner.start(), inner.end()))

        content_blocks: list[str] = []
        for match in delim_matches:
            if (match.start(), match.end()) in skip_spans:
                continue
            # Skip instructional meta-examples like "mellem <<<TAG og TAG>>>"
            prefix = raw[max(0, match.start() - 12) : match.start()].lower()
            if prefix.rstrip().endswith(("[", "mellem", "between")):
                continue
            val = match.group(2).strip()
            if val and val.lower() not in ("(ingen)", "ukendt", "og", "and"):
                content_blocks.append(val)

        if content_blocks:
            return "\n\n".join(content_blocks), subject_hint
        if subject_hint:
            return subject_hint, subject_hint
        # Prompt declared <<<TAG ... TAG>>> delimiters, but contained 0 real
        # data blocks (e.g. a quiet day with no posts). Never fall back to
        # parsing the surrounding prompt instructions as school content.
        return "", None

    # 2. Triple-quoted blocks ("""...""")
    subject_match = _SUBJECT_LINE_RE.search(raw)
    if subject_match:
        candidate = subject_match.group(1).strip()
        if candidate and not candidate.startswith('"""'):
            subject_hint = candidate[:160]

    quoted_blocks = [
        block.strip()
        for block in _TRIPLE_QUOTED_RE.findall(raw)
        if block and block.strip()
    ]
    if quoted_blocks:
        return "\n\n".join(quoted_blocks), subject_hint

    return raw, subject_hint


def _inspect_structure(structure: Any) -> dict[str, dict[str, Any]]:
    """Extract field metadata from a Voluptuous, Probatio, or dict schema."""
    fields: dict[str, dict[str, Any]] = {}
    if structure is None:
        return fields

    # 1. Probatio or JSON-Schema-capable objects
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

    # 2. Voluptuous Schema or plain dict (including HA selector dicts)
    schema_dict = getattr(structure, "schema", structure)
    if isinstance(schema_dict, dict):
        for raw_key, raw_val in schema_dict.items():
            name = str(getattr(raw_key, "schema", raw_key))
            is_required = type(raw_key).__name__ == "Required" or (
                isinstance(raw_val, dict) and bool(raw_val.get("required"))
            )
            selector_val = raw_val.get("selector", raw_val) if isinstance(raw_val, dict) else raw_val
            ftype = _infer_field_type(selector_val)
            fields[name] = {"type": ftype, "required": is_required}
    return fields


def _infer_field_type(validator: Any) -> str:
    """Infer a coarse JSON type name from a Voluptuous/Probatio/HA selector validator."""
    if validator is bool:
        return "boolean"
    if validator in (int, float):
        return "number"
    if validator is list or isinstance(validator, list):
        return "array"
    # Unwrap probatio.All / voluptuous.All composites
    sub_validators = getattr(validator, "validators", None)
    if isinstance(sub_validators, (list, tuple)):
        for sub in sub_validators:
            sub_type = _infer_field_type(sub)
            if sub_type != "string":
                return sub_type
    # Home Assistant selector.Selector instances (HA 2025.8+/2026.x probatio.Schema)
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
        if config_dict.get("multiple"):
            return "array"
        return "string"
    if isinstance(validator, dict):
        if "boolean" in validator:
            return "boolean"
        if "number" in validator:
            return "number"
        if (
            "select" in validator
            and isinstance(validator["select"], dict)
            and validator["select"].get("multiple")
        ):
            return "array"
        if "object" in validator:
            if isinstance(validator["object"], dict) and validator["object"].get("multiple"):
                return "array"
            return "object"
    return "string"


def _normalize_hhmm(raw: str) -> str:
    parts = raw.replace(".", ":").split(":")
    if len(parts) != 2:
        return ""
    try:
        h, m = int(parts[0]), int(parts[1])
    except ValueError:
        return ""
    if 0 <= h <= 23 and 0 <= m <= 59:
        return f"{h:02d}:{m:02d}"
    return ""


def _extract_times(action: dict[str, Any]) -> tuple[str, str]:
    """Extract optional HH:MM start/end time from an engine action."""
    for candidate in (
        action.get("time"),
        action.get("timePlace"),
        action.get("quote"),
        action.get("title"),
    ):
        text = str(candidate or "")
        if not text:
            continue
        rng = _TIME_RANGE_RE.search(text)
        if rng:
            return _normalize_hhmm(rng.group(1)), _normalize_hhmm(rng.group(2))
        single = _SINGLE_TIME_RE.search(text)
        if single:
            return _normalize_hhmm(single.group(1)), ""
    return "", ""


def _action_due_date(action: dict[str, Any]) -> str:
    for key in ("date", "deadline"):
        val = str(action.get(key) or "").strip()
        if len(val) >= 10:
            return val[:10]
    return ""


def _format_plain_summary(actions: list[dict[str, Any]]) -> str:
    """Build a crisp, factual Danish summary from extracted local actions."""
    if not actions:
        return "Ingen konkrete handlinger eller huskeliste-punkter fundet."
    parts: list[str] = []
    for action in actions[:6]:
        title = str(action.get("title") or "").strip()
        if not title:
            continue
        due = _action_due_date(action)
        child = str(action.get("child") or "").strip()
        prefix = f"{child}: " if child else ""
        suffix = f" ({due})" if due else ""
        parts.append(f"{prefix}{title}{suffix}")
    return "; ".join(parts) if parts else "Ingen konkrete handlinger fundet."


def _format_handling_line(
    actions: list[dict[str, Any]],
    husk: list[dict[str, Any]],
    parent_tasks: list[dict[str, Any]],
) -> str:
    """Build a concise actionable summary string for notifications/packing."""
    ordered = [*husk, *parent_tasks] or list(actions)
    children_present = {
        str(item.get("child") or "").strip()
        for item in ordered
        if str(item.get("child") or "").strip()
    }
    include_child = len(children_present) > 1
    titles: list[str] = []
    seen: set[str] = set()
    for item in ordered:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        child = str(item.get("child") or "").strip()
        label = f"{child}: {title}" if (include_child and child) else title
        key = label.lower()
        if key in seen:
            continue
        seen.add(key)
        titles.append(label)
        if len(titles) >= 6:
            break
    return ", ".join(titles)


def _build_event_list(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert dated skole-parser actions into normalized event dictionaries."""
    events: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for action in actions:
        due = _action_due_date(action)
        title = str(action.get("title") or "").strip()
        if not due or not title:
            continue
        dedupe_key = (due, title.lower())
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        start, end = _extract_times(action)
        atype = str(action.get("type") or "").lower()
        medbring = (
            title
            if (
                atype != "aendring"
                and (action.get("stream") == "kid_packing" or atype in _PACKING_TYPES)
            )
            else ""
        )
        events.append(
            {
                "titel": title[:80],
                "title": title[:80],
                "dato": due,
                "date": due,
                "start": start,
                "slut": end,
                "hele_dagen": not bool(start),
                "medbring": medbring[:200],
                "barn": str(action.get("child") or "").strip(),
                "type": atype,
            }
        )
        if len(events) >= 8:
            break
    return events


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
        (due := _action_due_date(a)) and today_iso <= due <= tomorrow_iso
        for a in actions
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
                parent_tasks
                if ftype != "string"
                else json.dumps(parent_tasks, ensure_ascii=False)
            )
        elif low in ("count", "antal", "action_count"):
            out[name] = len(actions)
        elif meta.get("required"):
            out[name] = False if ftype == "boolean" else (0 if ftype == "number" else "")
    return out


def _read_attachment_bytes(path: Path) -> tuple[bytes, str]:
    """Read an attachment file and guess its MIME type off the event loop."""
    if not path.is_file():
        raise HomeAssistantError(f"Attachment file not found: {path.name}")
    size = path.stat().st_size
    if size > MAX_MEDIA_FILE_BYTES:
        raise HomeAssistantError(
            f"Attachment exceeds maximum size of {MAX_MEDIA_FILE_BYTES // (1024 * 1024)} MB"
        )
    guessed_mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return path.read_bytes(), guessed_mime


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the local skole-parser AI Task entity."""
    coordinator: AulaSmartCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([AulaLocalAITaskEntity(coordinator, entry)])


class AulaLocalAITaskEntity(
    CoordinatorEntity[AulaSmartCoordinator],
    ai_task.AITaskEntity,
):
    """100 % local AI Task entity backed by aula-local-engine (skole-parser)."""

    _attr_has_entity_name = True
    _attr_name = "Lokal skole-parser"
    _attr_icon = "mdi:school-outline"
    _attr_supported_features = (
        ai_task.AITaskEntityFeature.GENERATE_DATA
        | ai_task.AITaskEntityFeature.SUPPORT_ATTACHMENTS
    )

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_local_skole_parser_ai_task"
        self._attr_device_info = device_info(entry)

    async def _async_generate_data(
        self,
        task: ai_task.GenDataTask,
        chat_log: conversation.ChatLog,
    ) -> ai_task.GenDataTaskResult:
        """Analyze Danish school text or attached PDF/images 100 % locally."""
        today_iso = dt_util.now().date().isoformat()
        use_onnx = bool(self.coordinator._opt(CONF_USE_ONNX_GATE, False))

        instructions = getattr(task, "instructions", "") or ""
        if not instructions and getattr(chat_log, "content", None):
            for msg in reversed(chat_log.content):
                content = getattr(msg, "content", None)
                if isinstance(content, str) and content.strip():
                    instructions = content
                    break

        sections = extract_child_sections(instructions)
        source_text = "\n\n".join(sec_text for _, sec_text, _ in sections)
        subject_hint = next((subj for _, _, subj in sections if subj), None)
        actions: list[dict[str, Any]] = []
        husk: list[dict[str, Any]] = []
        parent_tasks: list[dict[str, Any]] = []

        is_weekplan = bool(
            _WEEKPLAN_OVERVIEW_RE.search(instructions)
            or _WEEKPLAN_LABEL_RE.search(instructions)
            or (subject_hint and _WEEKPLAN_SUBJECT_RE.search(subject_hint))
            or _WEEKPLAN_BODY_RE.search(source_text)
        )
        wants_next_week = False
        parse_today_iso = today_iso
        if is_weekplan:
            today_date = date.fromisoformat(today_iso)
            wants_next_week = bool(
                re.search(
                    r"\b(?:kommende\s+uge|næste\s+uge|next\s+week)\b",
                    instructions,
                    re.I,
                )
            )
            if wants_next_week or today_date.weekday() >= 5:
                days_to_monday = (7 - today_date.weekday()) % 7 or 7
                parse_today_iso = (
                    today_date + timedelta(days=days_to_monday)
                ).isoformat()
        try:
            reconcile_fn = getattr(self.coordinator.client, "async_reconcile", None)
            if is_weekplan and sections and callable(reconcile_fn):
                week_key = "naeste_uge" if wants_next_week else "denne_uge"
                gear_rules = list(
                    self.coordinator._opt(CONF_ENABLED_GEAR_RULES, DEFAULT_GEAR_RULES)
                    or DEFAULT_GEAR_RULES
                )
                children_payload: list[dict[str, Any]] = []
                for idx, (child_name, sec_text, _sec_subj) in enumerate(sections):
                    normalized_text = restore_flattened_linebreaks(sec_text)
                    children_payload.append(
                        {
                            "name": child_name or f"Barn {idx + 1}",
                            "institutionType": "school",
                            "enabledGearRules": gear_rules,
                            "weekPlans": [
                                {
                                    "weekKey": week_key,
                                    "text": normalized_text,
                                }
                            ],
                        }
                    )
                reconciled = await reconcile_fn(
                    {
                        "today": today_iso if wants_next_week else parse_today_iso,
                        "useOnnxGate": use_onnx,
                        "children": children_payload,
                    }
                )
                strip_synthetic = len(sections) == 1 and not sections[0][0]
                for bucket, key in (
                    (actions, "actions"),
                    (husk, "husk"),
                    (parent_tasks, "parentTasks"),
                ):
                    for item in reconciled.get(key) or []:
                        if isinstance(item, dict):
                            if strip_synthetic and item.get("child") == "Barn 1":
                                item = {**item, "child": ""}
                            bucket.append(item)
            else:
                for child_name, sec_text, sec_subj in sections:
                    normalized_text = (
                        restore_flattened_linebreaks(sec_text)
                        if is_weekplan
                        else sec_text
                    )
                    combined_text = (
                        f"{sec_subj}\n\n{normalized_text}"
                        if sec_subj and sec_subj.lower() not in normalized_text.lower()
                        else normalized_text
                    )
                    payload: dict[str, Any] = {
                        "text": combined_text,
                        "today": parse_today_iso,
                        "source": "prose" if is_weekplan else "post",
                        "useOnnxGate": use_onnx,
                    }
                    if child_name:
                        payload["child"] = child_name
                    if not is_weekplan:
                        payload["publishedDateIso"] = today_iso
                    if sec_subj:
                        payload["subjectHint"] = sec_subj
                    parsed = await self.coordinator.client.async_parse_text(payload)
                    for bucket, key in (
                        (actions, "actions"),
                        (husk, "husk"),
                        (parent_tasks, "parentTasks"),
                    ):
                        for item in parsed.get(key) or []:
                            if isinstance(item, dict):
                                if child_name and not item.get("child"):
                                    item = {**item, "child": child_name}
                                bucket.append(item)

            for attachment in getattr(task, "attachments", None) or []:
                att_path = getattr(attachment, "path", None)
                if not att_path:
                    continue
                path_obj = Path(att_path)
                content_bytes, guessed_mime = await self.hass.async_add_executor_job(
                    _read_attachment_bytes, path_obj
                )
                mime_type = getattr(attachment, "mime_type", None) or guessed_mime
                doc_parsed = await self.coordinator.client.async_parse_document(
                    filename=path_obj.name,
                    mime_type=mime_type,
                    content_bytes=content_bytes,
                    today=today_iso,
                    subject_hint=subject_hint,
                    use_onnx_gate=use_onnx,
                )
                actions.extend(doc_parsed.get("actions") or [])
                husk.extend(doc_parsed.get("husk") or [])
                parent_tasks.extend(doc_parsed.get("parentTasks") or [])
        except EngineConnectionError as err:
            reason = sanitize_last_error(err) or "engine_error"
            raise HomeAssistantError(
                f"Aula Local Engine utilgængelig ({reason})"
            ) from None

        structure = getattr(task, "structure", None)
        if structure is None:
            result_data: Any = _format_plain_summary(actions)
            assistant_text = result_data
        else:
            clean_excerpt = re.sub(r"\s+", " ", source_text).strip()
            result_data = shape_structured_response(
                structure,
                actions=actions,
                husk=husk,
                parent_tasks=parent_tasks,
                today_iso=today_iso,
                source_excerpt=clean_excerpt,
            )
            assistant_text = json.dumps(result_data, ensure_ascii=False)

        add_assistant = getattr(
            chat_log, "async_add_assistant_content_without_tools", None
        )
        assistant_cls = getattr(conversation, "AssistantContent", None)
        if callable(add_assistant) and assistant_cls is not None:
            try:
                add_assistant(
                    assistant_cls(
                        agent_id=self.entity_id or DOMAIN,
                        content=assistant_text,
                    )
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Skipping chat_log assistant append: %s", err)

        return ai_task.GenDataTaskResult(
            conversation_id=getattr(chat_log, "conversation_id", ""),
            data=result_data,
        )

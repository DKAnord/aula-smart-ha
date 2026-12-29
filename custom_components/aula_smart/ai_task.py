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

from .ai_task_helpers import (
    _WEEKPLAN_BODY_RE,
    _WEEKPLAN_LABEL_RE,
    _WEEKPLAN_OVERVIEW_RE,
    _WEEKPLAN_SUBJECT_RE,
    _action_due_date,
    _build_event_list,
    _extract_times,
    _format_handling_line,
    _format_plain_summary,
    _normalize_hhmm,
    extract_child_sections,
    extract_source_text,
    restore_flattened_linebreaks,
)
from .ai_task_schema import (
    _infer_field_type,
    _inspect_structure,
    shape_structured_response,
)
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

__all__ = [
    "AulaLocalAITaskEntity",
    "_action_due_date",
    "_build_event_list",
    "_extract_times",
    "_format_handling_line",
    "_format_plain_summary",
    "_infer_field_type",
    "_inspect_structure",
    "_normalize_hhmm",
    "async_setup_entry",
    "extract_child_sections",
    "extract_source_text",
    "restore_flattened_linebreaks",
    "shape_structured_response",
]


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
                configured = self.coordinator._opt(CONF_ENABLED_GEAR_RULES, DEFAULT_GEAR_RULES)
                gear_rules = list(DEFAULT_GEAR_RULES if configured is None else configured)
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

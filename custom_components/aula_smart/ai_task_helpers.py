"""Pure text extraction and event-building helpers for Aula Smart AI Task."""

from __future__ import annotations

import re
from typing import Any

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
    """Restore structural line breaks when a caller flattened HTML into one line."""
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
    """Extract Danish source text and optional subject hint from delimited prompts."""
    raw = (instructions or "").strip()
    if not raw:
        return "", None

    subject_hint: str | None = None
    delim_matches = list(_DELIMITED_BLOCK_RE.finditer(raw))
    if delim_matches:
        skip_spans: set[tuple[int, int]] = set()
        for labeled in _DELIMITED_LABELED_RE.finditer(raw):
            label = labeled.group(1).lower()
            val = labeled.group(3).strip()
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
        return "", None

    subject_match = _SUBJECT_LINE_RE.search(raw)
    if subject_match:
        candidate = subject_match.group(1).strip()
        if candidate and not candidate.startswith('"""'):
            subject_hint = candidate[:160]

    quoted_blocks = [
        block.strip() for block in _TRIPLE_QUOTED_RE.findall(raw) if block and block.strip()
    ]
    if quoted_blocks:
        return "\n\n".join(quoted_blocks), subject_hint

    return raw, subject_hint


def _normalize_hhmm(raw: str) -> str:
    parts = raw.replace(".", ":").split(":")
    if len(parts) != 2:
        return ""
    try:
        h, m = int(parts[0]), int(parts[1])
    except ValueError:
        return ""
    return f"{h:02d}:{m:02d}" if (0 <= h <= 23 and 0 <= m <= 59) else ""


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
    """Convert dated skole-parser actions into normalized event dictionaries.

    Deduplicates by ``(due, child_norm, title_norm)`` so sibling events with the
    same title on the same date are never dropped.
    """
    events: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for action in actions:
        due = _action_due_date(action)
        title = str(action.get("title") or "").strip()
        if not due or not title:
            continue
        child = str(action.get("child") or "").strip()
        dedupe_key = (due, child.lower(), title.lower())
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
                "barn": child,
                "type": atype,
            }
        )
        if len(events) >= 8:
            break
    return events

"""Phone-number masking, MobilePay phone detection, and sms: URI validation."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

PHONE_MASK = "••••••••"
_ENCODED_CTRL_RE = re.compile(r"%(?:0[0-9a-f]|1[0-9a-f]|7f)", re.IGNORECASE)
_SAFE_SMS_HREF_RE = re.compile(
    r"^sms:\+?[0-9]{4,16}(?:[?&]body=[^<>\x00-\x1f\x7f&]{0,160})?$",
    re.IGNORECASE,
)
_URI_PHONE_RE = re.compile(
    r"\b(?:sms|tel):\+?[0-9][0-9 \u00a0.\-]{2,17}[0-9](?:\?[^\s<>\"']*)?",
    re.IGNORECASE,
)
_INTL_PHONE_RE = re.compile(
    r"(?<!\d)(?:\(\+\d{1,3}\)|(?:\+|00)[1-9]\d{0,2})[ \u00a0.\-]*(?:\(\d{1,4}\)[ \u00a0.\-]*)?\d(?:[ \u00a0.\-]?\d){5,13}(?!\d)"
)
_DK_PHONE_RE = re.compile(
    r"(?<!\d)(?:"
    r"\d{8}"
    r"|\d{4}[ \u00a0.\-]\d{4}"
    r"|\d{2}\.\d{2}\.\d{2}\.\d{2}"
    r"|\(\d{2}\)[ \u00a0\-]+\d{2}[ \u00a0\-]+\d{2}[ \u00a0\-]+\d{2}"
    r"|\d{2}[ \u00a0\-]+\d{2}[ \u00a0\-]+\d{2}[ \u00a0\-]+\d{2}"
    r"|\d{2}[ \u00a0\-]+\d{3}[ \u00a0\-]+\d{3}"
    r"|\d{3}[ \u00a0\-]+\d{2}[ \u00a0\-]+\d{3}"
    r")(?!\d)"
)
_ISO_COMPACT_DATE_RE = re.compile(
    r"^(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])$"
)
_DMY_COMPACT_DATE_RE = re.compile(
    r"^(?:0[1-9]|[12]\d|3[01])(?:0[1-9]|1[0-2])(?:19|20)\d{2}$"
)
_YEAR_RANGE_RE = re.compile(r"^(?:19|20)\d{2}-(?:19|20)\d{2}$")
_MP_STRIP_RE = re.compile(r"[\s\u00a0.\-()]")
_TOKEN_BOUNDARY_RE = re.compile(r"""[\s"'<>()\[\]{}]""")


def has_control_chars(text: str) -> bool:
    """Return True if text contains C0 control characters or DEL."""
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def validate_sms_href(raw: Any) -> str | None:
    """Validate strict sms: RSVP URIs; strip javascript:/data:/other schemes to None."""
    if not isinstance(raw, str) or has_control_chars(raw):
        return None
    text = raw.strip()
    if (
        not text
        or len(text) > 200
        or not text.lower().startswith("sms:")
        or _ENCODED_CTRL_RE.search(text)
    ):
        return None
    if urlsplit(text).scheme.lower() != "sms":
        return None
    return text if _SAFE_SMS_HREF_RE.fullmatch(text) else None


sanitize_sms_href = validate_sms_href


def is_phone_mobilepay_value(raw: Any) -> bool:
    """Return True when a MobilePay value looks like a personal phone number."""
    if not isinstance(raw, str):
        return False
    text = raw.strip()
    if not text or any(ch.isalpha() for ch in text):
        return False
    compact = _MP_STRIP_RE.sub("", text)
    if compact.startswith("+") and compact[1:].isdigit():
        return 7 <= len(compact) - 1 <= 15
    if compact.startswith("00") and compact[2:].isdigit():
        return 9 <= len(compact) <= 17
    return compact.isdigit() and len(compact) == 8


def public_mobilepay_box(raw: Any) -> str | None:
    """Return MobilePay box code for entity attributes, omitting phone numbers."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or is_phone_mobilepay_value(text):
        return None
    return text


def action_known_phones(action: dict[str, Any]) -> tuple[str, ...]:
    """Collect explicit phone numbers attached to an action for masking."""
    phones: list[str] = []
    raw_rsvp = action.get("rsvpPhone") or action.get("rsvp_phone")
    if isinstance(raw_rsvp, str) and raw_rsvp.strip():
        phones.append(raw_rsvp.strip())
    raw_mp = action.get("mobilePayBox") or action.get("mobilepay_box")
    if isinstance(raw_mp, str) and is_phone_mobilepay_value(raw_mp):
        phones.append(raw_mp.strip())
    return tuple(phones)


def _is_year_range(raw: str) -> bool:
    if not _YEAR_RANGE_RE.fullmatch(raw):
        return False
    return 0 <= int(raw[5:9]) - int(raw[:4]) <= 10


def _is_inside_url_path(src: str, start: int) -> bool:
    if start <= 0 or src[start - 1] != "/":
        return False
    tok_start = start
    while tok_start > 0 and not _TOKEN_BOUNDARY_RE.match(src[tok_start - 1]):
        tok_start -= 1
    return "://" in src[tok_start:start]


def _mask_intl_match(match: re.Match[str]) -> str:
    raw = match.group(0)
    digit_count = sum(ch.isdigit() for ch in raw)
    return PHONE_MASK if 7 <= digit_count <= 15 else raw


def _mask_dk_match(match: re.Match[str]) -> str:
    if _is_inside_url_path(match.string, match.start()):
        return match.group(0)
    raw = match.group(0)
    if _is_year_range(raw):
        return raw
    if raw.isdigit() and (
        _ISO_COMPACT_DATE_RE.fullmatch(raw) or _DMY_COMPACT_DATE_RE.fullmatch(raw)
    ):
        return raw
    return PHONE_MASK


def _mask_single_known_phone(text: str, known_phone: Any) -> str:
    digits = re.sub(r"\D", "", str(known_phone))
    if len(digits) == 10 and digits.startswith("45"):
        dk_pat = re.compile(
            r"(?<!\d)(?:\(\+45\)[ \u00a0.\-]*|(?:\+|00)45[ \u00a0.\-]*)?"
            + r"[ \u00a0.\-]?".join(re.escape(ch) for ch in digits[2:])
            + r"(?!\d)"
        )
        return dk_pat.sub(PHONE_MASK, text)
    if 4 <= len(digits) <= 16:
        gen_pat = re.compile(
            r"(?<!\d)(?:\+|00)?"
            + r"[ \u00a0.\-]?".join(re.escape(ch) for ch in digits)
            + r"(?!\d)"
        )
        return gen_pat.sub(PHONE_MASK, text)
    return text


def mask_phone_numbers(text: Any, *, known_phone: Any = None) -> str:
    """Mask phone numbers and sms:/tel: URIs in entity attributes and descriptions."""
    if text is None:
        return ""
    out = text if isinstance(text, str) else str(text)
    if not out:
        return ""

    # Pass 1: explicit known phone number(s) (separator-tolerant, handles +45/0045/intl).
    if isinstance(known_phone, (tuple, list, set, frozenset)):
        candidates = known_phone
    elif known_phone is not None:
        candidates = (known_phone,)
    else:
        candidates = ()
    for cand in candidates:
        if cand is not None:
            out = _mask_single_known_phone(out, cand)

    # Pass 2: sms:/tel: URIs.
    out = _URI_PHONE_RE.sub(PHONE_MASK, out)
    # Pass 3: international numbers (+CC / 00CC / (+CC)).
    out = _INTL_PHONE_RE.sub(_mask_intl_match, out)
    # Pass 4: Danish 8-digit numbers (preserving dates, times, year ranges, URL paths).
    out = _DK_PHONE_RE.sub(_mask_dk_match, out)
    return out

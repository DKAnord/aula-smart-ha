"""Danish/Unicode HA-aligned ASCII folding and child/calendar matching helpers."""

from __future__ import annotations

import ipaddress
import re
import socket
from typing import Any
import unicodedata
from urllib.parse import urlsplit

from .const import (
    CONF_CHILD_CALENDAR,
    CONF_CHILD_INSTITUTION_TYPE,
    CONF_CHILD_NAME,
    CONF_CHILD_SENSOR,
)

_VALID_HOST_RE = re.compile(r"^[a-z0-9._:-]+$", re.IGNORECASE)
_INT_LABEL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)$")
_THIS_NETWORK_V4 = ipaddress.IPv4Network("0.0.0.0/8")
_ENCODED_CTRL_RE = re.compile(r"%(?:0[0-9a-f]|1[0-9a-f]|7f)", re.IGNORECASE)
_SAFE_SMS_HREF_RE = re.compile(
    r"^sms:\+?[0-9]{4,16}(?:[?&]body=[^<>\x00-\x1f\x7f&]{0,160})?$",
    re.IGNORECASE,
)
PHONE_MASK = "••••••••"
_URI_PHONE_RE = re.compile(
    r"\b(?:sms|tel):\+?[0-9][0-9 \u00a0.\-]{2,17}[0-9](?:\?[^\s<>\"']*)?",
    re.IGNORECASE,
)
_INTL_PHONE_RE = re.compile(
    r"(?<!\d)(?:\(\+\d{1,3}\)|(?:\+|00)[1-9]\d{0,2})[ \u00a0.\-]*(?:\(\d{1,4}\)[ \u00a0.\-]*)?\d(?:[ \u00a0.\-]?\d){5,13}(?!\d)"
)
_DK_PHONE_RE = re.compile(
    r"(?<!\d)(?:\d{8}|\d{4}[ \u00a0\-]\d{4}|\d{2}(?P<sep>[ \u00a0.\-])\d{2}(?P=sep)\d{2}(?P=sep)\d{2}|\d{2}[ \u00a0\-]\d{3}[ \u00a0\-]\d{3}|\d{3}[ \u00a0\-]\d{2}[ \u00a0\-]\d{3})(?!\d)"
)
_ISO_COMPACT_DATE_RE = re.compile(
    r"^(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])$"
)
_DMY_COMPACT_DATE_RE = re.compile(
    r"^(?:0[1-9]|[12]\d|3[01])(?:0[1-9]|1[0-2])(?:19|20)\d{2}$"
)


def _has_control_chars(text: str) -> bool:
    """Return True if text contains C0 control characters or DEL."""
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _is_non_canonical_ipv4(host: str) -> bool:
    """Return True for octal, hex, integer, or short-form IPv4 literals."""
    try:
        socket.inet_aton(host)
    except OSError:
        pass
    else:
        return True
    labels = host.split(".")
    return 1 <= len(labels) <= 4 and all(_INT_LABEL_RE.fullmatch(lbl) for lbl in labels)


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Block link-local, multicast, unspecified, and IPv4 0.0.0.0/8 addresses."""
    candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ip]
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            candidates.append(ip.ipv4_mapped)
        if ip.sixtofour is not None:
            candidates.append(ip.sixtofour)
    for addr in candidates:
        if addr.is_link_local or addr.is_multicast or addr.is_unspecified:
            return True
        if isinstance(addr, ipaddress.IPv4Address) and addr in _THIS_NETWORK_V4:
            return True
    return False


def validate_sms_href(raw: Any) -> str | None:
    """Validate strict sms: RSVP URIs; strip javascript:/data:/other schemes to None."""
    if not isinstance(raw, str) or _has_control_chars(raw):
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


def _mask_intl_match(match: re.Match[str]) -> str:
    raw = match.group(0)
    digit_count = sum(ch.isdigit() for ch in raw)
    return PHONE_MASK if 7 <= digit_count <= 15 else raw


def _mask_dk_match(match: re.Match[str]) -> str:
    src = match.string
    if match.start() > 0 and src[match.start() - 1] == "/":
        return match.group(0)
    raw = match.group(0)
    if raw.isdigit() and (
        _ISO_COMPACT_DATE_RE.fullmatch(raw) or _DMY_COMPACT_DATE_RE.fullmatch(raw)
    ):
        return raw
    return PHONE_MASK


def mask_phone_numbers(text: Any, *, known_phone: Any = None) -> str:
    """Mask phone numbers and sms:/tel: URIs in entity attributes and descriptions."""
    if text is None:
        return ""
    out = text if isinstance(text, str) else str(text)
    if not out:
        return ""

    # Pass 1: explicit known phone number (separator-tolerant, handles +45/0045/international prefixes).
    if known_phone is not None:
        digits = re.sub(r"\D", "", str(known_phone))
        if len(digits) == 10 and digits.startswith("45"):
            dk_pat = re.compile(
                r"(?<!\d)(?:\(\+45\)[ \u00a0.\-]*|(?:\+|00)45[ \u00a0.\-]*)?"
                + r"[ \u00a0.\-]?".join(re.escape(ch) for ch in digits[2:])
                + r"(?!\d)"
            )
            out = dk_pat.sub(PHONE_MASK, out)
        elif 4 <= len(digits) <= 16:
            gen_pat = re.compile(
                r"(?<!\d)(?:\+|00)?"
                + r"[ \u00a0.\-]?".join(re.escape(ch) for ch in digits)
                + r"(?!\d)"
            )
            out = gen_pat.sub(PHONE_MASK, out)

    # Pass 2: sms:/tel: URIs.
    out = _URI_PHONE_RE.sub(PHONE_MASK, out)
    # Pass 3: international numbers (+CC / 00CC / (+CC)).
    out = _INTL_PHONE_RE.sub(_mask_intl_match, out)
    # Pass 4: Danish 8-digit numbers (avoiding dates, times, prices, MobilePay boxes).
    out = _DK_PHONE_RE.sub(_mask_dk_match, out)
    return out

_PRIMARY_FOLD = str.maketrans({
    "æ": "ae",
    "ø": "o",
    "å": "a",
    "ß": "ss",
    "ð": "d",
    "þ": "th",
    "ł": "l",
})
_ALT_FOLD = str.maketrans({
    "æ": "ae",
    "ø": "oe",
    "å": "aa",
    "ß": "ss",
    "ð": "d",
    "þ": "th",
    "ł": "l",
})
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_EXCLUDED_CAL_PARTS = ("samtaler", "fodselsdag", "fødselsdag", "ugeplan")


def _strip_combining(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if unicodedata.category(ch) != "Mn"
    )


def fold_danish_ascii(text: str) -> str:
    """Fold Danish and accented characters into HA-slugify-aligned ASCII."""
    return _strip_combining(text.lower().translate(_PRIMARY_FOLD))


def _fold_danish_alt(text: str) -> str:
    """Fold Danish characters using traditional ø->oe / å->aa transliteration."""
    return _strip_combining(text.lower().translate(_ALT_FOLD))


def slugify_child(name: str) -> str:
    """Convert a child name into an HA-aligned ASCII slug (æ->ae, ø->o, å->a)."""
    return _NON_ALNUM_RE.sub("_", fold_danish_ascii(name)).strip("_")


def child_slug_variants(name: str) -> tuple[str, ...]:
    """Return distinct ASCII slug variants for matching Danish names in entity IDs."""
    primary = slugify_child(name)
    alt = _NON_ALNUM_RE.sub("_", _fold_danish_alt(name)).strip("_")
    variants: list[str] = []
    for cand in (primary, alt):
        if cand and cand not in variants:
            variants.append(cand)
    return tuple(variants)


def _has_boundary_token(haystack_slug: str, needle_slug: str) -> bool:
    """Return True when needle_slug appears on underscore/string boundaries."""
    if not haystack_slug or not needle_slug:
        return False
    return bool(re.search(rf"(?:^|_){re.escape(needle_slug)}(?:$|_)", haystack_slug))


def match_configured_child(hint: str, configured: list[str]) -> str | None:
    """Match hint against configured child names (exact first, then longest boundary)."""
    raw = hint.strip()
    if not raw or not configured:
        return None
    raw_low = raw.lower()
    hint_slug = slugify_child(raw)
    hint_alt = _NON_ALNUM_RE.sub("_", _fold_danish_alt(raw)).strip("_")

    # 1. Exact match (raw or folded slug) takes priority over any partial match.
    for name in configured:
        variants = child_slug_variants(name)
        if name.strip().lower() == raw_low or (
            hint_slug and hint_slug in variants
        ) or (hint_alt and hint_alt in variants):
            return name

    # 2. Longest boundary-aware token/phrase match prevents Bo/Bodil & Ida/Frida collisions.
    best: tuple[int, str] | None = None
    for name in configured:
        for variant in child_slug_variants(name):
            if _has_boundary_token(hint_slug, variant) or _has_boundary_token(hint_alt, variant):
                score = len(variant)
                if best is None or score > best[0]:
                    best = (score, name)
    return best[1] if best is not None else None


def match_child_name(hint: str, configured: list[str], fallback: str = "") -> str:
    """Resolve hint to a configured child name, falling back cleanly."""
    matched = match_configured_child(hint, configured)
    if matched is not None:
        return matched
    if fallback:
        return fallback
    raw = hint.strip()
    return raw.capitalize() if raw else ""


def match_calendar_for_child(short_name: str, calendars: list[str]) -> str:
    """Find best matching Aula integration timetable calendar entity for a child."""
    variants = child_slug_variants(short_name)
    if not variants:
        return ""
    eligible: list[tuple[str, str]] = []
    for cal in calendars:
        raw_slug = cal.split(".")[-1].lower()
        if any(ex in raw_slug for ex in _EXCLUDED_CAL_PARTS):
            continue
        eligible.append((cal, slugify_child(raw_slug)))

    for prefix in ("skoleskema_", "skema_", "aula_", ""):
        best_cal = ""
        best_len = -1
        for cal, cal_slug in eligible:
            for variant in variants:
                pat = f"{prefix}{variant}"
                if _has_boundary_token(cal_slug, pat) and len(pat) > best_len:
                    best_cal, best_len = cal, len(pat)
        if best_cal:
            return best_cal
    return ""


def iter_unique_child_names(children_cfg: list[dict[str, Any]]) -> list[str]:
    """Return unique configured child names deduplicated by HA-aligned child slug."""
    names: list[str] = []
    seen: set[str] = set()
    for child in children_cfg:
        if not isinstance(child, dict):
            continue
        name = str(child.get(CONF_CHILD_NAME) or "").strip()
        if not name:
            continue
        key = slugify_child(name) or name.lower()
        if key not in seen:
            seen.add(key)
            names.append(name)
    return names


def validate_engine_url(raw: Any) -> str | None:
    """Validate and normalize engine_url (http/https, valid host, no userinfo/query/fragment)."""
    if not isinstance(raw, str) or _has_control_chars(raw):
        return None
    text = raw.strip().rstrip("/")
    if not text or any(ch.isspace() for ch in text):
        return None
    try:
        parsed = urlsplit(text)
        port = parsed.port
    except ValueError:
        return None
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return None
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return None
    if parsed.query or parsed.fragment:
        return None
    host = (parsed.hostname or "").strip().lower()
    if (
        not host
        or host.startswith(".")
        or host.endswith(".")
        or ".." in host
        or not _VALID_HOST_RE.fullmatch(host)
    ):
        return None
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip):
            return None
    elif ":" in host or _is_non_canonical_ipv4(host):
        return None
    if port is not None and not (1 <= port <= 65535):
        return None
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc = f"{netloc}:{port}"
    path = parsed.path.rstrip("/")
    return f"{scheme}://{netloc}{path}"


def build_children_from_sensors(
    selected_sensors: list[str],
    discovered: list[dict[str, str]],
    existing: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Build normalized child config entries from selected sensor entity IDs."""
    by_discovered = {c[CONF_CHILD_SENSOR]: c for c in discovered if c.get(CONF_CHILD_SENSOR)}
    by_existing = {
        str(c[CONF_CHILD_SENSOR]): c
        for c in (existing or [])
        if isinstance(c, dict) and c.get(CONF_CHILD_SENSOR)
    }
    children: list[dict[str, str]] = []
    seen_sensors: set[str] = set()
    for raw_sid in selected_sensors:
        sensor_id = str(raw_sid).strip()
        if not sensor_id or sensor_id in seen_sensors:
            continue
        seen_sensors.add(sensor_id)
        if sensor_id in by_discovered:
            entry = dict(by_discovered[sensor_id])
            prev = by_existing.get(sensor_id)
            if prev and not entry.get(CONF_CHILD_CALENDAR) and prev.get(CONF_CHILD_CALENDAR):
                entry[CONF_CHILD_CALENDAR] = str(prev[CONF_CHILD_CALENDAR])
            children.append(entry)
        elif sensor_id in by_existing:
            prev = by_existing[sensor_id]
            children.append(
                {
                    CONF_CHILD_NAME: str(prev.get(CONF_CHILD_NAME) or "").strip()
                    or sensor_id.split(".")[-1].split("_")[-1].capitalize(),
                    CONF_CHILD_SENSOR: sensor_id,
                    CONF_CHILD_CALENDAR: str(prev.get(CONF_CHILD_CALENDAR) or ""),
                    CONF_CHILD_INSTITUTION_TYPE: str(
                        prev.get(CONF_CHILD_INSTITUTION_TYPE) or "school"
                    ),
                }
            )
        else:
            name = sensor_id.split(".")[-1].split("_")[-1].capitalize()
            children.append(
                {
                    CONF_CHILD_NAME: name,
                    CONF_CHILD_SENSOR: sensor_id,
                    CONF_CHILD_CALENDAR: "",
                    CONF_CHILD_INSTITUTION_TYPE: "school",
                }
            )
    return children

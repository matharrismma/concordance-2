"""Redact — strip personal context to stable placeholders, then reapply. Sovereign.

The same shape as the National Design Studio's Rampart (CC BY 4.0): strip personal context
to stable placeholders BEFORE text is stored or sent, reapply it after. The context is
stripped and reapplied — never laundered, never lost; the original stays with the user, the
placeholder stands in everywhere else.

This is the DETERMINISTIC layer — the regex half Rampart runs first, at ~100% recall on the
checksummable / structured classes: emails, US SSNs, credit cards (Luhn-checked), IPv4
addresses, URLs, and phone numbers written in a phone's own shape (a North American number with
its separators, or an international one that starts with +). Stdlib only, zero dependencies,
fully offline. The contextual ML layer (names, free-form phone numbers) is a future opt-in
(Rampart's 14.7 MB ONNX model); this layer stands on its own and never leaves the engine.

    clean, mapping = redact("write me at a@b.com")   # -> ("write me at [EMAIL_1]", {...})
    restore(clean, mapping) == "write me at a@b.com"

Placeholders are STABLE within a text (the same value → the same token), so structure and
relationships survive the strip. A sealed record stores the redacted form; the PII never
enters the ledger. `mapping` is held by the caller (the user's side) for reveal — it is not
sealed.
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

PLACEHOLDER_RE = re.compile(r"\[([A-Z]+)_(\d+)\]")


def _luhn_ok(digits: str) -> bool:
    ds = [int(c) for c in digits if c.isdigit()]
    if not (13 <= len(ds) <= 19):
        return False
    total, parity = 0, len(ds) % 2
    for i, d in enumerate(ds):
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _phone_digits_ok(text: str) -> bool:
    return 8 <= sum(c.isdigit() for c in text) <= 15


def _ipv4_ok(text: str) -> bool:
    parts = text.split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


# (label, pattern, validator|None) — ORDER IS PRIORITY (first match on a span wins).
# URL before EMAIL/IP (a URL can contain both); SSN before CARD (xxx-xx-xxxx is not a card).
_RULES: List[Tuple[str, "re.Pattern[str]", object]] = [
    ("URL", re.compile(r"\bhttps?://[^\s<>\")]+", re.I), None),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), None),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), None),
    # digit, THEN (separator-digit) pairs — a separator can only fall BETWEEN two digits, never
    # trail the match. The naive "(?:\d[ -]?){13,19}" is greedy and a trailing space is ALSO a
    # valid \b boundary (space-then-word-char), so it would swallow the space after the card
    # number in ordinary prose ("card 4532...66 ssn" -> "[CARD_1]ssn", jamming the words together).
    # (?<![.\d]) / (?!\.\d): the digits of a DECIMAL are never a card. "the fine structure constant is
    # 0.0072973525693" lost its value to this rule — the 13 digits after the point passed Luhn, became
    # [CARD_1], and the CHECK door judged "… is 0" BROKEN: a true claim turned false by the airlock
    # (caught 2026-10-03 on the 137 slide). A run preceded by a digit-and-point, or followed by a
    # point-and-digit, is part of a number, not an account.
    ("CARD", re.compile(r"(?<![.\d])\b\d(?:[ -]?\d){12,18}\b(?!\.\d)"), _luhn_ok),
    ("IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), _ipv4_ok),
    # A phone number in a phone's own shape, never a bare run of digits (that is a quantity): a North
    # American number, (901) 555-0142 or 901-555-0142 or 901.555.0142 (one separator, used twice),
    # optionally led by 1; or an international one led by + with 8 to 15 digits in at least three groups
    # (+1 901 555 0142, +44 20 7946 0958). Numbers set apart by spaces alone are left as they are: "the
    # sum 100 200 3000" is three quantities. A date (2026-12-07), an SSN (3-2-4), a count in thousands
    # (8 000 000 000) and a decimal are none of these shapes. Added 2026-12-07 (plan A8): house.next_step
    # carried phone numbers out verbatim.
    ("PHONE", re.compile(r"(?<![\w.+-])(?:(?:1[ .-]?)?\(\d{3}\) ?\d{3}[ .-]\d{4}|(?:1[.-])?\d{3}([.-])\d{3}\1\d{4})"
                         r"(?![\w-]|\.\d)"), None),
    ("PHONE", re.compile(r"(?<![\w.+])\+\d{1,3}(?:[ .-]\(?\d{1,4}\)?){2,5}(?![\w-]|\.\d)"), _phone_digits_ok),
]


def pii_spans(text: str) -> List[Tuple[int, int, str, str]]:
    """The chosen, non-overlapping PII spans as (start, end, label, value), left to right.

    The SINGLE source of PII-span detection: redact() and concordance.context both build on this, so
    the traveling skeleton and the placeholder mapping can never disagree about where the PII is.
    """
    if not text or not isinstance(text, str):
        return []
    spans: List[Tuple[int, int, str, str]] = []  # (start, end, label, value)
    for label, pattern, validator in _RULES:
        for m in pattern.finditer(text):
            if validator is None or validator(m.group(0)):
                spans.append((m.start(), m.end(), label, m.group(0)))
    # Resolve overlaps: sort by start, then longest-first; greedily keep non-overlapping spans. The
    # result is in ascending start order (we only append when start >= last_end).
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    chosen: List[Tuple[int, int, str, str]] = []
    last_end = -1
    for start, end, label, value in spans:
        if start >= last_end:
            chosen.append((start, end, label, value))
            last_end = end
    return chosen


def redact(text: str) -> Tuple[str, Dict[str, str]]:
    """Strip PII to stable placeholders. Returns (clean_text, {placeholder: original})."""
    if not text or not isinstance(text, str):
        return text, {}

    chosen = pii_spans(text)
    mapping: Dict[str, str] = {}
    value_to_token: Dict[Tuple[str, str], str] = {}
    counters: Dict[str, int] = {}
    out: List[str] = []
    cursor = 0
    for start, end, label, value in chosen:
        token = value_to_token.get((label, value))
        if token is None:
            counters[label] = counters.get(label, 0) + 1
            token = f"[{label}_{counters[label]}]"
            value_to_token[(label, value)] = token
            mapping[token] = value
        out.append(text[cursor:start])
        out.append(token)
        cursor = end
    out.append(text[cursor:])
    return "".join(out), mapping


def restore(text: str, mapping: Dict[str, str]) -> str:
    """Reapply the stripped context: replace each placeholder with its original value."""
    if not text or not mapping:
        return text
    return PLACEHOLDER_RE.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)


def has_pii(text: str) -> bool:
    """True if redact() would strip anything — a cheap pre-check."""
    _, mapping = redact(text)
    return bool(mapping)

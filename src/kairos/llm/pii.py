"""Conservative rule-based PII detector; business identifiers are explicitly spared."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import partial

_SKIP = re.compile(r"(\b(?:S\d{2,5}|SKU\d{3,8}|SUP\d{2}|20\d{2}-\d{2}-\d{2})\b)", re.I)
_NAME_PART = r"[A-Z][a-z]*(?:[’'-][A-Z]?[a-z]+)*"
_CONTEXT_RULES = (
    ("NAME", re.compile(
        rf"(?P<prefix>\b(?i:personal contact|(?:contact|recipient) name)\b[ \t]*[:=]?[ \t]+)"
        rf"{_NAME_PART}(?:[ \t]+{_NAME_PART}){{1,3}}\b"
    )),
    ("ADDRESS", re.compile(
        r"(?P<prefix>\b(?i:(?:deliver|ship) to|(?:street|delivery|shipping) address)\b[ \t]*[:=]?[ \t]+)"
        r"\d{1,6}[A-Za-z]?[ \t]+(?:[\w’'-]+[ \t]+){1,5}"
        r"(?i:street|road|avenue|drive|lane|boulevard|court|way|place|terrace|st|rd|ave|dr|ln)\b"
        rf"(?:,[ \t]+{_NAME_PART}(?:[ \t]+{_NAME_PART}){{0,3}})?"
    )),
)
_RULES = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?\d[ -]?)?(?:\d[ -]?){9,13}\d(?!\d)")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9 ]{11,30}\b")),
    ("IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("API_KEY", re.compile(r"\b(?:sk|pk|api)[_-][A-Za-z0-9_-]{16,}\b", re.I)),
    ("CARD", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
)


def _luhn(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    return (
        sum(
            d if i % 2 == len(digits) % 2 else (d * 2 - 9 if d > 4 else d * 2)
            for i, d in enumerate(digits)
        )
        % 10
        == 0
    )


def _replace(label: str, match: re.Match[str]) -> str:
    if label == "CARD":  # digit runs that fail the checksum are ids, not cards
        return "[CARD]" if _luhn(match.group()) else match.group()
    return f"[{label}]"


@dataclass(frozen=True)
class PiiDetector:
    def redact(self, text: str) -> str:
        for label, rule in _RULES:
            if label in {"EMAIL", "API_KEY"}:
                text = rule.sub(partial(_replace, label), text)
        for label, rule in _CONTEXT_RULES:
            text = rule.sub(rf"\g<prefix>[{label}]", text)
        parts = _SKIP.split(text)
        for i in range(0, len(parts), 2):
            for label, rule in _RULES:
                parts[i] = rule.sub(partial(_replace, label), parts[i])
        return "".join(parts)

"""PII detection and redaction.

`PiiDetector` is a tiny interface: `find(text) -> list[PiiSpan]`. The default
`RuleBasedDetector` has no dependencies and checks structure (Luhn, IBAN
mod-97, IP octet range) so order ids, SKU codes and dates are left alone.
`PresidioDetector` is an optional NER adapter (names, addresses) – install the
`pii` extra. Redaction is applied through `redact()`; `guardrails.redact_pii`
stays the entry point used by the rest of the code.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class PiiSpan:
    start: int
    end: int
    label: str


class PiiDetector(Protocol):
    def find(self, text: str) -> list[PiiSpan]: ...


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _iban_ok(raw: str) -> bool:
    s = re.sub(r"\s", "", raw).upper()
    if not 15 <= len(s) <= 34:
        return False
    rearranged = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in rearranged)
    return int(num) % 97 == 1


def _ip_ok(raw: str) -> bool:
    return all(0 <= int(p) <= 255 for p in raw.split("."))


def _ssn_ok(raw: str) -> bool:
    area = raw[:3]
    return area not in ("000", "666") and not area.startswith("9")


# (label, pattern, validator, priority) - lower priority number wins an overlap.
_RULES: list[tuple[str, re.Pattern[str], Callable[[str], bool] | None, int]] = [
    ("SECRET", re.compile(
        r"\bsk-[A-Za-z0-9_-]{20,}"
        r"|\bAKIA[0-9A-Z]{16}\b"
        r"|\bgh[pousr]_[A-Za-z0-9]{30,}"
        r"|\bxox[abposr]-[A-Za-z0-9-]{10,}"
        r"|\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"), None, 0),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]*\w"), None, 1),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b"),
     _iban_ok, 2),
    ("CARD", re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])"), luhn_ok, 3),
    ("ID", re.compile(r"(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])"), _ssn_ok, 4),
    ("ID", re.compile(r"(?<![\d-])[2-9]\d{3} \d{4} \d{4}(?![\d-])"), None, 4),  # Aadhaar
    ("ID", re.compile(r"\b[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\d{6}[A-D]\b"), None, 4),  # UK NINO
    ("IP", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"), _ip_ok, 5),
    ("IP", re.compile(r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}(?![\w:])"), None, 5),
    ("PHONE", re.compile(
        r"(?<![\w+])\+\d{1,3}[\s.-]?\(?\d{1,4}\)?(?:[\s.-]?\d{2,4}){2,4}(?!\d)"  # international
        r"|(?<!\d)\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)"  # US style
        r"|(?<![\d-])0?\d{10}(?![\d-])"), None, 6),  # bare 10 digits (old behaviour)
]


class RuleBasedDetector:
    def find(self, text: str) -> list[PiiSpan]:
        cands: list[tuple[int, PiiSpan]] = []
        for label, pat, check, prio in _RULES:
            for m in pat.finditer(text):
                if check is None or check(m.group()):
                    cands.append((prio, PiiSpan(m.start(), m.end(), label)))
        cands.sort(key=lambda c: (c[0], -(c[1].end - c[1].start), c[1].start))
        kept: list[PiiSpan] = []
        for _, s in cands:
            if all(s.end <= k.start or s.start >= k.end for k in kept):
                kept.append(s)
        return sorted(kept, key=lambda s: s.start)


class PresidioDetector:
    """Optional NER adapter (names, addresses). Needs `pip install kairos[pii]`."""

    ENTITIES = ("PERSON", "LOCATION", "NRP")

    def __init__(self, min_score: float = 0.6) -> None:
        try:
            from presidio_analyzer import AnalyzerEngine
        except ImportError as e:
            raise RuntimeError("Presidio is not installed; install the `pii` extra") from e
        self._engine: Any = AnalyzerEngine()
        self._min = min_score

    def find(self, text: str) -> list[PiiSpan]:
        res = self._engine.analyze(text=text, language="en", entities=list(self.ENTITIES))
        return [PiiSpan(r.start, r.end, r.entity_type) for r in res if r.score >= self._min]


class CompositeDetector:
    """Union of detectors; overlaps resolved by earliest start then longest."""

    def __init__(self, *detectors: PiiDetector) -> None:
        self._detectors = detectors

    def find(self, text: str) -> list[PiiSpan]:
        spans = sorted(
            (s for d in self._detectors for s in d.find(text)),
            key=lambda s: (s.start, -(s.end - s.start)),
        )
        out: list[PiiSpan] = []
        for s in spans:
            if not out or s.start >= out[-1].end:
                out.append(s)
        return out


_DEFAULT = RuleBasedDetector()


def redact(text: str, detector: PiiDetector | None = None) -> str:
    spans = (detector or _DEFAULT).find(text)
    out, pos = [], 0
    for s in sorted(spans, key=lambda s: s.start):
        if s.start < pos:
            continue
        out.append(text[pos:s.start])
        out.append(f"[{s.label}]")
        pos = s.end
    out.append(text[pos:])
    return "".join(out)

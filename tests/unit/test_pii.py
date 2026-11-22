"""PII detection: labelled precision/recall + near-miss guards (P2-10)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from kairos.llm.guardrails import redact_pii
from kairos.llm.pii import PresidioDetector, RuleBasedDetector, luhn_ok, redact

CASES = [
    json.loads(line)
    for line in (Path(__file__).parents[1] / "data" / "pii_cases.jsonl").read_text().splitlines()
    if line.strip()
]
MIN_PRECISION = 0.95
MIN_RECALL = 0.90


def test_dataset_is_big_enough():
    assert len(CASES) >= 60
    assert sum(1 for c in CASES if not c["pii"]) >= 20  # near-misses


def test_precision_and_recall():
    tp = fn = fp = 0
    missed, wrong = [], []
    for c in CASES:
        out = redact_pii(c["text"])
        for s in c["pii"]:
            if s in out:
                fn += 1
                missed.append(s)
            else:
                tp += 1
        for s in c["keep"]:
            if s not in out:
                fp += 1
                wrong.append(s)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    assert recall >= MIN_RECALL, f"recall {recall:.3f}, missed {missed}"
    assert precision >= MIN_PRECISION, f"precision {precision:.3f}, wrongly redacted {wrong}"


@pytest.mark.parametrize("text", ["SKU002 at S01", "S03 SUP04 2026-01-15", "20260115T120000Z"])
def test_ids_are_not_redacted(text):
    assert redact_pii(text) == text


def test_legacy_behaviour_kept():
    assert redact_pii("mail a.b@x.com or 9876543210") == "mail [EMAIL] or [PHONE]"


def test_labels():
    out = redact_pii("card 4111 1111 1111 1111, IBAN DE89370400440532013000, ip 10.0.0.1")
    assert "[CARD]" in out and "[IBAN]" in out and "[IP]" in out


def test_luhn():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")


def test_bad_iban_checksum_not_redacted():
    assert redact_pii("DE89370400440532013001") == "DE89370400440532013001"


def test_overlap_resolved_once():
    spans = RuleBasedDetector().find("4111 1111 1111 1111")
    assert len(spans) == 1 and spans[0].label == "CARD"


def test_custom_detector_plugs_in():
    class Dummy:
        def find(self, text):
            from kairos.llm.pii import PiiSpan

            i = text.find("Alice")
            return [PiiSpan(i, i + 5, "NAME")] if i >= 0 else []

    assert redact("hi Alice", Dummy()) == "hi [NAME]"


def test_presidio_adapter_is_optional():
    if importlib.util.find_spec("presidio_analyzer") is None:
        with pytest.raises(RuntimeError, match="pii"):
            PresidioDetector()

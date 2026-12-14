"""Measure redaction precision and recall on the labelled synthetic sample."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from kairos.llm.pii import PiiDetector

LABEL = re.compile(r"\[(EMAIL|PHONE|IP|API_KEY|IBAN|CARD|NAME|ADDRESS)\]")


def measure(path: Path) -> dict[str, object]:
    detector = PiiDetector()
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    tp = fp = fn = exact = 0
    misses: list[str] = []
    for row in rows:
        actual = detector.redact(row["input"])
        found = Counter(LABEL.findall(actual))
        expected = Counter(LABEL.findall(row["expected"]))
        tp += sum((found & expected).values())
        fp += sum((found - expected).values())
        fn += sum((expected - found).values())
        exact += int(actual == row["expected"])
        if actual != row["expected"]:
            misses.append(row["kind"])
    return {"cases": len(rows), "precision": tp / (tp + fp), "recall": tp / (tp + fn),
            "exact": exact, "true_positive_labels": tp, "false_positive_labels": fp,
            "missed_labels": fn, "mismatched_kinds": misses}


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "tests" / "data" / "pii_labeled.jsonl"
    print(json.dumps(measure(path), indent=2))

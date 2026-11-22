---
id: P2-10
title: Proper PII detection beyond email and phone
priority: P2
phase: 3
source: PDF P2 Platform#1
status: BLOCKED
depends_on: []
effort: 2d
adr: none
allowed:
  - NEW src/kairos/llm/pii.py
  - src/kairos/llm/guardrails.py
  - pyproject.toml
  - uv.lock
  - NEW tests/data/pii_cases.jsonl
  - NEW tests/unit/test_pii.py
tests:
  - .venv/bin/pytest tests/unit/test_pii.py -q
verify:
  - .venv/bin/pytest tests/unit/test_pii.py -q
  - test $(wc -l < tests/data/pii_cases.jsonl) -ge 60
  - .venv/bin/kairos eval --gate
---

# P2-10 - Proper PII detection beyond email and phone

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 2d · Audit source: PDF P2 Platform#1

## Why
PARTIAL: `redact_pii` handles email and phone with regex only.

## Current state (checked 2026-11-22)
- `llm/guardrails.py:30-31` `_EMAIL`, `_PHONE`; `:40-41 redact_pii`. Used before logging and caching (docstring `:6`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 28,44p src/kairos/llm/guardrails.py
grep -rn 'redact_pii' src | head
```

## Goal
A `PiiDetector` interface. Default: rule-based (emails, phones, IBAN, credit-card with Luhn, national-ID patterns, API-key shapes, IPs). Optional adapter for Presidio (NER: names, addresses) as an extra. A labelled test set measures precision and recall; thresholds documented.

## Steps (do them in order)
1. Add `src/kairos/llm/pii.py` (NEW). Keep `redact_pii()` as the entry point.
2. Create `tests/data/pii_cases.jsonl` (NEW, 60+ labelled lines incl. near-misses like order ids and SKU codes that must NOT match).
3. Test recall >= 0.9 and precision >= 0.95 on the rule-based detector.

## Do not
- Do not redact SKU, store, supplier ids or dates (`_IDLIKE` guards numbers in grounding).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_pii.py -q`: precision/recall on 60+ cases; ids not redacted.

## Verify
`taskctl verify P2-10` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test $(wc -l < tests/data/pii_cases.jsonl) -ge 60`, `.venv/bin/kairos eval --gate`

## Done when
- Eval gate unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

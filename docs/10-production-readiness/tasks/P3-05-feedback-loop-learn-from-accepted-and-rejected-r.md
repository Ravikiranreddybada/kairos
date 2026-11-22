---
id: P3-05
title: Feedback loop: learn from accepted and rejected recommendations
priority: P3
phase: 4
source: PDF P3#5
status: TODO
depends_on: [P2-04, E-06]
effort: 1w
adr: none
allowed:
  - NEW src/kairos/decisions/fva.py
  - src/kairos/api/main.py
  - src/kairos/forecasting/pipeline.py
  - NEW tests/unit/test_fva.py
tests:
  - .venv/bin/pytest tests/unit/test_fva.py -q
verify:
  - .venv/bin/pytest tests/unit/test_fva.py -q
---

# P3-05 - Feedback loop: learn from accepted and rejected recommendations

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 1w · Audit source: PDF P3#5

## Why
PARTIAL: the ledger records proposals, decisions, outcomes and builds lessons (ADR-0021).

## Current state (checked 2026-11-22)
- `decisions/ledger.py:136 record_outcome`, `:186 lessons`, `:221 _hindsight`. Lessons are advisory text for planners; they do not change model inputs.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 186,228p src/kairos/decisions/ledger.py
```

## Goal
Measure override value-add per planner and category (FVA: model vs planner vs naive) and expose it. Feed approved overrides with realised outcomes as candidate features or bias corrections, but only through the normal gates. No automatic model change.

## Steps (do them in order)
1. Compute FVA from ledger rows (read-only).
2. Add `GET /v1/decisions/fva` and a Prometheus gauge.
3. Add an optional bias-correction candidate; gate it.
4. Tests: FVA on a hand-made ledger.

## Do not
- The ledger stays human-written only (invariant 4).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_fva.py -q`: FVA numbers on a fixed ledger.

## Verify
`taskctl verify P3-05` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

---
id: P3-03
title: Causal and promotion uplift modelling
priority: P3
phase: 4
source: PDF P3#3
status: TODO
depends_on: [P2-04]
effort: 2w
adr: required: causal uplift
allowed:
  - NEW src/kairos/forecasting/uplift.py
  - src/kairos/forecasting/service.py
  - docs/06-evaluation/results.md
  - src/kairos/data/synthetic.py
  - NEW tests/unit/test_uplift.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_uplift.py -q
verify:
  - .venv/bin/pytest tests/unit/test_uplift.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
---

# P3-03 - Causal and promotion uplift modelling

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 2w · Audit source: PDF P3#3

## Why
Price, promotion and weather effects are mixed into baseline demand.

## Current state (checked 2026-11-22)
- `/v1/whatif/promo` exists (`api/main.py:149`) using promo features of the GBM (`service.py` what-if).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 145,155p src/kairos/api/main.py
grep -n 'whatif\|what_if' src/kairos/forecasting/service.py | head
```

## Goal
Separate baseline from uplift: elasticity estimates (log-log with controls / double ML) with confidence intervals and a validation on held-out promo events. What-if outputs state the method and its uncertainty. Weather only if data is ingested (P0-16).

## Steps (do them in order)
1. Write ADR. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Implement estimators in `forecasting/uplift.py` (NEW).
3. Validate on held-out promo events; document error in `docs/06-evaluation/results.md`.
4. Tests: recover a known simulated elasticity within tolerance.

## Do not
- Do not claim causality without stating assumptions in the ADR.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_uplift.py -q`: recovers a planted elasticity.

## Verify
`taskctl verify P3-03` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`

## Done when
- Planted-effect recovery proven.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

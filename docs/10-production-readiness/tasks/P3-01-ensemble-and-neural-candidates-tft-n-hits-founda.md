---
id: P3-01
title: Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles)
priority: P3
phase: 4
source: PDF P3#1
status: TODO
depends_on: [P2-01]
effort: 1w
adr: required: neural candidates
allowed:
  - src/kairos/forecasting/models.py
  - src/kairos/forecasting/foundation.py
  - NEW src/kairos/forecasting/neural.py
  - NEW src/kairos/forecasting/stacking.py
  - src/kairos/forecasting/pipeline.py
  - pyproject.toml
  - uv.lock
  - NEW tests/unit/test_stacking.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_stacking.py -q
verify:
  - .venv/bin/pytest tests/unit/test_stacking.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
---

# P3-01 - Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 1w · Audit source: PDF P3#1

## Why
PARTIAL: a Chronos foundation adapter exists as a gated candidate (ADR-0018). No neural or stacked ensembles.

## Current state (checked 2026-11-22)
- `forecasting/foundation.py:35 chronos_predictor`, `:51` class; optional extra `foundation` in `pyproject.toml`. `models.py` has ETS/TSB/LightGBM and a simple ensemble (check).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'class ' src/kairos/forecasting/models.py
sed -n 1,34p src/kairos/forecasting/foundation.py
```

## Goal
Neural candidates behind an optional extra; stacking weights learned on inner folds; everything still judged by the same gates and Diebold-Mariano test. Never import torch at module top level.

## Steps (do them in order)
1. Write ADR. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add the candidates and a stacker; inject stub predictors in tests (no weights download).
3. Tests: gate path, stub-based, no top-level torch import (`python -X importtime` or an import test).

## Do not
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- No network or model download in tests.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_stacking.py -q`: stacker weights, gate path, no top-level torch import.

## Verify
`taskctl verify P3-01` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`

## Done when
- Offline tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

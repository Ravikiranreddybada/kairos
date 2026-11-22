---
id: P2-01
title: Hyperparameter tuning with Optuna and time-series CV inside the gates
priority: P2
phase: 3
source: PDF P2 ML#1
status: TODO
depends_on: [P0-02]
effort: 4d
adr: required: tuning inside gates
allowed:
  - NEW src/kairos/forecasting/tuning.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/forecasting/models.py
  - src/kairos/cli.py
  - src/kairos/config.py
  - pyproject.toml
  - uv.lock
  - NEW tests/unit/test_tuning.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_tuning.py -q
verify:
  - .venv/bin/pytest tests/unit/test_tuning.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
---

# P2-01 - Hyperparameter tuning with Optuna and time-series CV inside the gates

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 4d · Audit source: PDF P2 ML#1

## Why
Model settings are fixed. Tuning can raise accuracy, but it can also leak or overfit.

## Current state (checked 2026-11-22)
- No Optuna (`grep -rni optuna src pyproject.toml` returns nothing).
- `forecasting/models.py` (214 lines) has the model classes; `backtest.py` (73 lines) does rolling-origin folds; `pipeline.py:117 train` selects per segment.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -rni optuna src pyproject.toml | head -2
sed -n 1,73p src/kairos/forecasting/backtest.py
```

## Goal
Optional `tune` extra. A `tune` step searches LightGBM params with trials scored by walk-forward folds that END before the gate's test folds. The tuned model is just another candidate: it must beat the champion through the same gates (Diebold-Mariano, ADR-0014). Search is seeded and budgeted. Best params are stored in the manifest.

## Steps (do them in order)
1. Write ADR. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add `src/kairos/forecasting/tuning.py` (NEW). Use inner folds disjoint from the gate folds. Seed the sampler with `settings.seed`.
3. Add `kairos train --tune --trials N`. Default train is unchanged.
4. Tests: tuning never sees the gate folds (assert date ranges); same seed gives same params; tuned candidate goes through `evaluate_gates`.

## Do not
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Do not lower `promotion_min_improvement`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_tuning.py -q`: fold disjointness, determinism, gate path.

## Verify
`taskctl verify P2-01` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`

## Done when
- Default `kairos train` output unchanged (golden metrics same).
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

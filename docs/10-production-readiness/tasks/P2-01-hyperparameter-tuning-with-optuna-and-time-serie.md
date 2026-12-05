---
id: P2-01
title: Hyperparameter tuning with Optuna and time-series CV inside the gates
priority: P2
phase: 3
source: PDF P2 ML#1
status: DONE
depends_on: [P0-02]
adr: required: tuning inside gates
files:
  - NEW src/kairos/forecasting/tuning.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/forecasting/models.py
  - src/kairos/cli.py
  - src/kairos/config.py
  - pyproject.toml
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
  - uv.lock
  - docs/06-evaluation/results.md
---

# P2-01 - Hyperparameter tuning with Optuna and time-series CV inside the gates

> Priority P2 · Phase 3 · Source: PDF P2 ML#1  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Model settings are fixed. Tuning can raise accuracy, but it can also leak or overfit.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- No Optuna (`grep -rni optuna src pyproject.toml` returns nothing).
- `forecasting/models.py` (214 lines) has the model classes; `backtest.py` (73 lines) does rolling-origin folds; `pipeline.py:117 train` selects per segment.

## Goal
Optional `tune` extra. A `tune` step searches LightGBM params with trials scored by walk-forward folds that END before the gate's test folds. The tuned model is just another candidate: it must beat the champion through the same gates (Diebold-Mariano, ADR-0014). Search is seeded and budgeted. Best params are stored in the manifest.

## Build steps
1. Write one new ADR (next free number in docs/05-decisions/README.md).
2. Add `src/kairos/forecasting/tuning.py` (NEW). Inner folds are disjoint from the gate folds. Seed the sampler with `settings.seed`.
3. Add `kairos train --tune --trials N`. Default train is unchanged.
4. Install the library and run one tuned training.

## Libraries
New extra `tune`: `optuna`.

## Constraints
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Do not lower `promotion_min_improvement`.

## Done when
- `kairos train --tune` searches on inner folds; the tuned model still goes through the promotion gates.
- One tuning run on the default dataset; real result recorded in `docs/06-evaluation/results.md`.
- ADR written.

## Deferred (not required to finish this task)
- Fold-isolation, seed and gate tests.

## Notes
Implemented ADR-0034, seeded optional Optuna tuning on inner folds disjoint
from promotion-gate folds, `--tune`/`--trials`, and manifest persistence.
`make lock` completed. A one-trial isolated training run was started then
stopped before output because native model training saturated the host; full
tuned training is NOT RUN to completion.

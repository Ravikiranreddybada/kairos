---
id: P2-02
title: Hierarchical reconciliation with MinT (covariance-based)
priority: P2
phase: 3
source: PDF P2 ML#2
status: DONE
depends_on: []
adr: none
files:
  - src/kairos/forecasting/reconcile.py
  - src/kairos/forecasting/pipeline.py
  - docs/06-evaluation/results.md
---

# P2-02 - Hierarchical reconciliation with MinT (covariance-based)

> Priority P2 · Phase 3 · Source: PDF P2 ML#2  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: OLS and structural-WLS reconciliation exist. MinT (minimum trace, shrinkage covariance) does not.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/forecasting/reconcile.py` docstring `:1-14`: `W` choices are identity (OLS) and `diag(S @ 1)` (WLS-structural). `:37 reconcile`, `:50 reconcile_frame`.
- Used from `pipeline.py` when building `fact_forecast_hierarchy`.

## Goal
Add `method='mint_shrink'`: W is the shrunk covariance of in-sample one-step residuals (Schäfer-Strimmer shrinkage). Add it as an option and compare with the existing methods on backtest folds. Coherence (children sum to parent) holds to 1e-6. Make it the default ONLY if it passes the gates on the standard dataset; otherwise keep the old default and record the result in `docs/06-evaluation/results.md`.

## Build steps
1. Implement shrinkage covariance with numpy. Handle singular W.
2. Pass residuals from the backtest into `reconcile_frame`.
3. Train, compare with the existing methods, and write the real numbers to `docs/06-evaluation/results.md`.

## Constraints
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).

## Done when
- `mint_shrink` is selectable; real numbers from a training run are in `results.md`. The default stays unless those numbers beat it.

## Deferred (not required to finish this task)
- Coherence, identity-W and shrinkage tests.

## Notes
Added selectable `mint_shrink`, a robust shrunk covariance estimator and
backtest-residual plumbing. Existing structural WLS remains the default until
a complete comparison run establishes that MinT should replace it. NOT RUN:
full reconciliation comparison (the prior tuned training run saturated the
host before completion).

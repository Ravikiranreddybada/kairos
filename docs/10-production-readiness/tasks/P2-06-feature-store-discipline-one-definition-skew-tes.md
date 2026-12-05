---
id: P2-06
title: Feature store discipline: one definition, skew test
priority: P2
phase: 3
source: PDF P2 ML#6
status: DONE
depends_on: []
adr: none
files:
  - src/kairos/forecasting/features.py
  - src/kairos/forecasting/service.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/observability.py
---

# P2-06 - Feature store discipline: one definition, skew test

> Priority P2 · Phase 3 · Source: PDF P2 ML#6  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: ADR-0017 stores the feature schema in the model artifact and a skew guard disables an incompatible model. There is no test that train features equal serve features numerically.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `forecasting/features.py` (119 lines): `build_frame`, `future_frame`, `feature_columns`. `service.py:96-97` compares column names only (`missing = set(gbm.features) - set(feature_columns(...))`).
- ADR-0017 in `docs/05-decisions/0017-feature-schema-in-model-artifact.md`.

## Goal
One feature definition for training and serving. The manifest stores min/max per training feature, and a served value outside that range is logged and increments `feature_out_of_range_total`.

## Build steps
1. Check `build_frame` and `future_frame` share one definition per feature; fix any divergence.
2. Store training min/max per feature in the manifest. Add the runtime range check (log + metric, no blocking).

## Constraints
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).

## Done when
- Training min/max stored in the manifest; out-of-range served features are logged and counted.

## Deferred (not required to finish this task)
- Numeric train-vs-serve skew test (it may expose real skew).

## Notes
_Decisions taken, files touched, anything NOT RUN._

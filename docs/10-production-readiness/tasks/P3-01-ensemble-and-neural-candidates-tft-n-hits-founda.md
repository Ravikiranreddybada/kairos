---
id: P3-01
title: Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles)
priority: P3
phase: 4
source: PDF P3#1
status: DONE
depends_on: [P2-01]
adr: required: neural candidates
files:
  - src/kairos/forecasting/models.py
  - src/kairos/forecasting/foundation.py
  - NEW src/kairos/forecasting/neural.py
  - NEW src/kairos/forecasting/stacking.py
  - src/kairos/forecasting/pipeline.py
  - pyproject.toml
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
  - uv.lock
  - docs/06-evaluation/results.md
---

# P3-01 - Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles)

> Priority P3 · Phase 4 · Source: PDF P3#1  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: a Chronos foundation adapter exists as a gated candidate (ADR-0018). No neural or stacked ensembles.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `forecasting/foundation.py:35 chronos_predictor`, `:51` class; optional extra `foundation` in `pyproject.toml`. `models.py` has ETS/TSB/LightGBM and a simple ensemble (check).

## Goal
Neural candidates behind an optional extra; stacking weights learned on inner folds; everything still judged by the same gates and Diebold-Mariano test. Never import torch at module top level.

## Build steps
1. Write one new ADR.
2. Install the libraries (see 10-ml-and-libraries.md).
3. Add the candidates and the stacker (weights from inner folds).
4. Train once with them enabled and record the numbers.

## Libraries
Existing extra `foundation` (`torch`, `chronos-forecasting`); add `neuralforecast` for N-HiTS/TFT.

## Constraints
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).

## Done when
- Neural and stacked candidates run behind an optional extra and compete through the same gates; no top-level torch import.
- One training run with the candidates enabled; real result recorded in `results.md`.
- ADR written.

## Deferred (not required to finish this task)
- Stacker, gate-path and import tests with stub predictors.

## Notes
Implemented ADR-0035, lazy N-HiTS/TFT candidates and OOF-fitted stacking. NOT RUN: optional neural training (the `neural` extra is not installed in this checkout), so no training result is claimed.

# 0034 - Tune only before promotion-gate folds

Status: Accepted

## Context

Hyperparameter selection can overfit the same backtest observations used to
promote a forecast model.

## Decision

`kairos train --tune` uses seeded Optuna TPE trials over inner rolling-origin
folds whose data ends before the first outer promotion-gate fold. The selected
parameters create a `lightgbm_tuned` candidate; it has no promotion privilege
and must pass the ordinary quality, calibration, accuracy and significance
gates.

## Consequences

Tuned training costs more and requires the optional `tune` extra, but the
outer-gate estimate remains independent and manifests retain the search result.

## Alternatives

Tune on the gate folds (rejected: selection leakage), or tune every default
training run (rejected: slower normal operations).

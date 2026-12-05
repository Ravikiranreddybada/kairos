---
id: P2-03
title: Drift-triggered retraining through the gates
priority: P2
phase: 3
source: PDF P2 ML#3
status: DONE
depends_on: [P1-09, P2-04]
adr: none
files:
  - src/kairos/forecasting/monitor.py
  - src/kairos/ops/jobs.py
  - src/kairos/cli.py
  - infra/k8s/kairos.yaml
---

# P2-03 - Drift-triggered retraining through the gates

> Priority P2 · Phase 3 · Source: PDF P2 ML#3  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: PSI drift with a noise floor exists and is reported. Nothing starts a retrain.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/forecasting/monitor.py:35 psi`, `:50 psi_noise_floor`, `assess(...)` used by `service.py:330 model_health`. KS test: not present (check).
- Retrain only by cron or `POST /v1/admin/train`.

## Goal
A scheduled `drift-check` job evaluates feature PSI/KS and residual drift (from P2-04 realised errors). If thresholds are exceeded for K consecutive checks it launches a normal train job (P1-09). A retrain never auto-promotes: the gates decide. Cooldown prevents loops. Every trigger is logged with reasons and emitted as an event.

## Build steps
1. Add the KS test next to PSI and the residual-drift check (rolling bias, coverage vs nominal).
2. Add `kairos drift-check` and a CronJob. Keep state in `job_runs`.

## Constraints
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Do not write `fact_forecast` anywhere new.

## Done when
- `kairos drift-check` and a CronJob start a normal train job after K breaches, with cooldown; no auto-promotion.

## Deferred (not required to finish this task)
- Trigger, cooldown and gate tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

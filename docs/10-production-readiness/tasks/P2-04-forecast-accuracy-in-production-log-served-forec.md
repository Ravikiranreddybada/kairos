---
id: P2-04
title: Forecast accuracy in production (log served forecasts, realised WAPE)
priority: P2
phase: 3
source: PDF P2 ML#4
status: DONE
depends_on: [P0-01, P0-15]
adr: none
files:
  - src/kairos/data/warehouse.py
  - src/kairos/data/pg_warehouse.py
  - src/kairos/forecasting/pipeline.py
  - NEW src/kairos/forecasting/accuracy.py
  - src/kairos/api/main.py
  - src/kairos/cli.py
  - src/kairos/observability.py
  - migrations/versions/*.py
---

# P2-04 - Forecast accuracy in production (log served forecasts, realised WAPE)

> Priority P2 · Phase 3 · Source: PDF P2 ML#4  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Accuracy is measured in backtests only. Nobody knows realised accuracy per segment.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `fact_forecast` is replaced on every publish (`pipeline.py:291-304`): history of served forecasts is lost.
- `monitor.assess` compares recent sales to the forecast table only.

## Goal
Before each publish, append the previous forecast snapshot to `fact_forecast_history` (run_id, made_at). A daily job joins history with realised sales (excluding stockout days: invariant 2) and writes `forecast_accuracy` (WAPE, bias, interval coverage by segment, horizon, tenant). A `GET /v1/forecast/accuracy` endpoint and Prometheus gauges expose it.

## Build steps
1. Add migrations for the two tables.
2. Append history inside `publish_forecasts` (same transaction).
3. Add `kairos accuracy-refresh` and the read-only route.

## Constraints
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).

## Done when
- Served forecasts are logged; `forecast_accuracy` excludes stockout days and is exposed by route and gauges.

## Deferred (not required to finish this task)
- Hand-computed WAPE and coverage tests.

## Notes
Built DuckDB history capture in the sole forecast publisher, realised WAPE/bias/coverage refresh, CLI and read-only API route, plus the production table migration. NOT RUN: PostgreSQL migration and end-to-end refresh.

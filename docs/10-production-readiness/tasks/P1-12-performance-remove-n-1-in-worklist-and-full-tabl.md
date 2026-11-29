---
id: P1-12
title: Performance: remove N+1 in worklist and full-table loads in model health
priority: P1
phase: 2
source: PDF P1#12
status: TODO
depends_on: [P0-01]
adr: none
files:
  - src/kairos/forecasting/service.py
  - src/kairos/data/warehouse.py
  - src/kairos/data/pg_warehouse.py
  - pyproject.toml
  - Makefile
---

# P1-12 - Performance: remove N+1 in worklist and full-table loads in model health

> Priority P1 · Phase 2 · Source: PDF P1#12  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
`reorder_worklist` loops per SKU and `model_health` loads the full tables on each call.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/forecasting/service.py:258 reorder_worklist` loops `for sku in skus` (`:266`) and builds policy per SKU.
- `service.py:330 model_health` calls `self.wh.sales()` (all sales) and `SELECT ... FROM fact_forecast` (all forecasts) each call.

## Goal
Worklist makes a constant number of queries regardless of SKU count (batch the forecast and inventory reads). `model_health` pushes aggregation into SQL or caches by `data_version`. Numeric results are IDENTICAL to today.

## Build steps
1. Batch the forecast and inventory reads in the worklist.
2. Push `model_health` aggregation into SQL or cache it by `data_version`.

## Constraints
- Do not change any numeric output.
- Do not remove the seeded Monte-Carlo (cache relies on repeatable numbers).

## Done when
- Worklist uses a constant number of queries; `model_health` aggregates in SQL or caches by `data_version`.

## Deferred (not required to finish this task)
- Reference-output test (numbers must not change).
- Query-count and latency budget tests, `perf` marker.

## Notes
_Decisions taken, files touched, anything NOT RUN._

---
id: P2-07
title: Lead-time variability from data, used in policy and worklist
priority: P2
phase: 3
source: PDF P2 Inventory#1
status: TODO
depends_on: [P0-16]
adr: none
files:
  - NEW src/kairos/inventory/leadtime.py
  - src/kairos/forecasting/service.py
  - src/kairos/data/synthetic.py
  - src/kairos/data/contracts.py
  - migrations/versions/*.py
---

# P2-07 - Lead-time variability from data, used in policy and worklist

> Priority P2 · Phase 3 · Source: PDF P2 Inventory#1  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: the simulator already draws lead times from a Gamma distribution (`simulate.sample_lead_times`). The supplier mean and std are static master data (`dim_supplier`), not estimated from receipts.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `inventory/simulate.py:75 sample_lead_times`, `:42-50 SimInput.lead_time_mean/std`, `lead_time_delay_days`.
- `data/warehouse.py` `dim_supplier(lead_time_mean_days, lead_time_std_days, on_time_rate)`. No receipts table.

## Goal
A `fact_receipts` table (PO date, receipt date). `estimate_lead_time(supplier)` fits mean/std (and a Gamma/empirical distribution) with credible bounds and a minimum sample rule (fallback to master data). Policy and worklist use the estimate and show its source (`estimated` or `master_data`).

## Build steps
1. Add the table and ingest mapping.
2. Implement estimation in `inventory/leadtime.py` (NEW).
3. Use it in `ForecastService._policy_input`.

## Constraints
- Keep simulation seeded.

## Done when
- Lead time is estimated from receipts with a fallback; policy output shows its source.

## Deferred (not required to finish this task)
- Parameter-recovery and fallback tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

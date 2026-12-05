---
id: P2-08
title: Service-level differentiation by ABC/XYZ class
priority: P2
phase: 3
source: PDF P2 Inventory#2
status: DONE
depends_on: []
adr: none
files:
  - src/kairos/forecasting/segmentation.py
  - src/kairos/forecasting/service.py
  - src/kairos/config.py
  - src/kairos/api/schemas.py
---

# P2-08 - Service-level differentiation by ABC/XYZ class

> Priority P2 · Phase 3 · Source: PDF P2 Inventory#2  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: demand pattern segments (ADI/CV², smooth/erratic/intermittent/lumpy) exist. There is no ABC value class and no per-class target service level.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `forecasting/segmentation.py:1-30` ADI 1.32 / CV² 0.49 classes. `PolicyRequest.service_level` default 0.95 (`api/schemas.py:32`).
- `reorder_worklist(..., service_level=0.95)` (`service.py:258`).

## Goal
ABC class from cumulative revenue share (A 80%, B 15%, C 5%), XYZ from CV of demand. A config table maps class to target service level (A/X 0.98 ... C/Z 0.90). Policy uses the class target when the caller does not pass one. The class and target appear in the explanation.

## Build steps
1. Add `abc_xyz()` in `segmentation.py` (data-driven, never generator labels).
2. Add `Settings.service_level_matrix`.
3. Use it in policy resolution.

## Constraints
- Do not use generator labels (invariant 3).

## Done when
- ABC/XYZ class drives the default service level and appears in the explanation.

## Deferred (not required to finish this task)
- Class-boundary tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

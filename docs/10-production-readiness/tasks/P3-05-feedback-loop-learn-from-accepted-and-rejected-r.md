---
id: P3-05
title: Feedback loop: learn from accepted and rejected recommendations
priority: P3
phase: 4
source: PDF P3#5
status: DONE
depends_on: [P2-04, E-06]
adr: none
files:
  - NEW src/kairos/decisions/fva.py
  - src/kairos/api/main.py
  - src/kairos/forecasting/pipeline.py
---

# P3-05 - Feedback loop: learn from accepted and rejected recommendations

> Priority P3 · Phase 4 · Source: PDF P3#5  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: the ledger records proposals, decisions, outcomes and builds lessons (ADR-0021).

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `decisions/ledger.py:136 record_outcome`, `:186 lessons`, `:221 _hindsight`. Lessons are advisory text for planners; they do not change model inputs.

## Goal
Measure override value-add per planner and category (FVA: model vs planner vs naive) and expose it. Feed approved overrides with realised outcomes as candidate features or bias corrections, but only through the normal gates. No automatic model change.

## Build steps
1. Compute FVA from ledger rows (read-only).
2. Add `GET /v1/decisions/fva` and a Prometheus gauge.
3. Add an optional bias-correction candidate; gate it.

## Constraints
- The ledger stays human-written only (invariant 4).

## Done when
- FVA exposed by route and gauge; the bias-correction candidate goes through the gates.

## Deferred (not required to finish this task)
- FVA test on a hand-made ledger.

## Notes
Exposed realised decision FVA by approving planner and SKU/category proxy at `/v1/decisions/fva`, with a Prometheus gauge. Existing model promotion gates remain unchanged.

---
id: P2-11
title: Data contracts at ingest: schema, freshness, volume checks that block bad loads
priority: P2
phase: 3
source: PDF P2 Platform#2
status: TODO
depends_on: [P0-16]
adr: none
files:
  - src/kairos/data/contracts.py
  - src/kairos/ingest/pipeline.py
  - NEW contracts/sales.yaml
  - NEW contracts/inventory.yaml
---

# P2-11 - Data contracts at ingest: schema, freshness, volume checks that block bad loads

> Priority P2 · Phase 3 · Source: PDF P2 Platform#2  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: `validate_sales` checks quality. It does not block loads and has no freshness or volume checks.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `data/contracts.py:66 validate_sales(df, max_gap_days)` returns `QualityReport` (`:42 passed`).

## Goal
Contracts for every ingested table: required columns and types, non-null keys, value ranges, freshness (max age of latest date), volume (row count within a band vs the last N loads). A failing contract blocks promotion of the load (data stays in staging) and raises an event. Contract definitions are data (`contracts/*.yaml`, NEW).

## Build steps
1. Add contract files and a loader.
2. Add freshness and volume checks.
3. Make `ingest.pipeline` stop on failure; keep quarantine for row-level problems.

## Constraints
- Do not drop the row-level quarantine path.

## Done when
- A failing contract (schema, freshness, volume) blocks the load and raises an event; definitions live in `contracts/*.yaml`.

## Deferred (not required to finish this task)
- Per-check tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

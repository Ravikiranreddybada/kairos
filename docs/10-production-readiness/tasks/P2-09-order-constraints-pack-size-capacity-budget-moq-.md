---
id: P2-09
title: Order constraints: pack size, capacity, budget (MOQ exists)
priority: P2
phase: 3
source: PDF P2 Inventory#3
status: DONE
depends_on: [P2-08]
adr: none
files:
  - src/kairos/inventory/policy.py
  - src/kairos/forecasting/service.py
  - src/kairos/api/main.py
  - src/kairos/api/schemas.py
  - src/kairos/agent/tools.py
  - src/kairos/mcp_server/server.py
---

# P2-09 - Order constraints: pack size, capacity, budget (MOQ exists)

> Priority P2 · Phase 3 · Source: PDF P2 Inventory#3  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: MOQ is in the policy (`order qty = max(MOQ, EOQ, gap)`). Pack sizes, capacity and budget are missing.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `inventory/policy.py:13` formula; `:41 moq: float = 0.0`; `:94 qty = max(p.moq, eoq, target - ip)`.
- `worklist` ranks orders but does not respect a shared budget.

## Goal
Rounding up to pack multiples. Per-store capacity limit (units or volume). A budget-constrained worklist: choose orders by value per currency spent (greedy by expected stockout-cost avoided) until the budget ends. Every constraint that changed the quantity is named in the explanation.

## Build steps
1. Add fields to `PolicyInput` with safe defaults.
2. Implement rounding and capacity clipping, then `allocate(worklist, budget)`.
3. Expose `budget` as an optional worklist parameter.

## Constraints
- Default behaviour must not change.

## Done when
- Pack size, capacity and budget constraints work and are named in the explanation; defaults change nothing; MCP mirrors any tool signature change.

## Deferred (not required to finish this task)
- Rounding, clipping, allocator and golden tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

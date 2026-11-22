---
id: P2-09
title: Order constraints: pack size, capacity, budget (MOQ exists)
priority: P2
phase: 3
source: PDF P2 Inventory#3
status: TODO
depends_on: [P2-08]
effort: 3d
adr: none
allowed:
  - src/kairos/inventory/policy.py
  - src/kairos/forecasting/service.py
  - src/kairos/api/main.py
  - src/kairos/api/schemas.py
  - src/kairos/agent/tools.py
  - src/kairos/mcp_server/server.py
  - NEW tests/unit/test_constraints.py
tests:
  - .venv/bin/pytest tests/unit/test_constraints.py -q
verify:
  - .venv/bin/pytest tests/unit/test_constraints.py -q
  - .venv/bin/kairos eval --gate
---

# P2-09 - Order constraints: pack size, capacity, budget (MOQ exists)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 3d · Audit source: PDF P2 Inventory#3

## Why
PARTIAL: MOQ is in the policy (`order qty = max(MOQ, EOQ, gap)`). Pack sizes, capacity and budget are missing.

## Current state (checked 2026-11-22)
- `inventory/policy.py:13` formula; `:41 moq: float = 0.0`; `:94 qty = max(p.moq, eoq, target - ip)`.
- `worklist` ranks orders but does not respect a shared budget.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,121p src/kairos/inventory/policy.py
```

## Goal
Rounding up to pack multiples. Per-store capacity limit (units or volume). A budget-constrained worklist: choose orders by value per currency spent (greedy by expected stockout-cost avoided) until the budget ends. Every constraint that changed the quantity is named in the explanation.

## Steps (do them in order)
1. Add fields to `PolicyInput` with safe defaults (no behaviour change when unset).
2. Implement rounding and capacity clipping, then the budget allocator `allocate(worklist, budget)`.
3. Expose `budget` as an optional worklist parameter.
4. Tests: pack rounding; capacity clip; allocator picks the higher value per spend; defaults leave current outputs identical (golden).

## Do not
- Default behaviour must not change.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_constraints.py -q`: pack, capacity, budget; unchanged defaults.

## Verify
`taskctl verify P2-09` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/kairos eval --gate`

## Done when
- If a tool signature changed, MCP mirrors it (invariant 7).
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

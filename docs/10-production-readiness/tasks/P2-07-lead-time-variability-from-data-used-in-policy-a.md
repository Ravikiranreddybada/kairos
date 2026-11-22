---
id: P2-07
title: Lead-time variability from data, used in policy and worklist
priority: P2
phase: 3
source: PDF P2 Inventory#1
status: TODO
depends_on: [P0-16]
effort: 3d
adr: none
allowed:
  - NEW src/kairos/inventory/leadtime.py
  - src/kairos/forecasting/service.py
  - src/kairos/data/synthetic.py
  - src/kairos/data/contracts.py
  - migrations/versions/*.py
  - NEW tests/unit/test_leadtime.py
tests:
  - .venv/bin/pytest tests/unit/test_leadtime.py -q
verify:
  - .venv/bin/pytest tests/unit/test_leadtime.py -q
  - .venv/bin/kairos eval --gate
---

# P2-07 - Lead-time variability from data, used in policy and worklist

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 3d · Audit source: PDF P2 Inventory#1

## Why
PARTIAL: the simulator already draws lead times from a Gamma distribution (`simulate.sample_lead_times`). The supplier mean and std are static master data (`dim_supplier`), not estimated from receipts.

## Current state (checked 2026-11-22)
- `inventory/simulate.py:75 sample_lead_times`, `:42-50 SimInput.lead_time_mean/std`, `lead_time_delay_days`.
- `data/warehouse.py` `dim_supplier(lead_time_mean_days, lead_time_std_days, on_time_rate)`. No receipts table.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 75,98p src/kairos/inventory/simulate.py
grep -n 'dim_supplier' src/kairos/data/warehouse.py
```

## Goal
A `fact_receipts` table (PO date, receipt date). `estimate_lead_time(supplier)` fits mean/std (and a Gamma/empirical distribution) with credible bounds and a minimum sample rule (fallback to master data). Policy and worklist use the estimate and show its source (`estimated` or `master_data`).

## Steps (do them in order)
1. Add table + ingest mapping.
2. Implement estimation in `inventory/leadtime.py` (NEW).
3. Use it in `ForecastService._policy_input`.
4. Tests: recovers known parameters from simulated receipts; falls back below min sample; policy output reports source.

## Do not
- Keep simulation seeded.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_leadtime.py -q`: parameter recovery, fallback, source label.

## Verify
`taskctl verify P2-07` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/kairos eval --gate`

## Done when
- Eval gate unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

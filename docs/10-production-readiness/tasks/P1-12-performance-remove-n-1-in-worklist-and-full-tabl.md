---
id: P1-12
title: Performance: remove N+1 in worklist and full-table loads in model health
priority: P1
phase: 2
source: PDF P1#12
status: TODO
depends_on: [P0-01]
effort: 2d
adr: none
allowed:
  - src/kairos/forecasting/service.py
  - src/kairos/data/warehouse.py
  - src/kairos/data/pg_warehouse.py
  - pyproject.toml
  - uv.lock
  - Makefile
  - tests/conftest.py
  - NEW tests/unit/test_worklist_queries.py
  - NEW tests/perf/test_budgets.py
tests:
  - .venv/bin/pytest tests/unit/test_worklist_queries.py -q
verify:
  - .venv/bin/pytest tests/unit/test_worklist_queries.py -q
  - .venv/bin/pytest -m perf tests/perf/test_budgets.py -q
---

# P1-12 - Performance: remove N+1 in worklist and full-table loads in model health

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 2d · Audit source: PDF P1#12

## Why
`reorder_worklist` loops per SKU and `model_health` loads the full tables on each call.

## Current state (checked 2026-11-22)
- `src/kairos/forecasting/service.py:258 reorder_worklist` loops `for sku in skus` (`:266`) and builds policy per SKU.
- `service.py:330 model_health` calls `self.wh.sales()` (all sales) and `SELECT ... FROM fact_forecast` (all forecasts) each call.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 255,300p src/kairos/forecasting/service.py
sed -n 328,334p src/kairos/forecasting/service.py
```

## Goal
Worklist makes a constant number of queries regardless of SKU count (batch the forecast and inventory reads). `model_health` pushes aggregation into SQL or caches by `data_version`. Numeric results are IDENTICAL to today (golden tests). A benchmark test sets budgets.

## Steps (do them in order)
1. Before editing, write a test that records current worklist and model_health outputs for the test fixture. Commit it as the reference.
2. Count queries with a Warehouse spy; add a test: worklist query count does not grow with SKU count.
3. Refactor to batch queries. Cache `model_health` by `data_version`.
4. Add `tests/perf/test_budgets.py` (NEW, marker `perf`) with latency budgets. Register the `perf` marker in `pyproject.toml` and extend the `tests/conftest.py` collection hook (from P0-17) so `perf` tests are deselected unless `-m perf` is given. Add `make perf`.

## Do not
- Do not change any numeric output.
- Do not remove the seeded Monte-Carlo (cache relies on repeatable numbers).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_worklist_queries.py -q`: query count constant in SKU count; outputs equal the recorded reference.

## Verify
`taskctl verify P1-12` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/pytest -m perf tests/perf/test_budgets.py -q`

## Done when
- Outputs identical.
- Query count constant.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

---
id: P2-04
title: Forecast accuracy in production (log served forecasts, realised WAPE)
priority: P2
phase: 3
source: PDF P2 ML#4
status: TODO
depends_on: [P0-01, P0-15]
effort: 3d
adr: none
allowed:
  - src/kairos/data/warehouse.py
  - src/kairos/data/pg_warehouse.py
  - src/kairos/forecasting/pipeline.py
  - NEW src/kairos/forecasting/accuracy.py
  - src/kairos/api/main.py
  - src/kairos/cli.py
  - src/kairos/observability.py
  - migrations/versions/*.py
  - NEW tests/unit/test_accuracy.py
tests:
  - .venv/bin/pytest tests/unit/test_accuracy.py -q
verify:
  - .venv/bin/pytest tests/unit/test_accuracy.py -q
---

# P2-04 - Forecast accuracy in production (log served forecasts, realised WAPE)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 3d · Audit source: PDF P2 ML#4

## Why
Accuracy is measured in backtests only. Nobody knows realised accuracy per segment.

## Current state (checked 2026-11-22)
- `fact_forecast` is replaced on every publish (`pipeline.py:291-304`): history of served forecasts is lost.
- `monitor.assess` compares recent sales to the forecast table only.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 291,304p src/kairos/forecasting/pipeline.py
```

## Goal
Before each publish, append the previous forecast snapshot to `fact_forecast_history` (run_id, made_at). A daily job joins history with realised sales (excluding stockout days: invariant 2) and writes `forecast_accuracy` (WAPE, bias, interval coverage by segment, horizon, tenant). A `GET /v1/forecast/accuracy` endpoint and Prometheus gauges expose it.

## Steps (do them in order)
1. Add migrations for the two tables.
2. Append history inside `publish_forecasts` (same transaction).
3. Add `kairos accuracy-refresh` and the route (read-only).
4. Tests: stockout days excluded; WAPE equals a hand-computed value on a tiny fixture; coverage computed per segment.

## Do not
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_accuracy.py -q`: WAPE hand-check, stockout exclusion, per-segment coverage.

## Verify
`taskctl verify P2-04` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Hand-computed fixture matches.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

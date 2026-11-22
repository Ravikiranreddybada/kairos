---
id: E-11
title: Business metrics: accuracy, approvals, stockouts, value
priority: P2
phase: 2
source: MD §10 (extra)
status: TODO
depends_on: [E-06]
effort: 2d
adr: none
allowed:
  - src/kairos/observability.py
  - NEW src/kairos/metrics_business.py
  - src/kairos/bootstrap.py
  - NEW infra/grafana/dashboards/business.json
  - infra/grafana/**
  - NEW tests/unit/test_business_metrics.py
tests:
  - .venv/bin/pytest tests/unit/test_business_metrics.py -q
verify:
  - .venv/bin/pytest tests/unit/test_business_metrics.py -q
---

# E-11 - Business metrics: accuracy, approvals, stockouts, value

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 2 · Effort 2d · Audit source: MD §10 (extra)

## Why
Prometheus has HTTP, LLM and tool metrics. It has no business metrics.

## Current state (checked 2026-11-22)
- `observability.py` defines `HTTP_LATENCY`, `TOOL_CALLS` and LLM metrics. No forecast-accuracy, approval-rate or stockout metric.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'Counter\|Gauge\|Histogram' src/kairos/observability.py
```

## Goal
Gauges and counters: proposals created/approved/rejected, approval rate, override rate, realised WAPE by segment (after P2-04), stockout days, estimated value of accepted recommendations (from `_hindsight` in the ledger). Updated by event-bus subscribers (E-06). A Grafana dashboard JSON.

## Steps (do them in order)
1. Define metrics. Subscribe to events. Compute value from existing ledger hindsight fields; do not invent a new formula.
2. Add `infra/grafana/dashboards/business.json` (NEW) and provision it.
3. Tests: approving a proposal moves the counters.

## Do not
- No new metric may use unbounded label values (no SKU or user id labels).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_business_metrics.py -q`: counter changes on events; bounded labels.

## Verify
`taskctl verify E-11` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Dashboard file parses as JSON.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

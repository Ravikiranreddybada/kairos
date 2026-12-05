---
id: E-11
title: Business metrics: accuracy, approvals, stockouts, value
priority: P2
phase: 2
source: MD §10 (extra)
status: DONE
depends_on: [E-06]
adr: none
files:
  - src/kairos/observability.py
  - NEW src/kairos/metrics_business.py
  - src/kairos/bootstrap.py
  - NEW infra/grafana/dashboards/business.json
  - infra/grafana/**
---

# E-11 - Business metrics: accuracy, approvals, stockouts, value

> Priority P2 · Phase 2 · Source: MD §10 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Prometheus has HTTP, LLM and tool metrics. It has no business metrics.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `observability.py` defines `HTTP_LATENCY`, `TOOL_CALLS` and LLM metrics. No forecast-accuracy, approval-rate or stockout metric.

## Goal
Gauges and counters: proposals created/approved/rejected, approval rate, override rate, realised WAPE by segment (after P2-04), stockout days, estimated value of accepted recommendations (from `_hindsight` in the ledger). Updated by event-bus subscribers (E-06). A Grafana dashboard JSON.

## Build steps
1. Define metrics. Subscribe to events. Compute value from existing ledger hindsight fields; do not invent a new formula.
2. Add `infra/grafana/dashboards/business.json` (NEW) and provision it.

## Constraints
- No new metric may use unbounded label values (no SKU or user id labels).

## Done when
- Business metrics update from events; dashboard JSON provisioned.

## Deferred (not required to finish this task)
- Counter tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

---
id: E-10
title: Log aggregation (shipping, retention, search)
priority: P1
phase: 2
source: MD §7, §10 (extra)
status: DONE
depends_on: []
adr: none
files:
  - docker-compose.yml
  - NEW infra/loki.yml
  - NEW infra/promtail.yml
  - infra/grafana/datasources/*.yml
  - NEW infra/k8s/logging.yaml
  - NEW docs/07-runbooks/logging.md
---

# E-10 - Log aggregation (shipping, retention, search)

> Priority P1 · Phase 2 · Source: MD §7, §10 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Structured logs go to stderr and are lost with the pod.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `observability.configure_logging` writes JSON to stderr (`CLAUDE.md` gotcha). `docker-compose.yml` has Prometheus and Grafana but no log store.

## Goal
Compose and K8s examples ship logs (Promtail+Loki or Fluent Bit) with a Grafana datasource and a saved log query by `trace_id`. Retention and PII rules documented. Log lines carry `tenant_id` (after P0-15) and never raw keys.

## Build steps
1. Add Loki + Promtail to `docker-compose.yml` and a Grafana datasource under `infra/grafana/datasources/`.
2. Add `infra/k8s/logging.yaml` (NEW) (DaemonSet example).
3. Write `docs/07-runbooks/logging.md` (NEW).

## Constraints
- Do not log request bodies.

## Done when
- Compose and K8s examples ship logs to a searchable store; logging runbook written.

## Deferred (not required to finish this task)
- Log-format test.
- Running the log stack in a real cluster.

## Notes
Built 2026-11-29 with Loki + Promtail, a Grafana datasource, and a Kubernetes
DaemonSet example. Local retention is seven days; deployment-specific retention and
access controls are documented in the logging runbook. Not run against a real cluster.

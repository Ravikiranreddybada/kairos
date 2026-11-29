---
id: P1-05
title: Alert rules, SLOs, burn-rate paging, on-call runbooks
priority: P1
phase: 2
source: PDF P1#5; MD §7
status: TODO
depends_on: [P1-04, E-10]
adr: none
files:
  - NEW infra/alerts.yml
  - infra/prometheus.yml
  - docs/07-runbooks/incident-playbook.md
  - src/kairos/observability.py
  - src/kairos/api/main.py
---

# P1-05 - Alert rules, SLOs, burn-rate paging, on-call runbooks

> Priority P1 · Phase 2 · Source: PDF P1#5; MD §7  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Metrics exist but nothing pages a human. SLO targets are in `docs/02-requirements/non-functional-slos.md` but not enforced.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `infra/prometheus.yml` and `infra/grafana/` exist. No `alerts.yml`.
- SLO text: `docs/02-requirements/non-functional-slos.md`.

## Goal
`infra/alerts.yml` (NEW) with multi-window burn-rate alerts for availability and latency, plus alerts for: 5xx rate, LLM breaker open, ledger chain broken, drift, queue saturation, backup age. Each alert has a runbook link. Prometheus loads the file.

## Build steps
1. Write the rules and annotate with `runbook_url` pointing to anchors in `docs/07-runbooks/incident-playbook.md`.
2. Add runbook sections for each alert (symptom, check, fix, escalate).
3. Add `rule_files` to `infra/prometheus.yml`.
4. Add a metric for chain verification (`ledger_chain_valid` gauge, set by a periodic verifier).

## Constraints
- Do not page on every error; use burn rate.

## Done when
- `infra/alerts.yml` written, loaded by Prometheus, each alert linked to a runbook section.

## Deferred (not required to finish this task)
- `promtool` / schema check.
- Paging integration and on-call rota.

## Notes
_Decisions taken, files touched, anything NOT RUN._

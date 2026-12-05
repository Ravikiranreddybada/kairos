---
id: E-13
title: Canary or blue-green rollout with automatic rollback
priority: P1
phase: 2
source: MD §7 (extra)
status: DONE
depends_on: [P0-08]
adr: none
files:
  - NEW infra/k8s/rollout.yaml
  - NEW docs/07-runbooks/rollout.md
---

# E-13 - Canary or blue-green rollout with automatic rollback

> Priority P1 · Phase 2 · Source: MD §7 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
A bad build reaches all traffic at once. The only rollback is the model rollback.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `infra/k8s/kairos.yaml` is a plain Deployment. `render.yaml` single service.

## Goal
Argo Rollouts (or Flagger) manifest: 10% -> 50% -> 100% with an analysis on 5xx rate and p95 latency from Prometheus, automatic abort and rollback. A runbook for manual promote/abort.

## Build steps
1. Add `infra/k8s/rollout.yaml` (NEW) and `AnalysisTemplate`.
2. Write `docs/07-runbooks/rollout.md` (NEW).

## Constraints
- Do not delete the plain Deployment until the Rollout is documented as the default.

## Done when
- Rollout and AnalysisTemplate manifests plus runbook exist.

## Deferred (not required to finish this task)
- Manifest test.
- Installing Argo Rollouts and doing a real canary.

## Notes
Built 2026-11-29 using Argo Rollouts canary steps (10%, 50%, 100%) and Prometheus
analysis of 5xx rate and p95 latency. The plain Deployment remains the default
until this is installed and exercised in a cluster. Real cluster rollout not run.

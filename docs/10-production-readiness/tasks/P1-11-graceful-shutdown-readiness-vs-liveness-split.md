---
id: P1-11
title: Graceful shutdown; readiness vs liveness split
priority: P1
phase: 2
source: PDF P1#11
status: DONE
depends_on: [P0-04]
adr: none
files:
  - src/kairos/api/main.py
  - src/kairos/config.py
  - infra/k8s/kairos.yaml
---

# P1-11 - Graceful shutdown; readiness vs liveness split

> Priority P1 · Phase 2 · Source: PDF P1#11  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
On SIGTERM, in-flight chats and training can be cut. `/healthz` and `/readyz` exist but readiness does not reflect draining.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `api/main.py:102-117` `/healthz` always ok; `/readyz` checks only a champion exists. `lifespan` (`:50`) has no shutdown logic. K8s probes at `infra/k8s/kairos.yaml:~40-41`.

## Goal
On SIGTERM: readiness returns 503 immediately, new requests get 503 with `Retry-After`, in-flight requests finish up to `Settings.shutdown_grace_s`, SSE streams end with a final `event: shutdown`, a running training is left to its job (not killed by the API). `terminationGracePeriodSeconds` and a `preStop` sleep are set in the manifest.

## Build steps
1. Add a `draining` flag in `app.state` set by lifespan shutdown.
2. Track in-flight count with middleware; wait until zero or timeout.
3. Update `/readyz`. Update the manifest.

## Constraints
- Do not make `/healthz` depend on external services.

## Done when
- Draining, readiness 503, in-flight completion and manifest settings in place.

## Deferred (not required to finish this task)
- Shutdown test.

## Notes
_Decisions taken, files touched, anything NOT RUN._

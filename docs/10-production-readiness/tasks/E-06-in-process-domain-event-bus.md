---
id: E-06
title: In-process domain event bus
priority: P2
phase: 2
source: MD §8 (extra)
status: DONE
depends_on: []
adr: required: domain events
files:
  - NEW src/kairos/events.py
  - src/kairos/bootstrap.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/decisions/ledger.py
  - src/kairos/anomaly/detector.py
  - src/kairos/config.py
  - NEW src/kairos/webhooks.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
---

# E-06 - In-process domain event bus

> Priority P2 · Phase 2 · Source: MD §8 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Promotion, approval and anomaly detection are procedural. Webhooks, notifications and audit sinks need a hook.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `forecasting/pipeline.py:225` promotes inside `train`. `decisions/ledger.py` approves in `decide` (`:118`). `anomaly/detector.py` returns results only.

## Goal
`EventBus` (publish/subscribe, sync handlers, handler errors isolated and logged) in `src/kairos/events.py`. Events: `ModelPromoted`, `ModelRolledBack`, `ProposalCreated`, `ProposalDecided`, `OutcomeRecorded`, `AnomalyDetected`, `IngestFinished`. Domain code publishes; nothing subscribes by default. Handlers can never change domain outcomes.

## Build steps
1. Write one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Create the bus and event dataclasses. Wire it through `bootstrap.build()` only.
3. Publish from the 5 places listed. Keep behaviour identical.
4. Add an optional webhook subscriber (HMAC-signed POST, bounded retry) behind a setting; off by default.

## Constraints
- Tools stay read-only: a handler must not write the ledger.

## Done when
- Events are published from all listed places; handlers cannot change outcomes.
- ADR written.

## Deferred (not required to finish this task)
- Ordering and failure-isolation tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._

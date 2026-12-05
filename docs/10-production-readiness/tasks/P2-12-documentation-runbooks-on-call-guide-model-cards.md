---
id: P2-12
title: Documentation: runbooks, on-call guide, model cards, data dictionary
priority: P2
phase: 3
source: PDF P2 Platform#3
status: DONE
depends_on: [P1-05]
adr: none
files:
  - NEW docs/07-runbooks/on-call.md
  - NEW docs/06-evaluation/model-card.md
  - NEW docs/03-system-design/data-dictionary.md
  - docs/README.md
---

# P2-12 - Documentation: runbooks, on-call guide, model cards, data dictionary

> Priority P2 · Phase 3 · Source: PDF P2 Platform#3  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: `docs/07-runbooks/` has deployment, incident and local-dev. Missing: on-call guide, model cards, data dictionary.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `docs/07-runbooks/deployment.md`, `incident-playbook.md`, `local-dev.md` exist. `docs/03-system-design/data-model-and-flow.md` exists.

## Goal
NEW: `docs/07-runbooks/on-call.md`, `docs/06-evaluation/model-card.md` (generated numbers from the real `kairos train` output), `docs/03-system-design/data-dictionary.md` (every table and column with type, unit, owner, source, PII flag). The dictionary covers every table in `warehouse.TABLES`.

## Build steps
1. Write the three documents from the actual code and a real `kairos train` run. Do not invent numbers.

## Constraints
- No placeholder text like TBD.

## Done when
- On-call guide, model card (from a real train run) and data dictionary written.

## Deferred (not required to finish this task)
- Dictionary-vs-schema test.

## Notes
_Decisions taken, files touched, anything NOT RUN._

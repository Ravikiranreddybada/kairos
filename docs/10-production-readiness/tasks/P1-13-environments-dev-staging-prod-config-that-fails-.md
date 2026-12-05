---
id: P1-13
title: Environments: dev, staging, prod config that fails closed
priority: P1
phase: 2
source: PDF P1#13
status: DONE
depends_on: [P0-08]
adr: none
files:
  - src/kairos/config.py
  - .env.example
  - render.yaml
  - NEW config/dev.env.example
  - NEW config/staging.env.example
  - NEW config/prod.env.example
---

# P1-13 - Environments: dev, staging, prod config that fails closed

> Priority P1 · Phase 2 · Source: PDF P1#13  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Dev keys sit in `.env.example`. A forgotten variable could start prod with dev defaults.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `config.py:~85-91` blocks the three dev keys when `env=prod`. `env` accepts `dev|test|prod` only; no `staging`.
- Defaults: `llm_provider='fake'`, `cors` none, limiter in memory.

## Goal
Add `staging`. In `staging` and `prod` the app refuses to start when: any dev default key is used, `llm_provider == 'fake'` (unless `allow_fake_llm=true`, set only on the free demo host), in-memory limiter/cache with `replicas > 1` declared, no CORS origins, no TLS DSN. A `config/` folder with `dev.env.example`, `staging.env.example`, `prod.env.example` (placeholders only).

## Build steps
1. Extend the validator with the rules above (collect all errors in one message).
2. Add the three example files (NEW) and delete real-looking values from `.env.example`.

## Constraints
- Do not break the Render demo: it sets `allow_fake_llm` explicitly (update `render.yaml` only if needed).

## Done when
- `staging` and `prod` fail closed on unsafe config; example env files written.

## Deferred (not required to finish this task)
- One test per rule.

## Notes
_Decisions taken, files touched, anything NOT RUN._

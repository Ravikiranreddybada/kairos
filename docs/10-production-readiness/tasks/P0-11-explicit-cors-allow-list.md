---
id: P0-11
title: Explicit CORS allow-list
priority: P0
phase: 1
source: PDF P0#11; MD §5
status: DONE
depends_on: [E-05]
adr: none
files:
  - src/kairos/api/main.py
  - src/kairos/config.py
  - .env.example
---

# P0-11 - Explicit CORS allow-list

> Priority P0 · Phase 1 · Source: PDF P0#11; MD §5  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
No CORS policy. The web app (`web/`) calls the API from another origin (Vercel).

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/api/main.py:57` creates `FastAPI(...)`. No `CORSMiddleware` anywhere (check with grep).
- `web/` is a Vite app that calls the API.

## Goal
`Settings.cors_origins: list[str]` (default empty in prod, `['http://localhost:5173']` in dev). `CORSMiddleware` with explicit origins, methods and headers (`X-API-Key`, `Content-Type`, `Idempotency-Key`, `X-Trace-Id`). Wildcard origin is rejected in prod.

## Build steps
1. Add the setting and a validator: `*` is invalid when `env == 'prod'`.
2. Add `CORSMiddleware` in `api/main.py` from settings (inside `lifespan` or at app creation, as FastAPI requires).

## Constraints
- Do not use `allow_origins=['*']` with credentials.
- Do not edit `web/`.

## Done when
- CORS comes from `Settings`; `*` is rejected in prod.

## Deferred (not required to finish this task)
- Preflight and origin tests.

## Notes
Built 2026-11-29.
- `cors_origins`: dev default `http://localhost:5173`, otherwise empty; `*` rejected in prod. GET/POST, five headers, no credentials. `web/` not edited.
- One-off preflight check passed (allowed and refused origin). NOT RUN: repository tests.

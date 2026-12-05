---
id: P0-12
title: Request size limits (body, question, headers)
priority: P0
phase: 1
source: PDF P0#12; MD §5
status: DONE
depends_on: [E-05]
adr: none
files:
  - src/kairos/api/main.py
  - src/kairos/api/schemas.py
  - src/kairos/config.py
---

# P0-12 - Request size limits (body, question, headers)

> Priority P0 · Phase 1 · Source: PDF P0#12; MD §5  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
A huge body can exhaust memory. Only `ChatRequest.message` has a cap.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/api/schemas.py:11` `message: str = Field(..., min_length=1, max_length=2000)` already exists (partial). Other request models have field limits only for some fields.
- No body-size middleware in `api/main.py`.

## Goal
A middleware rejects bodies larger than `Settings.max_body_bytes` (default 64 KiB) with `413`, based on `Content-Length` AND on streamed bytes. Every request model has bounded string and list lengths. Header size is capped by the server settings (documented).

## Build steps
1. Add the setting. Add a pure ASGI middleware that counts bytes while reading and returns 413 early.
2. Review all models in `schemas.py`: add `max_length` to every free-text field and `max_length` to lists.

## Constraints
- Do not buffer the whole body in memory to measure it.

## Done when
- Oversize bodies get 413 (declared and streamed); request fields have length limits.

## Deferred (not required to finish this task)
- Boundary tests.

## Notes
Built 2026-11-29.
- `api/middleware.py` (pure ASGI): 431 headers, 400 bad Content-Length, 413 declared and streamed. `kairos serve` also caps headers in h11. Path, query and body fields have length limits.
- One-off check of 413 (both ways) and 431 passed. NOT RUN: boundary tests.

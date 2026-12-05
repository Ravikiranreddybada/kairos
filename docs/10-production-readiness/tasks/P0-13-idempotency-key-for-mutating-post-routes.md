---
id: P0-13
title: Idempotency-Key for mutating POST routes
priority: P0
phase: 1
source: PDF P0#13
status: DONE
depends_on: [P0-03, P0-01]
adr: none
files:
  - NEW src/kairos/api/idempotency.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - migrations/versions/*.py
---

# P0-13 - Idempotency-Key for mutating POST routes

> Priority P0 · Phase 1 · Source: PDF P0#13  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
A client retry can create two proposals or start two training runs.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- Mutating routes in `src/kairos/api/main.py`: `:177` POST `/v1/decisions/proposals`, `:203` approve, `:209` reject, `:215` outcome, `:262` POST `/v1/admin/train`, `:282` POST `/v1/admin/rollback`.
- No `Idempotency-Key` handling. Ledger state checks give some natural safety (409 on repeat decide).

## Goal
Header `Idempotency-Key` on every mutating route. Same key + same request body returns the first stored response (status and body). Same key + different body returns 422. Store: Redis with TTL 24h by default; Postgres table in production without Redis. Keys are scoped per principal.

## Build steps
1. Create NEW `src/kairos/api/idempotency.py`: `IdempotencyStore` Protocol, in-memory, Redis and Postgres implementations; request fingerprint = sha256(method + path + body).
2. Add a FastAPI dependency used by each mutating route. First call: reserve key (atomic set-if-absent), run, store response. Concurrent duplicate while in flight: return 409 `request in progress`.

## Constraints
- Do not apply to GET routes.
- Do not store response bodies that include secrets (none exist; check).

## Done when
- Every mutating route accepts `Idempotency-Key` with replay, mismatch and in-flight handling.

## Deferred (not required to finish this task)
- Replay, mismatch, concurrency and TTL tests.

## Notes
Built 2026-11-29.
- `api/idempotency.py`: memory, Redis and Postgres stores (migration 0004) on the six mutating routes; replay, 422, 409, release on refusal, reservation kept for the lock time after a crash.
- One-off checks of all three stores passed. NOT RUN: concurrency and TTL tests.

---
id: P1-02
title: Shared Redis layer: one client, key policy, job locks
priority: P1
phase: 2
source: PDF P1#2
status: DONE
depends_on: [P0-05, P0-13]
adr: none
files:
  - NEW src/kairos/infra/keys.py
  - NEW src/kairos/infra/lock.py
  - src/kairos/infra/redis.py
  - src/kairos/llm/redis_cache.py
  - src/kairos/api/redis_limiter.py
  - src/kairos/api/idempotency.py
  - src/kairos/api/main.py
---

# P1-02 - Shared Redis layer: one client, key policy, job locks

> Priority P1 · Phase 2 · Source: PDF P1#2  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Cache, limiter and idempotency each use Redis. They need one client module, one key naming policy, health reporting and a job-lock helper.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/infra/redis.py` is created by P0-03 (check it exists).
- Keys are named inside each module.

## Goal
Single key builder (`kairos:{tenant}:{area}:{version}:...`), shared pool with timeouts and retry, `/readyz` shows Redis state as informational, and `RedisLock` (SET NX PX + token + Lua release) for job locks.

## Build steps
1. Add `keys.py` and `lock.py` in `src/kairos/infra/` (NEW). Move key building from the three modules to it.
2. Add the Redis check to the `/readyz` body (`redis: ok|down|disabled`). Readiness stays true when Redis is disabled or down (document the fail-open policy).

## Done when
- One key builder and `RedisLock`; `/readyz` reports Redis state.

## Deferred (not required to finish this task)
- Key and lock tests.

## Notes
Built 2026-11-29: namespaced key builder, ownership-safe Redis job lock, and
informational Redis readiness state. Redis remains optional; readiness stays
available when the backend is disabled or down.

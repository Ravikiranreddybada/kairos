---
id: E-02
title: Distributed training lock replacing asyncio.Lock
priority: P1
phase: 2
source: MD §3 (extra)
status: DONE
depends_on: [P0-01]
adr: none
files:
  - NEW src/kairos/ops/__init__.py
  - NEW src/kairos/ops/locks.py
  - src/kairos/api/main.py
  - src/kairos/config.py
---

# E-02 - Distributed training lock replacing asyncio.Lock

> Priority P1 · Phase 2 · Source: MD §3 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
`asyncio.Lock` is per process and is released in a background callback. A crash can leave it stuck; two replicas can train at once.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `api/main.py:54` `app.state.training = asyncio.Lock()`; `:262-279` takes it in the request and releases in `job()`. `:282-296` rollback uses it too.

## Goal
A `TrainLock` with expiry: Postgres advisory lock (`pg_try_advisory_lock`) or Redis lock (P1-02), in-process lock as default. Lock has a TTL and a heartbeat. A crashed holder frees the lock automatically. Rollback and train exclude each other.

## Build steps
1. Add NEW `src/kairos/ops/locks.py` with the three implementations.
2. Use it in both admin routes.

## Done when
- `TrainLock` (in-process default, Postgres or Redis) is used by train and rollback.

## Deferred (not required to finish this task)
- Lock contention and expiry tests.

## Notes
Built 2026-11-29: `TrainLock` now serializes tenant training and rollback.
`memory` remains the offline default; configure `KAIROS_TRAINING_LOCK_BACKEND=postgres`
or `redis` for replicas. Postgres holds a tenant-bound transaction advisory lock;
Redis uses an ownership token, TTL, and heartbeat. Lock contention and expiry tests are deferred.

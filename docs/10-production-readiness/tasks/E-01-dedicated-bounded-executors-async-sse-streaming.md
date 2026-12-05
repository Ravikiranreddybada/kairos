---
id: E-01
title: Dedicated bounded executors; async SSE streaming
priority: P1
phase: 1
source: MD §3 (extra)
status: DONE
depends_on: [P0-04]
adr: none
files:
  - src/kairos/api/main.py
  - src/kairos/config.py
---

# E-01 - Dedicated bounded executors; async SSE streaming

> Priority P1 · Phase 1 · Source: MD §3 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
The agent shares Starlette's default threadpool (40 threads). Streaming holds a thread for the whole chat.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `api/main.py:245` and `:274,:293` use `run_in_threadpool` (default pool). `:250-259` `chat_stream` iterates a sync generator in `StreamingResponse`.

## Goal
Separate bounded `ThreadPoolExecutor`s for agent work, DuckDB/Postgres queries and training. Sizes in `Settings`. The SSE endpoint runs the generator in the agent executor and yields without blocking the event loop. Saturation returns 429/503 (not a hang). `/healthz` p99 stays low while all agent workers are busy.

## Build steps
1. Create executors in `lifespan`; store on `app.state`.
2. Replace `run_in_threadpool` calls with `loop.run_in_executor(executor, ...)`.
3. Make the stream bridge use a queue so the event loop never blocks.

## Constraints
- Do not share the training executor with request handling.

## Done when
- Agent, query and training work run on their own bounded executors.
- SSE streaming does not block the event loop; saturation returns 429/503.

## Deferred (not required to finish this task)
- Saturation test (health stays fast, documented status codes).

## Notes
Built 2026-11-29 (built, not tested by the repo suite).
- `api/executors.py`: bounded agent, query and training (one worker) pools; a full pool raises `Saturated` -> 503. A slot is held until its thread really ends.
- Chat and stream share the LLM concurrency limit (429); the SSE bridge uses an `asyncio.Queue`; stream failures emit an `error` event.
- Idempotency store calls on train/rollback still use Starlette's default pool (small, I/O only).
- Settings: `agent_workers`, `query_workers`, `query_queue`, `training_queue`.
- One-off smoke check: pool saturation and slot release passed. NOT RUN: load/saturation test.

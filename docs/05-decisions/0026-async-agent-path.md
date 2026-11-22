# ADR-0026: Async agent path (async LLM client, bounded concurrency, request deadline)

Status: Accepted · Date: 2026-11-22 · Extends ADR-0010, ADR-0016

## Context

`/v1/agent/chat` ran the whole sync graph in Starlette's thread pool. Each chat held one
thread for the full LLM wait (seconds). About 40 slow chats used every thread, so other
endpoints (even the health check) had to wait. There was no cap on LLM calls and no
deadline per request.

## Decision

* `LLMClient` gets `acomplete()` next to `complete()`. `AnthropicClient` holds a sync
  `anthropic.Anthropic` and an `anthropic.AsyncAnthropic` client. Both share one param
  builder, one error mapper and one response mapper, so every rule in CLAUDE.md (tool_choice
  auto, full content blocks, refusal check, `LLMBadRequest`/`LLMUnavailable`) holds on both
  paths. `FakeLLM.acomplete` mirrors `complete`; `FakeLLM.delay_s` simulates latency.
* **The graph's LLM node is async; the other nodes stay sync.** The node is a
  `RunnableLambda(self._llm, afunc=self._allm)`. `Copilot.ask` (CLI, tests, SSE stream) still
  uses the sync node. `Copilot.aask` uses `ainvoke`; LangGraph runs the sync nodes (tools,
  DuckDB) in its executor. Why not "run the whole sync graph in a dedicated executor": the
  LLM wait is the long part, and it would still hold one thread per chat. An async node holds
  none. A dedicated bounded executor for the tool nodes and async SSE is E-01.
* `LLMGate` (`asyncio.Semaphore`) wraps every LLM call: `llm_max_concurrency` run at once,
  up to `llm_max_queue` wait, more raise `LLMOverloaded`. The API maps it to
  `429` + `Retry-After` (`llm_retry_after_s`). It is not caught by the graph's
  `LLMUnavailable` degrade path: overload is back-pressure, not an outage.
* `/v1/agent/chat` runs under `asyncio.timeout(request_timeout_s)`. On timeout the awaiting
  LLM call is cancelled and the route returns `504 {"detail": "chat exceeded the Ns deadline"}`.
* `/healthz` is `async def`: it never needs a pool thread.

## Consequences

* A tool node already running in an executor thread cannot be cancelled; it finishes, then
  the cancelled graph stops before the next node. E-01 bounds those threads.
* The gate is per process. A fleet-wide cap needs a shared limiter (P0-14 adds the breaker
  and spend caps).
* If the queue fills in the middle of a chat (second LLM step), that chat returns 429 after
  some work was done. The client can retry; tools are read-only (invariant 4).
* `/v1/agent/chat/stream` still uses the sync graph in the thread pool until E-01.

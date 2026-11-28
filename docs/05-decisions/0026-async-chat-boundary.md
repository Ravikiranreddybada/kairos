# ADR-0026: Async chat boundary with bounded synchronous graph execution

**Status:** Accepted

## Context

The REST chat route ran the synchronous agent graph in Starlette's shared worker pool without a
route-specific concurrency cap or request deadline. Enough slow provider calls could consume the
pool and delay health checks. The CLI and deterministic evaluation suite still require the existing
synchronous graph path.

## Decision

Keep the graph synchronous for CLI and offline evaluation, and make the REST boundary asynchronous.
The Anthropic adapter exposes both `complete` and `acomplete` and owns sync and `AsyncAnthropic`
clients with identical request parameters and response handling.

REST chat execution uses a dedicated concurrency semaphore before dispatching the synchronous graph
off the event loop. Requests above the configured capacity receive 429 and `Retry-After`; admitted
requests run under a hard `asyncio.timeout` deadline and receive an RFC 7807-style 504 body when it
expires. This isolates health and other async endpoints. E-01 owns replacing the worker dispatch with
a dedicated bounded executor, while a future graph migration may consume `acomplete` directly.

## Consequences

- Health checks remain responsive during slow chat traffic.
- Concurrency and deadlines are explicit configuration rather than global pool behavior.
- Sync CLI and test behavior remains byte-for-byte compatible at the LLM request boundary.
- Cancellation stops waiting for a timed-out worker result, but Python cannot forcibly stop a thread
  already executing synchronous graph code; the provider's own timeout remains the final bound.

## Alternatives

- Rewriting every graph node as async now would combine provider concurrency work with DuckDB and
  tool execution changes and substantially widen this task.
- Relying on the shared Starlette pool provides no chat-specific admission control.

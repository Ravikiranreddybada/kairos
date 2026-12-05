---
id: P0-14
title: LLM circuit breaker, fallback tier, budget caps
priority: P0
phase: 1
source: PDF P0#14; MD §4
status: DONE
depends_on: [P0-04]
adr: none
files:
  - NEW src/kairos/llm/breaker.py
  - src/kairos/llm/client.py
  - src/kairos/agent/graph.py
  - src/kairos/observability.py
  - src/kairos/config.py
---

# P0-14 - LLM circuit breaker, fallback tier, budget caps

> Priority P0 · Phase 1 · Source: PDF P0#14; MD §4  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
When the provider is down, every request waits for the timeout, then degrades. That multiplies latency.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/agent/graph.py:~180` catches `LLMUnavailable` and calls `_degrade` (`:~197`) which uses `FakeLLM` summaries. No breaker, no cooldown.
- `graph.py:165-167` `_over_budget` caps steps and tokens per request (`agent_max_steps`, `agent_token_budget`). No daily or per-tenant cost cap.
- Strong tier is `claude-opus-5-5`, fast tier `claude-haiku-5-5` (`config.py`).

## Goal
A circuit breaker (closed, open, half-open) wraps LLM calls. After N consecutive failures it opens for a cooldown and requests go straight to degraded mode. Half-open sends one probe. If the strong tier is open but the fast tier works, route to the fast tier. A cost budget (`Settings.llm_daily_budget_usd`) stops calls and degrades when spent. State is exposed as Prometheus gauges and in `/readyz` details (not as a failure).

## Build steps
1. Create NEW `src/kairos/llm/breaker.py` with a small, tested state machine. Inject a clock so tests need no sleeping.
2. Wrap calls in `AnthropicClient` (or the async path from P0-04). Count only `LLMUnavailable`; never count `LLMBadRequest` (that is a bug, not an outage).
3. Add fallback-tier routing and the daily budget check. Keep `FakeLLM` degrade as the last tier.
4. Add metrics `llm_breaker_state`, `llm_budget_spent_usd` in `observability.py`.

## Constraints
- Do not change `tool_choice` or thinking settings.
- Do not swallow `stop_reason == 'refusal'`.

## Done when
- Breaker, fallback tier and daily budget cap wrap LLM calls; metrics exposed.

## Deferred (not required to finish this task)
- State-machine and outage tests.
- Eval-gate comparison.

## Notes
Built 2026-11-29.
- `llm/breaker.py`: breaker per tier, strong -> fast fallback, global and per-tenant daily budget (memory or Redis; fails closed). Wraps the Anthropic client in `build_client`.
- Gauges `kairos_llm_breaker_state`, `kairos_llm_budget_spent_usd`; `/readyz` has `llm` details.
- One-off checks with a fake provider passed. NOT RUN: real provider, outage tests, eval gate.

---
id: P0-14
title: LLM circuit breaker, fallback tier, budget caps
priority: P0
phase: 1
source: PDF P0#14; MD §4
status: DONE
depends_on: [P0-04]
effort: 2d
adr: none
allowed:
  - NEW src/kairos/llm/breaker.py
  - src/kairos/llm/client.py
  - src/kairos/agent/graph.py
  - src/kairos/observability.py
  - src/kairos/config.py
  - NEW tests/unit/test_breaker.py
  - NEW tests/integration/test_llm_outage.py
tests:
  - .venv/bin/pytest tests/unit/test_breaker.py -q
  - .venv/bin/pytest tests/integration/test_llm_outage.py -q
verify:
  - .venv/bin/pytest tests/unit/test_breaker.py -q
  - .venv/bin/pytest tests/integration/test_llm_outage.py -q
  - grep -q 'llm_breaker_state' src/kairos/observability.py
---

# P0-14 - LLM circuit breaker, fallback tier, budget caps

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 2d · Audit source: PDF P0#14; MD §4

## Why
When the provider is down, every request waits for the timeout, then degrades. That multiplies latency.

## Current state (checked 2026-11-22)
- `src/kairos/agent/graph.py:~180` catches `LLMUnavailable` and calls `_degrade` (`:~197`) which uses `FakeLLM` summaries. No breaker, no cooldown.
- `graph.py:165-167` `_over_budget` caps steps and tokens per request (`agent_max_steps`, `agent_token_budget`). No daily or per-tenant cost cap.
- Strong tier is `claude-opus-5-5`, fast tier `claude-haiku-5-5` (`config.py`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'LLMUnavailable\|_degrade\|_over_budget' src/kairos/agent/graph.py
grep -n 'class LLMUnavailable' -B2 -A4 src/kairos/llm/client.py
```

## Goal
A circuit breaker (closed, open, half-open) wraps LLM calls. After N consecutive failures it opens for a cooldown and requests go straight to degraded mode. Half-open sends one probe. If the strong tier is open but the fast tier works, route to the fast tier. A cost budget (`Settings.llm_daily_budget_usd`) stops calls and degrades when spent. State is exposed as Prometheus gauges and in `/readyz` details (not as a failure).

## Steps (do them in order)
1. Create NEW `src/kairos/llm/breaker.py` with a small, tested state machine. Inject a clock so tests need no sleeping.
2. Wrap calls in `AnthropicClient` (or the async path from P0-04). Count only `LLMUnavailable`; never count `LLMBadRequest` (that is a bug, not an outage).
3. Add fallback-tier routing and the daily budget check. Keep `FakeLLM` degrade as the last tier.
4. Add metrics `llm_breaker_state`, `llm_budget_spent_usd` in `observability.py`.
5. Tests: open after N failures; no provider calls while open (assert call count); half-open probe closes on success and reopens on failure; bad-request does not trip it; budget stops calls.

## Do not
- Do not change `tool_choice` or thinking settings.
- Do not swallow `stop_reason == 'refusal'`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_breaker.py -q`: state machine with an injected clock.
- `.venv/bin/pytest tests/integration/test_llm_outage.py -q`: sustained outage: after the breaker opens, the fake provider receives zero calls and answers still return in degraded mode.

## Verify
`taskctl verify P0-14` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'llm_breaker_state' src/kairos/observability.py`

## Done when
- Outage test proves zero provider calls while open.
- Eval gate unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

---
id: P0-04
title: Async LLM client, bounded concurrency, request timeouts
priority: P0
phase: 1
source: PDF P0#4; MD §3
status: TODO
depends_on: [E-05]
effort: 3d
adr: required: async agent path
allowed:
  - src/kairos/llm/client.py
  - src/kairos/agent/graph.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - src/kairos/bootstrap.py
  - pyproject.toml
  - uv.lock
  - NEW tests/integration/test_async_chat.py
  - tests/conftest.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/integration/test_async_chat.py -q
verify:
  - .venv/bin/pytest tests/integration/test_async_chat.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -q 'AsyncAnthropic' src/kairos/llm/client.py
  - grep -q 'llm_max_concurrency' src/kairos/config.py
---

# P0-04 - Async LLM client, bounded concurrency, request timeouts

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 3d · Audit source: PDF P0#4; MD §3

## Why
LLM calls block threadpool threads. 40 slow chats can starve every endpoint, including the health check.

## Current state (checked 2026-11-22)
- `src/kairos/llm/client.py:109` `AnthropicClient`; `:152` sync `client.beta.messages.create(**params)`. `:80`, `:120`, `:392` sync `complete()` methods.
- `src/kairos/agent/graph.py` is synchronous. `:165-215` `_llm` calls `self.llm.complete(...)` and catches `LLMUnavailable`.
- `src/kairos/api/main.py:245` `await run_in_threadpool(s.copilot.ask, ...)`. Default Starlette pool, no cap per route, no overall request timeout.
- `settings.llm_timeout_s = 60.0` and `llm_max_retries = 3` exist in `config.py`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 140,165p src/kairos/llm/client.py
grep -n 'run_in_threadpool' src/kairos/api/main.py
grep -n 'llm_timeout_s\|llm_max_retries' src/kairos/config.py
```

## Goal
The LLM call is async (`anthropic.AsyncAnthropic`). A semaphore caps concurrent LLM calls (`Settings.llm_max_concurrency`). Every chat request has a hard deadline (`Settings.request_timeout_s`) and returns `504`-style problem details on timeout, not a hung socket. Sync paths used by CLI and tests keep working.

## Steps (do them in order)
1. Write ADR for the async agent path. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add `acomplete()` to `LLMClient` Protocol and to `AnthropicClient` (async SDK) and `FakeLLM`. Keep sync `complete()` for CLI/tests. Keep every rule in CLAUDE.md 'Claude API usage' (tool_choice auto, full content blocks, refusal check, error mapping).
3. Make the graph's LLM node async OR run the sync graph in a dedicated executor (E-01 covers the executor). Choose one and write the reason in the ADR.
4. Add `asyncio.Semaphore(settings.llm_max_concurrency)` around LLM calls. When the queue is full, return 429 with `Retry-After`.
5. Wrap `/v1/agent/chat` in `asyncio.timeout(settings.request_timeout_s)`. On timeout cancel the work and return a problem response.
6. Tests with `FakeLLM` that sleeps: 50 concurrent chats while `/healthz` stays under 100 ms; timeout returns the documented error; semaphore caps concurrency (count max in-flight).

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not send `budget_tokens` or `thinking: disabled`. Do not force `tool_choice`.
- Do not remove `FakeLLM`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_async_chat.py -q`: health stays fast under 50 slow chats; semaphore cap; deadline error.

## Verify
`taskctl verify P0-04` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -q 'AsyncAnthropic' src/kairos/llm/client.py`, `grep -q 'llm_max_concurrency' src/kairos/config.py`

## Done when
- Health check latency stays low under load in the test.
- Timeout and queue-full responses are tested.
- `make check` and eval gate unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

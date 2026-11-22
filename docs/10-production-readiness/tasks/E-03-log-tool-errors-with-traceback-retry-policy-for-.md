---
id: E-03
title: Log tool errors with traceback; retry policy for transient failures
priority: P1
phase: 1
source: MD §4 (extra)
status: DONE
depends_on: []
effort: 1d
adr: none
allowed:
  - src/kairos/agent/tools.py
  - NEW src/kairos/infra/__init__.py
  - NEW src/kairos/infra/retry.py
  - src/kairos/data/warehouse.py
  - NEW tests/unit/test_tool_errors.py
  - NEW tests/unit/test_retry.py
tests:
  - .venv/bin/pytest tests/unit/test_tool_errors.py -q
  - .venv/bin/pytest tests/unit/test_retry.py -q
verify:
  - .venv/bin/pytest tests/unit/test_tool_errors.py -q
  - .venv/bin/pytest tests/unit/test_retry.py -q
---

# E-03 - Log tool errors with traceback; retry policy for transient failures

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 1 · Effort 1d · Audit source: MD §4 (extra)

## Why
A tool crash returns only the exception name. The cause is lost. Transient errors are never retried.

## Current state (checked 2026-11-22)
- `src/kairos/agent/tools.py:323` `except Exception as e:` returns `{'error': 'internal tool error: <Type>'}` with no log of the traceback (`:307-327`).
- `src/kairos/llm/client.py:152-161` SDK retries exist (`llm_max_retries`). No retry on DuckDB errors.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 305,327p src/kairos/agent/tools.py
```

## Goal
The generic handler logs the traceback at ERROR with trace id and tool name, still returns the sanitised message to the model, and increments `TOOL_CALLS{status='internal_error'}`. A small `retry()` helper (jittered backoff, only for named transient exception types) is used for read queries that hit transient DuckDB/Postgres errors.

## Steps (do them in order)
1. Use `log.exception(...)` (see `observability.get_logger`) in the handler. Do not include raw user input in the log fields.
2. Add NEW `src/kairos/infra/retry.py` with a tested helper. Use it in `Warehouse.query` only for the transient error classes you can name.
3. Tests: failing tool logs a traceback (use `caplog`); model-facing text has no traceback; retry succeeds on the 2nd attempt, gives up after N, never retries `UnsafeSQL`/`ValueError`.

## Do not
- Do not leak stack traces to the model or API client.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_tool_errors.py -q`: traceback logged, sanitised output.
- `.venv/bin/pytest tests/unit/test_retry.py -q`: jittered retry rules.

## Verify
`taskctl verify E-03` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: NOT RUN (the task commit is created immediately after this evidence block)
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/E-03.evidence.json
git diff --stat base..HEAD: 11 files changed, 247 insertions(+), 16 deletions(-)
```

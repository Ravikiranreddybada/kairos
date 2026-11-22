---
id: E-01
title: Dedicated bounded executors; async SSE streaming
priority: P1
phase: 1
source: MD §3 (extra)
status: TODO
depends_on: [P0-04]
effort: 2d
adr: none
allowed:
  - src/kairos/api/main.py
  - src/kairos/config.py
  - NEW tests/integration/test_executors.py
tests:
  - .venv/bin/pytest tests/integration/test_executors.py -q
verify:
  - .venv/bin/pytest tests/integration/test_executors.py -q
  - ! grep -n 'run_in_threadpool' src/kairos/api/main.py
---

# E-01 - Dedicated bounded executors; async SSE streaming

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 1 · Effort 2d · Audit source: MD §3 (extra)

## Why
The agent shares Starlette's default threadpool (40 threads). Streaming holds a thread for the whole chat.

## Current state (checked 2026-11-22)
- `api/main.py:245` and `:274,:293` use `run_in_threadpool` (default pool). `:250-259` `chat_stream` iterates a sync generator in `StreamingResponse`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'run_in_threadpool\|StreamingResponse' src/kairos/api/main.py
```

## Goal
Separate bounded `ThreadPoolExecutor`s for agent work, DuckDB/Postgres queries and training. Sizes in `Settings`. The SSE endpoint runs the generator in the agent executor and yields without blocking the event loop. Saturation returns 429/503 (not a hang). `/healthz` p99 stays low while all agent workers are busy.

## Steps (do them in order)
1. Create executors in `lifespan`; store on `app.state`.
2. Replace `run_in_threadpool` calls with `loop.run_in_executor(executor, ...)`.
3. Make the stream bridge use a queue so the event loop never blocks.
4. Test: saturate the agent pool; assert health stays fast and extra requests get the documented status.

## Do not
- Do not share the training executor with request handling.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_executors.py -q`: health stays fast when the agent pool is full; SSE works.

## Verify
`taskctl verify E-01` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `! grep -n 'run_in_threadpool' src/kairos/api/main.py`

## Done when
- No default-pool use for agent work.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

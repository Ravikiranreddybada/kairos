---
id: E-05
title: HTTP contract tests (auth, rate limit, errors) - safety net first
priority: P0
phase: 1
source: MD §6 (extra, not in PDF)
status: DONE
depends_on: []
effort: 2d
adr: none
allowed:
  - NEW tests/integration/test_http_contract.py
  - tests/conftest.py
tests:
  - .venv/bin/pytest tests/integration/test_http_contract.py -q
verify:
  - .venv/bin/pytest tests/integration/test_http_contract.py -q
  - grep -c 'app.routes' tests/integration/test_http_contract.py | grep -qv '^0$'
---

# E-05 - HTTP contract tests (auth, rate limit, errors) - safety net first

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 2d · Audit source: MD §6 (extra, not in PDF)

## Why
PARTIAL: three integration tests already use `TestClient` (`test_system.py`, `test_decision_layer.py`, `test_decision_tools.py`). They do not cover every route, every status code (401/403/404/409/422/429), rate limiting or the SSE shape. Gaps in auth, middleware and serialisation can pass CI. Do this FIRST: later tasks change the API.

## Current state (checked 2026-11-22)
- `tests/integration/` has `test_system.py`, `test_lifecycle.py`, `test_isolation.py`, `test_decision_layer.py`, `test_decision_tools.py`. `test_system.py`, `test_decision_layer.py` and `test_decision_tools.py` already import `fastapi.testclient.TestClient` (verified by Codex 2026-11-22). Treat them as partial coverage. Reuse their app/fixture style. Do not edit them.
- `api/main.py` takes a pre-built `app.state.system` in tests (lifespan comment `:53`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -ln 'TestClient\|httpx' tests -r
sed -n 1,60p tests/conftest.py
```

## Goal
A suite that talks to the FastAPI app through `TestClient`: every route returns the documented status for success, 401 (no key), 403 (wrong scope), 404, 409, 422, 429 (rate limit). Includes the SSE stream shape and the four-eyes rule through HTTP.

## Steps (do them in order)
1. Add a fixture that builds the app with a test `System` (`KAIROS_ENV=test`, FakeLLM).
2. Write one parametrised test table covering all 25 routes in `api/main.py` (`grep -n '@app\.' src/kairos/api/main.py`). A route missing from the table fails a guard test that compares the table to `app.routes`.
3. Test rate limiting by lowering the bucket in the fixture.
4. Test SSE event order (`event:` names) for `/v1/agent/chat/stream`.

## Do not
- Do not change application code in this task. If you find a bug, record it in QUESTIONS.md.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_http_contract.py -q`: all routes x status codes; guard test lists every route.

## Verify
`taskctl verify E-05` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -c 'app.routes' tests/integration/test_http_contract.py | grep -qv '^0$'`

## Done when
- Every route is in the table.
- No production code changed.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: NOT RUN (the task commit is created immediately after this evidence block)
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/E-05.evidence.json
git diff --stat base..HEAD: tests/conftest.py | 15 +++++++++++++++; tests/integration/test_http_contract.py | 141 +++++++++++++++++++++
```

---
id: P0-11
title: Explicit CORS allow-list
priority: P0
phase: 1
source: PDF P0#11; MD §5
status: DONE
depends_on: [E-05]
effort: 0.5d
adr: none
allowed:
  - src/kairos/api/main.py
  - src/kairos/config.py
  - .env.example
  - NEW tests/integration/test_cors.py
tests:
  - .venv/bin/pytest tests/integration/test_cors.py -q
verify:
  - .venv/bin/pytest tests/integration/test_cors.py -q
  - grep -q 'cors_origins' src/kairos/config.py
---

# P0-11 - Explicit CORS allow-list

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 0.5d · Audit source: PDF P0#11; MD §5

## Why
No CORS policy. The web app (`web/`) calls the API from another origin (Vercel).

## Current state (checked 2026-11-22)
- `src/kairos/api/main.py:57` creates `FastAPI(...)`. No `CORSMiddleware` anywhere (check with grep).
- `web/` is a Vite app that calls the API.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'CORS' -r src | head -3
grep -n 'VITE_\|fetch(' -r web/src | head -5
```

## Goal
`Settings.cors_origins: list[str]` (default empty in prod, `['http://localhost:5173']` in dev). `CORSMiddleware` with explicit origins, methods and headers (`X-API-Key`, `Content-Type`, `Idempotency-Key`, `X-Trace-Id`). Wildcard origin is rejected in prod.

## Steps (do them in order)
1. Add the setting and a validator: `*` is invalid when `env == 'prod'`.
2. Add `CORSMiddleware` in `api/main.py` from settings (inside `lifespan` or at app creation, as FastAPI requires).
3. Tests: allowed origin gets `access-control-allow-origin`; unknown origin does not; preflight works; `*` rejected in prod.

## Do not
- Do not use `allow_origins=['*']` with credentials.
- Do not edit `web/`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_cors.py -q`: allowed/blocked origin, preflight, wildcard rejected in prod.

## Verify
`taskctl verify P0-11` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'cors_origins' src/kairos/config.py`

## Done when
- CORS tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: NOT RUN (the task commit is created immediately after this evidence block)
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/P0-11.evidence.json
git diff --stat base..HEAD: 9 files changed, 130 insertions(+), 3 deletions(-)
```

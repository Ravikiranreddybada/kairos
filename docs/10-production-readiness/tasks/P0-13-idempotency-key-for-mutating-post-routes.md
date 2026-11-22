---
id: P0-13
title: Idempotency-Key for mutating POST routes
priority: P0
phase: 1
source: PDF P0#13
status: DONE
depends_on: [P0-03, P0-01]
effort: 2d
adr: none
allowed:
  - NEW src/kairos/api/idempotency.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - migrations/versions/*.py
  - NEW tests/integration/test_idempotency.py
  - NEW tests/service/test_idempotency_redis.py
tests:
  - .venv/bin/pytest tests/integration/test_idempotency.py -q
  - .venv/bin/pytest -m service tests/service/test_idempotency_redis.py -q
verify:
  - .venv/bin/pytest tests/integration/test_idempotency.py -q
  - .venv/bin/pytest -m service tests/service/test_idempotency_redis.py -q
  - grep -c 'Idempotency' src/kairos/api/main.py | grep -qv '^0$'
---

# P0-13 - Idempotency-Key for mutating POST routes

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 2d · Audit source: PDF P0#13

## Why
A client retry can create two proposals or start two training runs.

## Current state (checked 2026-11-22)
- Mutating routes in `src/kairos/api/main.py`: `:177` POST `/v1/decisions/proposals`, `:203` approve, `:209` reject, `:215` outcome, `:262` POST `/v1/admin/train`, `:282` POST `/v1/admin/rollback`.
- No `Idempotency-Key` handling. Ledger state checks give some natural safety (409 on repeat decide).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n '@app.post' src/kairos/api/main.py
```

## Goal
Header `Idempotency-Key` on every mutating route. Same key + same request body returns the first stored response (status and body). Same key + different body returns 422. Store: Redis with TTL 24h by default; Postgres table in production without Redis. Keys are scoped per principal.

## Steps (do them in order)
1. Create NEW `src/kairos/api/idempotency.py`: `IdempotencyStore` Protocol, in-memory, Redis and Postgres implementations; request fingerprint = sha256(method + path + body).
2. Add a FastAPI dependency used by each mutating route. First call: reserve key (atomic set-if-absent), run, store response. Concurrent duplicate while in flight: return 409 `request in progress`.
3. Tests: replay returns identical body and status; mismatch returns 422; concurrent duplicate returns 409; different principal with same key does not collide; TTL expiry.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not apply to GET routes.
- Do not store response bodies that include secrets (none exist; check).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_idempotency.py -q`: replay, mismatch, in-flight duplicate, per-principal scope on the in-memory store.
- `.venv/bin/pytest -m service tests/service/test_idempotency_redis.py -q`: same behaviour on Redis, with TTL.

## Verify
`taskctl verify P0-13` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -c 'Idempotency' src/kairos/api/main.py | grep -qv '^0$'`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Every POST route accepts the header.
- Tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

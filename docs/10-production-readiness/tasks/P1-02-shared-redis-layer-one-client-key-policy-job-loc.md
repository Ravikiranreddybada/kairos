---
id: P1-02
title: Shared Redis layer: one client, key policy, job locks
priority: P1
phase: 2
source: PDF P1#2
status: TODO
depends_on: [P0-05, P0-13]
effort: 1.5d
adr: none
allowed:
  - NEW src/kairos/infra/keys.py
  - NEW src/kairos/infra/lock.py
  - src/kairos/infra/redis.py
  - src/kairos/llm/redis_cache.py
  - src/kairos/api/redis_limiter.py
  - src/kairos/api/idempotency.py
  - src/kairos/api/main.py
  - NEW tests/unit/test_keys.py
  - NEW tests/service/test_redis_lock.py
tests:
  - .venv/bin/pytest tests/unit/test_keys.py -q
  - .venv/bin/pytest -m service tests/service/test_redis_lock.py -q
verify:
  - .venv/bin/pytest tests/unit/test_keys.py -q
  - .venv/bin/pytest -m service tests/service/test_redis_lock.py -q
---

# P1-02 - Shared Redis layer: one client, key policy, job locks

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: PDF P1#2

## Why
Cache, limiter and idempotency each use Redis. They need one client module, one key naming policy, health reporting and a job-lock helper.

## Current state (checked 2026-11-22)
- `src/kairos/infra/redis.py` is created by P0-03 (check it exists).
- Keys are named inside each module.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls src/kairos/infra/
grep -rn 'kairos:' src | head
```

## Goal
Single key builder (`kairos:{tenant}:{area}:{version}:...`), shared pool with timeouts and retry, `/readyz` shows Redis state as informational, and `RedisLock` (SET NX PX + token + Lua release) for job locks.

## Steps (do them in order)
1. Add `keys.py` and `lock.py` in `src/kairos/infra/` (NEW). Move key building from the three modules to it.
2. Add Redis check to `/readyz` response body (`redis: ok|down|disabled`). Readiness stays true when Redis is disabled or down (fail-open policy documented).
3. Tests: key format, lock mutual exclusion, lock expiry, safe release (wrong token cannot release).

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_keys.py -q`: key format includes tenant and version.
- `.venv/bin/pytest -m service tests/service/test_redis_lock.py -q`: mutual exclusion, expiry, wrong-token release is refused.

## Verify
`taskctl verify P1-02` runs `make check` first, then every command in the front matter `verify:` list.


**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- One key builder used by all three modules.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

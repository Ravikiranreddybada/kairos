---
id: P0-05
title: Redis-backed rate limiter per key and tenant
priority: P0
phase: 1
source: PDF P0#5; MD §2
status: TODO
depends_on: [P0-03]
effort: 1d
adr: none
allowed:
  - src/kairos/api/security.py
  - NEW src/kairos/api/redis_limiter.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - NEW tests/unit/test_limiter_contract.py
  - NEW tests/service/test_redis_limiter.py
tests:
  - .venv/bin/pytest tests/unit/test_limiter_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_redis_limiter.py -q
verify:
  - .venv/bin/pytest tests/unit/test_limiter_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_redis_limiter.py -q
  - grep -q 'limiter_backend' src/kairos/config.py
---

# P0-05 - Redis-backed rate limiter per key and tenant

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 1d · Audit source: PDF P0#5; MD §2

## Why
Each replica has its own token bucket. With N replicas the real limit is N times the configured one.

## Current state (checked 2026-11-22)
- `src/kairos/api/security.py:18` `class TokenBucket` keeps `_state` in a dict with a lock. Header comment at `:1-6` says to move it to Redis.
- `security.py:40-47` `require_api_key` calls `request.app.state.limiter.allow(kid, cost)`; agent routes cost 5.0.
- `api/main.py:~54` creates `TokenBucket(rate_limit_per_min)` in `lifespan`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 18,38p src/kairos/api/security.py
grep -n 'limiter' src/kairos/api/main.py src/kairos/api/security.py
```

## Goal
A `Limiter` Protocol with the in-memory `TokenBucket` as default and a `RedisTokenBucket` (atomic Lua script) that is global across replicas. Key is `tenant:key_id` once P0-15 lands (use `key_id` now). `Retry-After` stays correct.

## Steps (do them in order)
1. Define `Limiter` Protocol (`allow(key, cost) -> (bool, retry_after)`). `TokenBucket` already fits.
2. Add NEW `src/kairos/api/redis_limiter.py` with a Lua token-bucket script (single round trip, atomic). Use the Redis client factory from P0-03.
3. Add `Settings.limiter_backend: Literal['memory','redis']`. Build in `lifespan`. If Redis fails: fail OPEN with a warning and a metric, unless `Settings.limiter_fail_closed=True`.
4. Tests: two limiter instances sharing Redis share one budget; refill over time (use a fake clock or short rates); cost weighting; fail-open and fail-closed modes.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not log raw API keys (use `key_id`).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_limiter_contract.py -q`: contract on the in-memory limiter (cost, refill, retry-after).
- `.venv/bin/pytest -m service tests/service/test_redis_limiter.py -q`: two limiter instances share one global budget on Redis; fail-open/closed.

## Verify
`taskctl verify P0-05` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'limiter_backend' src/kairos/config.py`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Global limit proven with two instances on one Redis.
- 429 and Retry-After unchanged for default backend.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

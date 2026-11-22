---
id: P0-03
title: Shared semantic cache (Redis, TTL, versioned keys)
priority: P0
phase: 1
source: PDF P0#3, P1#2; MD §2
status: DONE
depends_on: [P0-17]
effort: 2d
adr: none
allowed:
  - src/kairos/llm/cache.py
  - NEW src/kairos/llm/redis_cache.py
  - NEW src/kairos/infra/__init__.py
  - NEW src/kairos/infra/redis.py
  - src/kairos/bootstrap.py
  - src/kairos/config.py
  - pyproject.toml
  - uv.lock
  - NEW tests/unit/test_cache_contract.py
  - NEW tests/service/test_redis_cache.py
tests:
  - .venv/bin/pytest tests/unit/test_cache_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_redis_cache.py -q
verify:
  - .venv/bin/pytest tests/unit/test_cache_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_redis_cache.py -q
  - grep -q 'redis_url' src/kairos/config.py
---

# P0-03 - Shared semantic cache (Redis, TTL, versioned keys)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 2d · Audit source: PDF P0#3, P1#2; MD §2

## Why
The cache is a Python list. It is lost on restart, not shared between replicas, and each lookup scans up to 2000 items.

## Current state (checked 2026-11-22)
- `src/kairos/llm/cache.py:52` `class SemanticCache`; `:58` `self._items: list[_Entry]`; `:53` `max_items=2000`; `:66` linear scan in `get`; `:83-84` append and trim in `put`.
- Entries are keyed by `data_version` and `scope` (preferences). Invalidation on a new model works today because `data_version` is part of the match.
- `bootstrap.py` builds `SemanticCache(embedder, threshold)`. `Copilot` calls `cache.get/put`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 36,85p src/kairos/llm/cache.py
grep -n 'cache' src/kairos/bootstrap.py src/kairos/agent/graph.py | head
```

## Goal
Cache has a Protocol. In-memory stays default. A Redis implementation stores entries with TTL and keys that include `data_version` and `scope`. A new champion model makes old entries unreachable. Lookup is bounded (not a full scan).

## Steps (do them in order)
1. Create `CacheBackend` Protocol in `src/kairos/llm/cache.py` (`get`, `put`). Keep `SemanticCache` behaviour for the in-memory backend.
2. Create NEW `src/kairos/llm/redis_cache.py`. Key: `kairos:cache:v1:{data_version}:{scope_hash}:{question_hash}`. Store the embedding and payload. Use TTL (`ttl_s` from settings). Bound the scan: per `(data_version, scope)` set capped to N entries.
3. Create a shared Redis client factory NEW `src/kairos/infra/redis.py` (used again by P0-05, P0-13). Settings: `redis_url`, `cache_backend: Literal['memory','redis']`.
4. Wire in `bootstrap.build()` only. If Redis is down, `get` returns a miss and `put` is a no-op. Log a warning. Never fail the request.
5. Tests: contract test for both backends (hit, miss, TTL expiry, version change = miss, scope change = miss, entity mismatch = miss as today). Redis test is a service test.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not cache ungrounded answers (invariant 6).
- Do not store raw PII (invariant: redact before cache).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_cache_contract.py -q`: contract on the in-memory backend, incl. data_version invalidation.
- `.venv/bin/pytest -m service tests/service/test_redis_cache.py -q`: same contract on Redis + restart survival + Redis-down returns a miss.

## Verify
`taskctl verify P0-03` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'redis_url' src/kairos/config.py`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Cache survives a process restart with Redis.
- Redis outage never breaks `/v1/agent/chat`.
- `make check` green offline.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

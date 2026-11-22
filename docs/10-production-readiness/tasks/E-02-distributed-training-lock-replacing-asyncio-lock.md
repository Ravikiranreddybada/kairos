---
id: E-02
title: Distributed training lock replacing asyncio.Lock
priority: P1
phase: 2
source: MD §3 (extra)
status: TODO
depends_on: [P0-01]
effort: 1.5d
adr: none
allowed:
  - NEW src/kairos/ops/__init__.py
  - NEW src/kairos/ops/locks.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - NEW tests/unit/test_train_lock.py
  - NEW tests/service/test_pg_lock.py
tests:
  - .venv/bin/pytest tests/unit/test_train_lock.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_lock.py -q
verify:
  - .venv/bin/pytest tests/unit/test_train_lock.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_lock.py -q
---

# E-02 - Distributed training lock replacing asyncio.Lock

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: MD §3 (extra)

## Why
`asyncio.Lock` is per process and is released in a background callback. A crash can leave it stuck; two replicas can train at once.

## Current state (checked 2026-11-22)
- `api/main.py:54` `app.state.training = asyncio.Lock()`; `:262-279` takes it in the request and releases in `job()`. `:282-296` rollback uses it too.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 262,296p src/kairos/api/main.py
```

## Goal
A `TrainLock` with expiry: Postgres advisory lock (`pg_try_advisory_lock`) or Redis lock (P1-02), in-process lock as default. Lock has a TTL and a heartbeat. A crashed holder frees the lock automatically. Rollback and train exclude each other.

## Steps (do them in order)
1. Add NEW `src/kairos/ops/locks.py` with the three implementations.
2. Use it in both admin routes.
3. Tests: second acquire fails; expired lock can be taken; release only by holder; train and rollback exclude each other.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_train_lock.py -q`: in-process lock: exclusion, TTL, holder-only release.
- `.venv/bin/pytest -m service tests/service/test_pg_lock.py -q`: two connections: only one holds the advisory lock.

## Verify
`taskctl verify E-02` runs `make check` first, then every command in the front matter `verify:` list.


**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

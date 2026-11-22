---
id: P0-02
title: Move all state off the local disk (ledger, memory, models)
priority: P0
phase: 1
source: PDF P0#2; MD §1, §2
status: DONE
depends_on: [P0-01]
effort: 4d
adr: required: shared state stores
allowed:
  - src/kairos/decisions/ledger.py
  - src/kairos/agent/memory.py
  - src/kairos/forecasting/registry.py
  - src/kairos/forecasting/service.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/bootstrap.py
  - src/kairos/config.py
  - pyproject.toml
  - uv.lock
  - NEW src/kairos/data/stores.py
  - NEW src/kairos/decisions/pg_ledger.py
  - NEW src/kairos/agent/pg_memory.py
  - NEW src/kairos/forecasting/s3_store.py
  - NEW tests/unit/test_store_contracts.py
  - NEW tests/service/test_pg_ledger.py
  - NEW tests/service/test_s3_registry.py
  - migrations/versions/*.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_store_contracts.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_ledger.py -q
  - .venv/bin/pytest -m service tests/service/test_s3_registry.py -q
verify:
  - .venv/bin/pytest tests/unit/test_store_contracts.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_ledger.py -q
  - .venv/bin/pytest -m service tests/service/test_s3_registry.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -rn 'sqlite3' src/kairos/decisions/pg_ledger.py src/kairos/agent/pg_memory.py | wc -l | grep -q '^ *0$'
---

# P0-02 - Move all state off the local disk (ledger, memory, models)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 4d · Audit source: PDF P0#2; MD §1, §2

## Why
The decision ledger and agent memory are SQLite files. The model registry is a local folder. A second replica or a redeploy loses or splits this state. The hash chain forks if two replicas append.

## Current state (checked 2026-11-22)
- `src/kairos/decisions/ledger.py:51` `DecisionLedger` uses `sqlite3` with `check_same_thread=False` (`:55`) and a `threading.Lock` (`:57`). Hash chain: `_append` at `:74-82` reads the last hash then inserts. Two writers can read the same `prev`.
- `src/kairos/agent/memory.py:25` `Memory` is SQLite (`:29`) with a lock (`:30`).
- `src/kairos/forecasting/registry.py:44` `Registry(root: Path)` writes runs to local disk. `ForecastService.__init__` (`service.py:~73`) builds `Registry(settings.registry_dir)`. `pipeline.py:118` does the same.
- `src/kairos/bootstrap.py:44,48` build the ledger and memory with paths from `Settings`. In `env == 'test'` they use `:memory:`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'sqlite3\|Lock' src/kairos/decisions/ledger.py src/kairos/agent/memory.py
grep -n 'class Registry' -A8 src/kairos/forecasting/registry.py
grep -n 'Registry(' -r src
```

## Goal
Three seams with SQLite/local-disk defaults and shared-store implementations. `LedgerStore` and `MemoryStore` get Postgres implementations. `ArtifactStore` gets an S3-compatible implementation. Chain append is safe under concurrent writers.

## Steps (do them in order)
1. Write ADR for shared state stores. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Define Protocols: `LedgerStore`, `MemoryStore` (new file `src/kairos/data/stores.py`) and `ArtifactStore` (in `registry.py` or new file). Keep today's classes as the default implementations. Public method names do not change.
3. Add Postgres implementations in NEW `src/kairos/decisions/pg_ledger.py` and `src/kairos/agent/pg_memory.py`. Chain append runs in a `SERIALIZABLE` transaction (or uses `pg_advisory_xact_lock`). Retry on serialisation failure.
4. Add `S3ArtifactStore` in NEW `src/kairos/forecasting/s3_store.py` (boto3, optional extra `prod`). `Registry` takes an `ArtifactStore`. Local-disk store stays the default. Run IDs and manifests stay immutable.
5. Add settings: `ledger_backend`, `memory_backend`, `artifact_backend` (`local|postgres|s3`). Wire in `bootstrap.build()` and in `ForecastService`/`pipeline.train` through one factory. No other module reads these settings directly.
6. Add migrations for ledger and memory tables (P0-17 baseline already holds them; add a revision only if columns change).
7. Write contract tests run on both implementations: propose/approve/outcome flow, `verify_chain()` stays valid, four-eyes rule holds.
8. Write a Postgres test with two threads appending at once. `verify_chain()` must report valid and the sequence has no fork.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not change the hash formula in `ledger._append` (existing chains must still verify).
- Do not let any tool write to the ledger (invariant 4).
- Do not make boto3 or psycopg core dependencies.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_store_contracts.py -q`: ledger, memory and registry contracts on local implementations.
- `.venv/bin/pytest -m service tests/service/test_pg_ledger.py -q`: contracts on Postgres + concurrent append keeps one valid chain.
- `.venv/bin/pytest -m service tests/service/test_s3_registry.py -q`: registry save/promote/rollback on MinIO.

## Verify
`taskctl verify P0-02` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -rn 'sqlite3' src/kairos/decisions/pg_ledger.py src/kairos/agent/pg_memory.py | wc -l | grep -q '^ *0$'`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- All three stores pass the same contract on default and shared implementations.
- Concurrent-append test proves one valid chain.
- `make check` green offline.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

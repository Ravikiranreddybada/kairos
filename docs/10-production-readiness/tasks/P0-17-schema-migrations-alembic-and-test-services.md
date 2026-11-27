---
id: P0-17
title: Schema migrations (Alembic) and test services
priority: P0
phase: 1
source: PDF P0#17; MD §1
status: DONE
depends_on: []
effort: 2d
adr: required: optional production backends and migrations
allowed:
  - pyproject.toml
  - uv.lock
  - Makefile
  - src/kairos/config.py
  - tests/conftest.py
  - NEW alembic.ini
  - NEW migrations/env.py
  - NEW migrations/script.py.mako
  - NEW migrations/versions/0001_baseline.py
  - NEW docker-compose.test.yml
  - NEW tests/service/conftest.py
  - NEW tests/service/test_migrations.py
  - NEW tests/unit/test_config_pg.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest -m service tests/service/test_migrations.py -q
  - .venv/bin/pytest tests/unit/test_config_pg.py -q
verify:
  - .venv/bin/pytest -m service tests/service/test_migrations.py -q
  - .venv/bin/pytest tests/unit/test_config_pg.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -q "'service'\|service:" pyproject.toml
  - grep -q 'service' tests/conftest.py
  - .venv/bin/pytest tests/service -q -m "not slow" >/dev/null 2>&1; test $? -eq 5
  - grep -q 'postgres' docker-compose.test.yml
  - .venv/bin/pytest -q --collect-only -m 'not service' | tail -1
---

# P0-17 - Schema migrations (Alembic) and test services

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 2d · Audit source: PDF P0#17; MD §1

## Why
Tables are created in code with CREATE OR REPLACE. One column change can destroy data. Every later task (Postgres, tenancy, ledger) needs versioned, reversible schema changes. This task also adds the Docker test services all service-backed tests use.

## Current state (checked 2026-11-22)
- `src/kairos/data/warehouse.py:68-69` loads tables with `CREATE OR REPLACE TABLE`. No migration tool exists.
- `src/kairos/forecasting/pipeline.py:296-304` `_publish` creates `fact_forecast` and `fact_forecast_hierarchy` the same way.
- `src/kairos/decisions/ledger.py:55-70` and `src/kairos/agent/memory.py:29` create SQLite tables inline.
- No `alembic.ini`, no `migrations/` directory, no `docker-compose.test.yml`. `pyproject.toml` has no `service` pytest marker.
- Baseline `make check` is green (105 tests, eval gate pass).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls alembic.ini migrations docker-compose.test.yml 2>&1 | head -3
grep -n 'CREATE OR REPLACE' -r src | head
grep -n 'markers' -A3 pyproject.toml
```

## Goal
Alembic is set up for the PostgreSQL schema (warehouse tables, ledger, memory, later tenants). A baseline migration creates every table that exists today. `docker-compose.test.yml` starts Postgres, Redis and MinIO for service tests. Default tests stay offline.

## Steps (do them in order)
1. Write ADR: Postgres, Redis and S3 are OPTIONAL backends behind the existing seams. DuckDB, SQLite and in-memory stay the default. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add `alembic`, `psycopg[binary]` and `sqlalchemy` to a NEW optional extra `prod` in `pyproject.toml`. Do not add them to core dependencies.
3. Register pytest markers `service` in `pyproject.toml` (keep `addopts` as it is; a `-m` in `addopts` is overridden by any `-m` on the command line, such as `-m "not slow"`). Add a `pytest_collection_modifyitems` hook in `tests/conftest.py` that DESELECTS items marked `service` unless the marker expression (`config.option.markexpr`) contains `service`. Deselect, never skip.
4. Add `src/kairos/config.py` settings: `pg_dsn: str | None = None`. Read it only through `Settings`.
5. Create `alembic.ini` and `migrations/env.py` (reads `Settings.pg_dsn`). Create baseline revision `0001_baseline.py` for all tables listed in `warehouse.TABLES`, `fact_forecast`, `fact_forecast_hierarchy`, the ledger tables and the memory tables. Include `downgrade()`.
6. Create `docker-compose.test.yml` with postgres:16, redis:7 and minio. Pin image tags. Add Makefile targets `services-up`, `services-down`, `migrate`.
7. Create `tests/service/conftest.py`. A `pg_dsn` fixture reads `KAIROS_TEST_PG_URL`. If it is unset the fixture calls `pytest.fail` with a clear message. It must NOT skip.
8. Write `tests/service/test_migrations.py`: upgrade to head, check every baseline table exists, downgrade to base, check tables are gone, upgrade again.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not make Postgres a core dependency.
- Do not write a migration that drops user data in `upgrade()`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest -m service tests/service/test_migrations.py -q`: up/down/up cycle on a real Postgres. Fails now: file does not exist.
- `.venv/bin/pytest tests/unit/test_config_pg.py -q`: `Settings().pg_dsn` defaults to None and reads `KAIROS_PG_DSN`.

## Verify
`taskctl verify P0-17` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -q "'service'\|service:" pyproject.toml`, `grep -q 'service' tests/conftest.py`, `.venv/bin/pytest tests/service -q -m "not slow" >/dev/null 2>&1; test $? -eq 5`, `grep -q 'postgres' docker-compose.test.yml`, `.venv/bin/pytest -q --collect-only -m 'not service' | tail -1`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Alembic upgrade and downgrade pass on real Postgres (`-m service`).
- `make check` is still green and needs no service.
- ADR exists and README index lists it.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
Red check ok: the new tests fail before the change. Now write the code.
VERIFY PASSED -> docs/10-production-readiness/evidence/P0-17.evidence.json
AUDIT ok: 66 tasks checked
```

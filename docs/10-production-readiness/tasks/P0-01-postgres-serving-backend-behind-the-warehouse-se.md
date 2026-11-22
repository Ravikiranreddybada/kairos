---
id: P0-01
title: Postgres serving backend behind the Warehouse seam
priority: P0
phase: 1
source: PDF P0#1, P1#1; MD §1
status: DONE
depends_on: [P0-17]
effort: 3d
adr: required: Postgres serving backend
allowed:
  - src/kairos/data/warehouse.py
  - NEW src/kairos/data/protocol.py
  - NEW src/kairos/data/pg_warehouse.py
  - src/kairos/bootstrap.py
  - src/kairos/config.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/cli.py
  - pyproject.toml
  - uv.lock
  - Makefile
  - tests/conftest.py
  - NEW tests/unit/test_warehouse_contract.py
  - NEW tests/service/test_pg_warehouse.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_warehouse_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_warehouse.py -q
verify:
  - .venv/bin/pytest tests/unit/test_warehouse_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_warehouse.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -q 'publish_forecasts' src/kairos/forecasting/pipeline.py
  - ! grep -n 'wh\.cursor' src/kairos/forecasting/pipeline.py
  - grep -q 'external_access\|enable_external_access' src/kairos/data/warehouse.py
---

# P0-01 - Postgres serving backend behind the Warehouse seam

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 3d · Audit source: PDF P0#1, P1#1; MD §1

## Why
DuckDB is one file with one writer and a `threading.Lock`. The K8s manifest runs 2-10 replicas. Many replicas cannot share one DuckDB file. This blocks all horizontal scaling.

## Current state (checked 2026-11-22)
- `src/kairos/data/warehouse.py:48` `class Warehouse` holds ONE DuckDB connection. `:58` one `threading.Lock` serialises every read and write.
- Public API used by callers: `query`, `sales`, `table`, `load`, `cursor`, `close`. `cursor()` is used outside the class only in `src/kairos/forecasting/pipeline.py:296` (`_publish`).
- `src/kairos/bootstrap.py:50` builds `Warehouse(settings.warehouse_path)`. It is the only place that wires it (CLAUDE.md rule).
- Text-to-SQL runs through `agent/sql_guard.py:56 guard` then `Warehouse.query` with `SANDBOX_CONFIG` (`warehouse.py:~27`: external access off, config locked). ADR-0015 depends on this.
- `infra/k8s/kairos.yaml` mounts one PVC at `/data` into every replica.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'class Warehouse\|threading.Lock\|def ' src/kairos/data/warehouse.py
grep -rn 'wh\.cursor\|\.cursor(' src | grep -v warehouse.py
grep -rn 'Warehouse(' src tests | head
```

## Goal
`Warehouse` becomes a Protocol with two implementations. DuckDB stays default. A new `PgWarehouse` is opt-in with `KAIROS_WAREHOUSE_BACKEND=postgres` and `KAIROS_PG_DSN`. Serving reads use Postgres connection pooling (no global lock). There is ONE writer path: the train job. The text-to-SQL tool keeps running on a read-only, sandboxed DuckDB snapshot, never on Postgres.

## Steps (do them in order)
1. Write ADR for the Postgres serving backend. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Create `src/kairos/data/protocol.py` with `class WarehouseProtocol(Protocol)`: `query`, `sales`, `table`, `load`, `publish_forecasts`, `close`. Add `publish_forecasts(bottom, coherent)` so `_publish` no longer needs `cursor()`.
3. Make the DuckDB `Warehouse` implement it. Move the body of `pipeline._publish` into `Warehouse.publish_forecasts`. `pipeline._publish` stays the ONLY caller (invariant 3).
4. Create `src/kairos/data/pg_warehouse.py`: `PgWarehouse` with a psycopg connection pool. Use parameterised SQL. Replace both forecast tables in ONE transaction (`DELETE`+`INSERT` or table swap). Readers see old or new, never half.
5. Add `Settings.warehouse_backend: Literal['duckdb','postgres'] = 'duckdb'`. Wire in `bootstrap.build()` only.
6. For the SQL tool in postgres mode: export the served tables to a read-only DuckDB file after each publish. `ToolContext.wh` for text-to-SQL points to that snapshot.
7. Write one contract test class run against both backends (`tests/unit/test_warehouse_contract.py` for DuckDB, `tests/service/test_pg_warehouse.py` for Postgres).
8. Add a concurrency test: 8 threads read while one thread publishes. No reader ever sees an empty or half table.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not enable DuckDB external access. Do not let the SQL tool connect to Postgres.
- Do not add a second writer of `fact_forecast`.
- Do not change query results for the DuckDB backend.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_warehouse_contract.py -q`: contract for the DuckDB backend, including `publish_forecasts` atomicity.
- `.venv/bin/pytest -m service tests/service/test_pg_warehouse.py -q`: same contract on Postgres + 8-reader/1-writer concurrency test.

## Verify
`taskctl verify P0-01` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -q 'publish_forecasts' src/kairos/forecasting/pipeline.py`, `! grep -n 'wh\.cursor' src/kairos/forecasting/pipeline.py`, `grep -q 'external_access\|enable_external_access' src/kairos/data/warehouse.py`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Both backends pass the same contract tests.
- No `cursor()` call remains outside the DuckDB class.
- `make check` green, offline.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

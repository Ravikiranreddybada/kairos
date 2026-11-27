---
id: P0-15
title: Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas
priority: P0
phase: 1
source: PDF P0#15
status: BLOCKED
depends_on: [P0-01, P0-06, P0-17]
effort: 5d
adr: required: tenancy model
allowed:
  - src/kairos/**/*.py
  - migrations/versions/*.py
  - NEW tests/service/test_tenant_isolation.py
  - NEW tests/integration/test_tenant_isolation_offline.py
  - tests/conftest.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/integration/test_tenant_isolation_offline.py -q
  - .venv/bin/pytest -m service tests/service/test_tenant_isolation.py -q
verify:
  - .venv/bin/pytest tests/integration/test_tenant_isolation_offline.py -q
  - .venv/bin/pytest -m service tests/service/test_tenant_isolation.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -rq 'tenant_id' src/kairos
  - grep -rq 'ROW LEVEL SECURITY\|ENABLE ROW LEVEL' migrations
---

# P0-15 - Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 5d · Audit source: PDF P0#15

## Why
One global dataset and ledger. A second customer would see the first customer's data.

## Current state (checked 2026-11-22)
- Tables in `warehouse.py:~34-45` (`dim_store`, `dim_sku`, `dim_supplier`, `fact_sales`, `fact_inventory`) have no tenant column.
- `fact_forecast`, `fact_forecast_hierarchy` (pipeline.py) and ledger tables have no tenant column.
- Memory is keyed by `session_id` only (`agent/memory.py`). The registry holds one champion for all data.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'store_id' src/kairos/data/warehouse.py | head -5
grep -n 'CREATE TABLE' -A3 src/kairos/decisions/ledger.py | head -20
```

## Goal
Every Postgres table has `tenant_id`. Postgres Row-Level Security policies use `current_setting('kairos.tenant_id')`. Every request sets the tenant from the authenticated principal (P0-06). One champion model per tenant in the registry. Rate limits and LLM budgets are per tenant. A cross-tenant leak test proves tenant A never reads tenant B data through REST, tools, the SQL tool, cache, memory or the ledger. DuckDB mode uses a default tenant `default` and behaves as today.

## Steps (do them in order)
1. Write ADR for the tenancy model. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add migrations: `tenant_id` on all tables + RLS policies + `tenants` table. Backfill existing rows with `default`.
3. Carry `tenant_id` in a `RequestContext`. Per-request values go through `Copilot._session_ctx` (ADR-0016). NEVER mutate shared `ToolContext`.
4. Scope cache keys, memory keys, limiter keys and registry paths by tenant.
5. Add per-tenant quota settings and enforcement (requests per minute, LLM USD per day).
6. Write `tests/service/test_tenant_isolation.py` (NEW): two tenants, every read path, every write path, SQL tool, cache, memory, ledger. Add an `tests/integration/test_tenant_isolation_offline.py` (NEW) for the in-process default.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not rely on application code alone for isolation in Postgres: RLS must enforce it.
- Do not mutate the shared `ToolContext`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_tenant_isolation_offline.py -q`: two tenants in-process: no leak via API, tools, cache, memory, ledger.
- `.venv/bin/pytest -m service tests/service/test_tenant_isolation.py -q`: same on Postgres with RLS; a query without tenant setting returns zero rows.

## Verify
`taskctl verify P0-15` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -rq 'tenant_id' src/kairos`, `grep -rq 'ROW LEVEL SECURITY\|ENABLE ROW LEVEL' migrations`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Leak tests pass on both modes.
- RLS enabled on every tenant table (list them in the evidence).
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

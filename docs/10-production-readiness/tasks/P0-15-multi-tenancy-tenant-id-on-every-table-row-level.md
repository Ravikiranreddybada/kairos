---
id: P0-15
title: Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas
priority: P0
phase: 1
source: PDF P0#15
status: TODO
depends_on: [P0-01, P0-06, P0-17]
adr: required: tenancy model
files:
  - src/kairos/**/*.py
  - migrations/versions/*.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
---

# P0-15 - Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas

> Priority P0 · Phase 1 · Source: PDF P0#15  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
One global dataset and ledger. A second customer would see the first customer's data.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- Tables in `warehouse.py:~34-45` (`dim_store`, `dim_sku`, `dim_supplier`, `fact_sales`, `fact_inventory`) have no tenant column.
- `fact_forecast`, `fact_forecast_hierarchy` (pipeline.py) and ledger tables have no tenant column.
- Memory is keyed by `session_id` only (`agent/memory.py`). The registry holds one champion for all data.

## Goal
Every Postgres table has `tenant_id`. Postgres Row-Level Security policies use `current_setting('kairos.tenant_id')`. Every request sets the tenant from the authenticated principal (P0-06). One champion model per tenant in the registry. Rate limits and LLM budgets are per tenant. Tenant A never reads tenant B data through REST, tools, the SQL tool, cache, memory or the ledger. DuckDB mode uses a default tenant `default` and behaves as today.

## Build steps
1. Write the ADR for the tenancy model. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add migrations: `tenant_id` on all tables + RLS policies + `tenants` table. Backfill existing rows with `default`.
3. Carry `tenant_id` in a `RequestContext`. Per-request values go through `Copilot._session_ctx` (ADR-0016). NEVER mutate shared `ToolContext`.
4. Scope cache keys, memory keys, limiter keys and registry paths by tenant.
5. Add per-tenant quota settings and enforcement (requests per minute, LLM USD per day).

## Constraints
- Do not rely on application code alone for isolation in Postgres: RLS must enforce it.
- Do not mutate the shared `ToolContext`.

## Done when
- `tenant_id` and RLS policies are in a migration for every tenant table (list them in the task Notes).
- Tenant flows from the principal into cache, memory, limiter, registry and ledger keys.
- Tenancy ADR written.

## Deferred (not required to finish this task)
- Cross-tenant leak tests, offline and on Postgres. **Run these before a second real tenant uses the system.**

## Notes
_Decisions taken, files touched, anything NOT RUN._

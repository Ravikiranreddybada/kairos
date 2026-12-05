# ADR-0029: Tenancy model

**Status:** Accepted

## Context

One global dataset, ledger, memory and champion model. A second customer would see the first
customer's data. Isolation must hold in REST, the tools, LLM-written SQL, the cache, memory,
the ledger and the model registry, and in Postgres it must not depend on application code alone.

## Decision

**Identity.** The tenant comes from the authenticated principal (database key or OIDC claim,
ADR-0027), never from the request. Environment keys, the CLI and MCP act for
`Settings.tenant_id` (`default`). A tenant id is validated strictly
(`[a-z0-9][a-z0-9_-]{0,62}`), because it reaches file paths, object prefixes, Redis keys and a
database setting (`kairos/tenancy.py`).

**One `System` per tenant.** `bootstrap.TenantSystems` lazily builds a warehouse, registry,
forecast service, ledger, memory, tool context and copilot for each tenant, up to
`max_tenants` per process. The LLM client, document index, embedder and answer cache are
shared; cache entries are scoped by tenant. Every `/v1` route receives its `System` from an auth
dependency, so a handler cannot reach data without a tenant. The shared `ToolContext` is still
never mutated (ADR-0016): each tenant has its own.

**Postgres.** Every tenant table has `tenant_id` with forced row-level security reading
`current_setting('kairos.tenant_id')`, set transaction-locally on pooled connections. A role
that bypasses row-level security (superuser or `BYPASSRLS`) is refused in prod and for any
tenant other than `default`. `api_keys` and `tenants` have no policy: a key is looked up before
its tenant is known.

**Local backends.** `default` keeps the original layout under `data_dir`. Other tenants live in
`data_dir/tenants/<id>/`: separate DuckDB, SQLite and registry files. With S3, other tenants use
the prefix `tenants/<id>/`. Each tenant has its own champion and its own ledger hash chain.

**LLM-written SQL** runs only against the tenant's own DuckDB file (in Postgres mode, a
per-tenant snapshot). It never reaches Postgres.

**Quotas.** `tenant_quotas` sets requests per minute (a bucket shared by the tenant's keys, on
top of the per-key bucket) and LLM USD per UTC day (on top of the global cap).

The tenant tables are: `dim_store`, `dim_sku`, `dim_supplier`, `fact_sales`, `fact_inventory`,
`fact_forecast`, `fact_forecast_hierarchy`, `proposals`, `audit`, `turns`, `prefs`
(migration 0003), `idempotency_keys` (0004), `ingest_runs` and `quarantine` (0005).

## Consequences

- A missing tenant setting shows no rows and rejects writes, so a forgotten filter fails closed.
- Memory and process cost grow with active tenants; `max_tenants` bounds it (503 beyond it).
- Operators must run the API with a non-superuser role and migrations with the owning role.
- Backups need a separate `BYPASSRLS` read-only role, or `pg_dump` fails.
- A tenant exists as soon as an authenticated principal names it; there is no registration gate.
  Issuing keys and OIDC claims is therefore the control point.
- Downgrading migration 0003 is refused while other tenants have rows.
- Metrics carry no tenant labels (cardinality, and `/metrics` is unauthenticated).
- The repository has no cross-tenant leak tests yet. Add them, offline and on Postgres, before a
  second real tenant uses the system.

## Alternatives

- A database or schema per tenant: stronger separation, much more operational work and
  migration fan-out for this stage.
- Tenant filters only in application queries: one missed `WHERE` leaks data.
- One shared `System` with a tenant argument threaded through every call: every new method
  would be a new chance to forget it.

# Runbook: tenants, database roles and quotas

Design: [ADR-0029](../05-decisions/0029-tenancy-model.md).

## How a request gets its tenant

| Caller | Tenant |
|---|---|
| Database API key | The key's `tenant_id` |
| OIDC token | The tenant claim of the verified token |
| Environment API key (dev only), CLI, MCP | `KAIROS_TENANT_ID` (`default`); CLI and MCP accept `--tenant` |

A tenant id is 1-63 characters of `a-z`, `0-9`, `_` or `-`, starting with a letter or digit.
Anything else gets 403. Creating a key or token for a new id creates that tenant, so control who
can do it.

## Postgres roles

Run migrations as the owner. Run the application as a role **without** `SUPERUSER` and
`BYPASSRLS`; Kairos refuses such a role in prod and for any tenant except `default`.

```sql
-- run as the owner, so the default privileges cover tables from later migrations
CREATE ROLE kairos_app LOGIN PASSWORD :'app_password';
GRANT USAGE ON SCHEMA public TO kairos_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO kairos_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO kairos_app;
-- The audit chain is append-only for the application role (run after the migrations create the table).
REVOKE UPDATE, DELETE, TRUNCATE ON audit FROM kairos_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO kairos_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO kairos_app;

-- backups only (see backup-restore.md): reads every tenant, writes nothing
CREATE ROLE kairos_backup LOGIN BYPASSRLS PASSWORD :'backup_password';
GRANT USAGE ON SCHEMA public TO kairos_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO kairos_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO kairos_backup;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO kairos_backup;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO kairos_backup;
```

```bash
KAIROS_PG_DSN='postgresql+psycopg://OWNER:...@host/kairos?sslmode=verify-full' alembic upgrade head
kairos doctor        # with the application DSN: postgres.role and postgres.rls must pass
```

Migration `0003_tenancy` backfills existing rows to `default`. Its downgrade is refused while any
other tenant has rows.

## Add a tenant

Over HTTP, only an admin of the process's own tenant (`KAIROS_TENANT_ID`) may call
`POST /v1/admin/tenants` or dry-run ingest for another tenant. Other admins get 403, and see only
their own tenant's jobs.

```bash
kairos keys create --tenant acme --scope read --scope plan          # planner key
kairos keys create --tenant acme --scope read --scope approve       # a different person
kairos keys create --tenant acme --scope read --scope admin
kairos --tenant acme ingest csv /data/incoming/acme/                # or: ingest s3 s3://bucket/acme/
kairos --tenant acme train                                          # its own champion
kairos --tenant acme ledger-verify
```

The secret is printed once. With DuckDB, stop the API before `ingest` or `train` on a tenant it
has open (single writer).

## Quotas

```bash
KAIROS_TENANT_QUOTAS='{"acme": {"rate_limit_per_min": 600, "llm_daily_budget_usd": 20}}'
```

* Requests: the tenant bucket is shared by all its keys and applies on top of the per-key limit.
  Agent routes cost 5. Over the limit: 429 with `Retry-After`.
* LLM spend: per UTC day, on top of `KAIROS_LLM_DAILY_BUDGET_USD`. When spent, answers are
  `degraded` (built from tool results).
* With more than one replica set `KAIROS_LIMITER_BACKEND=redis`, so limits and spend are shared.

## Limits to know

* One API process holds at most `KAIROS_MAX_TENANTS` (100) tenant systems; further tenants get 503.
* `/readyz` reports the process's own tenant (`KAIROS_TENANT_ID`) only.
* The training CronJob in `infra/k8s/kairos.yaml` trains that tenant only. Add one job per extra
  tenant (`command: ["kairos", "--tenant", "acme", "train"]`).
* The repository has no cross-tenant leak tests yet. Add them before a second real tenant goes live.

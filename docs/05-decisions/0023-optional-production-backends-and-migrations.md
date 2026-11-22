# ADR-0023: Optional production backends and schema migrations

Status: Accepted · Date: 2026-11-22 · Extends ADR-0003

## Context

DuckDB, SQLite and in-memory stores are one file with one writer. That blocks
horizontal scale. Tables are created in code with `CREATE OR REPLACE`, so a
column change can destroy data.

## Decision

* Postgres, Redis and S3 (MinIO in tests) are **optional** backends behind the
  existing seams. DuckDB, SQLite and in-memory stay the default.
* New extra `prod` (`sqlalchemy`, `alembic`, `psycopg[binary]`). Never core.
* `Settings.pg_dsn` (`KAIROS_PG_DSN`) is the only way to reach Postgres.
* Alembic owns the Postgres schema. Baseline `0001` creates every table that
  exists today and has a working `downgrade()`.
* Service tests carry the `service` marker. They are deselected unless the
  marker expression names `service`. Default `make check` stays offline.
  Missing `KAIROS_TEST_PG_URL` fails the test; it never skips.
* `docker-compose.test.yml` starts pinned Postgres, Redis and MinIO.

## Consequences

* A new column is a new revision, not an edit of old ones.
* CI needs a service job later to run `-m service`.

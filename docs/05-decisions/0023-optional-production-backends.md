# 0023: Optional production backends and versioned migrations

## Context
The default DuckDB, SQLite and local state are convenient offline but cannot supply shared multi-replica state. Schemas need ordered, reviewable changes.

## Decision
Postgres, Redis and S3-compatible storage are optional backends behind existing seams. DuckDB, SQLite and in-memory remain default. Alembic owns PostgreSQL schema revisions; settings select the connection. The baseline creates empty tables, not data. Service tests use isolated Postgres, Redis and MinIO. The default suite deselects service tests.

## Consequences
Optional dependencies and operational services must be installed and configured deliberately. Migrations run before application rollout. Never downgrade a populated production database without a tested backup: baseline downgrade removes its tables and data. Production recovery uses a new forward migration when possible. This baseline is not a data migration from local databases.

## Alternatives
Making all services mandatory would break offline development; mutating schema inline would lose version history and controlled rollout.

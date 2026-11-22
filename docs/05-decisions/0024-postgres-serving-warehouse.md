# ADR-0024: Postgres serving warehouse behind the Warehouse seam

Status: Accepted · Date: 2026-11-22 · Extends ADR-0003, ADR-0015, ADR-0023

## Context

One DuckDB file has one writer and a global lock. Many replicas cannot share it.

## Decision

* `WarehouseProtocol` (`data/protocol.py`): `query`, `sales`, `table`, `load`,
  `publish_forecasts`, `close`. DuckDB `Warehouse` stays the default.
* `PgWarehouse` is opt-in: `KAIROS_WAREHOUSE_BACKEND=postgres` + `KAIROS_PG_DSN`.
  Reads use a psycopg pool, no global lock. Schema comes from Alembic (ADR-0023).
* One writer path: `pipeline._publish` -> `publish_forecasts`. Postgres replaces both
  forecast tables in one transaction; readers see old or new rows.
* The text-to-SQL tool never connects to Postgres. After each write a read-only
  DuckDB snapshot (`sql_snapshot.duckdb`) is exported by atomic rename. The engine keeps
  external access off (ADR-0015).
* Only `bootstrap.open_warehouse` constructs a warehouse.

## Consequences

* A running replica keeps its open snapshot until restart; new files appear on rebuild.
* `ForecastService` is typed for DuckDB `Warehouse`; it uses only the protocol methods.

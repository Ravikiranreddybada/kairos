# ADR-0024: PostgreSQL serving warehouse behind the warehouse protocol

Status: Accepted

## Context

The in-process DuckDB warehouse owns one connection protected by one lock. Multiple API replicas
cannot safely share its local file, while forecast publication must remain atomic and text-to-SQL
must retain DuckDB's locked-down execution environment.

## Decision

Define a structural `WarehouseProtocol` and retain DuckDB as the default implementation. Production
may select a pooled PostgreSQL implementation with `KAIROS_WAREHOUSE_BACKEND=postgres` and
`KAIROS_PG_DSN`. Training replaces both served forecast tables in one PostgreSQL transaction.

PostgreSQL is never exposed to LLM-written SQL. The PostgreSQL implementation mirrors loaded data
and each published forecast into a DuckDB snapshot, and the copilot receives only that sandboxed
DuckDB warehouse. DuckDB external access remains disabled and locked.

## Consequences

- API replicas can perform serving reads through independent pooled PostgreSQL connections.
- Readers observe either the previous or next complete forecast publication.
- Offline and development operation continues to require no external service.
- PostgreSQL deployments operate an additional DuckDB snapshot for grounded SQL tools.
- Snapshot refresh is synchronous with the writer and can add publication latency.

## Alternatives considered

Sharing a DuckDB file across replicas preserves a single-writer bottleneck. Giving the SQL tool
PostgreSQL credentials expands the prompt-injection blast radius. Maintaining two unrelated writer
paths risks serving inconsistent forecast tables.

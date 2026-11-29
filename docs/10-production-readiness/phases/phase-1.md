# Phase 1 - Platform safety

Finish state, API protection, tenancy, ingestion, backups.

To build: 11. Done before this list: 13. Deferred: 0.

Tasks in the same wave can run in parallel if their files do not overlap. Status lives in [STATUS.md](../STATUS.md).
There is no exit gate: the phase is complete when its tasks are DONE, and later tasks may start before that.

| Wave | Task | Title | ADR | Build first |
|---|---|---|---|---|
| 1 | [E-01](../tasks/E-01-dedicated-bounded-executors-async-sse-streaming.md) | Dedicated bounded executors; async SSE streaming | - | - |
| 1 | [E-12](../tasks/E-12-artifact-strategy-stop-baking-data-into-the-imag.md) | Artifact strategy: stop baking data into the image | - | - |
| 1 | [E-14](../tasks/E-14-ledger-concurrent-append-correctness-under-postg.md) | Ledger concurrent-append correctness under Postgres | - | - |
| 1 | [P0-09](../tasks/P0-09-encryption-at-rest-database-buckets-backups.md) | Encryption at rest (database, buckets, backups) | - | - |
| 1 | [P0-11](../tasks/P0-11-explicit-cors-allow-list.md) | Explicit CORS allow-list | - | - |
| 1 | [P0-12](../tasks/P0-12-request-size-limits-body-question-headers.md) | Request size limits (body, question, headers) | - | - |
| 1 | [P0-13](../tasks/P0-13-idempotency-key-for-mutating-post-routes.md) | Idempotency-Key for mutating POST routes | - | - |
| 1 | [P0-14](../tasks/P0-14-llm-circuit-breaker-fallback-tier-budget-caps.md) | LLM circuit breaker, fallback tier, budget caps | - | - |
| 1 | [P0-15](../tasks/P0-15-multi-tenancy-tenant-id-on-every-table-row-level.md) | Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas | yes | - |
| 1 | [P0-16](../tasks/P0-16-real-data-ingestion-connectors-with-contracts-an.md) | Real data ingestion connectors with contracts and quarantine | yes | - |
| 1 | [P0-18](../tasks/P0-18-backups-pitr-tested-restore-rpo-and-rto.md) | Backups, PITR, tested restore, RPO and RTO | - | - |

Already done: E-03, E-05, E-09, P0-01, P0-02, P0-03, P0-04, P0-05, P0-06, P0-07, P0-08, P0-10, P0-17.

# 03 - Target architecture

Rule one: **every production service is an OPTIONAL backend behind a seam.** The default stays DuckDB + SQLite + in-memory.
So the default run, CI and a laptop need no service (ADR-0003, CLAUDE.md testing rules). Production turns the backends on with settings.

## Seams: default vs production

| Seam (Protocol) | Default (offline) | Production backend | Task |
|---|---|---|---|
| `Warehouse` (`data/protocol.py`) | DuckDB file | PostgreSQL (pooled). Text-to-SQL keeps a read-only DuckDB snapshot | P0-01 |
| `LedgerStore` | SQLite | PostgreSQL, chain append under an advisory lock (ADR-0031) | P0-02, E-14 |
| `MemoryStore` | SQLite | PostgreSQL (Redis for hot session state if needed) | P0-02 |
| `ArtifactStore` (model registry) | Local folder | S3-compatible, write-once runs | P0-02, P1-03 |
| `CacheBackend` (semantic cache) | In-memory list | Redis with TTL and versioned keys | P0-03 |
| `Limiter` | In-memory token bucket | Redis Lua token bucket | P0-05 |
| `IdempotencyStore` | In-memory | Redis (or Postgres table) | P0-13 |
| `IndexStore` (RAG) | In-process hybrid index | pgvector + keyword | P1-01 |
| `JobLauncher` | In-process thread | Kubernetes Job | P1-09 |
| `TrainLock` | In-process lock | Postgres advisory lock / Redis lock | E-02 |
| `KeyStore` | Env var keys (dev/test only) | Hashed keys in Postgres + OIDC/JWT | P0-06 |

Wiring happens in ONE place: `bootstrap.build()` (CLAUDE.md rule). No module reads backend settings directly.

## Production picture

```mermaid
flowchart LR
  user[Planner / web app] --> ing[Ingress + TLS + HSTS]
  ing --> api1[API replica 1]
  ing --> api2[API replica N]
  api1 & api2 --> pg[(PostgreSQL + pgvector\nwarehouse, ledger, memory, keys, jobs)]
  api1 & api2 --> rd[(Redis\ncache, limiter, idempotency, locks)]
  api1 & api2 --> s3[(Object store\nmodels, backups)]
  api1 & api2 --> llm[LLM API\nasync + circuit breaker]
  api1 & api2 -.read-only snapshot.-> dk[(DuckDB snapshot\ntext-to-SQL sandbox)]
  job[Train / ingest / drift Jobs] --> pg
  job --> s3
  conn[Connectors: CSV, S3, ERP, WMS] --> job
  api1 & api2 --> otel[OpenTelemetry + Prometheus + Logs]
```

## Security layers (all tasks add up to this)

Network: TLS ingress, NetworkPolicy default-deny (P0-10, P1-07). Transport: HSTS, CORS allow-list, body limits (P0-10..12).
Identity: hashed keys, scopes, expiry, rotation, OIDC (P0-06). Tenant: `tenant_id` + Postgres RLS (P0-15).
Data: encryption at rest and in transit (P0-09), backups (P0-18). LLM: layered injection defence, read-only tools, SQL guard, circuit breaker (P0-07, P0-14; guard fuzzing E-04 is deferred).
Supply chain: lockfile, scans, SBOM, signing (E-09, P1-08). Secrets: manager, rotation (P1-06).

## Assumptions (change them in [QUESTIONS.md](QUESTIONS.md) if wrong)

- Cloud-neutral. Kubernetes is the target (`infra/k8s/`). Render free tier stays a **demo** target only (E-12).
- PostgreSQL 16 with pgvector. Redis 7. S3-compatible object store (MinIO in tests).
- Targets: RPO 15 min and RTO 1 h for the ledger; RPO 24 h for models (P0-18).
- Python 3.12 in images (Dockerfile). The local `.venv` uses Python 3.14.7. Do not use syntax newer than 3.11 (`requires-python >=3.11`).
- Snowflake or BigQuery as the analytics warehouse is out of scope. The `Warehouse` seam allows it later.

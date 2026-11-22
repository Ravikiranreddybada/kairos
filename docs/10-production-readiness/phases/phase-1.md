# Phase 1 - Weeks 1-2: Make it safe to serve real clients (all P0 + prerequisites)

24 tasks. About 54.5 engineer-days. Work top to bottom. A task may start only when every dependency is DONE (`taskctl start` checks this).

Run order = dependency wave, then ID. Tasks in the same wave do not depend on each other. One agent should still do ONE task at a time. Two agents may do two tasks of the same wave, but only on separate branches and only if their `allowed` lists do not overlap.

| Wave | Task | Title | Effort | Depends on |
|---|---|---|---|---|
| 1 | [E-03](../tasks/E-03-log-tool-errors-with-traceback-retry-policy-for-.md) | Log tool errors with traceback; retry policy for transient failures | 1d | - |
| 1 | [E-05](../tasks/E-05-http-contract-tests-auth-rate-limit-errors-safet.md) | HTTP contract tests (auth, rate limit, errors) - safety net first | 2d | - |
| 1 | [E-09](../tasks/E-09-dependency-lockfile-and-reproducible-builds.md) | Dependency lockfile and reproducible builds | 1d | - |
| 1 | [P0-08](../tasks/P0-08-ci-cd-pipeline-build-scan-sign-push-deploy-by-di.md) | CI/CD pipeline: build, scan, sign, push, deploy by digest | 3d | - |
| 1 | [P0-10](../tasks/P0-10-tls-ingress-cert-manager-hsts.md) | TLS ingress, cert-manager, HSTS | 1d | - |
| 1 | [P0-17](../tasks/P0-17-schema-migrations-alembic-and-test-services.md) | Schema migrations (Alembic) and test services | 2d | - |
| 2 | [P0-01](../tasks/P0-01-postgres-serving-backend-behind-the-warehouse-se.md) | Postgres serving backend behind the Warehouse seam | 3d | P0-17 |
| 2 | [P0-03](../tasks/P0-03-shared-semantic-cache-redis-ttl-versioned-keys.md) | Shared semantic cache (Redis, TTL, versioned keys) | 2d | P0-17 |
| 2 | [P0-04](../tasks/P0-04-async-llm-client-bounded-concurrency-request-tim.md) | Async LLM client, bounded concurrency, request timeouts | 3d | E-05 |
| 2 | [P0-07](../tasks/P0-07-layered-prompt-injection-defence-and-red-team-su.md) | Layered prompt-injection defence and red-team suite | 3d | E-05 |
| 2 | [P0-11](../tasks/P0-11-explicit-cors-allow-list.md) | Explicit CORS allow-list | 0.5d | E-05 |
| 2 | [P0-12](../tasks/P0-12-request-size-limits-body-question-headers.md) | Request size limits (body, question, headers) | 0.5d | E-05 |
| 3 | [E-01](../tasks/E-01-dedicated-bounded-executors-async-sse-streaming.md) | Dedicated bounded executors; async SSE streaming | 2d | P0-04 |
| 3 | [P0-02](../tasks/P0-02-move-all-state-off-the-local-disk-ledger-memory-.md) | Move all state off the local disk (ledger, memory, models) | 4d | P0-01 |
| 3 | [P0-05](../tasks/P0-05-redis-backed-rate-limiter-per-key-and-tenant.md) | Redis-backed rate limiter per key and tenant | 1d | P0-03 |
| 3 | [P0-06](../tasks/P0-06-hashed-api-keys-in-db-with-scopes-expiry-rotatio.md) | Hashed API keys in DB with scopes, expiry, rotation; OIDC/JWT for users | 4d | P0-01, P0-17 |
| 3 | [P0-13](../tasks/P0-13-idempotency-key-for-mutating-post-routes.md) | Idempotency-Key for mutating POST routes | 2d | P0-03, P0-01 |
| 3 | [P0-14](../tasks/P0-14-llm-circuit-breaker-fallback-tier-budget-caps.md) | LLM circuit breaker, fallback tier, budget caps | 2d | P0-04 |
| 3 | [P0-16](../tasks/P0-16-real-data-ingestion-connectors-with-contracts-an.md) | Real data ingestion connectors with contracts and quarantine | 5d | P0-01, P0-17 |
| 4 | [E-12](../tasks/E-12-artifact-strategy-stop-baking-data-into-the-imag.md) | Artifact strategy: stop baking data into the image | 1.5d | P0-02, P0-08 |
| 4 | [E-14](../tasks/E-14-ledger-concurrent-append-correctness-under-postg.md) | Ledger concurrent-append correctness under Postgres | 1d | P0-02 |
| 4 | [P0-09](../tasks/P0-09-encryption-at-rest-database-buckets-backups.md) | Encryption at rest (database, buckets, backups) | 2d | P0-01, P0-02 |
| 4 | [P0-15](../tasks/P0-15-multi-tenancy-tenant-id-on-every-table-row-level.md) | Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas | 5d | P0-01, P0-06, P0-17 |
| 4 | [P0-18](../tasks/P0-18-backups-pitr-tested-restore-rpo-and-rto.md) | Backups, PITR, tested restore, RPO and RTO | 3d | P0-01, P0-02 |

## Exit gate for phase 1

Do not start the next phase until every box is true. Paste real command output as proof in `HANDOFF.md`.

- [ ] Two replicas serve traffic safely: run the service test suite with two app instances on one Postgres + Redis + MinIO (`.venv/bin/pytest -m service -q`).
- [ ] Restore drill passes: `.venv/bin/pytest tests/unit/test_backup_restore.py -q` and the drill in `docs/07-runbooks/backup-restore.md` (record its output).
- [ ] Deploy only through the pipeline: `render.yaml` has `autoDeploy: false`; `infra/k8s/kairos.yaml` has no `:latest`; CI has `publish` and `deploy` jobs.
- [ ] `make check` is green and needs no service.
- [ ] `python3 scripts/taskctl.py audit` passes.

Anything that needs a real cluster or cloud account that you do not have: write `NOT RUN` and the reason. Do not tick the box.

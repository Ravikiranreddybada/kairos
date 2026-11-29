# Phase 2 - Operability and system design

Events, flags, jobs, tracing, alerts, K8s, API contract.

To build: 20. Done before this list: 0. Deferred: 2.

Tasks in the same wave can run in parallel if their files do not overlap. Status lives in [STATUS.md](../STATUS.md).
There is no exit gate: the phase is complete when its tasks are DONE, and later tasks may start before that.

| Wave | Task | Title | ADR | Build first |
|---|---|---|---|---|
| 1 | [E-02](../tasks/E-02-distributed-training-lock-replacing-asyncio-lock.md) | Distributed training lock replacing asyncio.Lock | - | - |
| 1 | [E-06](../tasks/E-06-in-process-domain-event-bus.md) | In-process domain event bus | yes | - |
| 1 | [E-07](../tasks/E-07-feature-flags-for-models-tools-and-agent-behavio.md) | Feature flags for models, tools and agent behaviour | - | - |
| 1 | [E-10](../tasks/E-10-log-aggregation-shipping-retention-search.md) | Log aggregation (shipping, retention, search) | - | - |
| 1 | [E-13](../tasks/E-13-canary-or-blue-green-rollout-with-automatic-roll.md) | Canary or blue-green rollout with automatic rollback | - | - |
| 1 | [P1-01](../tasks/P1-01-postgres-pgvector-for-ledger-memory-and-rag-inde.md) | Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only | - | - |
| 1 | [P1-02](../tasks/P1-02-shared-redis-layer-one-client-key-policy-job-loc.md) | Shared Redis layer: one client, key policy, job locks | - | P0-13 |
| 1 | [P1-03](../tasks/P1-03-model-registry-on-object-storage-or-mlflow-with-.md) | Model registry on object storage (or MLflow) with immutable versions and lineage | - | - |
| 1 | [P1-04](../tasks/P1-04-opentelemetry-traces-across-api-graph-tools-and-.md) | OpenTelemetry traces across API, graph, tools and LLM calls | - | - |
| 1 | [P1-06](../tasks/P1-06-secrets-manager-integration-and-rotation.md) | Secrets manager integration and rotation | - | - |
| 1 | [P1-07](../tasks/P1-07-kubernetes-hardening-pdb-anti-affinity-networkpo.md) | Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs) | - | - |
| 1 | [P1-08](../tasks/P1-08-supply-chain-security-dependabot-pip-audit-trivy.md) | Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing | - | - |
| 1 | [P1-10](../tasks/P1-10-api-contract-cursor-pagination-rfc-7807-errors-v.md) | API contract: cursor pagination, RFC 7807 errors, versioned OpenAPI, contract tests | - | - |
| 1 | [P1-11](../tasks/P1-11-graceful-shutdown-readiness-vs-liveness-split.md) | Graceful shutdown; readiness vs liveness split | - | - |
| 1 | [P1-12](../tasks/P1-12-performance-remove-n-1-in-worklist-and-full-tabl.md) | Performance: remove N+1 in worklist and full-table loads in model health | - | - |
| 1 | [P1-13](../tasks/P1-13-environments-dev-staging-prod-config-that-fails-.md) | Environments: dev, staging, prod config that fails closed | - | - |
| 2 | [E-08](../tasks/E-08-api-versioning-and-deprecation-policy.md) | API versioning and deprecation policy | - | P1-10 |
| 2 | [E-11](../tasks/E-11-business-metrics-accuracy-approvals-stockouts-va.md) | Business metrics: accuracy, approvals, stockouts, value | - | E-06 |
| 2 | [P1-05](../tasks/P1-05-alert-rules-slos-burn-rate-paging-on-call-runboo.md) | Alert rules, SLOs, burn-rate paging, on-call runbooks | - | P1-04, E-10 |
| 2 | [P1-09](../tasks/P1-09-job-orchestration-k8s-jobs-with-retries-timeouts.md) | Job orchestration: K8s Jobs with retries, timeouts, backfills | yes | E-02 |

Deferred: E-04, P1-14 (see [deferred work](../11-deferred.md)).

# Phase 2 - Weeks 3-6: Operate it: observability, hardening, supply chain, API contract

22 tasks. About 43 engineer-days. Work top to bottom. A task may start only when every dependency is DONE (`taskctl start` checks this).

Run order = dependency wave, then ID. Tasks in the same wave do not depend on each other. One agent should still do ONE task at a time. Two agents may do two tasks of the same wave, but only on separate branches and only if their `allowed` lists do not overlap.

| Wave | Task | Title | Effort | Depends on |
|---|---|---|---|---|
| 1 | [E-04](../tasks/E-04-sql-guard-fuzzing-with-property-based-tests.md) | SQL guard fuzzing with property-based tests | 1.5d | - |
| 1 | [E-06](../tasks/E-06-in-process-domain-event-bus.md) | In-process domain event bus | 2d | - |
| 1 | [E-07](../tasks/E-07-feature-flags-for-models-tools-and-agent-behavio.md) | Feature flags for models, tools and agent behaviour | 1.5d | - |
| 1 | [E-10](../tasks/E-10-log-aggregation-shipping-retention-search.md) | Log aggregation (shipping, retention, search) | 1.5d | - |
| 1 | [P1-04](../tasks/P1-04-opentelemetry-traces-across-api-graph-tools-and-.md) | OpenTelemetry traces across API, graph, tools and LLM calls | 2d | - |
| 2 | [E-11](../tasks/E-11-business-metrics-accuracy-approvals-stockouts-va.md) | Business metrics: accuracy, approvals, stockouts, value | 2d | E-06 |
| 2 | [E-13](../tasks/E-13-canary-or-blue-green-rollout-with-automatic-roll.md) | Canary or blue-green rollout with automatic rollback | 2d | P0-08 |
| 2 | [P1-05](../tasks/P1-05-alert-rules-slos-burn-rate-paging-on-call-runboo.md) | Alert rules, SLOs, burn-rate paging, on-call runbooks | 2d | P1-04, E-10 |
| 2 | [P1-06](../tasks/P1-06-secrets-manager-integration-and-rotation.md) | Secrets manager integration and rotation | 2d | P0-08 |
| 2 | [P1-07](../tasks/P1-07-kubernetes-hardening-pdb-anti-affinity-networkpo.md) | Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs) | 1.5d | P0-08, P0-10 |
| 2 | [P1-08](../tasks/P1-08-supply-chain-security-dependabot-pip-audit-trivy.md) | Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing | 1.5d | E-09, P0-08 |
| 2 | [P1-10](../tasks/P1-10-api-contract-cursor-pagination-rfc-7807-errors-v.md) | API contract: cursor pagination, RFC 7807 errors, versioned OpenAPI, contract tests | 3d | E-05 |
| 2 | [P1-13](../tasks/P1-13-environments-dev-staging-prod-config-that-fails-.md) | Environments: dev, staging, prod config that fails closed | 1d | P0-08 |
| 3 | [E-02](../tasks/E-02-distributed-training-lock-replacing-asyncio-lock.md) | Distributed training lock replacing asyncio.Lock | 1.5d | P0-01 |
| 3 | [E-08](../tasks/E-08-api-versioning-and-deprecation-policy.md) | API versioning and deprecation policy | 1d | P1-10 |
| 3 | [P1-11](../tasks/P1-11-graceful-shutdown-readiness-vs-liveness-split.md) | Graceful shutdown; readiness vs liveness split | 1.5d | P0-04 |
| 3 | [P1-12](../tasks/P1-12-performance-remove-n-1-in-worklist-and-full-tabl.md) | Performance: remove N+1 in worklist and full-table loads in model health | 2d | P0-01 |
| 4 | [P1-01](../tasks/P1-01-postgres-pgvector-for-ledger-memory-and-rag-inde.md) | Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only | 3d | P0-02 |
| 4 | [P1-02](../tasks/P1-02-shared-redis-layer-one-client-key-policy-job-loc.md) | Shared Redis layer: one client, key policy, job locks | 1.5d | P0-05, P0-13 |
| 4 | [P1-03](../tasks/P1-03-model-registry-on-object-storage-or-mlflow-with-.md) | Model registry on object storage (or MLflow) with immutable versions and lineage | 2d | P0-02 |
| 4 | [P1-09](../tasks/P1-09-job-orchestration-k8s-jobs-with-retries-timeouts.md) | Job orchestration: K8s Jobs with retries, timeouts, backfills | 3d | E-02 |
| 4 | [P1-14](../tasks/P1-14-testing-load-tests-failure-injection-dast-proper.md) | Testing: load tests, failure injection, DAST, property-based tests on policy math | 4d | E-05, P1-12 |

## Exit gate for phase 2

Do not start the next phase until every box is true. Paste real command output as proof in `HANDOFF.md`.

- [ ] Dashboards and paging are live (alerts file loaded, runbook links resolve).
- [ ] Zero critical CVEs: `pip-audit` and Trivy jobs pass on `main`.
- [ ] Load test meets the budgets in `docs/06-evaluation/load-and-chaos.md`.
- [ ] `make check` green; `taskctl audit` passes.

Anything that needs a real cluster or cloud account that you do not have: write `NOT RUN` and the reason. Do not tick the box.

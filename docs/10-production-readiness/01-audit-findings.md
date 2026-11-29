# 01 - Audit findings and where each one is tracked

Two audits feed this plan. Every finding has exactly one task. Nothing is dropped.

- **PDF audit**: `Kairos Production-Readiness Audit.pdf` (2026-11-22). 52 findings: P0 18, P1 14, P2 12, P3 8. Source tag `PDF`.
- **MD audit**: `Claude outputs/kairos-production-audit.md`. It has findings the PDF does not list. Those became 14 extra tasks `E-01`..`E-14`. Source tag `MD (extra)`.
- Findings that both audits make (database, cache, rate limit, circuit breaker, CORS, size limits, backups, CI) are merged into the PDF task. The `source` field lists both.

**Total: 52 + 14 = 66 tasks.** `STATUS.md` must show 66. `scripts/taskctl.py audit` checks the files. Since 2026-11-29 the testing-only findings (E-04, P1-14, P3-06) are [deferred](11-deferred.md).

## What is already strong (protect it; do not break it)

Horizon-safe lag features with a leakage test; AST-based SQL guard with timeouts and DuckDB external access off; hash-chained decision ledger with four-eyes sign-off; Diebold-Mariano promotion gates and champion/challenger re-scoring; conformal intervals; censored-demand handling; data-driven segmentation; walk-forward backtests and seeded Monte-Carlo; correlation-aware DC pooling; golden-set eval gate in CI; clean composition root `bootstrap.build()` and the `Warehouse` seam (ADR-0003). See [09-baseline-and-invariants.md](09-baseline-and-invariants.md).

## Core gap in one paragraph

Kairos is a single-node system. DuckDB is a single-writer file. SQLite holds the ledger and memory. The model registry is local disk. The semantic cache and rate limiter are per process. That conflicts with the K8s manifest, which scales to many replicas. There is also no TLS, no encryption at rest, no CORS or body limits, only static API keys, no tenancy and no deploy pipeline.

## P0 - blocks serving real clients (18 PDF findings)

| Task | Finding | Phase | Effort | Source | Depends on |
|---|---|---|---|---|---|
| [P0-17](tasks/P0-17-schema-migrations-alembic-and-test-services.md) | Schema migrations (Alembic) and test services | 1 | 2d | PDF P0#17; MD §1 | - |
| [P0-01](tasks/P0-01-postgres-serving-backend-behind-the-warehouse-se.md) | Postgres serving backend behind the Warehouse seam | 1 | 3d | PDF P0#1, P1#1; MD §1 | P0-17 |
| [P0-02](tasks/P0-02-move-all-state-off-the-local-disk-ledger-memory-.md) | Move all state off the local disk (ledger, memory, models) | 1 | 4d | PDF P0#2; MD §1, §2 | P0-01 |
| [P0-03](tasks/P0-03-shared-semantic-cache-redis-ttl-versioned-keys.md) | Shared semantic cache (Redis, TTL, versioned keys) | 1 | 2d | PDF P0#3, P1#2; MD §2 | P0-17 |
| [P0-04](tasks/P0-04-async-llm-client-bounded-concurrency-request-tim.md) | Async LLM client, bounded concurrency, request timeouts | 1 | 3d | PDF P0#4; MD §3 | E-05 |
| [P0-05](tasks/P0-05-redis-backed-rate-limiter-per-key-and-tenant.md) | Redis-backed rate limiter per key and tenant | 1 | 1d | PDF P0#5; MD §2 | P0-03 |
| [P0-06](tasks/P0-06-hashed-api-keys-in-db-with-scopes-expiry-rotatio.md) | Hashed API keys in DB with scopes, expiry, rotation; OIDC/JWT for users | 1 | 4d | PDF P0#6, P1#6; MD §5 | P0-01, P0-17 |
| [P0-07](tasks/P0-07-layered-prompt-injection-defence-and-red-team-su.md) | Layered prompt-injection defence and red-team suite | 1 | 3d | PDF P0#7 | E-05 |
| [P0-08](tasks/P0-08-ci-cd-pipeline-build-scan-sign-push-deploy-by-di.md) | CI/CD pipeline: build, scan, sign, push, deploy by digest | 1 | 3d | PDF P0#8; MD §7 | - |
| [P0-09](tasks/P0-09-encryption-at-rest-database-buckets-backups.md) | Encryption at rest (database, buckets, backups) | 1 | 2d | PDF P0#9 | P0-01, P0-02 |
| [P0-10](tasks/P0-10-tls-ingress-cert-manager-hsts.md) | TLS ingress, cert-manager, HSTS | 1 | 1d | PDF P0#10 | - |
| [P0-11](tasks/P0-11-explicit-cors-allow-list.md) | Explicit CORS allow-list | 1 | 0.5d | PDF P0#11; MD §5 | E-05 |
| [P0-12](tasks/P0-12-request-size-limits-body-question-headers.md) | Request size limits (body, question, headers) | 1 | 0.5d | PDF P0#12; MD §5 | E-05 |
| [P0-13](tasks/P0-13-idempotency-key-for-mutating-post-routes.md) | Idempotency-Key for mutating POST routes | 1 | 2d | PDF P0#13 | P0-03, P0-01 |
| [P0-14](tasks/P0-14-llm-circuit-breaker-fallback-tier-budget-caps.md) | LLM circuit breaker, fallback tier, budget caps | 1 | 2d | PDF P0#14; MD §4 | P0-04 |
| [P0-15](tasks/P0-15-multi-tenancy-tenant-id-on-every-table-row-level.md) | Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas | 1 | 5d | PDF P0#15 | P0-01, P0-06, P0-17 |
| [P0-16](tasks/P0-16-real-data-ingestion-connectors-with-contracts-an.md) | Real data ingestion connectors with contracts and quarantine | 1 | 5d | PDF P0#16 | P0-01, P0-17 |
| [P0-18](tasks/P0-18-backups-pitr-tested-restore-rpo-and-rto.md) | Backups, PITR, tested restore, RPO and RTO | 1 | 3d | PDF P0#18; MD §7 | P0-01, P0-02 |

## P1 - needed in the first month of production (14 PDF findings)

| Task | Finding | Phase | Effort | Source | Depends on |
|---|---|---|---|---|---|
| [P1-01](tasks/P1-01-postgres-pgvector-for-ledger-memory-and-rag-inde.md) | Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only | 2 | 3d | PDF P1#1 | P0-02 |
| [P1-02](tasks/P1-02-shared-redis-layer-one-client-key-policy-job-loc.md) | Shared Redis layer: one client, key policy, job locks | 2 | 1.5d | PDF P1#2 | P0-05, P0-13 |
| [P1-03](tasks/P1-03-model-registry-on-object-storage-or-mlflow-with-.md) | Model registry on object storage (or MLflow) with immutable versions and lineage | 2 | 2d | PDF P1#3 | P0-02 |
| [P1-04](tasks/P1-04-opentelemetry-traces-across-api-graph-tools-and-.md) | OpenTelemetry traces across API, graph, tools and LLM calls | 2 | 2d | PDF P1#4; MD §10 | - |
| [P1-05](tasks/P1-05-alert-rules-slos-burn-rate-paging-on-call-runboo.md) | Alert rules, SLOs, burn-rate paging, on-call runbooks | 2 | 2d | PDF P1#5; MD §7 | P1-04, E-10 |
| [P1-06](tasks/P1-06-secrets-manager-integration-and-rotation.md) | Secrets manager integration and rotation | 2 | 2d | PDF P1#6 | P0-08 |
| [P1-07](tasks/P1-07-kubernetes-hardening-pdb-anti-affinity-networkpo.md) | Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs) | 2 | 1.5d | PDF P1#7 | P0-08, P0-10 |
| [P1-08](tasks/P1-08-supply-chain-security-dependabot-pip-audit-trivy.md) | Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing | 2 | 1.5d | PDF P1#8; MD §9 | E-09, P0-08 |
| [P1-09](tasks/P1-09-job-orchestration-k8s-jobs-with-retries-timeouts.md) | Job orchestration: K8s Jobs with retries, timeouts, backfills | 2 | 3d | PDF P1#9; MD §3 | E-02 |
| [P1-10](tasks/P1-10-api-contract-cursor-pagination-rfc-7807-errors-v.md) | API contract: cursor pagination, RFC 7807 errors, versioned OpenAPI, contract tests | 2 | 3d | PDF P1#10 | E-05 |
| [P1-11](tasks/P1-11-graceful-shutdown-readiness-vs-liveness-split.md) | Graceful shutdown; readiness vs liveness split | 2 | 1.5d | PDF P1#11 | P0-04 |
| [P1-12](tasks/P1-12-performance-remove-n-1-in-worklist-and-full-tabl.md) | Performance: remove N+1 in worklist and full-table loads in model health | 2 | 2d | PDF P1#12 | P0-01 |
| [P1-13](tasks/P1-13-environments-dev-staging-prod-config-that-fails-.md) | Environments: dev, staging, prod config that fails closed | 2 | 1d | PDF P1#13 | P0-08 |
| [P1-14](tasks/P1-14-testing-load-tests-failure-injection-dast-proper.md) | Testing: load tests, failure injection, DAST, property-based tests on policy math | 2 | 4d | PDF P1#14; MD §6 | E-05, P1-12 |

## P2 - maturity and ML depth (12 PDF findings)

| Task | Finding | Phase | Effort | Source | Depends on |
|---|---|---|---|---|---|
| [P2-01](tasks/P2-01-hyperparameter-tuning-with-optuna-and-time-serie.md) | Hyperparameter tuning with Optuna and time-series CV inside the gates | 3 | 4d | PDF P2 ML#1 | P0-02 |
| [P2-02](tasks/P2-02-hierarchical-reconciliation-with-mint-covariance.md) | Hierarchical reconciliation with MinT (covariance-based) | 3 | 2d | PDF P2 ML#2 | - |
| [P2-03](tasks/P2-03-drift-triggered-retraining-through-the-gates.md) | Drift-triggered retraining through the gates | 3 | 3d | PDF P2 ML#3 | P1-09, P2-04 |
| [P2-04](tasks/P2-04-forecast-accuracy-in-production-log-served-forec.md) | Forecast accuracy in production (log served forecasts, realised WAPE) | 3 | 3d | PDF P2 ML#4 | P0-01, P0-15 |
| [P2-05](tasks/P2-05-data-versioning-dvc-or-lakefs-so-any-model-is-re.md) | Data versioning (DVC or lakeFS) so any model is reproducible | 3 | 2d | PDF P2 ML#5 | P1-03 |
| [P2-06](tasks/P2-06-feature-store-discipline-one-definition-skew-tes.md) | Feature store discipline: one definition, skew test | 3 | 2d | PDF P2 ML#6 | - |
| [P2-07](tasks/P2-07-lead-time-variability-from-data-used-in-policy-a.md) | Lead-time variability from data, used in policy and worklist | 3 | 3d | PDF P2 Inventory#1 | P0-16 |
| [P2-08](tasks/P2-08-service-level-differentiation-by-abc-xyz-class.md) | Service-level differentiation by ABC/XYZ class | 3 | 2d | PDF P2 Inventory#2 | - |
| [P2-09](tasks/P2-09-order-constraints-pack-size-capacity-budget-moq-.md) | Order constraints: pack size, capacity, budget (MOQ exists) | 3 | 3d | PDF P2 Inventory#3 | P2-08 |
| [P2-10](tasks/P2-10-proper-pii-detection-beyond-email-and-phone.md) | Proper PII detection beyond email and phone | 3 | 2d | PDF P2 Platform#1 | - |
| [P2-11](tasks/P2-11-data-contracts-at-ingest-schema-freshness-volume.md) | Data contracts at ingest: schema, freshness, volume checks that block bad loads | 3 | 2d | PDF P2 Platform#2 | P0-16 |
| [P2-12](tasks/P2-12-documentation-runbooks-on-call-guide-model-cards.md) | Documentation: runbooks, on-call guide, model cards, data dictionary | 3 | 3d | PDF P2 Platform#3 | P1-05 |

## P3 - strategic evolution (8 PDF findings)

| Task | Finding | Phase | Effort | Source | Depends on |
|---|---|---|---|---|---|
| [P3-01](tasks/P3-01-ensemble-and-neural-candidates-tft-n-hits-founda.md) | Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles) | 4 | 1w | PDF P3#1 | P2-01 |
| [P3-02](tasks/P3-02-multivariate-anomaly-detection-across-demand-pri.md) | Multivariate anomaly detection across demand, price, promo and supply | 4 | 1w | PDF P3#2 | P2-04 |
| [P3-03](tasks/P3-03-causal-and-promotion-uplift-modelling.md) | Causal and promotion uplift modelling | 4 | 2w | PDF P3#3 | P2-04 |
| [P3-04](tasks/P3-04-stochastic-optimisation-for-multi-echelon-replen.md) | Stochastic optimisation for multi-echelon replenishment | 4 | 2w | PDF P3#4 | P2-09, P2-07 |
| [P3-05](tasks/P3-05-feedback-loop-learn-from-accepted-and-rejected-r.md) | Feedback loop: learn from accepted and rejected recommendations | 4 | 1w | PDF P3#5 | P2-04, E-06 |
| [P3-06](tasks/P3-06-agent-evaluation-at-scale-nightly-regression-adv.md) | Agent evaluation at scale: nightly regression, adversarial suites, budgets | 4 | 1w | PDF P3#6 | P0-07 |
| [P3-07](tasks/P3-07-self-serve-onboarding-tenants-connectors-data-qu.md) | Self-serve onboarding: tenants, connectors, data-quality report | 4 | 2w | PDF P3#7 | P0-15, P0-16, P2-11 |
| [P3-08](tasks/P3-08-compliance-posture-soc-2-and-iso-27001-readiness.md) | Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency | 4 | 2w | PDF P3#8 | P0-09, P0-15, P1-05, P1-08 |

## Extra findings from the MD audit (14)

| Task | Finding | Phase | Effort | Source | Depends on |
|---|---|---|---|---|---|
| [E-05](tasks/E-05-http-contract-tests-auth-rate-limit-errors-safet.md) | HTTP contract tests (auth, rate limit, errors) - safety net first | 1 | 2d | MD §6 (extra, not in PDF) | - |
| [E-03](tasks/E-03-log-tool-errors-with-traceback-retry-policy-for-.md) | Log tool errors with traceback; retry policy for transient failures | 1 | 1d | MD §4 (extra) | - |
| [E-09](tasks/E-09-dependency-lockfile-and-reproducible-builds.md) | Dependency lockfile and reproducible builds | 1 | 1d | MD §9 (extra) | - |
| [E-14](tasks/E-14-ledger-concurrent-append-correctness-under-postg.md) | Ledger concurrent-append correctness under Postgres | 1 | 1d | MD §1 (extra) | P0-02 |
| [E-12](tasks/E-12-artifact-strategy-stop-baking-data-into-the-imag.md) | Artifact strategy: stop baking data into the image | 1 | 1.5d | MD §7 (extra) | P0-02, P0-08 |
| [E-01](tasks/E-01-dedicated-bounded-executors-async-sse-streaming.md) | Dedicated bounded executors; async SSE streaming | 1 | 2d | MD §3 (extra) | P0-04 |
| [E-02](tasks/E-02-distributed-training-lock-replacing-asyncio-lock.md) | Distributed training lock replacing asyncio.Lock | 2 | 1.5d | MD §3 (extra) | P0-01 |
| [E-04](tasks/E-04-sql-guard-fuzzing-with-property-based-tests.md) | SQL guard fuzzing with property-based tests | 2 | 1.5d | MD §5 (extra) | - |
| [E-06](tasks/E-06-in-process-domain-event-bus.md) | In-process domain event bus | 2 | 2d | MD §8 (extra) | - |
| [E-07](tasks/E-07-feature-flags-for-models-tools-and-agent-behavio.md) | Feature flags for models, tools and agent behaviour | 2 | 1.5d | MD §8 (extra) | - |
| [E-08](tasks/E-08-api-versioning-and-deprecation-policy.md) | API versioning and deprecation policy | 2 | 1d | MD §8 (extra) | P1-10 |
| [E-10](tasks/E-10-log-aggregation-shipping-retention-search.md) | Log aggregation (shipping, retention, search) | 2 | 1.5d | MD §7, §10 (extra) | - |
| [E-11](tasks/E-11-business-metrics-accuracy-approvals-stockouts-va.md) | Business metrics: accuracy, approvals, stockouts, value | 2 | 2d | MD §10 (extra) | E-06 |
| [E-13](tasks/E-13-canary-or-blue-green-rollout-with-automatic-roll.md) | Canary or blue-green rollout with automatic rollback | 2 | 2d | MD §7 (extra) | P0-08 |

Note: `E-05`, `E-14` carry priority P0 and `E-03`, `E-09` run in phase 1 because other tasks need them first.

## Findings that are only PARTLY missing (the code already has a part)

Do not rebuild what exists. Each of these task files lists the existing code with `file:line`.

- P0-12 request limits: `ChatRequest.message` already has `max_length=2000` (`api/schemas.py:11`).
- P2-02 MinT: OLS and structural WLS exist in `forecasting/reconcile.py`.
- P2-03 drift retrain: PSI with a noise floor exists in `forecasting/monitor.py`.
- P2-05 data versioning: synthetic data is seeded and reproducible.
- P2-06 feature store: schema is stored in the artifact and a skew guard exists (ADR-0017).
- P2-07 lead time: Gamma lead-time sampling exists in `inventory/simulate.py`.
- P2-09 constraints: MOQ exists in `inventory/policy.py`.
- P2-10 PII: email and phone regex exist in `llm/guardrails.py`.
- P2-11 contracts: `validate_sales` exists in `data/contracts.py`.
- P3-01 neural: Chronos adapter exists (ADR-0018). P3-05 feedback: ledger outcomes and lessons exist. P3-06 evals: 36 golden cases and a nightly job exist.

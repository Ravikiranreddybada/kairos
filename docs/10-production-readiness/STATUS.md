# STATUS - one row per task

Rule: a task is DONE only if `taskctl done` accepted it and evidence exists. A box ticked by hand does not count. `taskctl audit` fails on false DONE claims.

## Baseline (recorded 2026-11-22, before any plan task)

| Check | Result |
|---|---|
| `.venv/bin/ruff check src tests` | All checks passed |
| `.venv/bin/mypy src` | Success: no issues found in 52 source files |
| `.venv/bin/pytest -q` | 105 tests passed (exit 0) |
| `.venv/bin/kairos eval --gate` | gate_passed true; all quality metrics 1.0; p95 latency 167.9 ms; mean cost 0.0 |
| Known failures | none |
| Working tree | `web/` has uncommitted edits from before this plan. `taskctl` ignores `web/`. |

Regression rule: after any task, `make check` must be at least this good. New tests raise the test count.

## Board

<!-- BOARD:START -->
Total **66** tasks. TODO 41, IN_PROGRESS 0, BLOCKED 0, DONE 25. Generated 2026-11-22T09:19:25+00:00 by `scripts/taskctl.py board`. Do not edit by hand.

| ID | Pri | Ph | Status | Deps | Evidence | Title |
|---|---|---|---|---|---|---|
| [E-01](tasks/E-01-dedicated-bounded-executors-async-sse-streaming.md) | P1 | 1 | DONE | P0-04 | `cc0ec17377` pass | Dedicated bounded executors; async SSE streaming |
| [E-02](tasks/E-02-distributed-training-lock-replacing-asyncio-lock.md) | P1 | 2 | TODO | P0-01 | - | Distributed training lock replacing asyncio.Lock |
| [E-03](tasks/E-03-log-tool-errors-with-traceback-retry-policy-for-.md) | P1 | 1 | DONE | - | `f559a6b7ef` pass | Log tool errors with traceback; retry policy for transient failures |
| [E-04](tasks/E-04-sql-guard-fuzzing-with-property-based-tests.md) | P1 | 2 | DONE | - | `7f1149fbbd` pass | SQL guard fuzzing with property-based tests |
| [E-05](tasks/E-05-http-contract-tests-auth-rate-limit-errors-safet.md) | P0 | 1 | DONE | - | `9af7958f37` pass | HTTP contract tests (auth, rate limit, errors) - safety net first |
| [E-06](tasks/E-06-in-process-domain-event-bus.md) | P2 | 2 | TODO | - | - | In-process domain event bus |
| [E-07](tasks/E-07-feature-flags-for-models-tools-and-agent-behavio.md) | P2 | 2 | DONE | - | `7c7a1528db` pass | Feature flags for models, tools and agent behaviour |
| [E-08](tasks/E-08-api-versioning-and-deprecation-policy.md) | P2 | 2 | TODO | P1-10 | - | API versioning and deprecation policy |
| [E-09](tasks/E-09-dependency-lockfile-and-reproducible-builds.md) | P1 | 1 | DONE | - | `d3d7392d8e` pass | Dependency lockfile and reproducible builds |
| [E-10](tasks/E-10-log-aggregation-shipping-retention-search.md) | P1 | 2 | TODO | - | - | Log aggregation (shipping, retention, search) |
| [E-11](tasks/E-11-business-metrics-accuracy-approvals-stockouts-va.md) | P2 | 2 | TODO | E-06 | - | Business metrics: accuracy, approvals, stockouts, value |
| [E-12](tasks/E-12-artifact-strategy-stop-baking-data-into-the-imag.md) | P1 | 1 | TODO | P0-02, P0-08 | - | Artifact strategy: stop baking data into the image |
| [E-13](tasks/E-13-canary-or-blue-green-rollout-with-automatic-roll.md) | P1 | 2 | TODO | P0-08 | - | Canary or blue-green rollout with automatic rollback |
| [E-14](tasks/E-14-ledger-concurrent-append-correctness-under-postg.md) | P0 | 1 | DONE | P0-02 | `db1160c73f` pass | Ledger concurrent-append correctness under Postgres |
| [P0-01](tasks/P0-01-postgres-serving-backend-behind-the-warehouse-se.md) | P0 | 1 | DONE | P0-17 | `e0a6215294` pass | Postgres serving backend behind the Warehouse seam |
| [P0-02](tasks/P0-02-move-all-state-off-the-local-disk-ledger-memory-.md) | P0 | 1 | DONE | P0-01 | `f6367f125f` pass | Move all state off the local disk (ledger, memory, models) |
| [P0-03](tasks/P0-03-shared-semantic-cache-redis-ttl-versioned-keys.md) | P0 | 1 | DONE | P0-17 | `baa4a7b923` pass | Shared semantic cache (Redis, TTL, versioned keys) |
| [P0-04](tasks/P0-04-async-llm-client-bounded-concurrency-request-tim.md) | P0 | 1 | DONE | E-05 | `63d55bdd47` pass | Async LLM client, bounded concurrency, request timeouts |
| [P0-05](tasks/P0-05-redis-backed-rate-limiter-per-key-and-tenant.md) | P0 | 1 | DONE | P0-03 | `1341372f32` pass | Redis-backed rate limiter per key and tenant |
| [P0-06](tasks/P0-06-hashed-api-keys-in-db-with-scopes-expiry-rotatio.md) | P0 | 1 | DONE | P0-01, P0-17 | `4043a9496f` pass | Hashed API keys in DB with scopes, expiry, rotation; OIDC/JWT for users |
| [P0-07](tasks/P0-07-layered-prompt-injection-defence-and-red-team-su.md) | P0 | 1 | DONE | E-05 | `b2f29e3c95` pass | Layered prompt-injection defence and red-team suite |
| [P0-08](tasks/P0-08-ci-cd-pipeline-build-scan-sign-push-deploy-by-di.md) | P0 | 1 | DONE | - | `5ecb41620b` pass | CI/CD pipeline: build, scan, sign, push, deploy by digest |
| [P0-09](tasks/P0-09-encryption-at-rest-database-buckets-backups.md) | P0 | 1 | DONE | P0-01, P0-02 | `d806540f96` pass | Encryption at rest (database, buckets, backups) |
| [P0-10](tasks/P0-10-tls-ingress-cert-manager-hsts.md) | P0 | 1 | DONE | - | `5572a96604` pass | TLS ingress, cert-manager, HSTS |
| [P0-11](tasks/P0-11-explicit-cors-allow-list.md) | P0 | 1 | DONE | E-05 | `965aabd147` pass | Explicit CORS allow-list |
| [P0-12](tasks/P0-12-request-size-limits-body-question-headers.md) | P0 | 1 | DONE | E-05 | `e437e678fe` pass | Request size limits (body, question, headers) |
| [P0-13](tasks/P0-13-idempotency-key-for-mutating-post-routes.md) | P0 | 1 | DONE | P0-03, P0-01 | `7d3ebfccc4` pass | Idempotency-Key for mutating POST routes |
| [P0-14](tasks/P0-14-llm-circuit-breaker-fallback-tier-budget-caps.md) | P0 | 1 | DONE | P0-04 | `9c87f897df` pass | LLM circuit breaker, fallback tier, budget caps |
| [P0-15](tasks/P0-15-multi-tenancy-tenant-id-on-every-table-row-level.md) | P0 | 1 | TODO | P0-01, P0-06, P0-17 | - | Multi-tenancy: tenant id on every table, row-level security, per-tenant quotas |
| [P0-16](tasks/P0-16-real-data-ingestion-connectors-with-contracts-an.md) | P0 | 1 | DONE | P0-01, P0-17 | `0c4345537f` pass | Real data ingestion connectors with contracts and quarantine |
| [P0-17](tasks/P0-17-schema-migrations-alembic-and-test-services.md) | P0 | 1 | DONE | - | `be84afbc06` pass | Schema migrations (Alembic) and test services |
| [P0-18](tasks/P0-18-backups-pitr-tested-restore-rpo-and-rto.md) | P0 | 1 | TODO | P0-01, P0-02 | - | Backups, PITR, tested restore, RPO and RTO |
| [P1-01](tasks/P1-01-postgres-pgvector-for-ledger-memory-and-rag-inde.md) | P1 | 2 | TODO | P0-02 | - | Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only |
| [P1-02](tasks/P1-02-shared-redis-layer-one-client-key-policy-job-loc.md) | P1 | 2 | TODO | P0-05, P0-13 | - | Shared Redis layer: one client, key policy, job locks |
| [P1-03](tasks/P1-03-model-registry-on-object-storage-or-mlflow-with-.md) | P1 | 2 | TODO | P0-02 | - | Model registry on object storage (or MLflow) with immutable versions and lineage |
| [P1-04](tasks/P1-04-opentelemetry-traces-across-api-graph-tools-and-.md) | P1 | 2 | DONE | - | `d3deecbc4f` pass | OpenTelemetry traces across API, graph, tools and LLM calls |
| [P1-05](tasks/P1-05-alert-rules-slos-burn-rate-paging-on-call-runboo.md) | P1 | 2 | TODO | P1-04, E-10 | - | Alert rules, SLOs, burn-rate paging, on-call runbooks |
| [P1-06](tasks/P1-06-secrets-manager-integration-and-rotation.md) | P1 | 2 | TODO | P0-08 | - | Secrets manager integration and rotation |
| [P1-07](tasks/P1-07-kubernetes-hardening-pdb-anti-affinity-networkpo.md) | P1 | 2 | TODO | P0-08, P0-10 | - | Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs) |
| [P1-08](tasks/P1-08-supply-chain-security-dependabot-pip-audit-trivy.md) | P1 | 2 | TODO | E-09, P0-08 | - | Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing |
| [P1-09](tasks/P1-09-job-orchestration-k8s-jobs-with-retries-timeouts.md) | P1 | 2 | TODO | E-02 | - | Job orchestration: K8s Jobs with retries, timeouts, backfills |
| [P1-10](tasks/P1-10-api-contract-cursor-pagination-rfc-7807-errors-v.md) | P1 | 2 | TODO | E-05 | - | API contract: cursor pagination, RFC 7807 errors, versioned OpenAPI, contract tests |
| [P1-11](tasks/P1-11-graceful-shutdown-readiness-vs-liveness-split.md) | P1 | 2 | TODO | P0-04 | - | Graceful shutdown; readiness vs liveness split |
| [P1-12](tasks/P1-12-performance-remove-n-1-in-worklist-and-full-tabl.md) | P1 | 2 | TODO | P0-01 | - | Performance: remove N+1 in worklist and full-table loads in model health |
| [P1-13](tasks/P1-13-environments-dev-staging-prod-config-that-fails-.md) | P1 | 2 | TODO | P0-08 | - | Environments: dev, staging, prod config that fails closed |
| [P1-14](tasks/P1-14-testing-load-tests-failure-injection-dast-proper.md) | P1 | 2 | TODO | E-05, P1-12 | - | Testing: load tests, failure injection, DAST, property-based tests on policy math |
| [P2-01](tasks/P2-01-hyperparameter-tuning-with-optuna-and-time-serie.md) | P2 | 3 | TODO | P0-02 | - | Hyperparameter tuning with Optuna and time-series CV inside the gates |
| [P2-02](tasks/P2-02-hierarchical-reconciliation-with-mint-covariance.md) | P2 | 3 | TODO | - | - | Hierarchical reconciliation with MinT (covariance-based) |
| [P2-03](tasks/P2-03-drift-triggered-retraining-through-the-gates.md) | P2 | 3 | TODO | P1-09, P2-04 | - | Drift-triggered retraining through the gates |
| [P2-04](tasks/P2-04-forecast-accuracy-in-production-log-served-forec.md) | P2 | 3 | TODO | P0-01, P0-15 | - | Forecast accuracy in production (log served forecasts, realised WAPE) |
| [P2-05](tasks/P2-05-data-versioning-dvc-or-lakefs-so-any-model-is-re.md) | P2 | 3 | TODO | P1-03 | - | Data versioning (DVC or lakeFS) so any model is reproducible |
| [P2-06](tasks/P2-06-feature-store-discipline-one-definition-skew-tes.md) | P2 | 3 | TODO | - | - | Feature store discipline: one definition, skew test |
| [P2-07](tasks/P2-07-lead-time-variability-from-data-used-in-policy-a.md) | P2 | 3 | TODO | P0-16 | - | Lead-time variability from data, used in policy and worklist |
| [P2-08](tasks/P2-08-service-level-differentiation-by-abc-xyz-class.md) | P2 | 3 | TODO | - | - | Service-level differentiation by ABC/XYZ class |
| [P2-09](tasks/P2-09-order-constraints-pack-size-capacity-budget-moq-.md) | P2 | 3 | TODO | P2-08 | - | Order constraints: pack size, capacity, budget (MOQ exists) |
| [P2-10](tasks/P2-10-proper-pii-detection-beyond-email-and-phone.md) | P2 | 3 | DONE | - | `46ccd778be` pass | Proper PII detection beyond email and phone |
| [P2-11](tasks/P2-11-data-contracts-at-ingest-schema-freshness-volume.md) | P2 | 3 | TODO | P0-16 | - | Data contracts at ingest: schema, freshness, volume checks that block bad loads |
| [P2-12](tasks/P2-12-documentation-runbooks-on-call-guide-model-cards.md) | P2 | 3 | TODO | P1-05 | - | Documentation: runbooks, on-call guide, model cards, data dictionary |
| [P3-01](tasks/P3-01-ensemble-and-neural-candidates-tft-n-hits-founda.md) | P3 | 4 | TODO | P2-01 | - | Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles) |
| [P3-02](tasks/P3-02-multivariate-anomaly-detection-across-demand-pri.md) | P3 | 4 | TODO | P2-04 | - | Multivariate anomaly detection across demand, price, promo and supply |
| [P3-03](tasks/P3-03-causal-and-promotion-uplift-modelling.md) | P3 | 4 | TODO | P2-04 | - | Causal and promotion uplift modelling |
| [P3-04](tasks/P3-04-stochastic-optimisation-for-multi-echelon-replen.md) | P3 | 4 | TODO | P2-09, P2-07 | - | Stochastic optimisation for multi-echelon replenishment |
| [P3-05](tasks/P3-05-feedback-loop-learn-from-accepted-and-rejected-r.md) | P3 | 4 | TODO | P2-04, E-06 | - | Feedback loop: learn from accepted and rejected recommendations |
| [P3-06](tasks/P3-06-agent-evaluation-at-scale-nightly-regression-adv.md) | P3 | 4 | TODO | P0-07 | - | Agent evaluation at scale: nightly regression, adversarial suites, budgets |
| [P3-07](tasks/P3-07-self-serve-onboarding-tenants-connectors-data-qu.md) | P3 | 4 | TODO | P0-15, P0-16, P2-11 | - | Self-serve onboarding: tenants, connectors, data-quality report |
| [P3-08](tasks/P3-08-compliance-posture-soc-2-and-iso-27001-readiness.md) | P3 | 4 | TODO | P0-09, P0-15, P1-05, P1-08 | - | Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency |
<!-- BOARD:END -->

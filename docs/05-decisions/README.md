# Architecture Decision Records

Format: context → decision → consequences (good and bad) → alternatives.
An ADR is never edited after acceptance; a new ADR supersedes it.

| # | Decision | Status |
|---|---|---|
| [0001](0001-decision-first-scope.md) | Optimise for decisions, not forecast accuracy alone | Accepted |
| [0002](0002-single-tool-registry-mcp.md) | One tool registry for agent, MCP and API | Accepted |
| [0003](0003-duckdb-behind-warehouse-seam.md) | DuckDB behind a `Warehouse` seam | Accepted |
| [0004](0004-censored-demand.md) | Treat stockout days as censored demand | Accepted |
| [0005](0005-horizon-safe-direct-forecasting.md) | Horizon-safe lags + direct multi-horizon GBM | Accepted |
| [0006](0006-conformal-intervals.md) | Split-conformal prediction intervals | Accepted |
| [0007](0007-batch-train-online-serve.md) | Batch training, read-only serving (CQRS) | Accepted |
| [0008](0008-registry-promotion-gates.md) | File registry with champion/challenger gates | Accepted |
| [0009](0009-vendor-neutral-observability.md) | Vendor-neutral observability module | Accepted |
| [0010](0010-offline-eval-gate-fake-llm.md) | Deterministic FakeLLM eval gate in CI | Accepted |
| [0011](0011-hybrid-retrieval.md) | Hybrid BM25 + dense retrieval with RRF | Accepted |
| [0012](0012-explicit-agent-graph-read-only-tools.md) | Explicit agent graph, read-only tools | Accepted |
| [0013](0013-data-driven-demand-segmentation.md) | Data-driven ADI/CV² demand segmentation | Accepted |
| [0014](0014-significance-gate.md) | Diebold–Mariano significance gate for promotion | Accepted |
| [0015](0015-sql-sandbox-defense-in-depth.md) | Text-to-SQL sandbox in depth (allow-list, engine lock, timeout) | Accepted |
| [0016](0016-session-isolation.md) | Per-session isolation of preferences and cache | Accepted |
| [0017](0017-feature-schema-in-model-artifact.md) | Feature schema in model artifact; rollback re-serves forecasts | Accepted |
| [0018](0018-foundation-models-as-gated-candidates.md) | Time-series foundation models are gated candidates | Accepted |
| [0019](0019-monte-carlo-supply-twin.md) | Monte-Carlo supply twin and distribution-free reorder points | Accepted |
| [0020](0020-two-echelon-pooling.md) | Two-echelon pooling with measured correlation | Accepted |
| [0021](0021-human-sign-off-decision-ledger.md) | Human sign-off and a hash-chained decision ledger that learns | Accepted |
| [0022](0022-drift-and-doc-tree.md) | Calibrated drift monitoring and a navigable document tree | Accepted |
| [0023](0023-optional-production-backends.md) | Optional production backends and versioned migrations | Accepted |
| [0024](0024-postgres-serving-warehouse.md) | PostgreSQL serving warehouse behind the warehouse protocol | Accepted |
| [0025](0025-shared-state-stores.md) | Shared state stores behind local-compatible seams | Accepted; ledger isolation superseded by 0031 |
| [0026](0026-async-chat-boundary.md) | Async chat boundary with bounded synchronous graph execution | Accepted |
| [0027](0027-database-keys-and-oidc-identities.md) | Database API keys and OIDC identities | Accepted |
| [0028](0028-layered-prompt-injection-defence.md) | Layered prompt-injection defence | Accepted |
| [0029](0029-tenancy-model.md) | Tenancy: tenant from the principal, one `System` per tenant, forced row-level security | Accepted |
| [0030](0030-ingestion-architecture.md) | Ingestion: read-only connectors, row contracts, quarantine, idempotent upsert | Accepted |
| [0031](0031-ledger-append-isolation.md) | Ledger appends at READ COMMITTED under the advisory lock | Accepted |
| [0032](0032-training-jobs.md) | Training runs as an observable job | Accepted |
| [0033](0033-domain-events.md) | Failure-isolated domain event hooks | Accepted |
| [0034](0034-tuning-inside-promotion-gates.md) | Tune only before promotion-gate folds | Accepted |
| [0035](0035-neural-candidates-and-stacking.md) | Neural candidates and out-of-fold stacking | Accepted |
| [0036](0036-observational-promotion-uplift.md) | Observational promotion uplift estimates | Accepted |
| [0037](0037-seeded-saa-multi-echelon-optimisation.md) | Seeded SAA multi-echelon optimiser | Retired |
| [0038](0038-planning-defaults-load-gates-and-retraining.md) | Planning defaults, load gates, snapshots, drift retraining | Accepted |
| [0039](0039-gemini-provider.md) | Gemini as a second real-model provider | Accepted |
| [0040](0040-planner-scopes-and-workflow.md) | Application permissions, order tracking and persisted settings | Accepted |
| [0041](0041-user-accounts-neon-auth.md) | User accounts through Neon Auth | Accepted |
| [0042](0042-account-workspaces.md) | Private account workspaces and sample data | Accepted |
| [0043](0043-durable-private-workspaces.md) | Durable private workspaces on hosted Kairos | Accepted |

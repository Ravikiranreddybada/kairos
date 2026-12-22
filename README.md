# Kairos

[![Push CI](https://github.com/Ravikiranreddybada/kairos/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/Ravikiranreddybada/kairos/actions/workflows/ci.yml?query=event%3Apush+branch%3Amain) · [MIT](LICENSE) · [Contributing](CONTRIBUTING.md)

**Supply-chain decision intelligence**: probabilistic demand forecasting →
inventory policy → a grounded AI copilot that planners can trust.

> "Should we reorder SKU002 at S01?"
> → *Reorder point 432, safety stock 153, inventory position 371 → order 520 units. Stockout probability 16%.*
> Every number traced to a tool call, a model run id and a data fingerprint.

**Live demo:** [kairos-web-mu.vercel.app](https://kairos-web-mu.vercel.app), with the API on Render's free tier.
The first request after it has been idle can take about a minute while the API wakes up.
See [deployment](docs/07-runbooks/deployment.md#live-demo-deployed-2026-12-08-from-the-cli).

1. [Sign in](https://kairos-web-mu.vercel.app/#/sign-in), then create a workspace and upload sales history, stores, SKUs and suppliers. Generate forecasts and choose a SKU to see its interval.
2. Open the [reorder worklist](https://kairos-web-mu.vercel.app/#/inventory?view=risk) and drill into a recommendation.
3. Ask the [copilot](https://kairos-web-mu.vercel.app/#/copilot) which SKUs at your store carry the most stockout risk, then open its source.

The landing page and [read-only walkthrough](https://kairos-web-mu.vercel.app/#/demo) are public. Workspace views and data require sign-in. New accounts can create a private workspace, upload and validate CSVs, and generate their first forecast. The sample workspace is a separate read-only option. See the [workspace verification guide](docs/07-runbooks/portfolio-verification.md).

![Kairos inventory worklist showing reorder recommendations on a phone](docs/images/planner-worklist.png)

```mermaid
flowchart LR
  data[(Sales · inventory · suppliers)] --> dq{Contracts} --> seg[ADI/CV² segments] --> bt[Backtest six candidates] --> cal[Conformal intervals] --> rec[Reconcile hierarchy] --> gate{Gates + DM test} --> fc[(Forecasts)]
  fm[Foundation model<br/>optional candidate] -.-> bt
  fc --> inv[Inventory policy + store worklist] & wi[What-if] & an[Anomalies] & ex[SHAP drivers]
  fc --> twin[Monte-Carlo supply twin] & net[DC pooling] & hl[Drift health]
  docs[(Policy docs)] --> rag[Hybrid RAG + doc tree]
  inv & wi & an & ex & twin & net & hl & rag & sql[Sandboxed SQL] --> tools[16 typed read-only tools]
  ledger[(Decision ledger<br/>hash-chained)] --> tools
  tools --> agent[LangGraph copilot<br/>guard · cache · route · verify]
  tools --> mcp[MCP server]
  agent --> api[FastAPI]
  api -- planner proposes / approver signs off --> ledger
```

## Results (synthetic benchmark, cutoff 2026-09-30)

| | Value |
|---|---|
| Champion | Per segment: stacked blend for regular demand, LightGBM (Tweedie) for intermittent |
| WAPE / MASE / bias | 0.323 / 0.724 / −0.9% (seasonal naive: 0.53 / 1.14) |
| 80% interval coverage (held-out fold) | 83.0% |
| Anomaly detector P / R | 0.77 / 0.62 vs injected ground truth |
| Copilot eval gate (42 cases) | Offline FakeLLM gate. See the CI evaluation artifact for scores. |
| Engineering | 257 Python tests (14 need Postgres/Redis/MinIO) · 41 ADRs · see [push CI](https://github.com/Ravikiranreddybada/kairos/actions/workflows/ci.yml?query=event%3Apush) for status |

## Quick start

Install [uv](https://docs.astral.sh/uv/) and Make. Setup uses Python 3.12 and the repository lockfile.

```bash
make setup
make seed train
make ask Q="What is the forecast for S01 SKU002 next week?"
make ask Q="Stress test S01 SKU002: what happens if the supplier is delayed 7 days?"
make serve            # http://localhost:8000/docs   (X-API-Key: dev-key)
make check            # lint + types + tests + eval gate
```

Seeded data ends yesterday by default. To run the historical synthetic benchmark in a fresh data directory:

```sh
export KAIROS_DATA_DIR="$(mktemp -d)"
export KAIROS_DATA_END=2026-09-30 KAIROS_LLM_PROVIDER=fake
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
make seed train check
```

Production data, real provider performance, and hosting latency require separate measurements.
Real model: `export KAIROS_LLM_PROVIDER=gemini KAIROS_GEMINI_API_KEY=...`, or `anthropic` with `KAIROS_ANTHROPIC_API_KEY`.
Foundation model candidate: `pip install -e '.[foundation]'` then `KAIROS_FOUNDATION_MODEL=chronos make train`.
Human sign-off: `POST /v1/decisions/proposals` (planner key) → `POST /v1/decisions/proposals/{id}/approve`
(`X-API-Key: dev-approver-key`) → `GET /v1/decisions/audit/verify`.
MCP: `claude mcp add kairos -- $(pwd)/.venv/bin/kairos mcp`.
Your own data: `kairos ingest csv <dir>` (bad rows are quarantined; stale or wrongly sized files are blocked). Operate: `make doctor`,
`kairos ledger-verify`, `make restore-drill`.
Full stack (web UI on :8080, API, Prometheus, Grafana, Loki): `make up`.

## What's inside

| Area | Highlights |
|---|---|
| Forecasting | Data-driven ADI/CV² demand segmentation (Syntetos–Boylan) · seasonal naive, damped ETS, Croston-TSB, LightGBM Tweedie, ensemble, stacked blend · rolling-origin backtest · per-segment selection · split-conformal intervals per horizon week · WLS hierarchical reconciliation · censored-demand handling · leakage test · per-forecast SHAP driver explanations (LightGBM TreeSHAP) |
| Decision intelligence (v2) | **Monte-Carlo supply twin**: stress-test the policy under supplier delay / demand shock – fill rate, lost units, chance of a stockout day, distribution-free reorder point and order-now qty · **two-echelon DC pooling** with measured cross-store correlation, break-even DC leg and a plain verdict · **human sign-off ledger**: planner proposes, a different approver signs off (four-eyes), SHA-256 hash-chained audit, realised outcomes → evidence-backed **lessons** and override value-add · **calibrated drift health** (PSI vs per-series noise floor + significant level shift) · **PageIndex-style doc tree** for navigating policies · optional **foundation-model** (Chronos-Bolt) candidate that must win the same backtest + gates |
| Decisions | Store reorder worklist ranked by stockout risk · safety stock with demand **and** lead-time variance · ROP · EOQ/MOQ · stockout probability · service-level cost curve · promo what-if with post-promo dip · explainable anomaly detection with cause attribution |
| MLOps | Data contracts · registry with atomic runs · champion/challenger gates on identical folds + Diebold–Mariano significance test · feature schema saved with the model (train/serve skew guard) · rollback that re-serves the old run's forecasts · MLflow mirror · batch-train/read-serve split |
| Copilot | LangGraph state machine · Claude (Opus 5.5 strong / Haiku 5.5 fast) with prompt caching, effort control, refusal fallback · hybrid BM25+dense RAG with RRF · text-to-SQL sandbox (AST guard + function allow-list + locked engine + query timeout) · numeric grounding verifier · semantic cache keyed on model version, planner preferences and exact entities · per-session memory + preferences (never shared across planners) · degraded mode · SSE streaming |
| Safety | Direct + indirect prompt-injection defence (poisoned doc in corpus) · PII redaction · read-only tools · weighted per-key and per-tenant limits · admin-only retrain/rollback keys · request size limits · CORS allow-list · idempotent writes · TLS and at-rest encryption required in prod |
| Tenancy and data | One isolated system per tenant, Postgres row-level security · CSV/Parquet and S3 ingestion with contracts and quarantine · verified backup/restore |
| Evals | 42-case golden set with live-SQL ground truth · CI gate · credentialed nightly real-model gate · RAGAS export |
| Ops | FastAPI · MCP server · Prometheus metrics · JSON traces · LLM circuit breaker and spend caps · bounded worker pools · Docker (non-root, `runtime` and `demo` targets) · compose · K8s (HPA, training and backup CronJobs) · GitHub Actions |

## Docs

Start at [docs/README.md](docs/README.md): plan, requirements, system design
(architecture, forecasting, inventory, agent, RAG, API, scaling, security,
observability, failure modes), tech stack, ADRs, evaluation, runbooks,
step-by-step build guide, and interview notes. Contributor/agent rules:
[CLAUDE.md](CLAUDE.md).

Data is synthetic by design (client data is confidential); the generator
encodes the pathologies real retail data has – see
[data model and flow](docs/03-system-design/data-model-and-flow.md).

The [December product-readiness report](docs/12-next-level/DELIVERY.md) records the browser workflow, local verification, model comparisons and hosted rollout work.

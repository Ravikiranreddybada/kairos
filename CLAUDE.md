# CLAUDE.md – working in the Kairos repo

Kairos = supply-chain decision platform: probabilistic forecasting → inventory
policy → grounded LangGraph copilot, exposed over REST and MCP. Deep docs live
in `docs/` (start at `docs/README.md`); decisions in `docs/05-decisions/`.

**Production-readiness plan:** `docs/10-production-readiness/` (66 tasks, roadmap, tracker `scripts/taskctl.py`).
Codex reads `AGENTS.md` (same invariants as below plus the work protocol). The plan is **build-first** (2026-11-29):
design, code, install libraries, train models, update docs, then `python3 scripts/taskctl.py done <ID>`. No tests,
eval runs, reviews, human answers or phase gates block a task; do not write or run tests for plan tasks unless asked.
`DONE` means built, not tested. Deferred work: `docs/10-production-readiness/11-deferred.md`.

## Hosted environments (keep the live URLs current)

| Part | Where | Notes |
|---|---|---|
| Web UI | Vercel project `kairos-web`, https://kairos-web-mu.vercel.app | Proxies `/v1/*` to the API (`web/api/proxy.ts`) and `/neon-auth/*` to Neon Auth (`web/api/auth.ts`; accounts, ADR-0041). Holds no LLM key. Redeploy: `cd web && vercel deploy --prod` |
| API + LLM | Render service `kairos-api` (`srv-dbbhc0s9v7es73f8lhjg`), https://kairos-api-s6nz.onrender.com | Builds branch `production`. Provider, `KAIROS_GEMINI_API_KEY` and `KAIROS_GEMINI_STRONG_MODEL=gemini-2.5-flash` are Render env vars (set 2026-12-15 because `gemini-3.8-flash` timed out or returned 503 under load; the default in `config.py` is unchanged) (dashboard or `PUT /v1/services/<id>/env-vars/<KEY>`; the CLI cannot set them). Redeploy: `render deploys create srv-dbbhc0s9v7es73f8lhjg` |
| Database | Neon project `still-mouse-69886584`, db `neondb` (Postgres 18) | Wired 2026-12-15: Render has `KAIROS_PG_DSN` (pooled host), `KAIROS_LEDGER_BACKEND=postgres`, `KAIROS_MEMORY_BACKEND=postgres`. The pooled DSN uses the restricted `kairos_app` role. Private workspace names, validated uploads, and published forecasts and model artifacts persist in Neon, alongside the ledger, settings and chat memory. The optional synthetic workspace stays in the image. The container does not migrate on start: after a new migration run `alembic upgrade head` from your machine with `KAIROS_PG_DSN` set to the direct (non-`-pooler`) host in `postgresql+psycopg://` form. The DSN lives only in Render, never in the repo. |

**Branches.** There are two: `main` for day-to-day work and `production` for what is live. Render and Vercel both
deploy `production`, so the live URLs always show it. To release: commit on `main`, push it, fast-forward
`production` (`git push origin main:production`), then redeploy Render (Vercel builds `production` on push). Never
commit to `production` directly or force-push either branch. Dependabot branches are ignored: `web/vercel.json` turns off Vercel builds for `dependabot/**`, and
`.github/dependabot.yml` groups the React packages so they update together.

**Before pushing to `production`** (it is what both hosts deploy):
1. Web change: `cd web && npm run build` must pass. Vercel project `kairos-web` has Root Directory `web`; keep it.
2. Python or Docker change: run `ruff` and the touched tests; read the Dockerfile `demo` stage (Render builds it and
   trains a model during the build, so a settings error there fails the deploy).
3. Render env vars are changed through the API, not the blueprint (`render.yaml` values are only first-time defaults).
4. After deploying, call the live API (`POST /v1/agent/chat` through the Vercel URL) and confirm `status` is `ok`.
   `degraded` means the model call failed (check `render logs -r <id> --type app`).

Standing rule (owner, 2026-12-15): after every change that affects behaviour, release as above so the live URLs
match the code. Update the table when a service changes. Never commit `.env` or put a key in the repo; keys live in
`.env` locally and in the host dashboards.

## Commands

```bash
make setup            # .venv + all extras (dev, mcp, llm, prod, tune)
make seed train       # data → var/warehouse.duckdb, then train + promote a champion
make check            # ruff + mypy + pytest (no service tests) + eval gate; CI also runs `pytest -m service`
.venv/bin/pytest -m "not slow" -q   # fast unit tests only
.venv/bin/kairos ask "Should we reorder SKU002 at S01?"
.venv/bin/kairos eval --gate        # golden-set gate; exits 1 on regression
.venv/bin/kairos ingest csv <dir>   # load real files; bad rows go to quarantine
.venv/bin/kairos drift-check        # retrain after repeated drift (gates still decide)
.venv/bin/kairos reproduce <run_id> # retrain from the run's data snapshot
.venv/bin/kairos --tenant acme train # act for another tenant
make doctor restore-drill           # check settings; backup -> restore -> verify
.venv/bin/kairos ledger-verify      # exits 1 on a broken audit chain or a cut-off audit tail
KAIROS_AUDIT_EXPORT_KEY=... .venv/bin/kairos audit-export --out <file>   # no default signing key
```

`KAIROS_DATA_DIR` picks the state dir (default `var/`). Use a temp dir for experiments so you never clobber `var/`.

## Layout (dependencies point down only)

```
src/kairos/
  api/ mcp_server/ cli.py      delivery – thin; no business logic (api: executors, idempotency, middleware)
  ingest/ ops/                 connectors -> contracts -> upsert/quarantine; ledger verify, backup, doctor
  tenancy.py                   tenant id rules; bootstrap.TenantSystems builds one System per tenant
  agent/                       graph.py (LangGraph), tools.py (THE tool registry), sql_guard.py, memory.py
  llm/ rag/                    client.py (Claude + FakeLLM), breaker.py (circuit breaker, budgets), guardrails, cache, embeddings; hybrid retrieval + corpus/
  decisions/                   ledger.py: proposals, four-eyes sign-off, hash-chained audit, lessons (humans write via API only)
  forecasting/ inventory/ anomaly/   models, foundation, features, backtest, conformal, reconcile, registry, pipeline, service, monitor; policy, simulate (Monte-Carlo), network (DC pooling)
  data/                        synthetic generator, contracts, DuckDB warehouse
  config.py observability.py bootstrap.py   settings, logs/spans/metrics, composition root
```

`bootstrap.build()` is the only place concrete classes are wired. API, MCP, CLI and tests all use it.

## Invariants – do not break these

1. **No leakage.** Every lag/rolling feature is shifted by ≥ horizon (`features.lag_set`). `test_features_do_not_leak_future_target` must pass.
2. **Stockout days are censored demand**: masked in targets, lag features and metrics (`metrics.summarize`). Never score against them.
3. **Models ship only through gates** (`registry.evaluate_gates`). The champion is re-scored on the challenger's folds. Do not add a code path that writes `fact_forecast` outside `pipeline._publish` (rollback uses `publish_run`). Gates include a Diebold–Mariano test (ADR-0014). Segments come from data (`segmentation.py`), never from generator labels.
4. **Tools are read-only.** No tool may write data or call external side-effecting systems. The decision ledger is written only by `/v1/decisions/*` with human keys (approver ≠ proposer); `decision_history` only reads it.
   Never mutate the shared `ToolContext`; per-request values go through `Copilot._session_ctx` (ADR-0016).
5. **All LLM-written SQL goes through `sql_guard.guard`** and runs with `timeout_s`. Parse with sqlglot; never validate SQL with regex. The DuckDB engine is opened with external access off – do not turn it on (ADR-0015).
6. **Numbers in answers come from tools.** Keep the grounding verifier in the graph; don't cache ungrounded answers.
7. **One tool registry.** Add capabilities in `agent/tools.py::TOOLS`; mirror the signature in `mcp_server/server.py`.
8. **Prompt-cache stability.** `SYSTEM_PROMPT` stays byte-stable (no timestamps, no per-user data); tool definitions stay sorted; per-user preferences go in the user turn.
9. **Config only via `Settings`.** No `os.environ` reads outside `config.py` (exception: optional `MLFLOW_TRACKING_URI` mirror).

## Claude API usage (src/kairos/llm/client.py)

- Models: strong `claude-opus-5-5` (effort `high`), fast `claude-haiku-5-5` (effort `low`). Thinking is adaptive/always on – control depth with `output_config.effort`; never send `budget_tokens` or `thinking: disabled`.
- `tool_choice` must stay `{"type": "auto"}` – forced `any`/`tool` returns 400 on current models.
- In the tool loop append the full `response.content` (thinking blocks included) as the assistant turn.
- Strong tier sends `betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`; always check `stop_reason == "refusal"`.
- Map SDK errors: `BadRequestError` → `LLMBadRequest` (bug); auth/429/5xx/connection → `LLMUnavailable` (graph degrades).
- Gemini (`llm/gemini.py`, ADR-0039) is the other provider, same error mapping. Keep `thoughtSignature` on assistant blocks.

## Testing rules

These apply when you write or run tests. Production-readiness plan tasks do not require it (see above); CI still
runs the existing suite and eval gate on push.

- CI and tests use `FakeLLM` (`KAIROS_LLM_PROVIDER=fake`, default). Never require an API key in tests.
- New tool or agent behaviour → add golden cases to `src/kairos/evals/golden.jsonl` with `reference_sql` (computed truth) rather than hard-coded numbers, and a FakeLLM planning rule if needed.
- Integration tests share one trained session fixture (`tests/conftest.py`, 2 stores × 6 SKUs); keep golden questions that need S03/S04/SKU007+ out of the in-test gate (handled by id filtering).
- Do not lower `evals/thresholds.json` to make a change pass. Fix the change or write an ADR.

## Gotchas

- DuckDB is single-writer: stop the API before running `kairos train` on the same file (or use `POST /v1/admin/train`).
- pandas 3 defaults to string dtype – compare with `pd.api.types`, not `dtype == object`.
- `mcp` is 2.x: `from mcp.server.mcpserver import MCPServer` (FastMCP was renamed).
- `trace()` context is not safe across SSE generator threads – `Copilot.stream` creates its trace id directly.
- On a busy many-core host set `OMP_NUM_THREADS=4`; uncapped training can be hundreds of times slower.
- LightGBM on macOS needs `libomp` (`brew install libomp`).
- Changing GBM features makes the old champion's what-if/explain unavailable (skew guard) until `kairos train` promotes a new run.
- Admin routes (`/v1/admin/*`) need a key from `KAIROS_ADMIN_API_KEYS` (dev: `dev-admin-key`). Approve/reject needs `KAIROS_APPROVER_API_KEYS` (dev: `dev-approver-key`).
- Simulation is seeded (`settings.seed`): keep it that way, the cache and the eval rely on repeatable numbers.
- Foundation models are optional (`.[foundation]`, torch). Never import `chronos`/`torch` at module top level; tests inject a stub predictor.
- Logs go to stderr; CLI JSON results go to stdout.
- Every Postgres statement runs in `infra.pg.tenant_transaction`; a new tenant table needs `tenant_id` and forced RLS in its migration, and an entry in `ops/doctor.RLS_TABLES`.
- A new `/v1` route takes its `System` from `read_system`/`approver_system`/`admin_system`; a new mutating route also takes an `IdempotentCall`. Blocking work goes to a pool in `api/executors.py`.
- Postgres roles: superuser/BYPASSRLS is refused in prod and for non-default tenants. Backups use a separate BYPASSRLS role (`docs/07-runbooks/`).

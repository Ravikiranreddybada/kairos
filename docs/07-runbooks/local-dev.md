# Runbook: local development

## First run (≈ 2 minutes)

```bash
make setup                 # venv + all extras
make seed                  # var/warehouse.duckdb (35,040 rows)
make train                 # backtest 4 models, calibrate, gate, promote (~25 s)
make ask Q="Should we reorder SKU002 at S01?"
make serve                 # http://localhost:8000/docs  (X-API-Key: dev-key)
```

## Daily loop

```bash
make check                 # ruff + mypy + pytest + eval gate  (what CI runs)
pytest -m "not slow" -q    # unit tests only, seconds
```

## Load real files

```bash
.venv/bin/kairos ingest csv data/incoming/                # sales.csv, skus.csv, ... or .parquet
.venv/bin/kairos ingest csv exports/pos.csv --table sales --mapping map.json
.venv/bin/kairos ingest s3 s3://bucket/prefix
```

`map.json` is `{"fact_sales": {"qty": "units_sold"}}` (source column to canonical column). Columns
and rules: `TABLE_CONTRACTS` in `src/kairos/data/contracts.py`. Rejected rows are in the
`quarantine` table with reason codes, runs in `ingest_runs`. The same content is not loaded twice
(`--force` reloads). Stop the API first (DuckDB single writer).

## Operate

```bash
make doctor                      # check settings
.venv/bin/kairos ledger-verify   # every tenant's audit chain
make restore-drill               # backup -> restore into a temp dir -> verify (stop the API first)
.venv/bin/kairos --tenant acme train      # another tenant (see tenancy.md)
```

## Use the real model

```bash
export KAIROS_LLM_PROVIDER=gemini             # or anthropic
export KAIROS_GEMINI_API_KEY=...              # for anthropic use the line below
export KAIROS_ANTHROPIC_API_KEY=sk-ant-...      # or `ant auth login`
make ask Q="Compare the reorder needs of SKU002 and SKU008 at S01 and explain why"
make eval                  # same golden set, real model (costs money)
```

## Connect the MCP server to Claude Code / Claude Desktop

```bash
claude mcp add kairos -- /abs/path/.venv/bin/kairos mcp
```
Claude Desktop `claude_desktop_config.json`:
```json
{"mcpServers": {"kairos": {"command": "/abs/path/.venv/bin/kairos", "args": ["mcp"],
                           "env": {"KAIROS_DATA_DIR": "/abs/path/var"}}}}
```

## Full stack with metrics

```bash
make up        # web :8080, api :8000, prometheus :9090, grafana :3000 (admin/admin), loki :3100
make down
```

`make up` copies `.env.example` to `.env` if there is none, runs the one-shot `bootstrap` job
(seed + train + promote a champion into the `kairos-data` volume), then starts the API and the
web UI. Open the UI on http://localhost:8080: nginx serves the built app and adds `X-API-Key` on
`/v1` calls (`KAIROS_WEB_API_KEY`, default `dev-key`), so the browser never holds a key.

If a default host port is taken, move it with `KAIROS_API_PORT`, `KAIROS_WEB_PORT`,
`PROMETHEUS_PORT`, `GRAFANA_PORT` or `LOKI_PORT` (in the shell or in `.env`). Compose pins
`KAIROS_DATA_DIR=/data` for `bootstrap` and `api`, whatever `.env` says, so both share the volume.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `/readyz` 503 | No champion | `make train` |
| `lightgbm` import error on macOS | missing OpenMP | `brew install libomp` |
| `IO Error: Could not set lock` | Another process holds the DuckDB file | Stop the API before `kairos train`, or use `/v1/admin/train` |
| `make up`: `Bind for 0.0.0.0:<port> failed` | Another program has that host port | Set the matching `*_PORT` variable, e.g. `KAIROS_WEB_PORT=18080 make up` |
| Agent answers `degraded` | LLM unavailable, bad key, open circuit breaker or spent daily budget | Check key; `/readyz` shows `llm.breakers` and spend; logs show `llm.call` |
| 413 / 431 | Body over 64 KiB / headers over 16 KiB | `KAIROS_MAX_BODY_BYTES`, `KAIROS_MAX_HEADER_BYTES` |
| 503 `... workers are busy` | A worker pool and its queue are full | Retry; raise `KAIROS_QUERY_WORKERS` or `KAIROS_AGENT_WORKERS` |
| Browser CORS error | Origin not allowed | `KAIROS_CORS_ORIGINS` (dev default `http://localhost:5173`) |

## Load gates, drift and reproduction

A file that fails freshness or volume checks is blocked whole (`--force` for a deliberate backfill);
rules live in `src/kairos/data/contract_specs/`. `kairos drift-check` retrains after repeated drift.
`kairos reproduce <run_id>` retrains from the run's data snapshot. `make test` skips service tests;
run them with `make services-up` and `pytest -m service` (see `.github/workflows/ci.yml` for the variables).

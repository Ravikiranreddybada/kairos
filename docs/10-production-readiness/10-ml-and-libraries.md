# 10 - Libraries and model training

## Install

```bash
make setup                                   # .venv + dev, mcp, llm extras
# locked install with production and foundation extras (list EVERY extra you want:
# `uv sync` removes the ones you leave out):
uv sync --frozen --extra dev --extra mcp --extra llm --extra prod --extra foundation
```

Add a dependency: edit `pyproject.toml` (optional extra unless the default path imports it), run `make lock`, sync again.

## Extras

| Extra | Libraries | State (2026-11-29, this checkout's `.venv`) | Used by |
|---|---|---|---|
| core | numpy, pandas, scikit-learn, statsmodels, lightgbm, duckdb, ... | installed | everything |
| `prod` | alembic, sqlalchemy, psycopg, boto3, redis, pyjwt | installed | platform tasks |
| `llm`, `mcp` | anthropic, mcp | installed | copilot, MCP |
| `foundation` | torch, chronos-forecasting | declared, **not installed** | ADR-0018, P3-01 |
| `tracking` | mlflow | declared | optional model tracking |
| `otel` | opentelemetry-sdk, OTLP exporter | to add | P1-04 |
| `tune` | optuna | to add | P2-01 |
| (new) | neuralforecast | to add | P3-01 |
| (new) | kubernetes | to add | P1-09 |
| (new) | presidio-analyzer (optional) | to add | P2-10 |
| (new) | pyarrow (if needed) | to add | P2-05 |

P1-01 also needs the `pgvector` extension, so a pgvector Postgres image.

## Train models

```bash
make seed        # synthetic data -> var/warehouse.duckdb
make train       # backtest, select, calibrate, gate, promote
```

With the Chronos foundation candidate (after installing `foundation`; downloads model weights on first use):

```bash
KAIROS_FOUNDATION_MODEL=chronos .venv/bin/kairos train
```

`foundation_model_id` defaults to `amazon/chronos-bolt-small` (`config.py`).

- Use `KAIROS_DATA_DIR=<temp dir>` for experiments so `var/` stays intact.
- Promotion is automatic: a challenger that does not beat the champion is not promoted. No human step.
- Record real numbers in `docs/06-evaluation/results.md` when a task changes models.

## Hardware seen on this machine (2026-11-29)

32 CPUs, 62 GB RAM, one NVIDIA L4 (23 GB, about 12 GB already in use), Docker present, `kubectl` not found.
`chronos_predictor` loads on CPU (`device_map="cpu"` in `foundation.py`). Using the GPU needs a code change
and a CUDA build of torch.

## Services for the optional backends

```bash
make services-up      # Postgres, Redis, MinIO (docker-compose.test.yml)
make migrate          # needs KAIROS_PG_DSN
make services-down
```

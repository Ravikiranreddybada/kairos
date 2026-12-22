# syntax=docker/dockerfile:1.7
# Targets:
#   runtime  production: no data baked in; the champion comes from the artifact store (default)
#   demo     runtime + synthetic data and a trained champion, for hosts with no persistent disk
# Pick with `--target`, or with BUILD_TARGET where `--target` is unavailable (Render passes
# service environment variables to the build as build args).
ARG BUILD_TARGET=runtime
# ---- build: compile wheels once, keep the runtime image small ------------------
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --extra llm --extra mcp --extra prod --no-editable

# ---- base: everything but data ----------------------------------------------
FROM python:3.12-slim AS base
# libgomp1: OpenMP runtime required by LightGBM
# upgrade: pick up OS security fixes newer than the base image (the CI scan fails on them).
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*
# OMP_NUM_THREADS: LightGBM uses host core count, which oversubscribes CPU-limited containers
# (a backtest fold took ~10 min on Render's builder instead of seconds).
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KAIROS_DATA_DIR=/data OMP_NUM_THREADS=2
COPY --from=build /src/.venv /src/.venv
ENV PATH="/src/.venv/bin:$PATH"
RUN useradd --uid 10001 --create-home kairos && mkdir -p /data && chown kairos /data
USER kairos
WORKDIR /home/kairos
# `alembic upgrade head` runs from here when a Postgres backend is selected.
COPY alembic.ini ./
COPY migrations ./migrations
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s CMD curl -fsS localhost:${PORT:-8000}/healthz || exit 1
CMD ["sh", "-c", "exec kairos serve --host 0.0.0.0 --port ${PORT:-8000}"]

# ---- runtime: the production image ------------------------------------------
FROM base AS runtime

# ---- demo: warehouse and a promoted champion baked in ------------------------
# Free hosts have no persistent disk and too little RAM to train at boot.
FROM base AS demo
ARG KAIROS_DATA_END=
ENV KAIROS_DEMO_DATA_DIR=/home/kairos/sample
RUN export KAIROS_DATA_DIR="$KAIROS_DEMO_DATA_DIR" \
    KAIROS_DATA_END="${KAIROS_DATA_END:-$(date -u -d yesterday +%F)}" \
    && kairos --tenant sample-demo seed && kairos --tenant sample-demo train

# ---- default target ---------------------------------------------------------
FROM ${BUILD_TARGET} AS final

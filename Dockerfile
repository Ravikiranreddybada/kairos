# syntax=docker/dockerfile:1.7
# ---- build: install the exact frozen dependency graph --------------------------
FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.12-slim AS build
COPY --from=uv /uv /uvx /bin/
WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --extra llm --extra mcp --no-editable

# ---- runtime ----------------------------------------------------------------
FROM python:3.12-slim AS runtime
# libgomp1: OpenMP runtime required by LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*
# OMP_NUM_THREADS: LightGBM uses host core count, which oversubscribes CPU-limited containers
# (a backtest fold took ~10 min on Render's builder instead of seconds).
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KAIROS_DATA_DIR=/data OMP_NUM_THREADS=2
ENV VIRTUAL_ENV=/opt/kairos/.venv PATH="/opt/kairos/.venv/bin:$PATH"
COPY --from=build /src/.venv /opt/kairos/.venv
RUN useradd --uid 10001 --create-home kairos && mkdir -p /data && chown kairos /data
USER kairos
WORKDIR /home/kairos
# Bake warehouse + a promoted champion into the image: free hosts have no persistent disk
# and too little RAM to train at boot. Set BAKE_DATA=0 to skip (compose trains in a job).
ARG BAKE_DATA=1
RUN if [ "$BAKE_DATA" = "1" ]; then kairos seed && kairos train; fi
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s CMD curl -fsS localhost:${PORT:-8000}/healthz || exit 1
CMD ["sh", "-c", "exec kairos serve --host 0.0.0.0 --port ${PORT:-8000}"]

PY ?= .venv/bin/python
BIN = .venv/bin
UV ?= python3 -m uv

.PHONY: setup lock seed train serve ask eval test lint type check plan-audit plan-board services-up services-down migrate docker up down mcp clean

setup:            ## create venv + install everything
	python3 -m pip install --user "uv==0.13.9"
	$(UV) sync --frozen --extra dev --extra mcp --extra llm

lock:             ## resolve the Python 3.12 dependency graph after editing pyproject.toml
	$(UV) lock --python 3.12

seed:             ## generate synthetic data into var/warehouse.duckdb
	$(BIN)/kairos seed

train:            ## backtest, select, calibrate, gate, promote
	$(BIN)/kairos train

serve:            ## REST API on :8000 (docs at /docs)
	$(BIN)/kairos serve

ask:              ## make ask Q="Should we reorder SKU002 at S01?"
	$(BIN)/kairos ask "$(Q)"

eval:             ## golden-set eval with CI gate
	$(BIN)/kairos eval --gate

mcp:              ## MCP server on stdio
	$(BIN)/kairos mcp

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check src tests

type:
	$(BIN)/mypy src

check: lint type test eval   ## everything CI runs

plan-audit:       ## production-readiness plan: files consistent, no false DONE
	python3 scripts/taskctl.py audit

plan-board:       ## production-readiness plan: refresh docs/10-production-readiness/STATUS.md
	python3 scripts/taskctl.py board

services-up:     ## Postgres, Redis, MinIO for -m service tests
	docker compose -f docker-compose.test.yml up -d --wait

services-down:
	docker compose -f docker-compose.test.yml down -v

migrate:          ## alembic upgrade head on KAIROS_PG_DSN
	$(BIN)/alembic upgrade head

docker:
	docker build -t kairos:local .

up:
	cp -n .env.example .env 2>/dev/null || true; docker compose up --build

down:
	docker compose down -v

clean:
	rm -rf var .pytest_cache .mypy_cache .ruff_cache

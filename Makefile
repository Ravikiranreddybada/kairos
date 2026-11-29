PY ?= .venv/bin/python
BIN = .venv/bin

.PHONY: services-up services-down migrate lock setup seed train serve ask eval test lint type check plan-audit plan-board docker up down mcp clean

services-up:       ## start isolated test services
	docker compose -p kairos-test -f docker-compose.test.yml up -d --wait

services-down:     ## stop isolated test services (retain data volumes)
	docker compose -p kairos-test -f docker-compose.test.yml down

migrate:           ## migrate the database selected by KAIROS_PG_DSN
	$(BIN)/alembic upgrade head

lock:             ## update the dependency lock with Python 3.12
	uv lock --python 3.12

setup:            ## create venv + install everything
	python3 -m venv .venv && $(BIN)/pip install -U pip && $(BIN)/pip install -e ".[dev,mcp,llm]"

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

plan-audit:       ## production-readiness plan: task files readable, links resolve
	python3 scripts/taskctl.py audit

plan-board:       ## production-readiness plan: refresh docs/10-production-readiness/STATUS.md
	python3 scripts/taskctl.py board

docker:
	docker build -t kairos:local .

up:
	cp -n .env.example .env 2>/dev/null || true; docker compose up --build

down:
	docker compose down -v

clean:
	rm -rf var .pytest_cache .mypy_cache .ruff_cache

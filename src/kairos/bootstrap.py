"""Composition root: the only place where concrete implementations are wired.

API, MCP server, CLI and tests all build the system through ``build()`` so
they cannot drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from kairos.agent.graph import Copilot
from kairos.agent.memory import Memory
from kairos.agent.tools import ToolContext
from kairos.config import Settings, get_settings
from kairos.data.protocol import WarehouseProtocol
from kairos.data.synthetic import generate
from kairos.data.warehouse import Warehouse
from kairos.decisions.ledger import DecisionLedger
from kairos.forecasting.service import ForecastService
from kairos.llm.cache import SemanticCache
from kairos.llm.client import LLMClient, build_client
from kairos.llm.embeddings import HashingEmbedder
from kairos.rag.index import HybridIndex
from kairos.rag.tree import DocTree


@dataclass
class System:
    settings: Settings
    wh: WarehouseProtocol
    forecasts: ForecastService
    index: HybridIndex
    ctx: ToolContext
    copilot: Copilot

    @property
    def ledger(self) -> DecisionLedger:
        assert self.ctx.ledger is not None
        return self.ctx.ledger


def open_warehouse(settings: Settings, read_only: bool = False) -> WarehouseProtocol:
    """The only place a serving warehouse is constructed (ADR-0024)."""
    if settings.warehouse_backend == "postgres":
        from kairos.data.pg_warehouse import PgWarehouse

        assert settings.pg_dsn is not None
        return PgWarehouse(settings.pg_dsn, snapshot_path=settings.sql_snapshot_path)
    return Warehouse(settings.warehouse_path, read_only=read_only)


def open_ledger(settings: Settings) -> DecisionLedger:
    """The only place a decision ledger is constructed (ADR-0025)."""
    if settings.ledger_backend == "postgres":
        from kairos.decisions.pg_ledger import PgDecisionLedger

        assert settings.pg_dsn is not None
        return PgDecisionLedger(settings.pg_dsn)
    return DecisionLedger(settings.decisions_path if settings.env != "test" else ":memory:")


def open_memory(settings: Settings) -> Memory:
    if settings.memory_backend == "postgres":
        from kairos.agent.pg_memory import PgMemory

        assert settings.pg_dsn is not None
        return PgMemory(settings.pg_dsn)
    return Memory(settings.memory_path if settings.env != "test" else ":memory:")


def seed(settings: Settings, wh: WarehouseProtocol | None = None) -> WarehouseProtocol:
    wh = wh or open_warehouse(settings)
    wh.load(generate(settings.n_stores, settings.n_skus, settings.history_days, seed=settings.seed))
    return wh


def build(settings: Settings | None = None, llm: LLMClient | None = None, wh: WarehouseProtocol | None = None,
          use_cache: bool = True) -> System:
    settings = settings or get_settings()
    wh = wh or open_warehouse(settings)
    # ForecastService only uses query/sales/table, which every backend provides.
    forecasts = ForecastService(cast(Warehouse, wh), settings)
    # Text-to-SQL never touches Postgres: it gets the read-only DuckDB snapshot (ADR-0015, ADR-0024).
    sql_wh = cast(Warehouse, wh)
    if settings.warehouse_backend == "postgres":
        from kairos.data.pg_warehouse import PgWarehouse

        if isinstance(wh, PgWarehouse) and not settings.sql_snapshot_path.exists():
            wh.export_snapshot()
        sql_wh = Warehouse(settings.sql_snapshot_path, read_only=True)
    embedder = HashingEmbedder()
    index = HybridIndex.from_dir(embedder=embedder)
    ledger = open_ledger(settings)
    ctx = ToolContext(wh=sql_wh, forecasts=forecasts, index=index, sql_timeout_s=settings.sql_timeout_s,
                      ledger=ledger, tree=DocTree.from_dir())
    memory = open_memory(settings)
    cache: SemanticCache | None = None
    if use_cache and settings.cache_backend == "redis":
        from kairos.infra.redis import make_redis
        from kairos.llm.redis_cache import RedisSemanticCache

        assert settings.redis_url is not None
        cache = RedisSemanticCache(embedder, make_redis(settings.redis_url), settings.semantic_cache_threshold,
                                   ttl_s=settings.cache_ttl_s, max_per_scope=settings.cache_max_per_scope)
    elif use_cache:
        cache = SemanticCache(embedder, settings.semantic_cache_threshold, ttl_s=settings.cache_ttl_s)
    copilot = Copilot(ctx, llm or build_client(settings), settings, memory=memory, cache=cache)
    return System(settings, wh, forecasts, index, ctx, copilot)

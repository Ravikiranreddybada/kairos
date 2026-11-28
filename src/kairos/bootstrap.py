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
from kairos.data.stores import LedgerStore, MemoryStore
from kairos.data.synthetic import generate
from kairos.data.warehouse import Warehouse
from kairos.decisions.ledger import DecisionLedger
from kairos.forecasting.registry import LocalArtifactStore, Registry
from kairos.forecasting.service import ForecastService
from kairos.llm.cache import CacheBackend, SemanticCache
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


def _build_warehouse(settings: Settings) -> WarehouseProtocol:
    if settings.warehouse_backend == "duckdb":
        return Warehouse(settings.warehouse_path)
    if not settings.pg_dsn:
        raise ValueError("KAIROS_PG_DSN is required for the postgres warehouse backend")
    from kairos.data.pg_warehouse import PgWarehouse

    snapshot = Warehouse(settings.warehouse_path)
    return PgWarehouse(settings.pg_dsn, snapshot=snapshot)


def _require_pg_dsn(settings: Settings) -> str:
    if not settings.pg_dsn:
        raise ValueError("KAIROS_PG_DSN is required for a postgres state backend")
    return settings.pg_dsn


def _build_ledger(settings: Settings) -> LedgerStore:
    if settings.ledger_backend == "local":
        return DecisionLedger(settings.decisions_path if settings.env != "test" else ":memory:")
    from kairos.decisions.pg_ledger import PgDecisionLedger

    return PgDecisionLedger(_require_pg_dsn(settings))


def _build_memory(settings: Settings) -> MemoryStore:
    if settings.memory_backend == "local":
        return Memory(settings.memory_path if settings.env != "test" else ":memory:")
    from kairos.agent.pg_memory import PgMemory

    return PgMemory(_require_pg_dsn(settings))


def _build_registry(settings: Settings) -> Registry:
    if settings.artifact_backend == "local":
        return Registry(LocalArtifactStore(settings.registry_dir))
    from kairos.forecasting.s3_store import S3ArtifactStore

    return Registry(
        S3ArtifactStore(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            region=settings.s3_region,
        )
    )


def _build_cache(settings: Settings, embedder: HashingEmbedder) -> CacheBackend:
    if settings.cache_backend == "memory":
        return SemanticCache(
            embedder,
            settings.semantic_cache_threshold,
            ttl_s=settings.cache_ttl_s,
            max_items=settings.cache_max_items,
        )
    from kairos.infra.redis import redis_client
    from kairos.llm.redis_cache import RedisSemanticCache

    return RedisSemanticCache(
        redis_client(settings.redis_url),
        embedder,
        settings.semantic_cache_threshold,
        ttl_s=settings.cache_ttl_s,
        max_items=settings.cache_max_items,
    )


def seed(settings: Settings, wh: WarehouseProtocol | None = None) -> WarehouseProtocol:
    wh = wh or _build_warehouse(settings)
    wh.load(generate(settings.n_stores, settings.n_skus, settings.history_days, seed=settings.seed))
    return wh


def build(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    wh: WarehouseProtocol | None = None,
    use_cache: bool = True,
) -> System:
    settings = settings or get_settings()
    wh = wh or _build_warehouse(settings)
    forecasts = ForecastService(cast(Warehouse, wh), settings, registry=_build_registry(settings))
    embedder = HashingEmbedder()
    index = HybridIndex.from_dir(embedder=embedder)
    ledger = _build_ledger(settings)
    tool_wh = getattr(wh, "snapshot", None) or wh
    ctx = ToolContext(
        wh=cast(Warehouse, tool_wh),
        forecasts=forecasts,
        index=index,
        sql_timeout_s=settings.sql_timeout_s,
        ledger=cast(DecisionLedger, ledger),
        tree=DocTree.from_dir(),
    )
    memory = _build_memory(settings)
    cache = _build_cache(settings, embedder) if use_cache else None
    copilot = Copilot(
        ctx,
        llm or build_client(settings),
        settings,
        memory=cast(Memory, memory),
        cache=cast(SemanticCache, cache),
    )
    return System(settings, wh, forecasts, index, ctx, copilot)

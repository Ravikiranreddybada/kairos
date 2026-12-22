"""Composition root: the only place where concrete implementations are wired.

API, MCP server, CLI and tests all build the system through ``build()`` so
they cannot drift apart.

Tenancy (ADR-0029): one ``System`` per tenant, each with its own warehouse,
registry, ledger, memory and tool context. Only stateless or tenant-scoped
parts (LLM client, document index, answer cache) are shared.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date, timedelta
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
from kairos.observability import get_logger
from kairos.rag.index import HybridIndex
from kairos.rag.tree import DocTree
from kairos.tenancy import DEFAULT_TENANT, validate_tenant_id
from kairos.workspaces import ACCOUNT_PREFIX, DEMO_TENANT

log = get_logger(__name__)


@dataclass
class Shared:
    """Components every tenant's system reuses. None of them holds tenant data unscoped."""

    llm: LLMClient
    embedder: HashingEmbedder
    index: HybridIndex
    tree: DocTree
    cache: CacheBackend | None


@dataclass
class System:
    settings: Settings
    wh: WarehouseProtocol
    forecasts: ForecastService
    index: HybridIndex
    ctx: ToolContext
    copilot: Copilot
    shared: Shared | None = None

    @property
    def ledger(self) -> DecisionLedger:
        assert self.ctx.ledger is not None
        return self.ctx.ledger


def _require_pg_dsn(settings: Settings) -> str:
    if not settings.pg_dsn:
        raise ValueError("KAIROS_PG_DSN is required for a postgres backend")
    return settings.pg_dsn


def _prepare_postgres(settings: Settings) -> str:
    """The DSN, after checking that this role cannot ignore tenant isolation."""
    dsn = _require_pg_dsn(settings)
    from kairos.infra.pg import register_tenant, require_rls

    require_rls(dsn, settings.tenant_id, settings.env)
    if settings.tenant_id != DEFAULT_TENANT:
        register_tenant(dsn, settings.tenant_id)
    return dsn


def build_warehouse(settings: Settings) -> WarehouseProtocol:
    if settings.warehouse_backend == "duckdb":
        return Warehouse(settings.warehouse_path)
    dsn = _prepare_postgres(settings)
    from kairos.data.pg_warehouse import PgWarehouse

    snapshot = Warehouse(settings.warehouse_path)
    return PgWarehouse(dsn, snapshot=snapshot, tenant_id=settings.tenant_id)


def build_ledger(settings: Settings) -> LedgerStore:
    if settings.ledger_backend == "local":
        return DecisionLedger(settings.decisions_path if settings.env != "test" else ":memory:")
    dsn = _prepare_postgres(settings)
    from kairos.decisions.pg_ledger import PgDecisionLedger

    return PgDecisionLedger(dsn, tenant_id=settings.tenant_id)


def _build_memory(settings: Settings) -> MemoryStore:
    if settings.memory_backend == "local":
        return Memory(settings.memory_path if settings.env != "test" else ":memory:")
    dsn = _prepare_postgres(settings)
    from kairos.agent.pg_memory import PgMemory

    return PgMemory(dsn, tenant_id=settings.tenant_id)


def build_registry(settings: Settings) -> Registry:
    """The model registry of ``settings.tenant_id``: one champion per tenant."""
    if settings.tenant_id.startswith(ACCOUNT_PREFIX) and settings.pg_dsn:
        from kairos.forecasting.pg_store import PgArtifactStore

        return Registry(PgArtifactStore(settings.pg_dsn, settings.tenant_id))
    if settings.artifact_backend == "local":
        return Registry(LocalArtifactStore(settings.registry_dir))
    from kairos.forecasting.s3_store import S3ArtifactStore

    tenant = settings.tenant_id
    return Registry(
        S3ArtifactStore(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            region=settings.s3_region,
            prefix="" if tenant == DEFAULT_TENANT else f"tenants/{tenant}/",
            sse=settings.s3_sse,
            kms_key_id=settings.s3_kms_key_id,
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


def _build_shared(settings: Settings, llm: LLMClient | None, use_cache: bool) -> Shared:
    embedder = HashingEmbedder()
    if settings.index_backend == "postgres":
        from kairos.rag.pg_index import PgIndex
        index = cast(HybridIndex, PgIndex(_require_pg_dsn(settings), settings.tenant_id, embedder))
    else:
        index = HybridIndex.from_dir(embedder=embedder)
    return Shared(
        llm=llm or build_client(settings),
        embedder=embedder,
        index=index,
        tree=DocTree.from_dir(),
        cache=_build_cache(settings, embedder) if use_cache else None,
    )


def seed(settings: Settings, wh: WarehouseProtocol | None = None) -> WarehouseProtocol:
    wh = wh or build_warehouse(settings)
    end = settings.data_end or date.today() - timedelta(days=1)
    wh.load(
        generate(
            settings.n_stores, settings.n_skus, settings.history_days, str(end), settings.seed
        )
    )
    return wh


def build(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    wh: WarehouseProtocol | None = None,
    use_cache: bool = True,
    shared: Shared | None = None,
) -> System:
    """Wire the system of ``settings.tenant_id``. Pass ``shared`` to add another tenant."""
    settings = settings or get_settings()
    shared = shared or _build_shared(settings, llm, use_cache)
    wh = wh or build_warehouse(settings)
    hydrate = getattr(wh, "hydrate_snapshot", None)
    if hydrate is not None:
        try:
            hydrate()
        except Exception:  # an unmigrated or briefly unavailable database must not stop startup
            log.warning("could not load the SQL snapshot from postgres", exc_info=True)
    forecasts = ForecastService(cast(Warehouse, wh), settings, registry=build_registry(settings))
    ledger = build_ledger(settings)
    tool_wh = getattr(wh, "snapshot", None) or wh
    ctx = ToolContext(
        wh=cast(Warehouse, tool_wh),
        forecasts=forecasts,
        index=cast(HybridIndex, shared.index),
        sql_timeout_s=settings.sql_timeout_s,
        ledger=cast(DecisionLedger, ledger),
        tree=shared.tree,
    )
    for_tenant = getattr(shared.llm, "for_tenant", None)  # per-tenant LLM budget
    copilot = Copilot(
        ctx,
        for_tenant(settings.tenant_id) if for_tenant else shared.llm,
        settings,
        memory=cast(Memory, _build_memory(settings)),
        cache=cast(SemanticCache, shared.cache),
    )
    return System(settings, wh, forecasts, shared.index, ctx, copilot, shared)


class TooManyTenants(RuntimeError):
    """This process already holds ``max_tenants`` tenant systems."""


class TenantSystems:
    """Lazily builds and keeps one ``System`` per tenant around a base system."""

    def __init__(self, base: System) -> None:
        self.base = base
        self._others: dict[str, System] = {}
        self._lock = threading.Lock()

    def get(self, tenant_id: str) -> System:
        if tenant_id == self.base.settings.tenant_id:
            return self.base
        validate_tenant_id(tenant_id)
        with self._lock:
            found = self._others.get(tenant_id)
            if found is None:
                if len(self._others) + 1 >= self.base.settings.max_tenants:
                    raise TooManyTenants(f"tenant limit of {self.base.settings.max_tenants} reached")
                settings = self.base.settings.for_tenant(tenant_id)
                warehouse = None
                if tenant_id.startswith(ACCOUNT_PREFIX) and settings.pg_dsn:
                    settings = settings.model_copy(update={"warehouse_backend": "postgres"})
                if tenant_id == DEMO_TENANT and settings.demo_data_dir:
                    settings = settings.model_copy(update={
                        "data_dir": settings.demo_data_dir,
                        "warehouse_backend": "duckdb",
                        "artifact_backend": "local",
                        "ledger_backend": "local",
                        "memory_backend": "local",
                    })
                    warehouse = Warehouse(settings.warehouse_path, read_only=True)
                found = build(settings, wh=warehouse, shared=self.base.shared)
                self._others[tenant_id] = found
            return found

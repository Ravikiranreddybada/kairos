"""Typed runtime configuration.

All settings come from env vars prefixed ``KAIROS_`` (or a ``.env`` file).
Nothing else in the codebase reads ``os.environ`` directly; this keeps
configuration auditable and testable.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_TENANT = "default"
_TENANT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")


def validate_tenant_id(tenant_id: str) -> str:
    """A tenant id ends up in file paths, S3 prefixes and cache keys, and it comes from a JWT claim or a key
    record. Accept only ``[a-z0-9][a-z0-9_-]{0,62}``: no dots, slashes, spaces, newlines or capitals."""
    if not isinstance(tenant_id, str) or not _TENANT_RE.fullmatch(tenant_id):
        raise ValueError(f"invalid tenant id {tenant_id!r}: use 1-63 chars of a-z, 0-9, '_' or '-', starting "
                         "with a letter or digit")
    return tenant_id


class TenantQuota(BaseModel):
    """Per-tenant limits. ``rpm`` = requests per minute (0 = no cap); ``llm_daily_usd`` = UTC-day LLM spend (0 = no cap)."""

    rpm: int = Field(0, ge=0)
    llm_daily_usd: float = Field(0.0, ge=0)


TLS_SSLMODES = frozenset({"verify-full", "verify-ca", "require"})


def dsn_sslmode(dsn: str) -> str | None:
    """The ``sslmode`` of a libpq DSN, URI (``?sslmode=``) or keyword (``sslmode=``) style. None if unset."""
    from urllib.parse import parse_qs, urlsplit

    if "://" in dsn:
        vals = parse_qs(urlsplit(dsn).query).get("sslmode")
        return vals[-1] if vals else None
    for part in dsn.split():
        key, _, val = part.partition("=")
        if key == "sslmode":
            return val
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KAIROS_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    data_dir: Path = Path("var")

    # --- Data ---------------------------------------------------------------
    n_stores: int = 4
    n_skus: int = 12
    history_days: int = 730
    seed: int = 7

    # --- Optional production backends (ADR-0023) ---------------------------
    warehouse_backend: Literal["duckdb", "postgres"] = Field(
        "duckdb", description="serving warehouse; postgres needs KAIROS_PG_DSN (ADR-0024)")
    redis_url: str | None = Field(None, description="Redis URL; None keeps in-process state")
    cache_backend: Literal["memory", "redis"] = Field(
        "memory", description="semantic answer cache backend (redis needs KAIROS_REDIS_URL)")
    idempotency_backend: Literal["memory", "redis", "postgres"] = Field(
        "memory", description="store for the Idempotency-Key header (redis needs redis_url, postgres pg_dsn)")
    idempotency_ttl_s: float = 86400.0
    cache_ttl_s: float = 3600.0
    cache_max_per_scope: int = Field(200, description="Redis lookup scans at most this many entries")
    ledger_backend: Literal["local", "postgres"] = Field("local", description="decision ledger store (ADR-0025)")
    memory_backend: Literal["local", "postgres"] = Field("local", description="agent memory store (ADR-0025)")
    artifact_backend: Literal["local", "s3"] = Field("local", description="model registry store (ADR-0025)")
    s3_bucket: str | None = None
    s3_prefix: str = "kairos"
    s3_endpoint_url: str | None = Field(None, description="set for MinIO / non-AWS S3")
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str | None = None
    s3_sse: Literal["aws:kms", "AES256"] | None = Field(
        None, description="server-side encryption for artifact uploads; required for s3 when KAIROS_ENV=prod")
    s3_sse_kms_key_id: str | None = Field(None, description="KMS key id/ARN when s3_sse=aws:kms (else the bucket default)")
    pg_dsn: str | None = Field(None, description="Postgres DSN; None keeps DuckDB/SQLite defaults")

    # --- Ingestion (ADR-0029) ---------------------------------------------
    ingest_max_quarantine_ratio: float = Field(
        0.5, ge=0.0, le=1.0, description="reject a whole file when more than this share of its rows fail the contracts")

    # --- Forecasting --------------------------------------------------------
    horizon_days: int = 28
    backtest_folds: int = 3
    interval_alpha: float = Field(0.2, description="1-alpha = nominal interval coverage")
    promotion_min_improvement: float = Field(
        0.02, description="challenger must beat champion WAPE by this fraction to be promoted"
    )
    foundation_model: Literal["none", "chronos"] = Field(
        "none", description="add a pretrained zero-shot forecaster as a backtest candidate (ADR-0018)")
    foundation_model_id: str = "amazon/chronos-bolt-small"

    # --- Decisions ----------------------------------------------------------
    simulation_paths: int = Field(2000, ge=200, le=20000, description="Monte-Carlo paths per stress test")
    dc_to_store_days: float = Field(2.0, gt=0, le=14, description="DC -> store transfer lead time")

    # --- LLM ----------------------------------------------------------------
    llm_provider: Literal["fake", "anthropic"] = "fake"
    anthropic_api_key: str | None = None
    llm_fast_model: str = "claude-haiku-5-5"
    llm_strong_model: str = "claude-opus-5-5"
    llm_fast_effort: Literal["low", "medium", "high"] = "low"
    llm_strong_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 3
    llm_max_concurrency: int = Field(16, ge=1, description="LLM calls allowed at once per process (ADR-0026)")
    llm_max_queue: int = Field(64, ge=0, description="chats allowed to wait for an LLM slot; more get 429")
    llm_retry_after_s: float = Field(2.0, gt=0, description="Retry-After sent with a 429 when the queue is full")
    agent_executor_workers: int = Field(8, ge=1, description="threads for streaming chats (SSE); own pool (E-01)")
    agent_executor_queue: int = Field(16, ge=0, description="streams allowed to wait for an agent thread; more get 503")
    query_executor_workers: int = Field(8, ge=1, description="threads for forecast/inventory/anomaly queries")
    query_executor_queue: int = Field(64, ge=0, description="queries allowed to wait for a query thread; more get 503")
    train_executor_workers: int = Field(1, ge=1, description="threads for training and rollback; never shared")
    llm_breaker_failures: int = Field(5, ge=1, description="consecutive LLMUnavailable errors that open a tier's breaker")
    llm_breaker_cooldown_s: float = Field(30.0, gt=0, description="seconds a breaker stays open before one probe")
    llm_daily_budget_usd: float = Field(0.0, ge=0, description="UTC-day LLM spend cap; 0 = no cap. Over it: degrade")
    request_timeout_s: float = Field(120.0, gt=0, description="hard deadline for one /v1/agent/chat request")
    # USD per 1M tokens (input, output). Override per deployment; used for cost accounting.
    llm_price_fast: tuple[float, float] = (0.10, 0.50)
    llm_price_strong: tuple[float, float] = (4.0, 20.0)

    # --- Tracing (optional `otel` extra) -------------------------------------
    otlp_endpoint: str | None = Field(
        None, description="OTLP/HTTP traces endpoint, e.g. http://otel-collector:4318/v1/traces; unset = off")
    otel_service_name: str = "kairos"

    # --- Agent --------------------------------------------------------------
    agent_max_steps: int = 6
    agent_token_budget: int = 40_000
    semantic_cache_threshold: float = 0.92
    sql_timeout_s: float = Field(5.0, description="wall-clock cap for one LLM-written SQL query")

    # --- API ----------------------------------------------------------------
    api_keys: list[str] = Field(default_factory=lambda: ["dev-key"])
    # Retrain / rollback change what every planner sees: separate, smaller key set.
    admin_api_keys: list[str] = Field(default_factory=lambda: ["dev-admin-key"])
    # May approve/reject purchase-order proposals (four-eyes: never the proposer's own).
    approver_api_keys: list[str] = Field(default_factory=lambda: ["dev-approver-key"])
    keystore_backend: Literal["memory", "postgres"] = Field(
        "memory", description="where hashed API keys live; postgres needs KAIROS_PG_DSN (ADR-0027)")
    # OIDC/JWT for people (all three needed to switch it on)
    jwt_issuer: str | None = Field(None, description="expected `iss`; setting it enables Bearer JWT auth")
    jwt_audience: str | None = Field(None, description="expected `aud`")
    jwt_jwks_url: str | None = Field(None, description="issuer JWKS endpoint (public signing keys)")
    jwt_algorithms: list[str] = Field(default_factory=lambda: ["RS256"],
                                      description="accepted signature algorithms (asymmetric only)")
    jwt_jwks_cache_s: int = Field(300, ge=1, description="how long fetched signing keys are cached")
    jwt_scope_claim: str = "scope"
    jwt_tenant_claim: str = "tenant_id"
    rate_limit_per_min: int = 120
    # --- Multi-tenancy (ADR-0030) ---------------------------------------------
    tenant_id: str = Field(DEFAULT_TENANT, description="the tenant this Settings view serves (set by for_tenant)")
    tenant_rate_limit_per_min: int = Field(0, ge=0, description="default per-tenant request cap; 0 = none")
    tenant_llm_daily_budget_usd: float = Field(0.0, ge=0, description="default per-tenant UTC-day LLM cap; 0 = none")
    tenant_quotas: dict[str, TenantQuota] = Field(default_factory=dict, description="per-tenant overrides")
    limiter_backend: Literal["memory", "redis"] = Field(
        "memory", description="rate-limit store; redis makes the limit global across replicas (needs redis_url)")
    limiter_fail_closed: bool = Field(
        False, description="if the redis limiter is down: True rejects requests (429), False lets them through")
    cors_origins: list[str] = Field(default_factory=list)
    max_body_bytes: int = Field(64 * 1024, ge=1024, description="maximum decoded HTTP request body")
    max_header_bytes: int = Field(
        16 * 1024,
        ge=1024,
        description="maximum HTTP header bytes; configure the ASGI server or ingress to the same value",
    )
    flags: dict[str, bool | int | float | dict[str, Any]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _redis_needs_url(self) -> Settings:
        if self.cache_backend == "redis" and not self.redis_url:
            raise ValueError("KAIROS_CACHE_BACKEND=redis needs KAIROS_REDIS_URL")
        return self

    @model_validator(mode="after")
    def _limiter_needs_url(self) -> Settings:
        if self.limiter_backend == "redis" and not self.redis_url:
            raise ValueError("KAIROS_LIMITER_BACKEND=redis needs KAIROS_REDIS_URL")
        return self

    @model_validator(mode="after")
    def _idempotency_backend_needs_url(self) -> Settings:
        if self.idempotency_backend == "redis" and not self.redis_url:
            raise ValueError("KAIROS_IDEMPOTENCY_BACKEND=redis needs KAIROS_REDIS_URL")
        if self.idempotency_backend == "postgres" and not self.pg_dsn:
            raise ValueError("KAIROS_IDEMPOTENCY_BACKEND=postgres needs KAIROS_PG_DSN")
        return self

    @model_validator(mode="after")
    def _shared_stores_need_config(self) -> Settings:
        if "postgres" in (self.ledger_backend, self.memory_backend) and not self.pg_dsn:
            raise ValueError("KAIROS_LEDGER_BACKEND / KAIROS_MEMORY_BACKEND=postgres need KAIROS_PG_DSN")
        if self.artifact_backend == "s3" and not self.s3_bucket:
            raise ValueError("KAIROS_ARTIFACT_BACKEND=s3 needs KAIROS_S3_BUCKET")
        return self

    @model_validator(mode="after")
    def _postgres_needs_dsn(self) -> Settings:
        if self.warehouse_backend == "postgres" and not self.pg_dsn:
            raise ValueError("KAIROS_WAREHOUSE_BACKEND=postgres needs KAIROS_PG_DSN")
        return self

    @model_validator(mode="after")
    def _auth_config(self) -> Settings:
        if self.keystore_backend == "postgres" and not self.pg_dsn:
            raise ValueError("KAIROS_KEYSTORE_BACKEND=postgres needs KAIROS_PG_DSN")
        if self.jwt_issuer and not (self.jwt_audience and self.jwt_jwks_url):
            raise ValueError("KAIROS_JWT_ISSUER needs KAIROS_JWT_AUDIENCE and KAIROS_JWT_JWKS_URL")
        allowed = {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"}
        bad = set(self.jwt_algorithms) - allowed
        if bad or not self.jwt_algorithms:
            raise ValueError(f"jwt_algorithms must be a non-empty subset of {sorted(allowed)} (no none, no HS*)")
        return self

    @model_validator(mode="after")
    def _encryption_in_prod(self) -> Settings:
        """Production refuses to start without TLS to the database and SSE on the artifact bucket."""
        if self.env != "prod":
            return self
        if self.pg_dsn and dsn_sslmode(self.pg_dsn) not in TLS_SSLMODES:
            raise ValueError(
                f"KAIROS_PG_DSN must set sslmode to one of {sorted(TLS_SSLMODES)} when KAIROS_ENV=prod")
        if self.artifact_backend == "s3" and self.s3_sse is None:
            raise ValueError("KAIROS_S3_SSE (s3_sse) must be 'aws:kms' or 'AES256' when KAIROS_ENV=prod")
        return self

    @model_validator(mode="after")
    def _no_dev_keys_in_prod(self) -> Settings:
        if "cors_origins" not in self.model_fields_set and self.env != "prod":
            self.cors_origins = ["http://localhost:5173"]
        if self.env == "prod" and "*" in self.cors_origins:
            raise ValueError("wildcard CORS origin is not allowed when KAIROS_ENV=prod")
        dev = {"dev-key", "dev-admin-key", "dev-approver-key"}
        used = dev & {*self.api_keys, *self.admin_api_keys, *self.approver_api_keys}
        if self.env == "prod" and used:
            raise ValueError(f"dev API keys not allowed when KAIROS_ENV=prod: {sorted(used)}")
        return self

    def quota(self, tenant_id: str) -> TenantQuota:
        """The tenant's limits: its override if configured, else the defaults."""
        return self.tenant_quotas.get(tenant_id) or TenantQuota(
            rpm=self.tenant_rate_limit_per_min, llm_daily_usd=self.tenant_llm_daily_budget_usd)

    def for_tenant(self, tenant_id: str) -> Settings:
        """Settings for one tenant. ``default`` keeps today's layout exactly; any other tenant gets its own
        directory tree (warehouse, registry, memory, ledger, SQL snapshot) and its own S3 prefix. In Postgres mode
        the tenant id is what binds every connection to its rows (RLS)."""
        validate_tenant_id(tenant_id)
        if tenant_id == self.tenant_id:
            return self
        if self.tenant_id != DEFAULT_TENANT:
            raise ValueError("for_tenant must be called on the default-tenant settings")
        prefix = self.s3_prefix.strip("/")
        return self.model_copy(update={
            "tenant_id": tenant_id,
            "data_dir": self.data_dir / "tenants" / tenant_id,
            "s3_prefix": f"{prefix}/tenants/{tenant_id}" if prefix else f"tenants/{tenant_id}",
        })

    @property
    def sql_snapshot_path(self) -> Path:
        """Read-only DuckDB copy of the served tables for the text-to-SQL tool (postgres mode)."""
        return self.data_dir / "sql_snapshot.duckdb"

    @property
    def warehouse_path(self) -> Path:
        return self.data_dir / "warehouse.duckdb"

    @property
    def registry_dir(self) -> Path:
        return self.data_dir / "registry"

    @property
    def memory_path(self) -> Path:
        return self.data_dir / "memory.sqlite"

    @property
    def decisions_path(self) -> Path:
        return self.data_dir / "decisions.sqlite"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

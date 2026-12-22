"""Typed runtime configuration.

All settings come from env vars prefixed ``KAIROS_`` (or a ``.env`` file).
Nothing else in the codebase reads ``os.environ`` directly; this keeps
configuration auditable and testable.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from kairos.tenancy import DEFAULT_TENANT, validate_tenant_id

DEV_CORS_ORIGINS = ["http://localhost:5173"]
SECURE_SSLMODES = frozenset({"require", "verify-full"})


def _secret_file(path: Path | None) -> str | None:
    """Read a mounted secret, stripping the newline Kubernetes commonly appends."""
    return path.read_text(encoding="utf-8").strip() if path is not None else None


def _secret_list(path: Path | None) -> list[str] | None:
    value = _secret_file(path)
    return (
        [item.strip() for item in value.split(",") if item.strip()] if value is not None else None
    )


def pg_sslmode(dsn: str) -> str | None:
    """The ``sslmode`` of a Postgres DSN in URL or ``key=value`` form (last one wins, as in libpq)."""
    if "://" in dsn:
        values = parse_qs(urlsplit(dsn).query).get("sslmode")
        return values[-1] if values else None
    found = [part.partition("=")[2] for part in dsn.split() if part.startswith("sslmode=")]
    return found[-1].strip("'") if found else None


class TenantQuota(BaseModel):
    """Per-tenant limits. ``None`` means no tenant-level limit of that kind."""

    rate_limit_per_min: int | None = Field(None, ge=1)
    llm_daily_budget_usd: float | None = Field(None, ge=0)


class Settings(BaseSettings):
    # hide_input_in_errors: a rejected config must not echo keys or DSN passwords into logs.
    model_config = SettingsConfigDict(
        env_prefix="KAIROS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"
    allow_fake_llm: bool = False
    flags: dict[str, bool | float] = Field(default_factory=dict)
    replicas: int = Field(1, ge=1)
    data_dir: Path = Path("var")
    warehouse_backend: Literal["duckdb", "postgres"] = "duckdb"
    pg_dsn: str | None = None
    pg_dsn_file: Path | None = None
    ledger_backend: Literal["local", "postgres"] = "local"
    memory_backend: Literal["local", "postgres"] = "local"
    artifact_backend: Literal["local", "s3"] = "local"
    s3_bucket: str = "kairos-models"
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_access_key_file: Path | None = None
    s3_secret_key: str | None = None
    s3_secret_key_file: Path | None = None
    s3_region: str = "us-east-1"
    tenant_regions: dict[str, str] = Field(default_factory=dict)
    s3_sse: Literal["aws:kms", "AES256"] | None = Field(
        None,
        description="server-side encryption sent with every artifact upload (required in prod)",
    )
    s3_kms_key_id: str | None = None

    # --- Tenancy (ADR-0029) -------------------------------------------------
    tenant_id: str = Field(
        DEFAULT_TENANT, description="tenant that CLI, MCP and environment API keys act for"
    )
    max_tenants: int = Field(100, ge=1, description="tenant systems one API process will hold")
    tenant_quotas: dict[str, TenantQuota] = Field(default_factory=dict)

    # --- Ingestion (ADR-0030) -----------------------------------------------
    ingest_max_file_bytes: int = Field(512 * 1024 * 1024, ge=1)

    # --- Data ---------------------------------------------------------------
    n_stores: int = 4
    n_skus: int = 12
    currency: str = Field("USD", pattern=r"^[A-Z]{3}$")
    history_days: int = 730
    data_end: date | None = Field(None, description="last day of synthetic data; unset = yesterday")
    seed: int = 7

    # --- Forecasting --------------------------------------------------------
    horizon_days: int = 28
    holiday_dates: tuple[date, ...] = ()
    backtest_folds: int = 3
    interval_alpha: float = Field(0.2, description="1-alpha = nominal interval coverage")
    promotion_min_improvement: float = Field(
        0.02, description="challenger must beat champion WAPE by this fraction to be promoted"
    )
    foundation_model: Literal["none", "chronos"] = Field(
        "none",
        description="add a pretrained zero-shot forecaster as a backtest candidate (ADR-0018)",
    )
    foundation_model_id: str = "amazon/chronos-bolt-small"
    neural_models: tuple[Literal["nhits", "tft"], ...] = ()
    reconciliation_method: Literal["ols", "wls_struct", "bottom_up", "mint_shrink"] = "wls_struct"

    # --- Decisions ----------------------------------------------------------
    simulation_paths: int = Field(
        2000, ge=200, le=20000, description="Monte-Carlo paths per stress test"
    )
    service_level_matrix: dict[str, float] = Field(
        default_factory=lambda: {
            "AX": 0.98, "AY": 0.97, "AZ": 0.95,
            "BX": 0.97, "BY": 0.95, "BZ": 0.92,
            "CX": 0.95, "CY": 0.92, "CZ": 0.90,
        },
        description="target cycle service level by ABC/XYZ class, used when the caller gives none",
    )
    drift_consecutive_checks: int = Field(3, ge=1, description="breaching checks before retraining")
    drift_cooldown_hours: float = Field(168.0, ge=0)
    drift_ks_share: float = Field(0.2, ge=0, le=1)
    drift_bias_share: float = Field(0.2, ge=0)
    drift_coverage_gap: float = Field(0.1, ge=0, le=1)
    lead_time_min_samples: int = Field(8, ge=2, description="receipts needed to estimate lead time")
    sku_pack_sizes: dict[str, int] = Field(default_factory=dict, description="order multiple per SKU")
    store_capacity_units: dict[str, float] = Field(
        default_factory=dict, description="max inventory position of one SKU line, per store"
    )
    dc_to_store_days: float = Field(2.0, gt=0, le=14, description="DC -> store transfer lead time")

    # --- LLM ----------------------------------------------------------------
    llm_provider: Literal["fake", "anthropic", "gemini"] = "fake"
    anthropic_api_key: str | None = None
    anthropic_api_key_file: Path | None = None
    gemini_api_key: str | None = None
    gemini_api_key_file: Path | None = None
    gemini_fast_model: str = "gemini-3.5-flash-lite"
    gemini_strong_model: str = "gemini-3.8-flash"
    llm_fast_model: str = "claude-haiku-5-5"
    llm_strong_model: str = "claude-opus-5-5"
    llm_fast_effort: Literal["low", "medium", "high"] = "low"
    llm_strong_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 3
    llm_max_concurrency: int = Field(8, ge=1)
    llm_breaker_failures: int = Field(5, ge=1, description="consecutive failures that open a tier")
    llm_breaker_cooldown_s: float = Field(30.0, gt=0, description="open time before one probe")
    llm_daily_budget_usd: float | None = Field(
        1.0, ge=0, description="UTC-day spend cap across all tenants"
    )
    llm_budget_backend: Literal["auto", "memory", "redis"] = "auto"
    request_timeout_s: float = Field(65.0, gt=0)
    # USD per 1M tokens (input, output). Override per deployment; used for cost accounting.
    llm_price_fast: tuple[float, float] = (0.10, 0.50)
    llm_price_strong: tuple[float, float] = (4.0, 20.0)
    gemini_price_fast: tuple[float, float] = (0.30, 2.50)
    gemini_price_strong: tuple[float, float] = (1.50, 7.50)

    # --- Agent --------------------------------------------------------------
    agent_max_steps: int = 6
    agent_token_budget: int = 40_000
    semantic_cache_threshold: float = 0.92
    cache_backend: Literal["memory", "redis"] = "memory"
    index_backend: Literal["memory", "postgres"] = "memory"
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_url_file: Path | None = None
    cache_ttl_s: int = Field(3600, ge=1)
    cache_max_items: int = Field(2000, ge=1)
    sql_timeout_s: float = Field(5.0, description="wall-clock cap for one LLM-written SQL query")

    # --- Stockout digest ----------------------------------------------------
    smtp_host: str | None = None
    smtp_port: int = Field(465, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_password_file: Path | None = None
    alert_from: str | None = None
    alert_to: list[str] = Field(default_factory=list)

    # --- Observability ------------------------------------------------------
    # Unset keeps OpenTelemetry entirely optional (and avoids importing its extra).
    otlp_endpoint: str | None = None

    # --- API ----------------------------------------------------------------
    api_keys: list[str] = Field(default_factory=lambda: ["dev-key"])
    api_keys_file: Path | None = None
    read_only_api_keys: list[str] = Field(default_factory=lambda: ["dev-read-key"])
    read_only_api_keys_file: Path | None = None
    # Retrain / rollback change what every planner sees: separate, smaller key set.
    admin_api_keys: list[str] = Field(default_factory=lambda: ["dev-admin-key"])
    admin_api_keys_file: Path | None = None
    # May approve/reject purchase-order proposals (four-eyes: never the proposer's own).
    approver_api_keys: list[str] = Field(default_factory=lambda: ["dev-approver-key"])
    approver_api_keys_file: Path | None = None
    auth_backend: Literal["env", "database"] = "env"
    demo_data_dir: Path | None = None
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    # Verified emails that get managed scopes on a tenant-assigned token without a scope claim.
    oidc_admin_emails: list[str] = Field(default_factory=list)
    oidc_signup_url: AnyHttpUrl | None = None
    oidc_password_reset_url: AnyHttpUrl | None = None
    oidc_manage_users_url: AnyHttpUrl | None = None
    rate_limit_per_min: int = 120
    limiter_backend: Literal["memory", "redis"] = "memory"
    limiter_fail_closed: bool = False
    cors_origins: list[str] = Field(
        default_factory=list,
        description="browser origins allowed to call the API; dev default: Vite",
    )
    max_upload_bytes: int = Field(10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    max_body_bytes: int = Field(64 * 1024, ge=1024)
    max_header_bytes: int = Field(16 * 1024, ge=1024)
    idempotency_backend: Literal["auto", "memory", "redis", "postgres"] = "auto"
    idempotency_ttl_s: int = Field(86_400, ge=60)
    idempotency_lock_s: int = Field(
        300, ge=1, description="how long an unfinished request holds a key"
    )
    # Bounded worker pools (agent defaults to llm_max_concurrency).
    agent_workers: int | None = Field(None, ge=1)
    query_workers: int = Field(8, ge=1)
    query_queue: int = Field(32, ge=0)
    training_queue: int = Field(4, ge=0)
    training_lock_backend: Literal["memory", "postgres", "redis"] = "memory"
    training_lock_ttl_s: float = Field(900.0, gt=1)
    training_lock_heartbeat_s: float = Field(30.0, gt=0)
    job_launcher: Literal["inprocess", "kubernetes"] = "inprocess"
    shutdown_grace_s: float = Field(30, ge=1, le=300)
    # Signs `kairos audit-export`; there is no default, so a signature means something.
    audit_export_key: str | None = None
    audit_export_key_file: Path | None = None

    @model_validator(mode="after")
    def _mounted_secrets(self) -> Settings:
        """Prefer ``*_FILE`` mounts over environment values to allow in-place rotation."""
        scalar_fields = (
            "pg_dsn",
            "s3_access_key",
            "s3_secret_key",
            "anthropic_api_key",
            "gemini_api_key",
            "smtp_password",
            "redis_url",
            "audit_export_key",
        )
        for field in scalar_fields:
            value = _secret_file(getattr(self, f"{field}_file"))
            if value is not None:
                setattr(self, field, value)
        for field in ("api_keys", "read_only_api_keys", "admin_api_keys", "approver_api_keys"):
            values = _secret_list(getattr(self, f"{field}_file"))
            if values is not None:
                setattr(self, field, values)
        return self

    @field_validator("tenant_id")
    @classmethod
    def _safe_tenant(cls, value: str) -> str:
        return validate_tenant_id(value)

    @field_validator("tenant_quotas")
    @classmethod
    def _safe_quota_tenants(cls, value: dict[str, TenantQuota]) -> dict[str, TenantQuota]:
        for tenant in value:
            validate_tenant_id(tenant)
        return value

    @model_validator(mode="after")
    def _cors_policy(self) -> Settings:
        if self.env == "dev" and "cors_origins" not in self.model_fields_set:
            self.cors_origins = list(DEV_CORS_ORIGINS)
        if self.env == "prod" and "*" in self.cors_origins:
            raise ValueError("wildcard CORS origin '*' is not allowed when KAIROS_ENV=prod")
        return self

    @model_validator(mode="after")
    def _encrypted_in_prod(self) -> Settings:
        if self.env != "prod":
            return self
        if self.pg_dsn and pg_sslmode(self.pg_dsn) not in SECURE_SSLMODES:
            raise ValueError(
                "KAIROS_PG_DSN must set sslmode=verify-full or sslmode=require when KAIROS_ENV=prod"
            )
        if self.artifact_backend == "s3" and self.s3_sse is None:
            raise ValueError("KAIROS_S3_SSE must be aws:kms or AES256 when KAIROS_ENV=prod")
        return self

    @model_validator(mode="after")
    def _no_dev_keys_in_prod(self) -> Settings:
        dev = {"dev-key", "dev-read-key", "dev-admin-key", "dev-approver-key"}
        if self.env in {"staging", "prod"} and "read_only_api_keys" not in self.model_fields_set:
            self.read_only_api_keys = []
        writers = {*self.api_keys, *self.admin_api_keys, *self.approver_api_keys}
        if writers.intersection(self.read_only_api_keys):
            raise ValueError("read-only API keys must be distinct from write credentials")
        used = dev & (writers | set(self.read_only_api_keys))
        if self.env in {"staging", "prod"} and used:
            raise ValueError(f"dev API keys not allowed when KAIROS_ENV=prod: {sorted(used)}")
        if self.env in {"staging", "prod"}:
            errors = []
            if self.llm_provider == "fake" and not self.allow_fake_llm:
                errors.append("real LLM provider required")
            if not self.cors_origins:
                errors.append("CORS origins required")
            if self.replicas > 1 and (
                self.limiter_backend == "memory" or self.cache_backend == "memory"
            ):
                errors.append("shared Redis limiter/cache required for replicas")
            if self.pg_dsn and pg_sslmode(self.pg_dsn) not in SECURE_SSLMODES:
                errors.append("TLS Postgres DSN required")
            if errors:
                raise ValueError("; ".join(errors))
        return self

    @model_validator(mode="after")
    def _training_lock_policy(self) -> Settings:
        if self.training_lock_heartbeat_s >= self.training_lock_ttl_s:
            raise ValueError("KAIROS_TRAINING_LOCK_HEARTBEAT_S must be below the lock TTL")
        return self

    def for_tenant(self, tenant_id: str) -> Settings:
        """These settings acting for another tenant. Returns ``self`` for the current one."""
        if tenant_id == self.tenant_id:
            return self
        tenant_id = validate_tenant_id(tenant_id)
        region = self.tenant_regions.get(tenant_id)
        if self.artifact_backend == "s3" and region and region != self.s3_region:
            raise ValueError(
                f"tenant {tenant_id} is pinned to {region}, not storage region {self.s3_region}"
            )
        return self.model_copy(update={"tenant_id": tenant_id})

    @property
    def tenant_dir(self) -> Path:
        """Local state root. The default tenant keeps the original layout."""
        if self.tenant_id == DEFAULT_TENANT:
            return self.data_dir
        return self.data_dir / "tenants" / self.tenant_id

    @property
    def warehouse_path(self) -> Path:
        return self.tenant_dir / "warehouse.duckdb"

    @property
    def registry_dir(self) -> Path:
        return self.tenant_dir / "registry"

    @property
    def memory_path(self) -> Path:
        return self.tenant_dir / "memory.sqlite"

    @property
    def decisions_path(self) -> Path:
        return self.tenant_dir / "decisions.sqlite"

    @property
    def policy_path(self) -> Path:
        return self.tenant_dir / "policy.sqlite"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

"""``kairos doctor``: pass / warn / fail list for a deployment's configuration.

``fail`` makes the command exit 1. ``warn`` marks what cannot be proven from
inside the application (disk encryption) or is acceptable only outside prod.
No check prints a DSN, key or other secret.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from kairos.api.idempotency import backend_name
from kairos.config import SECURE_SSLMODES, Settings, pg_sslmode

Status = Literal["pass", "warn", "fail"]
RLS_TABLES = (
    "dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory", "fact_forecast",
    "fact_forecast_hierarchy", "proposals", "audit", "turns", "prefs", "idempotency_keys",
    "ingest_runs", "quarantine", "fact_receipts", "policy_overrides", "account_workspaces", "forecast_artifacts",
)


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    detail: str


def load_settings() -> tuple[Settings | None, list[Check]]:
    try:
        return Settings(), [Check("config", "pass", "settings are valid")]
    except ValidationError as exc:
        messages = [
            f"{'.'.join(map(str, e['loc'])) or 'settings'}: {e['msg']}"
            for e in exc.errors(include_input=False, include_url=False)
        ]
        return None, [Check("config", "fail", "; ".join(messages))]


def _uses_postgres(s: Settings) -> bool:
    backends = (s.warehouse_backend, s.ledger_backend, s.memory_backend)
    return "postgres" in backends or s.auth_backend == "database" or backend_name(s) == "postgres"


def _static_checks(s: Settings) -> Iterator[Check]:
    prod = s.env == "prod"
    strict: Status = "fail" if prod else "warn"
    oidc = bool(s.oidc_issuer and s.oidc_audience and s.oidc_jwks_url)
    if s.auth_backend == "database" or oidc:
        yield Check("auth", "pass", "database keys or OIDC configured")
    else:
        yield Check(
            "auth", strict, "only environment API keys are configured; prod ignores them, so "
            "every request would be refused" if prod else "environment API keys (dev only)",
        )
    if s.pg_dsn:
        mode = pg_sslmode(s.pg_dsn)
        ok = mode in SECURE_SSLMODES
        yield Check("postgres.tls", "pass" if ok else strict, f"sslmode={mode or 'unset'}")
    if s.artifact_backend == "s3":
        yield Check(
            "s3.sse", "pass" if s.s3_sse else strict, f"upload encryption: {s.s3_sse or 'unset'}"
        )
    local = [
        name
        for name, backend in (
            ("warehouse", s.warehouse_backend == "duckdb"),
            ("ledger", s.ledger_backend == "local"),
            ("memory", s.memory_backend == "local"),
            ("registry", s.artifact_backend == "local"),
        )
        if backend
    ]
    if local:
        yield Check(
            "disk.encryption",
            "warn",
            f"{', '.join(local)} on local disk under {s.data_dir}: "
            "disk encryption cannot be verified from here",
        )
    redis_used = "redis" in (s.cache_backend, s.limiter_backend, backend_name(s))
    if redis_used and prod:
        secure = s.redis_url.startswith("rediss://")
        yield Check("redis.tls", "pass" if secure else "warn", "rediss://" if secure else "not TLS")
    yield Check(
        "cors",
        "warn" if "*" in s.cors_origins else "pass",
        f"{len(s.cors_origins)} allowed origins",
    )
    if prod:
        per_replica = [
            name
            for name, value in (("limiter", s.limiter_backend), ("idempotency", backend_name(s)))
            if value == "memory"
        ]
        yield Check(
            "shared.state",
            "warn" if per_replica else "pass",
            f"per-replica only: {per_replica}" if per_replica else "shared between replicas",
        )
    if s.llm_provider != "fake":
        capped = s.llm_daily_budget_usd is not None
        yield Check(
            "llm.budget",
            "pass" if capped else "warn",
            f"daily cap {s.llm_daily_budget_usd} USD" if capped else "no daily spend cap",
        )


def _postgres_checks(s: Settings) -> Iterator[Check]:
    strict: Status = "fail" if s.env == "prod" else "warn"
    if not s.pg_dsn:
        yield Check("postgres.connect", "fail", "a postgres backend is selected without a DSN")
        return
    try:
        import psycopg

        from kairos.infra.pg import normalize_dsn

        with psycopg.connect(normalize_dsn(s.pg_dsn), connect_timeout=5) as conn:
            tls = conn.execute(
                "SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
            ).fetchone()
            bypass = conn.execute(
                "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
            protected = {
                row[0]
                for row in conn.execute(
                    "SELECT relname FROM pg_class WHERE relname = ANY(%s) "
                    "AND relrowsecurity AND relforcerowsecurity",
                    [list(RLS_TABLES)],
                ).fetchall()
            }
    except Exception as exc:  # the message may contain the DSN: report the type only
        yield Check("postgres.connect", "fail", f"cannot connect ({type(exc).__name__})")
        return
    yield Check("postgres.connect", "pass", "connected")
    live = bool(tls and tls[0])
    yield Check(
        "postgres.tls.live",
        "pass" if live else strict,
        "connection is encrypted" if live else "connection is NOT encrypted",
    )
    bypasses = bool(bypass and bypass[0])
    yield Check(
        "postgres.role",
        strict if bypasses else "pass",
        "role bypasses row-level security" if bypasses else "role is subject to row-level security",
    )
    missing = sorted(set(RLS_TABLES) - protected)
    yield Check(
        "postgres.rls",
        "fail" if missing else "pass",
        f"missing tables or policies (run `alembic upgrade head`): {missing}"
        if missing
        else f"row-level security forced on {len(protected)} tables",
    )


def _s3_checks(s: Settings) -> Iterator[Check]:
    try:
        import boto3

        client: Any = boto3.client(
            "s3",
            endpoint_url=s.s3_endpoint_url,
            aws_access_key_id=s.s3_access_key,
            aws_secret_access_key=s.s3_secret_key,
            region_name=s.s3_region,
        )
        client.head_bucket(Bucket=s.s3_bucket)
    except Exception as exc:
        yield Check("s3.bucket", "fail", f"bucket unreachable ({type(exc).__name__})")
        return
    yield Check("s3.bucket", "pass", "bucket reachable")
    try:
        rules = client.get_bucket_encryption(Bucket=s.s3_bucket)
        encrypted = bool(rules["ServerSideEncryptionConfiguration"]["Rules"])
    except Exception as exc:  # no default encryption, or no permission to read it
        yield Check("s3.default_encryption", "warn", f"not confirmed ({type(exc).__name__})")
        return
    yield Check(
        "s3.default_encryption",
        "pass" if encrypted else "warn",
        "bucket default encryption is on" if encrypted else "no default encryption rule",
    )


def run_checks(settings: Settings) -> list[Check]:
    checks = list(_static_checks(settings))
    if _uses_postgres(settings):
        checks += _postgres_checks(settings)
    if settings.artifact_backend == "s3":
        checks += _s3_checks(settings)
    return checks


def doctor() -> tuple[int, list[Check]]:
    settings, checks = load_settings()
    if settings is not None:
        checks += run_checks(settings)
    return (1 if any(c.status == "fail" for c in checks) else 0), checks

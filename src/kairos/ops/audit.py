"""Verify every tenant's decision-ledger hash chain (``kairos ledger-verify``)."""

from __future__ import annotations

from typing import Any

from kairos.bootstrap import build_ledger
from kairos.config import Settings
from kairos.observability import get_logger, record_chain_check
from kairos.tenancy import local_tenants

log = get_logger(__name__)


def ledger_tenants(settings: Settings) -> list[str]:
    if settings.ledger_backend == "postgres":
        if not settings.pg_dsn:
            raise ValueError("KAIROS_PG_DSN is required for a postgres backend")
        from kairos.infra.pg import list_tenants

        return list_tenants(settings.pg_dsn)
    return local_tenants(settings.data_dir)


def verify_ledgers(settings: Settings, tenant: str | None = None) -> dict[str, Any]:
    """``{"ok": bool, "tenants": {id: chain report}}``; an unreadable ledger is not ok."""
    reports: dict[str, Any] = {}
    for tenant_id in [tenant] if tenant else ledger_tenants(settings):
        scoped = settings.for_tenant(tenant_id)
        try:
            if scoped.ledger_backend == "local" and not scoped.decisions_path.exists():
                # Verifying must not create an empty ledger that then looks healthy.
                missing_is_ok = tenant is None
                reports[tenant_id] = {"ok": missing_is_ok, "entries": 0, "detail": "no ledger file"}
            else:
                reports[tenant_id] = build_ledger(scoped).verify_chain()
        except Exception as exc:
            log.exception("ledger verification failed", fields={"tenant": tenant_id})
            reports[tenant_id] = {"ok": False, "error": type(exc).__name__}
        record_chain_check(tenant_id, bool(reports[tenant_id]["ok"]))
    return {"ok": all(r["ok"] for r in reports.values()), "tenants": reports}

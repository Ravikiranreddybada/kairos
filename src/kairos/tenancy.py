"""Tenant identity: the one place that decides what a tenant id may look like.

A tenant id reaches file paths (local state), object-store prefixes, Redis keys
and a Postgres setting that row-level security reads, so it is validated once,
strictly, before any of those uses (ADR-0029).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TENANT = "default"
_TENANT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}")


class InvalidTenant(ValueError):
    """The tenant id is not safe to use as a path, key or database setting."""


def validate_tenant_id(value: str) -> str:
    if not _TENANT_ID.fullmatch(value):
        raise InvalidTenant(
            "tenant id must be 1-63 characters of a-z, 0-9, '_' or '-', starting with a letter or digit"
        )
    return value


def local_tenants(data_dir: Path) -> list[str]:
    """Tenants with local state under ``data_dir`` (the default tenant always counts)."""
    root = data_dir / "tenants"
    found = [p.name for p in root.iterdir() if p.is_dir()] if root.is_dir() else []
    return [DEFAULT_TENANT, *sorted(n for n in found if _TENANT_ID.fullmatch(n))]


@dataclass(frozen=True)
class RequestContext:
    """Who one request acts for. Built from the authenticated principal, never from the body."""

    tenant_id: str
    principal_id: str
    subject: str

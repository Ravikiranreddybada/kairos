"""Private workspace names in the configured state backend."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from kairos.config import Settings

ACCOUNT_PREFIX = "account-"
DEMO_TENANT = "sample-demo"
WORKSPACE_NAME_FILE = "workspace-name"


@contextmanager
def _workspace_transaction(settings: Settings, dsn: str) -> Iterator[Any]:
    from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction

    pool = acquire_pool(dsn)
    try:
        with tenant_transaction(pool, settings.tenant_id) as conn:
            yield conn
    finally:
        release_pool(pool)


def workspace_name(settings: Settings) -> str | None:
    if settings.pg_dsn:
        with _workspace_transaction(settings, settings.pg_dsn) as conn:
            row = conn.execute(
                "SELECT name FROM account_workspaces WHERE tenant_id = %s",
                [settings.tenant_id],
            ).fetchone()
            return str(row[0]) if row else None
    directory = settings.tenant_dir
    try:
        return (directory / WORKSPACE_NAME_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def create_workspace(settings: Settings, name: str) -> str:
    if settings.pg_dsn:
        with _workspace_transaction(settings, settings.pg_dsn) as conn:
            conn.execute(
                "INSERT INTO account_workspaces (tenant_id, name) VALUES (%s, %s) "
                "ON CONFLICT (tenant_id) DO NOTHING",
                [settings.tenant_id, name],
            )
            row = conn.execute(
                "SELECT name FROM account_workspaces WHERE tenant_id = %s",
                [settings.tenant_id],
            ).fetchone()
            if row is None:
                raise RuntimeError("Workspace creation did not persist.")
            return str(row[0])
    directory = settings.tenant_dir
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / WORKSPACE_NAME_FILE
    # Publish a complete file only if no other request has already created it.
    with NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8", delete=False) as pending:
        pending.write(name)
    temporary = Path(pending.name)
    try:
        target.hardlink_to(temporary)
    except FileExistsError:
        pass
    finally:
        temporary.unlink()
    return target.read_text(encoding="utf-8")

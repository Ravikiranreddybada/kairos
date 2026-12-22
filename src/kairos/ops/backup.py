"""Backup and restore of the local (default) state backends.

``backup`` copies, for every tenant: the DuckDB warehouse (checkpointed while
holding its writer lock), the SQLite ledger and memory (online backup API) and
the model registry. A manifest with sha256 per file is written **last**, so an
interrupted backup has none and cannot be restored by mistake. ``restore``
checks every hash before it touches the target, and only fills an empty one.

Postgres and S3 backends are not copied here: see
``docs/07-runbooks/backup-restore.md`` (PITR, ``pg_dump`` job, bucket versioning).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import duckdb

from kairos.config import Settings
from kairos.data.warehouse import SANDBOX_CONFIG
from kairos.decisions.ledger import DecisionLedger
from kairos.tenancy import local_tenants
from kairos.workspaces import WORKSPACE_NAME_FILE

MANIFEST = "manifest.json"
VERSION = 1
_STAGING = ".restoring"
_IGNORABLE = {"lost+found"}  # present on a freshly formatted volume


class BackupError(RuntimeError):
    """The backup or restore cannot be completed safely."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_empty(directory: Path) -> bool:
    return not directory.exists() or all(p.name in _IGNORABLE for p in directory.iterdir())


def _copy_duckdb(source: Path, target: Path) -> None:
    try:
        connection = duckdb.connect(str(source), config=SANDBOX_CONFIG)
    except duckdb.IOException as exc:
        raise BackupError(
            f"cannot lock {source}: stop the API and training jobs, then run the backup again"
        ) from exc
    try:
        connection.execute("CHECKPOINT")
        shutil.copyfile(source, target)  # no writer can change it while we hold the lock
    finally:
        connection.close()


def _copy_sqlite(source: Path, target: Path) -> None:
    live = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    copy = sqlite3.connect(target)
    try:
        live.backup(copy)  # consistent even while the API is writing
    finally:
        copy.close()
        live.close()


def _registry_files(registry: Path) -> list[Path]:
    # The champion pointer first: runs are immutable and exist before they are promoted.
    pointer = [registry / "champion.json"]
    runs = [
        path
        for folder in ("runs", "snapshots")  # snapshots make a restored run reproducible
        if (registry / folder).is_dir()
        for path in sorted((registry / folder).rglob("*"))
    ]
    return [p for p in [*pointer, *runs] if p.is_file() and ".tmp" not in "".join(p.parts[-2:])]


def backup(settings: Settings, out: Path) -> dict[str, Any]:
    out = Path(out)
    if not _is_empty(out):
        raise BackupError(f"backup directory {out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    root = settings.data_dir
    files: list[Path] = []
    skipped: set[str] = set()

    def place(source: Path) -> Path:
        target = out / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        files.append(target)
        return target

    for tenant in local_tenants(root):
        scoped = settings.for_tenant(tenant)
        workspace_name = scoped.tenant_dir / WORKSPACE_NAME_FILE
        if workspace_name.is_file():
            shutil.copyfile(workspace_name, place(workspace_name))
        if scoped.warehouse_backend != "duckdb":
            skipped.add("warehouse (postgres)")
        elif scoped.warehouse_path.exists():
            _copy_duckdb(scoped.warehouse_path, place(scoped.warehouse_path))
        for name, backend, path in (
            ("ledger", scoped.ledger_backend, scoped.decisions_path),
            ("planning settings", scoped.ledger_backend, scoped.policy_path),
            ("memory", scoped.memory_backend, scoped.memory_path),
        ):
            if backend != "local":
                skipped.add(f"{name} (postgres)")
            elif path.exists():
                _copy_sqlite(path, place(path))
        if scoped.artifact_backend != "local":
            skipped.add("registry (s3)")
        elif scoped.registry_dir.is_dir():
            for source in _registry_files(scoped.registry_dir):
                shutil.copyfile(source, place(source))

    if not files:
        raise BackupError(f"nothing to back up under {root}")
    manifest = {
        "version": VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "files": [
            {"path": p.relative_to(out).as_posix(), "sha256": _sha256(p), "bytes": p.stat().st_size}
            for p in files
        ],
        "skipped": sorted(skipped),
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2))
    return manifest


def _checked_entries(source: Path) -> list[dict[str, Any]]:
    """Manifest entries after proving every file is inside the backup and unchanged."""
    try:
        manifest = json.loads((source / MANIFEST).read_text())
        entries = list(manifest["files"])
        version = manifest["version"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BackupError(f"{source} has no readable {MANIFEST}") from exc
    if version != VERSION:
        raise BackupError(f"unsupported backup version {version}")
    bad = []
    for entry in entries:
        relative = PurePosixPath(entry["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise BackupError(f"unsafe path in manifest: {entry['path']}")
        path = source / relative
        if path.is_symlink() or not path.resolve().is_relative_to(source.resolve()):
            raise BackupError(f"unsafe file in backup: {entry['path']}")
        if not path.is_file() or _sha256(path) != entry["sha256"]:
            bad.append(entry["path"])
    if bad:
        raise BackupError(f"sha256 mismatch or missing file, nothing restored: {bad}")
    return entries


def restore(source: Path, settings: Settings) -> dict[str, Any]:
    """Restore into ``settings.data_dir`` (must be empty), then verify every ledger chain."""
    source = Path(source)
    entries = _checked_entries(source)
    target = settings.data_dir
    if not _is_empty(target):
        raise BackupError(f"{target} is not empty; restore only into an empty data directory")
    # Stage inside the target so this also works when the target is a mount point.
    staging = target / _STAGING
    staging.mkdir(parents=True)
    try:
        for entry in entries:
            copy = staging / entry["path"]
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / entry["path"], copy)
            if _sha256(copy) != entry["sha256"]:
                raise BackupError(f"copy of {entry['path']} does not match its sha256")
        for child in sorted(staging.iterdir()):
            child.rename(target / child.name)
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    ledgers: dict[str, Any] = {}
    for tenant in local_tenants(target):
        path = settings.for_tenant(tenant).decisions_path
        if path.exists():
            ledger = DecisionLedger(path)
            try:
                ledgers[tenant] = ledger.verify_chain()
            finally:
                ledger.close()
    return {
        "restored": len(entries),
        "into": str(target),
        "ledgers": ledgers,
        "ok": all(report["ok"] for report in ledgers.values()),
    }

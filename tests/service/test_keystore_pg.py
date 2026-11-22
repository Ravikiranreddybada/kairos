"""Key store on Postgres through migration 0003 (needs `make services-up`)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from kairos.api.keystore import SqlKeyStore, hash_secret

pytestmark = pytest.mark.service

ROOT = Path(__file__).parents[2]


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture()
def pg_store(pg_dsn: str) -> Iterator[tuple[SqlKeyStore, Clock]]:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", pg_dsn.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    clock = Clock()
    store = SqlKeyStore(pg_dsn, clock)
    yield store, clock
    store.close()
    command.downgrade(cfg, "base")


def test_create_verify_revoke_on_postgres(pg_store: tuple[SqlKeyStore, Clock]) -> None:
    store, _ = pg_store
    rec, secret = store.create(scopes={"read", "approve"}, subject="alice", tenant_id="acme", ttl_days=30)
    p = store.verify(secret)
    assert p is not None and p.scopes == frozenset({"read", "approve"}) and p.tenant_id == "acme"
    assert store.revoke(rec.id) is True
    assert store.verify(secret) is None


def test_only_the_hash_is_stored_in_postgres(pg_store: tuple[SqlKeyStore, Clock], pg_dsn: str) -> None:
    store, _ = pg_store
    _, secret = store.create(scopes={"read"}, subject="a")
    eng = sa.create_engine(pg_dsn)
    with eng.connect() as con:
        rows = con.execute(sa.text("SELECT * FROM api_keys")).fetchall()
    eng.dispose()
    flat = " ".join(str(v) for r in rows for v in r)
    assert secret not in flat and hash_secret(secret) in flat


def test_expiry_and_rotation_overlap_on_postgres(pg_store: tuple[SqlKeyStore, Clock]) -> None:
    store, clock = pg_store
    old, old_secret = store.create(scopes={"read"}, subject="bob")
    _, new_secret = store.rotate(old.id, overlap_days=1)
    assert store.verify(old_secret) is not None and store.verify(new_secret) is not None
    clock.now += timedelta(days=1, seconds=1)
    assert store.verify(old_secret) is None
    assert store.verify(new_secret) is not None


def test_last_used_at_is_written(pg_store: tuple[SqlKeyStore, Clock]) -> None:
    store, _ = pg_store
    _, secret = store.create(scopes={"read"}, subject="a")
    assert store.list()[0].last_used_at is None
    store.verify(secret)
    assert store.list()[0].last_used_at is not None

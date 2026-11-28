import sqlite3
from datetime import UTC, datetime, timedelta

from kairos.api.keystore import KeyStore


def test_keystore_hashes_expires_revokes_and_checks_scopes(tmp_path):
    path = tmp_path / "keys.sqlite"
    store = KeyStore.sqlite(path)
    created = store.create(
        "tenant-a", {"read", "approve"}, expires_at=datetime.now(UTC) + timedelta(hours=1)
    )
    assert created.secret.startswith("krs_")
    assert store.verify(created.secret, "read").id == created.id
    assert store.verify(created.secret, "admin") is None
    raw = path.read_bytes()
    assert created.secret.encode() not in raw
    assert created.secret.encode() not in repr(store.list()).encode()
    store.revoke(created.id)
    assert store.verify(created.secret, "read") is None


def test_rotation_overlap_and_expiry(tmp_path):
    store = KeyStore.sqlite(tmp_path / "keys.sqlite")
    old = store.create("tenant-a", {"read"})
    new = store.rotate(old.id, overlap_s=60)
    assert store.verify(old.secret, "read") is not None
    assert store.verify(new.secret, "read") is not None
    expired = store.create(
        "tenant-a", {"read"}, expires_at=datetime.now(UTC) - timedelta(seconds=1)
    )
    assert store.verify(expired.secret, "read") is None
    with sqlite3.connect(tmp_path / "keys.sqlite") as connection:
        assert connection.execute(
            "SELECT last_used_at FROM api_keys WHERE id=?", [new.id]
        ).fetchone()[0]

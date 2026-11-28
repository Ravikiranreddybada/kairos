from datetime import UTC, datetime, timedelta

import pytest

from kairos.api.keystore import KeyStore


@pytest.mark.service
def test_postgres_keystore_rotation_revoke_and_expiry(pg_dsn):
    store = KeyStore.postgres(pg_dsn)
    store.clear()
    old = store.create("tenant-a", {"read", "admin"})
    new = store.rotate(old.id, overlap_s=60)
    assert store.verify(old.secret, "admin") is not None
    assert store.verify(new.secret, "read") is not None
    store.revoke(old.id)
    assert store.verify(old.secret, "read") is None
    expired = store.create(
        "tenant-a", {"read"}, expires_at=datetime.now(UTC) - timedelta(seconds=1)
    )
    assert store.verify(expired.secret, "read") is None
    assert all("secret" not in row for row in store.list())

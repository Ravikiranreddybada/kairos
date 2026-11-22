"""P0-06: hashed API keys: hash-only storage, expiry, revoke, scopes, rotation overlap, HTTP behaviour."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from kairos.api.keystore import KeyStore, MemoryKeyStore, SqlKeyStore, build_keystore, hash_secret
from kairos.api.security import (
    TokenBucket,
    require_admin_key,
    require_api_key,
    require_approver_key,
)
from kairos.config import Settings


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw: float) -> None:
        self.now += timedelta(**kw)


@pytest.fixture()
def clock() -> Clock:
    return Clock()


@pytest.fixture(params=["memory", "sql"])
def store(request: pytest.FixtureRequest, clock: Clock, tmp_path: Any) -> Iterator[KeyStore]:
    if request.param == "memory":
        yield MemoryKeyStore(clock)
        return
    sql = SqlKeyStore(f"sqlite:///{tmp_path}/keys.db", clock)
    sql.create_schema()
    yield sql
    sql.close()


def test_secret_is_returned_once_and_verifies(store: KeyStore) -> None:
    rec, secret = store.create(scopes={"read"}, subject="alice", tenant_id="acme")
    assert secret.startswith("kai_") and rec.prefix in secret
    p = store.verify(secret)
    assert p is not None
    assert (p.id, p.tenant_id, p.scopes, p.subject, p.source) == (rec.id, "acme", frozenset({"read"}), "alice", "key")
    assert p.actor == "alice"


def test_wrong_or_malformed_secret_is_rejected(store: KeyStore) -> None:
    _, secret = store.create(scopes={"read"}, subject="a")
    assert store.verify(secret[:-1] + ("A" if secret[-1] != "A" else "B")) is None
    assert store.verify("") is None
    assert store.verify("dev-key") is None
    assert store.verify("kai_deadbeef_" + "x" * 40) is None


def test_listing_never_exposes_secret_or_hash(store: KeyStore) -> None:
    rec, secret = store.create(scopes={"read", "admin"}, subject="a")
    dumped = repr(store.list()) + repr(rec)
    assert secret not in dumped and hash_secret(secret) not in dumped
    assert not any("hash" in f or "secret" in f for f in rec.__dataclass_fields__)


def test_invalid_scopes_rejected(store: KeyStore) -> None:
    with pytest.raises(ValueError):
        store.create(scopes={"root"}, subject="a")
    with pytest.raises(ValueError):
        store.create(scopes=set(), subject="a")


def test_expired_key_is_rejected(store: KeyStore, clock: Clock) -> None:
    _, secret = store.create(scopes={"read"}, subject="a", ttl_days=1)
    assert store.verify(secret) is not None
    clock.advance(days=1, seconds=1)
    assert store.verify(secret) is None


def test_revoked_key_is_rejected_immediately(store: KeyStore) -> None:
    rec, secret = store.create(scopes={"read"}, subject="a")
    assert store.verify(secret) is not None
    assert store.revoke(rec.id) is True
    assert store.verify(secret) is None
    assert store.revoke(rec.id) is False  # already revoked
    assert store.revoke("k_unknown") is False


def test_rotation_overlap_then_old_key_expires(store: KeyStore, clock: Clock) -> None:
    old, old_secret = store.create(scopes={"read", "approve"}, subject="bob", tenant_id="acme")
    new, new_secret = store.rotate(old.id, overlap_days=2)
    assert new.id != old.id and new_secret != old_secret
    assert (new.scopes, new.tenant_id, new.subject) == (old.scopes, "acme", "bob")  # identity survives rotation
    assert store.verify(old_secret) is not None and store.verify(new_secret) is not None  # overlap
    clock.advance(days=1)
    assert store.verify(old_secret) is not None
    clock.advance(days=1, seconds=1)
    assert store.verify(old_secret) is None
    assert store.verify(new_secret) is not None


def test_rotation_never_extends_an_earlier_expiry(store: KeyStore, clock: Clock) -> None:
    old, old_secret = store.create(scopes={"read"}, subject="a", ttl_days=1)
    store.rotate(old.id, overlap_days=30)
    clock.advance(days=1, seconds=1)
    assert store.verify(old_secret) is None


def test_rotate_revoked_key_fails(store: KeyStore) -> None:
    rec, _ = store.create(scopes={"read"}, subject="a")
    store.revoke(rec.id)
    with pytest.raises(KeyError):
        store.rotate(rec.id)


def test_last_used_is_touched_but_not_every_call(store: KeyStore, clock: Clock) -> None:
    rec, secret = store.create(scopes={"read"}, subject="a")
    assert store.list()[0].last_used_at is None
    store.verify(secret)
    first = store.list()[0].last_used_at
    assert first == clock.now
    clock.advance(seconds=10)
    store.verify(secret)
    assert store.list()[0].last_used_at == first  # throttled
    clock.advance(seconds=61)
    store.verify(secret)
    assert store.list()[0].last_used_at == clock.now
    assert rec.id == store.list()[0].id


def test_sql_store_keeps_only_the_hash(tmp_path: Any, clock: Clock) -> None:
    url = f"sqlite:///{tmp_path}/raw.db"
    sql = SqlKeyStore(url, clock)
    sql.create_schema()
    _, secret = sql.create(scopes={"read"}, subject="a")
    with sa.create_engine(url).connect() as con:
        rows = con.execute(sa.text("SELECT * FROM api_keys")).fetchall()
    flat = " ".join(str(v) for r in rows for v in r)
    assert secret not in flat
    assert hashlib.sha256(secret.encode()).hexdigest() in flat
    sql.close()


def test_build_keystore_defaults_to_memory() -> None:
    assert isinstance(build_keystore(Settings(env="test")), MemoryKeyStore)


# --------------------------------------------------------------------- HTTP behaviour
def make_app(settings: Settings, store: KeyStore) -> FastAPI:
    app = FastAPI()
    app.state.system = SimpleNamespace(settings=settings)
    app.state.limiter = TokenBucket(10_000)
    app.state.keystore = store
    app.state.jwt = None

    @app.get("/read")
    def read(kid: str = Depends(require_api_key)) -> dict[str, str]:
        return {"actor": kid}

    @app.get("/admin")
    def admin(kid: str = Depends(require_admin_key)) -> dict[str, str]:
        return {"actor": kid}

    @app.get("/approve")
    def approve(kid: str = Depends(require_approver_key)) -> dict[str, str]:
        return {"actor": kid}

    return app


@pytest.fixture()
def http(store: KeyStore) -> Callable[..., TestClient]:
    def _make(**settings: Any) -> TestClient:
        return TestClient(make_app(Settings(env="test", **settings), store))

    return _make


def get(c: TestClient, path: str, key: str | None) -> Any:
    return c.get(path, headers={"X-API-Key": key} if key else {})


def test_http_valid_key_and_actor_is_the_key_subject(http: Callable[..., TestClient], store: KeyStore) -> None:
    _, secret = store.create(scopes={"read"}, subject="alice")
    r = get(http(), "/read", secret)
    assert r.status_code == 200 and r.json() == {"actor": "alice"}


def test_http_missing_key_is_401(http: Callable[..., TestClient]) -> None:
    assert get(http(), "/read", None).status_code == 401


def test_http_expired_key_is_401(http: Callable[..., TestClient], store: KeyStore, clock: Clock) -> None:
    _, secret = store.create(scopes={"read"}, subject="a", ttl_days=1)
    clock.advance(days=2)
    assert get(http(), "/read", secret).status_code == 401


def test_http_revoked_key_is_401(http: Callable[..., TestClient], store: KeyStore) -> None:
    rec, secret = store.create(scopes={"read"}, subject="a")
    store.revoke(rec.id)
    assert get(http(), "/read", secret).status_code == 401


def test_http_wrong_scope_is_403(http: Callable[..., TestClient], store: KeyStore) -> None:
    _, reader = store.create(scopes={"read"}, subject="r")
    _, admin = store.create(scopes={"read", "admin"}, subject="ad")
    _, approver = store.create(scopes={"read", "approve"}, subject="ap")
    c = http()
    assert get(c, "/admin", reader).status_code == 403
    assert get(c, "/approve", reader).status_code == 403
    assert get(c, "/approve", admin).status_code == 403  # admin is not approver (segregation of duties)
    assert get(c, "/admin", approver).status_code == 403
    assert get(c, "/admin", admin).status_code == 200
    assert get(c, "/approve", approver).status_code == 200


def test_http_rotation_overlap(http: Callable[..., TestClient], store: KeyStore, clock: Clock) -> None:
    old, old_secret = store.create(scopes={"read"}, subject="a")
    _, new_secret = store.rotate(old.id, overlap_days=1)
    c = http()
    assert get(c, "/read", old_secret).status_code == 200
    assert get(c, "/read", new_secret).status_code == 200
    clock.advance(days=1, seconds=1)
    assert get(c, "/read", old_secret).status_code == 401
    assert get(c, "/read", new_secret).status_code == 200


def test_secret_is_never_logged(http: Callable[..., TestClient], store: KeyStore,
                                caplog: pytest.LogCaptureFixture) -> None:
    _, secret = store.create(scopes={"read"}, subject="a")
    bad = secret[:-1] + ("A" if secret[-1] != "A" else "B")
    with caplog.at_level(logging.DEBUG):
        get(http(), "/read", secret)
        get(http(), "/read", bad)
    assert secret not in caplog.text and bad not in caplog.text


def test_env_keys_work_in_dev_and_test_with_scopes(http: Callable[..., TestClient]) -> None:
    c = http(api_keys=["plain-read"], admin_api_keys=["plain-admin"], approver_api_keys=["plain-appr"])
    assert get(c, "/read", "plain-read").status_code == 200
    assert get(c, "/admin", "plain-read").status_code == 403
    assert get(c, "/admin", "plain-admin").status_code == 200
    assert get(c, "/read", "plain-admin").status_code == 200
    assert get(c, "/approve", "plain-appr").status_code == 200
    assert get(c, "/read", "nope").status_code == 401


def test_env_keys_are_refused_in_prod(store: KeyStore) -> None:
    s = Settings(env="prod", api_keys=["prod-env-key-not-dev"], admin_api_keys=["prod-env-admin"],
                 approver_api_keys=["prod-env-appr"])
    c = TestClient(make_app(s, store))
    for key in ("prod-env-key-not-dev", "prod-env-admin", "prod-env-appr"):
        assert get(c, "/read", key).status_code == 401
    _, secret = store.create(scopes={"read"}, subject="a")
    assert get(c, "/read", secret).status_code == 200  # the key store still works in prod


def test_settings_validation() -> None:
    with pytest.raises(ValueError, match="KEYSTORE_BACKEND"):
        Settings(env="test", keystore_backend="postgres")
    with pytest.raises(ValueError, match="JWT_AUDIENCE"):
        Settings(env="test", jwt_issuer="https://idp")
    with pytest.raises(ValueError, match="jwt_algorithms"):
        Settings(env="test", jwt_algorithms=["none"])
    with pytest.raises(ValueError, match="jwt_algorithms"):
        Settings(env="test", jwt_algorithms=["HS256"])


# --------------------------------------------------------------------- CLI
def test_cli_keys_lifecycle_prints_secret_once(tmp_path: Any, monkeypatch: pytest.MonkeyPatch,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    import json

    from kairos import cli

    url = f"sqlite:///{tmp_path}/cli.db"
    SqlKeyStore(url).create_schema()
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(env="test", keystore_backend="postgres", pg_dsn=url))

    assert cli.main(["keys", "create", "--scope", "read", "--scope", "approve", "--subject", "carol"]) == 0
    created = json.loads(capsys.readouterr().out)
    secret = created["secret"]
    assert secret.startswith("kai_") and created["scopes"] == ["approve", "read"]

    assert cli.main(["keys", "list"]) == 0
    listing = capsys.readouterr().out
    assert created["id"] in listing and secret not in listing and hash_secret(secret) not in listing

    assert cli.main(["keys", "rotate", created["id"], "--overlap-days", "1"]) == 0
    rotated = json.loads(capsys.readouterr().out)
    assert rotated["replaces"] == created["id"] and rotated["secret"] != secret

    assert cli.main(["keys", "revoke", rotated["id"]]) == 0
    capsys.readouterr()
    assert cli.main(["keys", "revoke", rotated["id"]]) == 1  # already revoked
    capsys.readouterr()
    assert cli.main(["keys", "rotate", "k_missing"]) == 1


def test_cli_keys_refuses_the_memory_backend(monkeypatch: pytest.MonkeyPatch,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    from kairos import cli

    monkeypatch.setattr(cli, "get_settings", lambda: Settings(env="test"))
    assert cli.main(["keys", "list"]) == 2
    assert "KEYSTORE_BACKEND" in capsys.readouterr().err

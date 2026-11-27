"""API-key store: keys are kept as SHA-256 hashes, with scopes, expiry, revocation and rotation (ADR-0027).

The secret (``kai_<prefix>_<random>``) is returned once by ``create``/``rotate`` and never stored or logged.
``MemoryKeyStore`` is the default (dev, tests). ``SqlKeyStore`` uses SQLAlchemy Core: Postgres in production,
SQLite in unit tests.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal, Protocol

from kairos.config import Settings, validate_tenant_id

if TYPE_CHECKING:
    pass

SCOPES = frozenset({"read", "admin", "approve"})
TOUCH_EVERY = timedelta(seconds=60)  # last_used_at is written at most once a minute per key
_SECRET = re.compile(r"^kai_([0-9a-f]{8})_[A-Za-z0-9_-]{20,}$")


@dataclass(frozen=True)
class Principal:
    """Who is calling. ``subject`` is the audit/four-eyes identity (JWT ``sub``, key subject, or key hash)."""

    id: str
    tenant_id: str
    scopes: frozenset[str]
    subject: str
    source: Literal["key", "env", "jwt"]

    def __post_init__(self) -> None:
        validate_tenant_id(self.tenant_id)  # the id reaches file paths and storage prefixes (ADR-0030)

    @property
    def actor(self) -> str:
        return self.subject


@dataclass(frozen=True)
class KeyRecord:
    """Everything about a key except its secret and hash."""

    id: str
    prefix: str
    scopes: frozenset[str]
    tenant_id: str
    subject: str
    created_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None

    def usable(self, now: datetime) -> bool:
        return self.revoked_at is None and (self.expires_at is None or self.expires_at > now)


class KeyStore(Protocol):
    def create(self, *, scopes: set[str] | frozenset[str], subject: str, tenant_id: str = "default",
               ttl_days: float | None = None) -> tuple[KeyRecord, str]: ...

    def verify(self, secret: str) -> Principal | None: ...

    def revoke(self, key_id: str) -> bool: ...

    def rotate(self, key_id: str, overlap_days: float = 7.0) -> tuple[KeyRecord, str]: ...

    def list(self) -> list[KeyRecord]: ...


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as UTC."""
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=UTC)


def _new_secret() -> tuple[str, str]:
    prefix = secrets.token_hex(4)
    return prefix, f"kai_{prefix}_{secrets.token_urlsafe(32)}"


def _check_scopes(scopes: set[str] | frozenset[str]) -> frozenset[str]:
    bad = set(scopes) - SCOPES
    if bad or not scopes:
        raise ValueError(f"scopes must be a non-empty subset of {sorted(SCOPES)}; got {sorted(scopes)}")
    return frozenset(scopes)


def _principal(rec: KeyRecord) -> Principal:
    return Principal(rec.id, rec.tenant_id, rec.scopes, rec.subject, "key")


def _parse(secret: str) -> str | None:
    m = _SECRET.match(secret or "")
    return m.group(1) if m else None


class MemoryKeyStore:
    def __init__(self, clock: Callable[[], datetime] = _utc_now) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._rows: dict[str, tuple[KeyRecord, str]] = {}  # id -> (record, key_hash)

    def create(self, *, scopes: set[str] | frozenset[str], subject: str, tenant_id: str = "default",
               ttl_days: float | None = None) -> tuple[KeyRecord, str]:
        sc = _check_scopes(scopes)
        validate_tenant_id(tenant_id)
        prefix, secret = _new_secret()
        now = self._clock()
        rec = KeyRecord(f"k_{secrets.token_hex(6)}", prefix, sc, tenant_id, subject, now,
                        now + timedelta(days=ttl_days) if ttl_days else None)
        with self._lock:
            self._rows[rec.id] = (rec, hash_secret(secret))
        return rec, secret

    def verify(self, secret: str) -> Principal | None:
        prefix = _parse(secret)
        if prefix is None:
            return None
        digest, now = hash_secret(secret), self._clock()
        with self._lock:
            for rec, stored in self._rows.values():
                if rec.prefix == prefix and hmac.compare_digest(stored, digest):
                    if not rec.usable(now):
                        return None
                    if rec.last_used_at is None or now - rec.last_used_at >= TOUCH_EVERY:
                        self._rows[rec.id] = (replace(rec, last_used_at=now), stored)
                    return _principal(rec)
        return None

    def revoke(self, key_id: str) -> bool:
        with self._lock:
            row = self._rows.get(key_id)
            if row is None or row[0].revoked_at is not None:
                return False
            self._rows[key_id] = (replace(row[0], revoked_at=self._clock()), row[1])
            return True

    def rotate(self, key_id: str, overlap_days: float = 7.0) -> tuple[KeyRecord, str]:
        with self._lock:
            row = self._rows.get(key_id)
        if row is None or not row[0].usable(self._clock()):
            raise KeyError(f"no active key {key_id}")
        old = row[0]
        new, secret = self.create(scopes=old.scopes, subject=old.subject, tenant_id=old.tenant_id)
        cutoff = self._clock() + timedelta(days=overlap_days)
        with self._lock:
            cur, h = self._rows[key_id]
            expires = cutoff if cur.expires_at is None else min(cur.expires_at, cutoff)
            self._rows[key_id] = (replace(cur, expires_at=expires), h)
        return new, secret

    def list(self) -> list[KeyRecord]:
        with self._lock:
            return sorted((r for r, _ in self._rows.values()), key=lambda r: r.created_at)


class SqlKeyStore:
    """Same contract on SQL. The ``api_keys`` table comes from migration 0003 (tests create it from the metadata)."""

    def __init__(self, url: str, clock: Callable[[], datetime] = _utc_now) -> None:
        import sqlalchemy as sa

        self._sa = sa
        self._clock = clock
        self.engine = sa.create_engine(url, pool_pre_ping=True)
        self.metadata = sa.MetaData()
        self.table = sa.Table(
            "api_keys", self.metadata,
            sa.Column("id", sa.Text, primary_key=True),
            sa.Column("prefix", sa.Text, nullable=False, index=True),
            sa.Column("key_hash", sa.Text, nullable=False),
            sa.Column("scopes", sa.Text, nullable=False),
            sa.Column("tenant_id", sa.Text, nullable=False, server_default="default"),
            sa.Column("subject", sa.Text, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True)),
            sa.Column("revoked_at", sa.DateTime(timezone=True)),
            sa.Column("last_used_at", sa.DateTime(timezone=True)),
        )

    def create_schema(self) -> None:
        """Tests only. Production schema is migration 0003."""
        self.metadata.create_all(self.engine)

    def close(self) -> None:
        self.engine.dispose()

    def _record(self, row: Any) -> KeyRecord:
        return KeyRecord(row.id, row.prefix, frozenset(row.scopes.split()), row.tenant_id, row.subject,
                         _aware(row.created_at) or self._clock(), _aware(row.expires_at),
                         _aware(row.revoked_at), _aware(row.last_used_at))

    def create(self, *, scopes: set[str] | frozenset[str], subject: str, tenant_id: str = "default",
               ttl_days: float | None = None) -> tuple[KeyRecord, str]:
        sc = _check_scopes(scopes)
        validate_tenant_id(tenant_id)
        prefix, secret = _new_secret()
        now = self._clock()
        rec = KeyRecord(f"k_{secrets.token_hex(6)}", prefix, sc, tenant_id, subject, now,
                        now + timedelta(days=ttl_days) if ttl_days else None)
        with self.engine.begin() as con:
            con.execute(self.table.insert().values(
                id=rec.id, prefix=prefix, key_hash=hash_secret(secret), scopes=" ".join(sorted(sc)),
                tenant_id=tenant_id, subject=subject, created_at=now, expires_at=rec.expires_at))
        return rec, secret

    def verify(self, secret: str) -> Principal | None:
        prefix = _parse(secret)
        if prefix is None:
            return None
        digest, now, t = hash_secret(secret), self._clock(), self.table
        with self.engine.begin() as con:
            for row in con.execute(self._sa.select(t).where(t.c.prefix == prefix)):
                if not hmac.compare_digest(row.key_hash, digest):
                    continue
                rec = self._record(row)
                if not rec.usable(now):
                    return None
                if rec.last_used_at is None or now - rec.last_used_at >= TOUCH_EVERY:
                    con.execute(t.update().where(t.c.id == rec.id).values(last_used_at=now))
                return _principal(rec)
        return None

    def revoke(self, key_id: str) -> bool:
        t = self.table
        with self.engine.begin() as con:
            res = con.execute(t.update().where((t.c.id == key_id) & t.c.revoked_at.is_(None))
                              .values(revoked_at=self._clock()))
            return bool(res.rowcount)

    def rotate(self, key_id: str, overlap_days: float = 7.0) -> tuple[KeyRecord, str]:
        t = self.table
        with self.engine.begin() as con:
            row = con.execute(self._sa.select(t).where(t.c.id == key_id)).first()
        if row is None or not self._record(row).usable(self._clock()):
            raise KeyError(f"no active key {key_id}")
        old = self._record(row)
        new, secret = self.create(scopes=old.scopes, subject=old.subject, tenant_id=old.tenant_id)
        cutoff = self._clock() + timedelta(days=overlap_days)
        expires = cutoff if old.expires_at is None else min(old.expires_at, cutoff)
        with self.engine.begin() as con:
            con.execute(t.update().where(t.c.id == key_id).values(expires_at=expires))
        return new, secret

    def list(self) -> list[KeyRecord]:
        t = self.table
        with self.engine.begin() as con:
            return [self._record(r) for r in con.execute(self._sa.select(t).order_by(t.c.created_at))]


def build_keystore(settings: Settings) -> KeyStore:
    """The only place a key store is chosen."""
    if settings.keystore_backend == "postgres":
        assert settings.pg_dsn is not None
        return SqlKeyStore(settings.pg_dsn)
    return MemoryKeyStore()

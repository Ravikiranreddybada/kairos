"""Hashed API-key persistence and OIDC/JWT verification."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from kairos.tenancy import validate_tenant_id
from kairos.workspaces import ACCOUNT_PREFIX


@dataclass(frozen=True)
class Principal:
    id: str
    tenant_id: str
    scopes: frozenset[str]
    subject: str
    personal_tenant: str | None = None
    workspace_name: str | None = None
    demo: bool = False


@dataclass(frozen=True)
class CreatedKey:
    id: str
    secret: str
    prefix: str
    tenant_id: str
    scopes: frozenset[str]


def _timestamp(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value else None


class KeyStore:
    def __init__(self, connection: Any, placeholder: str) -> None:
        self.connection = connection
        self.placeholder = placeholder

    @classmethod
    def sqlite(cls, path: Path) -> KeyStore:
        connection = sqlite3.connect(path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS api_keys(
                id TEXT PRIMARY KEY, hash TEXT NOT NULL, prefix TEXT NOT NULL, scopes TEXT NOT NULL,
                tenant_id TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT,
                revoked_at TEXT, last_used_at TEXT);
            CREATE INDEX IF NOT EXISTS ix_api_keys_prefix ON api_keys(prefix);
            """
        )
        return cls(connection, "?")

    @classmethod
    def postgres(cls, dsn: str) -> KeyStore:
        import psycopg
        from psycopg.rows import dict_row

        value = dsn.replace("postgresql+psycopg://", "postgresql://", 1)
        return cls(psycopg.connect(value, row_factory=dict_row, autocommit=True), "%s")

    def _execute(self, sql: str, params: list[Any] | None = None) -> Any:
        return self.connection.execute(sql, params or [])

    def create(
        self,
        tenant_id: str,
        scopes: set[str] | frozenset[str],
        expires_at: datetime | None = None,
    ) -> CreatedKey:
        validate_tenant_id(tenant_id)
        secret = "krs_" + secrets.token_urlsafe(32)
        key_id = uuid.uuid4().hex
        prefix = secret[:12]
        digest = hashlib.sha256(secret.encode()).hexdigest()
        scope_text = " ".join(sorted(scopes))
        self._execute(
            f"INSERT INTO api_keys(id, hash, prefix, scopes, tenant_id, created_at, expires_at) "
            f"VALUES ({','.join([self.placeholder] * 7)})",
            [
                key_id,
                digest,
                prefix,
                scope_text,
                tenant_id,
                _timestamp(datetime.now(UTC)),
                _timestamp(expires_at),
            ],
        )
        self.connection.commit()
        return CreatedKey(key_id, secret, prefix, tenant_id, frozenset(scopes))

    def verify(self, secret: str, required_scope: str | None = "read") -> Principal | None:
        rows = self._execute(
            f"SELECT * FROM api_keys WHERE prefix={self.placeholder}", [secret[:12]]
        ).fetchall()
        digest = hashlib.sha256(secret.encode()).hexdigest()
        now = datetime.now(UTC)
        for raw in rows:
            row = dict(raw)
            if not hmac.compare_digest(digest, row["hash"]):
                continue
            expires = datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None
            scopes = frozenset(row["scopes"].split())
            if (
                row["revoked_at"]
                or (expires and expires <= now)
                or (required_scope is not None and required_scope not in scopes)
            ):
                return None
            self._execute(
                f"UPDATE api_keys SET last_used_at={self.placeholder} WHERE id={self.placeholder}",
                [_timestamp(now), row["id"]],
            )
            self.connection.commit()
            return Principal(row["id"], row["tenant_id"], scopes, row["id"])
        return None

    def revoke(self, key_id: str) -> None:
        self._execute(
            f"UPDATE api_keys SET revoked_at={self.placeholder} WHERE id={self.placeholder}",
            [_timestamp(datetime.now(UTC)), key_id],
        )
        self.connection.commit()

    def rotate(self, key_id: str, overlap_s: int = 0) -> CreatedKey:
        row = self._execute(
            f"SELECT tenant_id, scopes FROM api_keys WHERE id={self.placeholder}", [key_id]
        ).fetchone()
        if row is None:
            raise KeyError(key_id)
        data = dict(row)
        replacement = self.create(data["tenant_id"], frozenset(data["scopes"].split()))
        if overlap_s:
            self._execute(
                f"UPDATE api_keys SET expires_at={self.placeholder} WHERE id={self.placeholder}",
                [_timestamp(datetime.now(UTC) + timedelta(seconds=overlap_s)), key_id],
            )
            self.connection.commit()
        else:
            self.revoke(key_id)
        return replacement

    def list(self) -> list[dict[str, Any]]:
        rows = self._execute(
            "SELECT id, prefix, scopes, tenant_id, created_at, expires_at, revoked_at, last_used_at "
            "FROM api_keys ORDER BY created_at"
        ).fetchall()
        return [dict(row) for row in rows]

    def clear(self) -> None:
        self._execute("DELETE FROM api_keys")
        self.connection.commit()


class JWTVerifier:
    def __init__(
        self,
        issuer: str,
        audience: str,
        jwks_url: str | None = None,
        public_key: Any | None = None,
        admin_emails: list[str] | None = None,
    ) -> None:
        import jwt

        self.jwt = jwt
        self.issuer = issuer
        self.audience = audience
        self.public_key = public_key
        self.admin_emails = {e.strip().lower() for e in admin_emails or []}
        self.jwks = jwt.PyJWKClient(jwks_url, cache_keys=True) if jwks_url else None

    def verify(self, token: str) -> Principal:
        try:
            header = self.jwt.get_unverified_header(token)
            if header.get("alg") not in {"RS256", "ES256", "EdDSA"}:
                raise ValueError("unsupported JWT algorithm")
            key = self.public_key
            if self.jwks is not None:
                key = self.jwks.get_signing_key_from_jwt(token).key
            if key is None:
                raise ValueError("no JWT verification key configured")
            claims = self.jwt.decode(
                token,
                key,
                algorithms=[header["alg"]],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except Exception as exc:
            raise ValueError("invalid JWT") from exc
        if claims.get("banned"):
            raise ValueError("account is banned")
        subject = str(claims["sub"])
        scopes = frozenset(str(claims.get("scope", "")).split())
        personal_tenant = None
        if "scope" not in claims:
            scopes = frozenset({"read"})
            if "tenant_id" not in claims:
                # Account tokens without an assigned tenant always start in their own workspace.
                account_id = hashlib.sha256(f"{self.issuer}\0{subject}".encode()).hexdigest()[:48]
                personal_tenant = f"{ACCOUNT_PREFIX}{account_id}"
            else:
                email = str(claims.get("email", "")).lower()
                if claims.get("emailVerified") is True and email in self.admin_emails:
                    scopes |= {"plan", "approve", "admin"}
        return Principal(
            f"oidc:{subject}", str(claims.get("tenant_id", "default")), scopes, subject,
            personal_tenant=personal_tenant,
        )

"""P0-06: Bearer JWT accept/reject matrix with a locally generated key pair (no network)."""

from __future__ import annotations

import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from kairos.api.keystore import MemoryKeyStore
from kairos.api.security import (
    JwtVerifier,
    TokenBucket,
    build_jwt_verifier,
    require_admin_key,
    require_api_key,
    require_approver_key,
)
from kairos.config import Settings

ISS, AUD = "https://idp.example", "kairos-api"


def _key() -> Any:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


GOOD, OTHER = _key(), _key()


def token(*, key: Any = GOOD, alg: str = "RS256", **over: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {"iss": ISS, "aud": AUD, "sub": "alice@example.com", "exp": now + 300, "iat": now,
                              "scope": "read", "tenant_id": "acme"}
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=alg)


def verifier(**kw: Any) -> JwtVerifier:
    return JwtVerifier(issuer=ISS, audience=AUD, key_for=lambda _t: GOOD.public_key(), algorithms=["RS256"], **kw)


def make_client(v: JwtVerifier | None) -> TestClient:
    app = FastAPI()
    app.state.system = SimpleNamespace(settings=Settings(env="test"))
    app.state.limiter = TokenBucket(10_000)
    app.state.keystore = MemoryKeyStore()
    app.state.jwt = v

    @app.get("/read")
    def read(a: str = Depends(require_api_key)) -> dict[str, str]:
        return {"actor": a}

    @app.get("/admin")
    def admin(a: str = Depends(require_admin_key)) -> dict[str, str]:
        return {"actor": a}

    @app.get("/approve")
    def approve(a: str = Depends(require_approver_key)) -> dict[str, str]:
        return {"actor": a}

    return TestClient(app)


def bearer(c: TestClient, path: str, tok: str) -> Any:
    return c.get(path, headers={"Authorization": f"Bearer {tok}"})


def test_valid_token_authenticates_and_actor_is_sub() -> None:
    c = make_client(verifier())
    r = bearer(c, "/read", token())
    assert r.status_code == 200 and r.json() == {"actor": "alice@example.com"}


def test_principal_fields_from_claims() -> None:
    p = verifier().verify(token(scope="read approve unknown:x", tenant_id="acme"))
    assert p is not None
    assert p.source == "jwt" and p.subject == p.id == "alice@example.com" and p.tenant_id == "acme"
    assert p.scopes == frozenset({"read", "approve"})


def test_scope_claim_may_be_a_list() -> None:
    p = verifier().verify(token(scope=["read", "admin"]))
    assert p is not None and p.scopes == frozenset({"read", "admin"})


@pytest.mark.parametrize("name,tok", [
    ("bad signature", lambda: token(key=OTHER)),
    ("wrong audience", lambda: token(aud="someone-else")),
    ("wrong issuer", lambda: token(iss="https://evil.example")),
    ("expired", lambda: token(exp=int(time.time()) - 3600)),
    ("no exp", lambda: token(exp=None)),
    ("no sub", lambda: token(sub=None)),
    ("no aud", lambda: token(aud=None)),
    ("alg none", lambda: jwt.encode({"iss": ISS, "aud": AUD, "sub": "x", "exp": int(time.time()) + 300,
                                     "scope": "admin"}, None, algorithm="none")),
    ("HS256 token (algorithm confusion)", lambda: jwt.encode(
        {"iss": ISS, "aud": AUD, "sub": "x", "exp": int(time.time()) + 300, "scope": "admin"},
        "x" * 40, algorithm="HS256")),
    ("garbage", lambda: "not.a.jwt"),
    ("empty", lambda: ""),
])
def test_bad_tokens_are_rejected(name: str, tok: Callable[[], str]) -> None:
    v = verifier()
    assert v.verify(tok()) is None, name
    assert bearer(make_client(v), "/read", tok()).status_code == 401, name


def test_token_valid_within_leeway_only() -> None:
    v = verifier()
    assert v.verify(token(exp=int(time.time()) - 10)) is not None  # 30 s leeway
    assert v.verify(token(exp=int(time.time()) - 120)) is None


def test_key_lookup_failure_is_a_401_not_a_crash() -> None:
    def boom(_t: str) -> Any:
        raise RuntimeError("jwks fetch failed")

    v = JwtVerifier(issuer=ISS, audience=AUD, key_for=boom, algorithms=["RS256"])
    assert v.verify(token()) is None


def test_scopes_gate_admin_and_approver_routes() -> None:
    c = make_client(verifier())
    assert bearer(c, "/admin", token(scope="read")).status_code == 403
    assert bearer(c, "/approve", token(scope="read admin")).status_code == 403
    assert bearer(c, "/admin", token(scope="admin")).status_code == 200
    assert bearer(c, "/approve", token(scope="approve")).status_code == 200


def test_token_without_known_scope_is_403() -> None:
    assert bearer(make_client(verifier()), "/read", token(scope="profile email")).status_code == 403


def test_bearer_is_401_when_jwt_is_not_configured() -> None:
    assert bearer(make_client(None), "/read", token()).status_code == 401


def test_non_bearer_authorization_scheme_is_401() -> None:
    c = make_client(verifier())
    assert c.get("/read", headers={"Authorization": f"Basic {token()}"}).status_code == 401


def test_algorithm_must_be_in_the_allow_list() -> None:
    v = JwtVerifier(issuer=ISS, audience=AUD, key_for=lambda _t: GOOD.public_key(), algorithms=["ES256"])
    assert v.verify(token()) is None  # RS256 token, ES256-only verifier


def test_build_jwt_verifier_needs_config() -> None:
    assert build_jwt_verifier(Settings(env="test")) is None
    s = Settings(env="test", jwt_issuer=ISS, jwt_audience=AUD, jwt_jwks_url="https://idp.example/jwks")
    assert isinstance(build_jwt_verifier(s), JwtVerifier)


def test_public_pem_roundtrip_key_provider() -> None:
    pem = GOOD.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo)
    v = JwtVerifier(issuer=ISS, audience=AUD, key_for=lambda _t: pem, algorithms=["RS256"])
    assert v.verify(token()) is not None

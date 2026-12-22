from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from kairos.api.keystore import JWTVerifier


def _keys():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private, private.public_key()


def _token(private, **changes):
    claims = {
        "sub": "user-1",
        "iss": "https://issuer.test",
        "aud": "kairos",
        "scope": "read approve",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    claims.update(changes)
    return jwt.encode(claims, private, algorithm="RS256")


def test_jwt_accepts_valid_and_rejects_bad_claims():
    private, public = _keys()
    verifier = JWTVerifier("https://issuer.test", "kairos", public_key=public)
    principal = verifier.verify(_token(private))
    assert principal.subject == "user-1"
    assert principal.scopes == frozenset({"read", "approve"})
    with pytest.raises(ValueError):
        verifier.verify(_token(private, aud="other"))
    with pytest.raises(ValueError):
        verifier.verify(_token(private, exp=datetime.now(UTC) - timedelta(seconds=1)))
    other, _ = _keys()
    with pytest.raises(ValueError):
        verifier.verify(_token(other))


def test_jwt_rejects_unsigned_tokens():
    _, public = _keys()
    verifier = JWTVerifier("https://issuer.test", "kairos", public_key=public)
    token = jwt.encode({"sub": "user-1"}, key="", algorithm="none")
    with pytest.raises(ValueError):
        verifier.verify(token)


def test_unscoped_accounts_have_stable_personal_tenants():
    private, public = _keys()
    verifier = JWTVerifier(
        "https://issuer.test", "kairos", public_key=public, admin_emails=["owner@example.invalid"],
    )

    def account(subject, **assigned):
        claims = {
            "sub": subject, "iss": "https://issuer.test", "aud": "kairos",
            "exp": datetime.now(UTC) + timedelta(minutes=5), "email": "owner@example.invalid",
            "emailVerified": True, **assigned,
        }
        return verifier.verify(jwt.encode(claims, private, algorithm="RS256"))

    first = account("user-1")
    assert first.personal_tenant is not None and first.personal_tenant.startswith("account-")
    assert account("user-1").personal_tenant == first.personal_tenant
    assert account("user-2").personal_tenant != first.personal_tenant
    assert first.scopes == frozenset({"read"})
    assert "admin" in account("user-1", tenant_id="acme").scopes
    assert verifier.verify(_token(private, tenant_id="acme")).personal_tenant is None

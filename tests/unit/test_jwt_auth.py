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

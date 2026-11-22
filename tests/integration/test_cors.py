from __future__ import annotations

import pytest
from pydantic import ValidationError

from kairos.config import Settings

DEV_ORIGIN = "http://localhost:5173"


def test_allowed_origin_receives_cors_header(http_client):
    response = http_client.get("/healthz", headers={"Origin": DEV_ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == DEV_ORIGIN


def test_unknown_origin_receives_no_cors_header(http_client):
    response = http_client.get("/healthz", headers={"Origin": "https://attacker.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_preflight_allows_explicit_methods_and_headers(http_client):
    response = http_client.options(
        "/v1/model",
        headers={
            "Origin": DEV_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-API-Key, Content-Type, Idempotency-Key, X-Trace-Id",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == DEV_ORIGIN
    assert {"GET", "POST", "OPTIONS"} <= {
        method.strip() for method in response.headers["access-control-allow-methods"].split(",")
    }
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    for header in ("x-api-key", "content-type", "idempotency-key", "x-trace-id"):
        assert header in allowed_headers


def test_cors_defaults_are_environment_safe():
    assert Settings(env="dev").cors_origins == [DEV_ORIGIN]
    prod = Settings(
        env="prod",
        api_keys=["prod-planner"],
        admin_api_keys=["prod-admin"],
        approver_api_keys=["prod-approver"],
    )
    assert prod.cors_origins == []


def test_wildcard_origin_is_rejected_in_production():
    with pytest.raises(ValidationError, match="wildcard CORS origin"):
        Settings(
            env="prod",
            api_keys=["prod-planner"],
            admin_api_keys=["prod-admin"],
            approver_api_keys=["prod-approver"],
            cors_origins=["*"],
        )

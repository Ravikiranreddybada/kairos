from __future__ import annotations

from kairos.config import Settings

PLANNER = {"X-API-Key": "test-key", "Content-Type": "application/json"}


def test_oversize_content_length_is_rejected(http_client):
    limit = Settings().max_body_bytes
    response = http_client.post(
        "/v1/agent/chat",
        content=b"x" * (limit + 1),
        headers=PLANNER,
    )
    assert response.status_code == 413
    assert response.json() == {"detail": "request body too large"}


def test_oversize_stream_without_content_length_is_rejected(http_client):
    limit = Settings().max_body_bytes

    def chunks():
        yield b'{"message":"'
        yield b"x" * limit
        yield b'"}'

    request = http_client.build_request(
        "POST",
        "/v1/agent/chat",
        content=chunks(),
        headers=PLANNER,
    )
    assert "content-length" not in request.headers
    response = http_client.send(request)
    assert response.status_code == 413
    assert response.json() == {"detail": "request body too large"}


def test_body_at_exact_boundary_is_not_rejected(http_client):
    limit = Settings().max_body_bytes
    prefix = b'{"message":"body boundary forecast for S01 SKU002"}'
    body = prefix + (b" " * (limit - len(prefix)))
    response = http_client.post("/v1/agent/chat", content=body, headers=PLANNER)
    assert response.status_code == 200


def test_chat_message_over_schema_limit_returns_422(http_client):
    response = http_client.post(
        "/v1/agent/chat",
        json={"message": "x" * 2001},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 422


def test_header_limit_is_explicit_server_configuration():
    settings = Settings()
    assert settings.max_header_bytes == 16 * 1024

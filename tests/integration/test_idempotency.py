"""Idempotency-Key behaviour: replay, mismatch, in-flight duplicate, per-principal scope, TTL."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from kairos.api.idempotency import IdempotencyStore, IdempotentRoute, MemoryIdempotencyStore

A = {"X-API-Key": "key-a"}
B = {"X-API-Key": "key-b"}


def make_app(store: IdempotencyStore, delay_s: float = 0.0) -> tuple[FastAPI, list[int]]:
    """A tiny app: POST /create has a visible side effect (a counter)."""
    app = FastAPI()
    app.router.route_class = IdempotentRoute
    app.state.idempotency = store
    calls: list[int] = []

    @app.post("/create", status_code=201)
    async def create(request: Request) -> dict[str, int]:
        body = await request.json()
        if delay_s:
            time.sleep(delay_s)
        calls.append(1)
        return {"n": len(calls), "echo": body.get("v", 0)}

    @app.post("/boom")
    async def boom() -> dict[str, int]:
        calls.append(1)
        raise RuntimeError("bad")

    @app.get("/read")
    async def read() -> dict[str, int]:
        calls.append(1)
        return {"n": len(calls)}

    return app, calls


class IdempotencyContract:
    """Subclasses provide `store(ttl_s)`: a fresh, empty IdempotencyStore."""

    def test_replay_returns_first_response(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store())
        c = TestClient(app)
        h = {**A, "Idempotency-Key": "k1"}
        r1 = c.post("/create", json={"v": 7}, headers=h)
        r2 = c.post("/create", json={"v": 7}, headers=h)
        assert (r1.status_code, r2.status_code) == (201, 201)
        assert r1.json() == r2.json() == {"n": 1, "echo": 7}
        assert r2.headers.get("Idempotent-Replayed") == "true"
        assert len(calls) == 1

    def test_same_key_different_body_is_422(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store())
        c = TestClient(app)
        h = {**A, "Idempotency-Key": "k2"}
        assert c.post("/create", json={"v": 1}, headers=h).status_code == 201
        assert c.post("/create", json={"v": 2}, headers=h).status_code == 422
        assert len(calls) == 1

    def test_no_header_means_no_idempotency(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store())
        c = TestClient(app)
        c.post("/create", json={}, headers=A)
        c.post("/create", json={}, headers=A)
        assert len(calls) == 2

    def test_other_principal_does_not_collide(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store())
        c = TestClient(app)
        assert c.post("/create", json={}, headers={**A, "Idempotency-Key": "k3"}).json()["n"] == 1
        assert c.post("/create", json={}, headers={**B, "Idempotency-Key": "k3"}).json()["n"] == 2
        assert len(calls) == 2

    def test_concurrent_duplicate_gets_409(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store(), delay_s=0.8)
        out: list[int] = []

        def fire() -> None:
            r = TestClient(app).post("/create", json={}, headers={**A, "Idempotency-Key": "k4"})
            out.append(r.status_code)

        t1 = threading.Thread(target=fire)
        t1.start()
        time.sleep(0.3)
        fire()  # arrives while the first is still running
        t1.join()
        assert sorted(out) == [201, 409]
        assert len(calls) == 1

    def test_server_error_releases_the_key(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store())
        c = TestClient(app, raise_server_exceptions=False)
        h = {**A, "Idempotency-Key": "k5"}
        assert c.post("/boom", headers=h).status_code == 500
        assert c.post("/boom", headers=h).status_code == 500  # retried, not stuck "in progress"
        assert len(calls) == 2

    def test_get_routes_are_untouched(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store())
        c = TestClient(app)
        h = {**A, "Idempotency-Key": "k6"}
        c.get("/read", headers=h)
        c.get("/read", headers=h)
        assert len(calls) == 2

    def test_ttl_expiry(self, store: Callable[..., IdempotencyStore]) -> None:
        app, calls = make_app(store(ttl_s=1.0))
        c = TestClient(app)
        h = {**A, "Idempotency-Key": "k7"}
        c.post("/create", json={}, headers=h)
        time.sleep(1.4)
        c.post("/create", json={}, headers=h)
        assert len(calls) == 2


class TestMemoryIdempotency(IdempotencyContract):
    @pytest.fixture()
    def store(self) -> Callable[..., IdempotencyStore]:
        return lambda ttl_s=86400.0: MemoryIdempotencyStore(ttl_s=ttl_s)


@pytest.mark.slow
def test_real_api_proposal_is_created_once(http_client: TestClient) -> None:
    h = {"X-API-Key": "test-key", "Idempotency-Key": "real-1"}
    body = {"store_id": "S01", "sku_id": "SKU002"}
    r1 = http_client.post("/v1/decisions/proposals", json=body, headers=h)
    r2 = http_client.post("/v1/decisions/proposals", json=body, headers=h)
    assert r1.status_code == r2.status_code == 201
    assert r1.json() == r2.json()

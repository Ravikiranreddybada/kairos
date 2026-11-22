from __future__ import annotations

from typing import Any

import pytest

from kairos.api.security import TokenBucket, key_id

PLANNER = {"X-API-Key": "test-key"}
APPROVER = {"X-API-Key": "dev-approver-key"}

ROUTE_CASES = [
    ("GET", "/healthz", "/healthz", None, None, 200),
    ("GET", "/readyz", "/readyz", None, None, 200),
    ("GET", "/metrics", "/metrics", None, None, 200),
    ("GET", "/v1/model", "/v1/model", None, PLANNER, 200),
    ("GET", "/v1/forecast/{store_id}/{sku_id}", "/v1/forecast/S01/SKU002", None, PLANNER, 200),
    ("GET", "/v1/forecast/{store_id}/{sku_id}/explain", "/v1/forecast/S01/SKU002/explain", None, PLANNER, 200),
    ("GET", "/v1/inventory/worklist/{store_id}", "/v1/inventory/worklist/S01", None, PLANNER, 200),
    ("POST", "/v1/inventory/policy", "/v1/inventory/policy", {"store_id": "S01", "sku_id": "SKU002"}, PLANNER, 200),
    ("POST", "/v1/whatif/promo", "/v1/whatif/promo", {"store_id": "S01", "sku_id": "SKU002"}, PLANNER, 200),
    ("POST", "/v1/inventory/stress-test", "/v1/inventory/stress-test", {"store_id": "S01", "sku_id": "SKU002"}, PLANNER, 200),
    ("GET", "/v1/inventory/network/{sku_id}", "/v1/inventory/network/SKU002", None, PLANNER, 200),
    ("GET", "/v1/model/health", "/v1/model/health", None, PLANNER, 200),
    ("POST", "/v1/decisions/proposals", "/v1/decisions/proposals", "orderable", PLANNER, 201),
    ("GET", "/v1/decisions/proposals", "/v1/decisions/proposals", None, PLANNER, 200),
    ("GET", "/v1/decisions/proposals/{proposal_id}", "proposal", None, PLANNER, 200),
    ("POST", "/v1/decisions/proposals/{proposal_id}/approve", "approve", {}, APPROVER, 200),
    ("POST", "/v1/decisions/proposals/{proposal_id}/reject", "reject", {"reason": "contract test"}, APPROVER, 200),
    ("POST", "/v1/decisions/proposals/{proposal_id}/outcome", "outcome", {"actual_demand": 10}, PLANNER, 200),
    ("GET", "/v1/decisions/lessons", "/v1/decisions/lessons", None, PLANNER, 200),
    ("GET", "/v1/decisions/audit/verify", "/v1/decisions/audit/verify", None, PLANNER, 200),
    ("GET", "/v1/anomalies", "/v1/anomalies", None, PLANNER, 200),
    ("POST", "/v1/agent/chat", "/v1/agent/chat", {"message": "contract-suite forecast for S01 SKU002"}, PLANNER, 200),
    ("POST", "/v1/agent/chat/stream", "/v1/agent/chat/stream", {"message": "contract-suite forecast for S01 SKU002"}, PLANNER, 200),
    ("POST", "/v1/admin/train", "/v1/admin/train", None, PLANNER, 403),
    ("POST", "/v1/admin/rollback", "/v1/admin/rollback", None, PLANNER, 403),
]


def _orderable(system: Any) -> dict[str, str]:
    for store_id in ("S01", "S02"):
        worklist = system.forecasts.reorder_worklist(store_id, 0.95, 50)
        for item in worklist["items"]:
            if item["should_order"]:
                return {"store_id": store_id, "sku_id": item["sku_id"]}
    pytest.fail("seeded contract-test system has no orderable SKU")


def _proposal(system: Any, *, approved: bool = False) -> str:
    snapshot = system.forecasts.inventory_policy("S01", "SKU002")
    proposal = system.ledger.propose(snapshot, actor=key_id("test-key"))
    if approved:
        system.ledger.decide(proposal["id"], True, actor=key_id("dev-approver-key"))
    return str(proposal["id"])


def _request_values(target: str, body: Any, system: Any) -> tuple[str, Any]:
    if body == "orderable":
        return target, _orderable(system)
    if target == "proposal":
        pid = _proposal(system)
        return f"/v1/decisions/proposals/{pid}", body
    if target in {"approve", "reject"}:
        pid = _proposal(system)
        return f"/v1/decisions/proposals/{pid}/{target}", body
    if target == "outcome":
        pid = _proposal(system, approved=True)
        return f"/v1/decisions/proposals/{pid}/outcome", body
    return target, body


def test_route_table_matches_every_application_route():
    from kairos.api.main import app

    actual = {
        (method, route.path)
        for route in app.routes
        if route.path in {"/healthz", "/readyz", "/metrics"} or route.path.startswith("/v1/")
        for method in route.methods
    }
    listed = {(method, path) for method, path, *_ in ROUTE_CASES}
    assert listed == actual
    assert len(listed) == 25


@pytest.mark.parametrize(
    ("method", "route_path", "target", "body", "headers", "expected"),
    ROUTE_CASES,
    ids=[f"{method} {path}" for method, path, *_ in ROUTE_CASES],
)
def test_documented_route_statuses(http_client, system, method, route_path, target, body, headers, expected):
    request_path, request_body = _request_values(target, body, system)
    response = http_client.request(method, request_path, json=request_body, headers=headers)
    assert response.status_code == expected, f"{route_path}: {response.text}"
    assert response.headers["x-trace-id"]


def test_auth_scope_validation_not_found_and_conflict_contracts(http_client, system):
    assert http_client.get("/v1/model").status_code == 401
    assert http_client.post("/v1/admin/train", headers=PLANNER).status_code == 403
    assert http_client.get("/v1/forecast/S99/SKU999", headers=PLANNER).status_code == 404
    invalid = http_client.post("/v1/inventory/policy", json={"store_id": "bad"}, headers=PLANNER)
    assert invalid.status_code == 422

    pid = _proposal(system)
    override = http_client.post(
        f"/v1/decisions/proposals/{pid}/approve", json={"qty": 12345}, headers=APPROVER
    )
    assert override.status_code == 409


def test_rate_limit_returns_429_with_retry_after(http_client):
    from kairos.api.main import app

    app.state.limiter = TokenBucket(1)
    assert http_client.get("/v1/model", headers=PLANNER).status_code == 200
    limited = http_client.get("/v1/model", headers=PLANNER)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) >= 1


def test_sse_stream_event_order(http_client):
    response = http_client.post(
        "/v1/agent/chat/stream", json={"message": "contract-suite forecast for S01 SKU002"}, headers=PLANNER
    )
    events = [line.removeprefix("event: ") for line in response.text.splitlines() if line.startswith("event: ")]
    assert events
    assert events[0] == "node"
    assert events[-1] == "result"
    assert events.count("result") == 1


def test_four_eyes_rule_is_enforced_over_http(http_client, system):
    snapshot = system.forecasts.inventory_policy("S01", "SKU002")
    proposal = system.ledger.propose(snapshot, actor=key_id("dev-approver-key"))
    response = http_client.post(
        f"/v1/decisions/proposals/{proposal['id']}/approve", json={}, headers=APPROVER
    )
    assert response.status_code == 409
    assert "four-eyes" in response.json()["detail"]

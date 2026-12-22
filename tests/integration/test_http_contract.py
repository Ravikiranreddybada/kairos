"""HTTP endpoint coverage and externally visible contracts."""

import json

import pytest
from fastapi.testclient import TestClient

from kairos.api.main import app
from kairos.api.security import TokenBucket
from kairos.bootstrap import build

PLANNER = {"X-API-Key": "test-key"}
APPROVER = {"X-API-Key": "dev-approver-key"}
PAIR = {"store_id": "S01", "sku_id": "SKU002"}

# The route path is kept separately from the concrete URL so the coverage
# assertion detects newly registered routes, including parameterized routes.
ROUTES = [
    ("GET", "/healthz", "/healthz", None, 200),
    ("GET", "/readyz", "/readyz", None, 200),
    ("GET", "/metrics", "/metrics", None, 200),
    ("GET", "/v1/model", "/v1/model", None, 200),
    ("GET", "/v1/forecast/{store_id}/{sku_id}", "/v1/forecast/S01/SKU002", None, 200),
    ("GET", "/v1/forecast/{store_id}/{sku_id}/explain", "/v1/forecast/S01/SKU002/explain", None, 200),
    ("GET", "/v1/inventory/worklist/{store_id}", "/v1/inventory/worklist/S01", None, 200),
    ("GET", "/v1/forecasts/{store_id}", "/v1/forecasts/S01?sku_id=SKU002", None, 200),
    ("GET", "/v1/inventory/status/{store_id}/{sku_id}", "/v1/inventory/status/S01/SKU002", None, 200),
    ("POST", "/v1/inventory/policy", "/v1/inventory/policy", PAIR, 200),
    ("POST", "/v1/whatif/promo", "/v1/whatif/promo", PAIR, 200),
    ("POST", "/v1/inventory/stress-test", "/v1/inventory/stress-test", PAIR, 200),
    ("GET", "/v1/inventory/network/{sku_id}", "/v1/inventory/network/SKU002", None, 200),
    ("GET", "/v1/model/health", "/v1/model/health", None, 200),
    ("POST", "/v1/decisions/proposals", "/v1/decisions/proposals", PAIR, 201),
    ("GET", "/v1/decisions/proposals", "/v1/decisions/proposals", None, 200),
    ("GET", "/v1/decisions/proposals/{proposal_id}", "/v1/decisions/proposals/PO-missing", None, 404),
    ("POST", "/v1/decisions/proposals/{proposal_id}/approve", "/v1/decisions/proposals/PO-missing/approve", {}, 404),
    ("POST", "/v1/decisions/proposals/{proposal_id}/reject", "/v1/decisions/proposals/PO-missing/reject", {"reason": "test"}, 404),
    ("POST", "/v1/decisions/proposals/{proposal_id}/outcome", "/v1/decisions/proposals/PO-missing/outcome", {"actual_demand": 1}, 404),
    ("GET", "/v1/decisions/lessons", "/v1/decisions/lessons", None, 200),
    ("GET", "/v1/decisions/audit/verify", "/v1/decisions/audit/verify", None, 200),
    ("GET", "/v1/anomalies", "/v1/anomalies", None, 200),
    ("POST", "/v1/agent/chat", "/v1/agent/chat", {"message": "forecast S01 SKU002"}, 200),
    ("POST", "/v1/agent/chat/stream", "/v1/agent/chat/stream", {"message": "forecast S01 SKU002"}, 200),
    ("POST", "/v1/admin/train", "/v1/admin/train", None, 403),
    ("POST", "/v1/admin/rollback", "/v1/admin/rollback", None, 403),
    ("GET", "/v1/admin/jobs/{job_id}", "/v1/admin/jobs/missing", None, 403),
    ("POST", "/v1/admin/tenants", "/v1/admin/tenants", {"tenant_id": "acme"}, 403),
    ("POST", "/v1/admin/connectors", "/v1/admin/connectors", {}, 403),
    ("POST", "/v1/admin/ingest/dry-run", "/v1/admin/ingest/dry-run", {}, 403),
    ("GET", "/v1/inventory/cost-comparison/{store_id}/{sku_id}", "/v1/inventory/cost-comparison/S01/SKU001", None, 200),
    ("GET", "/v1/inventory/settings/{store_id}/{sku_id}", "/v1/inventory/settings/S01/SKU001", None, 200),
    ("PUT", "/v1/inventory/settings/{store_id}/{sku_id}", "/v1/inventory/settings/S01/SKU001", {"service_level": 1}, 422),
    ("GET", "/v1/sales/totals", "/v1/sales/totals?group_by=category", None, 200),
    ("POST", "/v1/workspace", "/v1/workspace", {"name": "Warehouse"}, 403),
    ("GET", "/v1/workspace/status", "/v1/workspace/status", None, 403),
    ("GET", "/v1/session", "/v1/session", None, 200),
    ("POST", "/v1/admin/ingest/csv", "/v1/admin/ingest/csv", {"files": [{"name": "sales.csv", "text": "invalid"}]}, 403),
    ("POST", "/v1/decisions/proposals/{proposal_id}/{stage}", "/v1/decisions/proposals/PO-missing/ordered", {}, 404),
    ("GET", "/v1/decisions/fva", "/v1/decisions/fva", None, 200),
    ("GET", "/v1/forecast/accuracy", "/v1/forecast/accuracy", None, 200),
    ("GET", "/v1/sales/{store_id}/{sku_id}", "/v1/sales/S01/SKU002", None, 200),
    ("GET", "/v1/catalog", "/v1/catalog", None, 200),
]


@pytest.fixture(scope="module")
def contract_system(system):
    return build(system.settings, wh=system.wh)


@pytest.fixture
def client(contract_system):
    app.state.system = contract_system
    with TestClient(app) as client:
        yield client


def test_every_application_route_is_in_contract_table():
    actual = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods if method in {"get", "post", "put", "patch", "delete", "head"}
    }
    assert {(method, path) for method, path, *_ in ROUTES} == actual


@pytest.mark.parametrize("method,path,url,payload,expected", ROUTES)
def test_route_status_and_authentication(client, method, path, url, payload, expected):
    if path.startswith("/v1/"):
        no_key = client.request(method, url, json=payload)
        assert no_key.status_code == 401, (path, no_key.text)
    headers = APPROVER if path.endswith(("/approve", "/reject")) else PLANNER
    response = client.request(method, url, json=payload, headers=headers)
    assert response.status_code == expected, (path, response.text)
    assert response.headers["x-trace-id"]


def test_validation_not_found_and_rate_limit(client):
    assert client.get("/v1/forecast/S09/SKU999", headers=PLANNER).status_code == 404
    assert client.post("/v1/inventory/policy", json={"store_id": "bad store", "sku_id": "SKU002"},
                       headers=PLANNER).status_code == 422
    app.state.limiter = TokenBucket(1)
    assert client.get("/v1/model", headers=PLANNER).status_code == 200
    limited = client.get("/v1/model", headers=PLANNER)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0


def test_stream_event_order_and_json_payload(client):
    with client.stream("POST", "/v1/agent/chat/stream", headers=PLANNER,
                       json={"message": "forecast S01 SKU002 next week", "session_id": "contract-sse"}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        blocks = [block for block in "".join(response.iter_text()).split("\n\n") if block]
    events = [next(line[7:] for line in block.splitlines() if line.startswith("event: ")) for block in blocks]
    payloads = [json.loads(next(line[6:] for line in block.splitlines() if line.startswith("data: ")))
                for block in blocks]
    assert events[0] == "node" and events[-1] == "result"
    assert all(event == "node" for event in events[:-1])
    assert [payload["event"] for payload in payloads] == events
    assert "answer" in payloads[-1]


def test_four_eyes_and_decision_lifecycle_via_http(client, contract_system):
    worklist = client.get("/v1/inventory/worklist/S01?top_k=6", headers=PLANNER).json()
    sku = next(item["sku_id"] for item in worklist["items"] if item["should_order"])
    request = {"store_id": "S01", "sku_id": sku}
    created = client.post("/v1/decisions/proposals", json=request, headers=PLANNER)
    assert created.status_code == 201, created.text
    proposal = created.json()
    path = f"/v1/decisions/proposals/{proposal['id']}"
    assert client.post(path + "/approve", json={}, headers=PLANNER).status_code == 403
    approvers = contract_system.settings.approver_api_keys
    try:
        contract_system.settings.approver_api_keys = [*approvers, "test-key"]
        same_actor = client.post(path + "/approve", json={}, headers=PLANNER)
        assert same_actor.status_code == 409
        assert "four-eyes" in same_actor.json()["detail"]
    finally:
        contract_system.settings.approver_api_keys = approvers
    override = {"qty": proposal["recommended_qty"] + 1}
    assert client.post(path + "/approve", json=override, headers=APPROVER).status_code == 409
    approved = client.post(path + "/approve", json={}, headers=APPROVER)
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert client.post(path + "/approve", json={}, headers=APPROVER).status_code == 409
    outcome = client.post(path + "/outcome", json={"actual_demand": 10}, headers=PLANNER)
    assert outcome.status_code == 200
    detail = client.get(path, headers=PLANNER)
    assert [entry["action"] for entry in detail.json()["audit"]] == ["proposed", "approved", "outcome"]


def test_batched_forecasts_match_single_series(client):
    batch = client.get("/v1/forecasts/S01?sku_id=SKU002&sku_id=SKU003&horizon_days=7", headers=PLANNER)
    assert batch.status_code == 200
    assert [row["sku_id"] for row in batch.json()] == ["SKU002", "SKU003"]
    for row in batch.json():
        single = client.get(f"/v1/forecast/S01/{row['sku_id']}?horizon_days=7", headers=PLANNER)
        assert row == single.json()


def test_worklist_filters_before_paging_and_keeps_store_totals(client):
    path = "/v1/inventory/worklist/S01"
    base = client.get(path, params={"top_k": 50}, headers=PLANNER).json()
    due = [row for row in base["items"] if row["should_order"]]
    assert len(due) > 1
    second = client.get(path, params={"top_k": 1, "offset": 1, "view": "order"}, headers=PLANNER).json()
    assert second["items"] == due[1:2]
    assert second["matched"] == len(due)
    for field in ("skus_checked", "total_to_order", "total_at_risk", "budget_used"):
        assert second[field] == base[field]
    category = due[0]["category"]
    selected = client.get(path, params={"view": "order", "category": category}, headers=PLANNER).json()
    assert selected["items"] == [row for row in due if row["category"] == category]

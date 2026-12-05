"""A tenant admin must not reach another tenant through the admin routes."""

import pytest
from fastapi.testclient import TestClient

from kairos.api.main import admin_system, app, job_store
from kairos.bootstrap import build


@pytest.fixture
def other_admin(system):
    app.state.system = build(system.settings, wh=system.wh)
    other = build(system.settings.for_tenant("acme"), wh=system.wh)
    app.dependency_overrides[admin_system] = lambda: other
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(admin_system, None)


HEADERS = {"X-API-Key": "dev-admin-key"}


def test_cannot_create_tenants(other_admin):
    response = other_admin.post("/v1/admin/tenants", json={"tenant_id": "victim"}, headers=HEADERS)
    assert response.status_code == 403, response.text


def test_cannot_dry_run_another_tenant(other_admin):
    response = other_admin.post(
        "/v1/admin/ingest/dry-run", json={"tenant_id": "victim"}, headers=HEADERS
    )
    assert response.status_code == 403, response.text


def test_cannot_read_another_tenants_job(other_admin):
    run = job_store(app).create("default")
    response = other_admin.get(f"/v1/admin/jobs/{run.id}", headers=HEADERS)
    assert response.status_code == 404, response.text

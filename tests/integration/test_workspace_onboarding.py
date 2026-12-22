"""The customer import path must never fall back to the sample tenant."""

from functools import partial
from time import monotonic, sleep

import pandas as pd
from fastapi.testclient import TestClient

from kairos.api.keystore import Principal
from kairos.api.main import app
from kairos.bootstrap import build, seed
from kairos.data.contracts import check_load
from kairos.data.synthetic import generate
from kairos.ingest import pipeline
from kairos.workspaces import DEMO_TENANT


def test_private_workspace_import_and_first_forecast(settings, tmp_path, monkeypatch):
    config = settings.model_copy(update={"data_dir": tmp_path / "private",
                                         "demo_data_dir": tmp_path / "sample"})
    monkeypatch.setattr(pipeline, "check_load", partial(check_load, today=pd.Timestamp(config.data_end)))
    demo_config = config.for_tenant(DEMO_TENANT).model_copy(update={"data_dir": config.demo_data_dir})
    seed(demo_config)
    monkeypatch.setattr(app.state, "system", build(config), raising=False)

    class AccountVerifier:
        def verify(self, token):
            return Principal(token, "default", frozenset({"read"}), token,
                             personal_tenant=f"account-{token}")

    alice = {"Authorization": "Bearer alice"}
    bob = {"Authorization": "Bearer bob"}
    sample = {**alice, "X-Kairos-Workspace": "demo"}

    with TestClient(app) as client:
        monkeypatch.setattr(app.state, "jwt_verifier", AccountVerifier(), raising=False)
        assert client.get("/v1/catalog").status_code == 401
        assert client.get("/v1/session", headers=alice).json()["workspace"] == {"name": None}
        assert client.get("/v1/catalog", headers=alice).status_code == 403
        assert client.get("/v1/catalog", headers=sample).json()["stores"][0]["store_id"] == "S01"
        assert client.post("/v1/workspace", headers=sample, json={"name": "Sample"}).status_code == 403

        create = {**alice, "Idempotency-Key": "create-alice"}
        for _ in range(2):
            reply = client.post("/v1/workspace", headers=create, json={"name": "Northwind"})
            assert (reply.status_code, reply.json()) == (201, {"name": "Northwind"})
        assert client.get("/v1/catalog", headers=alice).json() == {"skus": [], "stores": []}
        assert client.post("/v1/admin/train", headers=alice).status_code == 422

        data = generate(
            n_stores=config.n_stores, n_skus=config.n_skus, days=config.history_days,
            seed=config.seed, end=config.data_end,
        )
        files = []
        for name in ("stores", "suppliers", "skus", "sales", "inventory"):
            frame = getattr(data, name).copy()
            if "store_id" in frame:
                frame["store_id"] = "NORTH-" + frame["store_id"]
            csv = frame.to_csv(index=False)
            if name == "sales":
                csv += csv.splitlines()[1].replace("NORTH-S01", "UNKNOWN") + "\n"
            files.append({"name": f"{name}.csv", "text": csv})
        result = client.post("/v1/admin/ingest/csv", headers=alice, json={"files": files})
        assert result.status_code == 200, result.text
        assert result.json()["quality"]["ready_to_train"], result.text
        assert result.json()["quality"]["quarantine_rows"] == 1
        assert client.get("/v1/catalog", headers=sample).json()["stores"][0]["store_id"] == "S01"
        assert client.post("/v1/admin/ingest/csv", headers=sample, json={"files": files}).status_code == 403

        result = client.post("/v1/admin/train", headers=alice)
        assert result.status_code == 202, result.text
        job = f"/v1/admin/jobs/{result.json()['job_id']}"
        assert client.post("/v1/workspace", headers=bob, json={"name": "Elsewhere"}).status_code == 201
        assert client.get(job, headers=bob).status_code == 404
        assert client.get("/v1/catalog", headers=bob).json() == {"skus": [], "stores": []}

        deadline = monotonic() + 120
        while monotonic() < deadline:
            run = client.get(job, headers=alice).json()
            if run["status"] in {"succeeded", "failed"}:
                break
            sleep(0.25)
        assert run["status"] == "succeeded", run
        assert client.get("/v1/workspace/status", headers=alice).json()["forecast_ready"]
        assert not client.get("/v1/workspace/status", headers=bob).json()["forecast_ready"]
        result = client.get("/v1/forecast/NORTH-S01/SKU002", headers=alice)
        assert result.status_code == 200, result.text
        assert client.get("/v1/forecast/S01/SKU002", headers=alice).status_code == 404

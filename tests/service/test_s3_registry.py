import os
import uuid

import pytest

from kairos.forecasting.registry import Registry
from kairos.forecasting.s3_store import S3ArtifactStore


@pytest.mark.service
def test_s3_registry_save_promote_and_rollback():
    endpoint = os.environ.get("KAIROS_TEST_S3_ENDPOINT")
    if not endpoint:
        pytest.fail("KAIROS_TEST_S3_ENDPOINT must identify an isolated S3-compatible service")
    bucket = f"kairos-test-{uuid.uuid4().hex}"
    store = S3ArtifactStore(
        bucket=bucket,
        endpoint_url=endpoint,
        access_key="kairos_test",
        secret_key="kairos_test_password",
    )
    store.create_bucket()
    registry = Registry(store)
    registry.save_run("run-a", {"spec": {"regular": "naive"}}, {"model.txt": "a"})
    registry.save_run("run-b", {"spec": {"regular": "gbm"}}, {"model.txt": "b"})
    registry.promote("run-a", "first")
    registry.promote("run-b", "better")
    assert registry.load_manifest("run-a")["run_id"] == "run-a"
    assert registry.read_file("run-b", "model.txt") == "b"
    assert registry.champion() == "run-b"
    assert registry.rollback() == "run-a"
    assert registry.list_runs() == ["run-a", "run-b"]

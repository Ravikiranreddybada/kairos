"""Registry on an S3-compatible store (MinIO). Needs `make services-up` and KAIROS_TEST_S3_URL."""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import boto3
import pytest

from kairos.forecasting.registry import Registry
from kairos.forecasting.s3_store import S3ArtifactStore

pytestmark = pytest.mark.service

_spec = importlib.util.spec_from_file_location(
    "store_contracts", Path(__file__).parents[1] / "unit" / "test_store_contracts.py")
assert _spec and _spec.loader
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

KEY, SECRET = "kairos", "kairos-secret"


@pytest.fixture(scope="session")
def s3_url() -> str:
    url = os.environ.get("KAIROS_TEST_S3_URL")
    if not url:
        pytest.fail("KAIROS_TEST_S3_URL is not set. Run `make services-up` and export it, "
                    "e.g. http://localhost:59000")
    return url


@pytest.fixture()
def bucket(s3_url: str) -> str:
    name = f"kairos-test-{uuid.uuid4().hex[:8]}"
    boto3.client("s3", endpoint_url=s3_url, aws_access_key_id=KEY, aws_secret_access_key=SECRET,
                 region_name="us-east-1").create_bucket(Bucket=name)
    return name


class TestS3Artifacts(_mod.ArtifactContract):
    @pytest.fixture()
    def artifacts(self, s3_url: str, bucket: str) -> S3ArtifactStore:
        return S3ArtifactStore(bucket, "t", s3_url, KEY, SECRET)

    @pytest.fixture()
    def registry(self, artifacts: S3ArtifactStore, tmp_path: Path) -> Registry:
        return Registry(tmp_path / "cache", store=artifacts)


def test_second_replica_sees_runs_and_champion(s3_url: str, bucket: str, tmp_path: Path) -> None:
    store = S3ArtifactStore(bucket, "t", s3_url, KEY, SECRET)
    one = Registry(tmp_path / "replica1", store=store)
    one.save_run("r1", {"spec": {"m": 1}}, {"lightgbm.txt": b"booster"})
    one.promote("r1", "first")
    two = Registry(tmp_path / "replica2", store=S3ArtifactStore(bucket, "t", s3_url, KEY, SECRET))  # empty disk
    assert two.champion() == "r1"
    assert two.load_manifest("r1")["spec"] == {"m": 1}
    assert (two.run_dir("r1") / "lightgbm.txt").read_bytes() == b"booster"
    assert two.list_runs() == ["r1"]


def test_immutable_across_replicas(s3_url: str, bucket: str, tmp_path: Path) -> None:
    one = Registry(tmp_path / "a", store=S3ArtifactStore(bucket, "t", s3_url, KEY, SECRET))
    two = Registry(tmp_path / "b", store=S3ArtifactStore(bucket, "t", s3_url, KEY, SECRET))
    one.save_run("r1", {"spec": {}}, {})
    with pytest.raises(FileExistsError):
        two.save_run("r1", {"spec": {"x": 1}}, {})

"""Encryption-at-rest config guards (P0-09): TLS DSN, S3 SSE, `kairos doctor`. Offline, no services."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from kairos.cli import doctor_checks, main
from kairos.config import Settings

PROD: dict[str, Any] = {
    "env": "prod",
    "api_keys": ["prod-planner"],
    "admin_api_keys": ["prod-admin"],
    "approver_api_keys": ["prod-approver"],
}
TLS_DSN = "postgresql://u:p@db.example.com:5432/kairos?sslmode=verify-full"


def _prod(**kw: Any) -> Settings:
    return Settings(**{**PROD, **kw})


# ---------------------------------------------------------------- DSN TLS
@pytest.mark.parametrize("mode", ["verify-full", "verify-ca", "require"])
def test_prod_accepts_tls_dsn(mode: str) -> None:
    s = _prod(pg_dsn=f"postgresql://u:p@db:5432/k?sslmode={mode}")
    assert s.pg_dsn is not None


@pytest.mark.parametrize("dsn", [
    "postgresql://u:p@db:5432/k",
    "postgresql://u:p@db:5432/k?sslmode=disable",
    "postgresql://u:p@db:5432/k?sslmode=prefer",
    "postgresql://u:p@db:5432/k?application_name=sslmode_require",
    "host=db dbname=k sslmode=allow",
])
def test_prod_rejects_non_tls_dsn(dsn: str) -> None:
    with pytest.raises(ValidationError, match="sslmode"):
        _prod(pg_dsn=dsn)


def test_prod_accepts_keyword_dsn_with_tls() -> None:
    assert _prod(pg_dsn="host=db dbname=k sslmode=verify-full").pg_dsn


def test_dev_may_use_plain_dsn() -> None:
    assert Settings(env="dev", pg_dsn="postgresql://u:p@localhost:5432/k").pg_dsn
    assert Settings(env="test", pg_dsn="postgresql://u:p@localhost:5432/k?sslmode=disable").pg_dsn


# ---------------------------------------------------------------- S3 SSE
def test_prod_s3_without_sse_is_rejected() -> None:
    with pytest.raises(ValidationError, match="s3_sse"):
        _prod(artifact_backend="s3", s3_bucket="b")


@pytest.mark.parametrize("sse", ["aws:kms", "AES256"])
def test_prod_s3_with_sse_is_accepted(sse: str) -> None:
    assert _prod(artifact_backend="s3", s3_bucket="b", s3_sse=sse).s3_sse == sse


def test_invalid_sse_value_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(env="dev", artifact_backend="s3", s3_bucket="b", s3_sse="rot13")


def test_dev_s3_without_sse_is_allowed_for_minio() -> None:
    assert Settings(env="dev", artifact_backend="s3", s3_bucket="b").s3_sse is None


def test_dev_key_validator_still_works() -> None:
    with pytest.raises(ValidationError, match="dev API keys"):
        Settings(env="prod", api_keys=["dev-key"], admin_api_keys=["a"], approver_api_keys=["b"])


# ---------------------------------------------------------------- S3 uploads carry SSE
class _FakeS3:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def put_object(self, **kw: Any) -> None:
        self.calls.append(kw)


def _store(monkeypatch: pytest.MonkeyPatch, **kw: Any) -> tuple[Any, _FakeS3]:
    fake = _FakeS3()
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda *a, **k: fake))
    from kairos.forecasting.s3_store import S3ArtifactStore

    return S3ArtifactStore("bucket", "pfx", **kw), fake


def test_put_sends_kms_sse_and_key_id(monkeypatch: pytest.MonkeyPatch) -> None:
    store, fake = _store(monkeypatch, sse="aws:kms", sse_kms_key_id="arn:aws:kms:eu-west-1:1:key/abc")
    store.put("a/b.bin", b"x")
    call = fake.calls[0]
    assert call["ServerSideEncryption"] == "aws:kms"
    assert call["SSEKMSKeyId"] == "arn:aws:kms:eu-west-1:1:key/abc"
    assert call["Key"] == "pfx/a/b.bin"


def test_put_sends_aes256_without_key_id(monkeypatch: pytest.MonkeyPatch) -> None:
    store, fake = _store(monkeypatch, sse="AES256")
    store.put("k", b"x")
    assert fake.calls[0]["ServerSideEncryption"] == "AES256"
    assert "SSEKMSKeyId" not in fake.calls[0]


def test_put_without_sse_sends_no_sse_params(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("kairos.config.get_settings", lambda: Settings(env="dev"))
    store, fake = _store(monkeypatch)
    store.put("k", b"x")
    assert "ServerSideEncryption" not in fake.calls[0]


def test_registry_factory_applies_sse_from_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    fake = _FakeS3()
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda *a, **k: fake))
    s = _prod(artifact_backend="s3", s3_bucket="b", s3_sse="aws:kms", s3_sse_kms_key_id="k1", data_dir=tmp_path)
    monkeypatch.setattr("kairos.config.get_settings", lambda: s)
    from kairos.forecasting.registry import open_registry

    reg = open_registry(s)
    assert reg.store is not None
    reg.store.put("x", b"1")
    assert fake.calls[0]["ServerSideEncryption"] == "aws:kms"
    assert fake.calls[0]["SSEKMSKeyId"] == "k1"


# ---------------------------------------------------------------- doctor
def _by_name(checks: list[tuple[str, bool, str]]) -> dict[str, bool]:
    return {n: ok for n, ok, _ in checks}


def test_doctor_passes_for_a_hardened_prod_config() -> None:
    s = _prod(pg_dsn=TLS_DSN, artifact_backend="s3", s3_bucket="b", s3_sse="aws:kms")
    checks = doctor_checks(s)
    assert all(ok for _, ok, _ in checks), checks
    assert {"db_tls", "artifact_sse", "dev_keys", "cors"} <= set(_by_name(checks))


def test_doctor_flags_plain_dsn_and_missing_sse_outside_prod() -> None:
    s = Settings(env="dev", pg_dsn="postgresql://u:p@db:5432/k", artifact_backend="s3", s3_bucket="b")
    got = _by_name(doctor_checks(s))
    assert got["db_tls"] is False
    assert got["artifact_sse"] is False
    assert got["dev_keys"] is False  # default dev keys are in use


def test_doctor_ok_when_no_remote_backends() -> None:
    got = _by_name(doctor_checks(_prod()))
    assert got["db_tls"] is True and got["artifact_sse"] is True


def test_doctor_exit_1_on_failure(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    bad = Settings(env="dev", pg_dsn="postgresql://u:p@db:5432/k")
    monkeypatch.setattr("kairos.cli.get_settings", lambda: bad)
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and "db_tls" in out


def test_doctor_exit_0_when_all_pass(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    good = _prod(pg_dsn=TLS_DSN, artifact_backend="s3", s3_bucket="b", s3_sse="AES256")
    monkeypatch.setattr("kairos.cli.get_settings", lambda: good)
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "FAIL" not in out and "PASS" in out


def test_doctor_reports_invalid_config_instead_of_a_traceback(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def boom() -> Settings:
        return _prod(pg_dsn="postgresql://u:p@db/k")  # raises: no TLS in prod

    monkeypatch.setattr("kairos.cli.get_settings", boom)
    assert main(["doctor"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_doctor_json_never_prints_secrets(monkeypatch: pytest.MonkeyPatch,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    s = _prod(pg_dsn="postgresql://user:hunter2@db:5432/k?sslmode=require")
    monkeypatch.setattr("kairos.cli.get_settings", lambda: s)
    main(["doctor", "--json"])
    out = capsys.readouterr().out
    assert "hunter2" not in out
    assert isinstance(json.loads(out)["checks"], list)

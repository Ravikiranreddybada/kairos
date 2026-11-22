"""CI/CD config contract (P0-08): parse the workflow, Render blueprint and k8s manifest."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"
RENDER = ROOT / "render.yaml"
K8S = ROOT / "infra" / "k8s" / "kairos.yaml"


@pytest.fixture(scope="module")
def ci() -> dict:
    return yaml.safe_load(CI.read_text())


def _steps_text(job: dict) -> str:
    return yaml.safe_dump(job.get("steps", []))


def _needs(job: dict) -> list[str]:
    n = job["needs"]
    return n if isinstance(n, list) else [n]


def test_workflow_has_least_privilege_permissions(ci: dict) -> None:
    perms = ci.get("permissions")
    assert perms is not None, "top-level permissions block is required"
    assert perms.get("contents") == "read"
    assert "write-all" not in str(perms)


def test_publish_job_runs_only_on_main_after_quality(ci: dict) -> None:
    pub = ci["jobs"]["publish"]
    assert "quality" in _needs(pub)
    cond = pub["if"]
    assert "refs/heads/main" in cond and "push" in cond
    assert pub["permissions"]["packages"] == "write"


def test_publish_pushes_by_sha_scans_signs_and_records_digest(ci: dict) -> None:
    pub = ci["jobs"]["publish"]
    text = _steps_text(pub)
    assert "docker/build-push-action" in text
    assert "push: true" in text
    assert "github.sha" in text
    assert "GITHUB_STEP_SUMMARY" in text
    assert "digest" in pub["outputs"]
    assert "trivy" in text.lower()
    assert "cosign" in text.lower()


def test_only_publish_pushes_images(ci: dict) -> None:
    assert "push: false" in _steps_text(ci["jobs"]["image"])
    pushers = [n for n, j in ci["jobs"].items() if "push: true" in _steps_text(j)]
    assert pushers == ["publish"]


def test_deploy_needs_publish_and_uses_production_environment(ci: dict) -> None:
    dep = ci["jobs"]["deploy"]
    assert "publish" in _needs(dep)
    env = dep["environment"]
    assert (env["name"] if isinstance(env, dict) else env) == "production"
    assert "refs/heads/main" in dep["if"]
    assert "needs.publish.outputs.digest" in yaml.safe_dump(dep)
    assert "concurrency" in dep


def test_ci_runs_plan_audit_and_latest_guard(ci: dict) -> None:
    text = _steps_text(ci["jobs"]["quality"])
    assert "taskctl.py audit" in text
    assert ":latest" in text  # the guard step greps for it


def test_nightly_eval_job_is_kept(ci: dict) -> None:
    assert "nightly-real-model-eval" in ci["jobs"]


def test_third_party_actions_are_pinned(ci: dict) -> None:
    for name, job in ci["jobs"].items():
        for step in job.get("steps", []):
            use = step.get("uses")
            if use:
                assert "@" in use, f"{name}: unpinned action {use}"
                assert not use.endswith(("@main", "@master")), use


def test_no_inline_secret_values_in_workflow() -> None:
    for line in CI.read_text().splitlines():
        low = line.lower()
        if ("secret" in low or "token" in low or "password" in low) and "=" in line and "secrets." not in line:
            pytest.fail(f"possible inline secret: {line}")


def test_render_autodeploy_is_off() -> None:
    d = yaml.safe_load(RENDER.read_text())
    for svc in d["services"]:
        assert svc["autoDeploy"] is False


def test_k8s_images_are_digest_pinned_not_latest() -> None:
    text = K8S.read_text()
    assert ":latest" not in text
    assert text.count("@sha256:REPLACED_BY_PIPELINE") >= 2


def test_deploy_job_rewrites_the_placeholder(ci: dict) -> None:
    assert "REPLACED_BY_PIPELINE" in _steps_text(ci["jobs"]["deploy"])

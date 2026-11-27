from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_release_pipeline_is_gated_and_uses_digest():
    workflow = yaml.safe_load((ROOT / '.github/workflows/ci.yml').read_text())
    jobs = workflow['jobs']
    assert 'quality' in jobs['publish']['needs']
    assert jobs['deploy']['needs'] == 'publish'
    assert jobs['deploy']['environment'] == 'production'
    assert 'github.event_name' in jobs['publish']['if']
    publish = str(jobs['publish'])
    deploy = str(jobs['deploy'])
    build = next(step for step in jobs['publish']['steps'] if step.get('id') == 'build')
    assert build['with']['push'] is True
    assert 'digest' in publish and 'digest' in deploy
    assert 'cosign sign' in publish and 'trivy' in publish
    assert 'taskctl.py audit' in str(jobs['quality'])


def test_manifests_require_explicit_deployment():
    render = yaml.safe_load((ROOT / 'render.yaml').read_text())
    assert all(service['autoDeploy'] is False for service in render['services'])
    manifest = (ROOT / 'infra/k8s/kairos.yaml').read_text()
    assert ':latest' not in manifest
    assert 'ghcr.io/your-org/kairos@sha256:REPLACED_BY_PIPELINE' in manifest


def test_release_is_serialized_and_records_reviewable_manifest():
    workflow = yaml.safe_load((ROOT / '.github/workflows/ci.yml').read_text())
    assert workflow['concurrency']['cancel-in-progress'] is False
    deploy = workflow['jobs']['deploy']
    assert deploy['concurrency']['cancel-in-progress'] is False
    assert deploy['permissions']['contents'] == 'write'
    script = '\n'.join(step.get('run', '') for step in deploy['steps'])
    assert 'git push origin' in script
    assert 'release/production-' in script
    assert 'awk' in script and 'IMAGE@$DIGEST' in script
    assert 'kubectl apply -f infra/k8s/kairos.yaml' in script
    quality = str(workflow['jobs']['quality'])
    assert ':latest' in quality


def test_release_rollback_covers_cronjob_and_api():
    runbook = (ROOT / 'docs/07-runbooks/deployment.md').read_text()
    assert 'release/production-' in runbook
    assert 'kubectl apply -f' in runbook
    assert 'CronJob' in runbook

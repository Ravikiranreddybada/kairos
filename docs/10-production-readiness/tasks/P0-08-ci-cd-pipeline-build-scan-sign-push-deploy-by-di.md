---
id: P0-08
title: CI/CD pipeline: build, scan, sign, push, deploy by digest
priority: P0
phase: 1
source: PDF P0#8; MD §7
status: DONE
depends_on: []
effort: 3d
adr: none
allowed:
  - .github/workflows/ci.yml
  - render.yaml
  - infra/k8s/kairos.yaml
  - docs/07-runbooks/deployment.md
  - Makefile
  - NEW tests/unit/test_ci_config.py
tests:
  - .venv/bin/pytest tests/unit/test_ci_config.py -q
verify:
  - .venv/bin/pytest tests/unit/test_ci_config.py -q
  - .venv/bin/python -c "import yaml;d=yaml.safe_load(open('.github/workflows/ci.yml'));assert 'publish' in d['jobs'] and 'deploy' in d['jobs']"
  - ! grep -n ':latest' infra/k8s/kairos.yaml
  - grep -q 'autoDeploy: false' render.yaml
---

# P0-08 - CI/CD pipeline: build, scan, sign, push, deploy by digest

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 3d · Audit source: PDF P0#8; MD §7

## Why
CI stops at tests and a local image build. Render has `autoDeploy: true`, so a push can deploy without a green CI.

## Current state (checked 2026-11-22)
- `.github/workflows/ci.yml` jobs: `quality`, `nightly-real-model-eval`, `image` (builds with `push: false`).
- `render.yaml:10` `autoDeploy: true`. `infra/k8s/kairos.yaml` image is `ghcr.io/your-org/kairos:latest`.
- `Dockerfile` bakes seed data and a trained champion into the image (`BAKE_DATA=1`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
cat .github/workflows/ci.yml | head -70
grep -n autoDeploy render.yaml
grep -n 'image:' infra/k8s/kairos.yaml
```

## Goal
On `main`: build, push to a registry by commit SHA, capture the digest, run the full test job as a required gate, then deploy that digest. Render `autoDeploy` is `false`; deploys come only from the pipeline (deploy hook or manifest update). Pull requests build but never push. `taskctl audit` runs in CI.

## Steps (do them in order)
1. Edit `.github/workflows/ci.yml`: add `permissions` (least privilege), a `publish` job (`needs: quality`, only on `main`) that logs in to GHCR, builds with `docker/build-push-action` (`push: true`, tag = `${{ github.sha }}`) and writes the digest to the job summary.
2. Add a `deploy` job (`needs: publish`, environment `production` with required reviewers) that updates the image digest in `infra/k8s/kairos.yaml` via `kustomize` or `sed` on a release branch, or calls a Render deploy hook with the digest. Document the choice in `docs/07-runbooks/deployment.md`.
3. Set `autoDeploy: false` in `render.yaml`.
4. Replace `:latest` in `infra/k8s/kairos.yaml` with a digest placeholder `ghcr.io/your-org/kairos@sha256:REPLACED_BY_PIPELINE`, and add a CI step that fails if `:latest` appears.
5. Add CI step: `python scripts/taskctl.py audit` (fails on false DONE claims).
6. Pin third-party actions to a full commit SHA or a major tag with a comment. Add `concurrency` per environment.

## Do not
- Do not add secrets to the repo. Reference `secrets.*` only.
- Do not push images from pull requests.
- Do not remove the nightly eval job.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_ci_config.py -q`: parses ci.yml, render.yaml and the k8s file: publish job exists, autoDeploy false, no ':latest', digest placeholder present, deploy needs publish.

## Verify
`taskctl verify P0-08` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/python -c "import yaml;d=yaml.safe_load(open('.github/workflows/ci.yml'));assert 'publish' in d['jobs'] and 'deploy' in d['jobs']"`, `! grep -n ':latest' infra/k8s/kairos.yaml`, `grep -q 'autoDeploy: false' render.yaml`

## Done when
- The workflow file is valid YAML and has publish and deploy jobs.
- No `:latest` and no `autoDeploy: true`.
- Runbook explains the pipeline and rollback.
- Evidence pasted. Note: a real run needs a GitHub repo; state clearly if you could not run the workflow.

## Evidence (paste real output only; leave empty until you have it)
```text
Red check ok: the new tests fail before the change. Now write the code.
VERIFY PASSED -> docs/10-production-readiness/evidence/P0-08.evidence.json
GitHub workflow and live deployment: NOT RUN (no configured production environment or cluster).
```

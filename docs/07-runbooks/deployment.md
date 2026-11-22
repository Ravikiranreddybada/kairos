# Runbook: deployment

## Artefacts
One image (`Dockerfile`) runs every role: API (`kairos serve`), training
job (`kairos train`), MCP server (`kairos mcp`), eval (`kairos eval`).

## Release flow

```mermaid
flowchart LR
  pr[PR] --> ci[CI: plan audit · lint · types · tests · eval gate · image build, no push]
  ci --> merge[merge to main]
  merge --> pub[publish: build, push :sha, Trivy scan, cosign sign, digest in job summary]
  pub --> appr[production environment: required reviewers approve]
  appr --> dep[deploy: pin digest in manifest, push release branch, Render hook]
  dep --> prod[prod: rolling update, maxUnavailable 0]
```

## The pipeline (`.github/workflows/ci.yml`)

| Job | Runs on | What it does |
|---|---|---|
| `quality` | PR + main | `taskctl audit`, no `:latest` guard, lock check, ruff, mypy, pytest, eval gate |
| `image` | PR + main | Builds the image with `push: false`. Pull requests never push. |
| `publish` | main only, after `quality` | Pushes `ghcr.io/<repo>:<commit sha>`, scans with Trivy (HIGH/CRITICAL, fixable), signs the digest with keyless cosign, writes the digest to the job summary and to the job output. |
| `deploy` | main only, after `publish` | Needs approval of the `production` environment. Replaces `REPLACED_BY_PIPELINE` in `infra/k8s/kairos.yaml` with the digest, commits it to the `release` branch, and calls the Render deploy hook if `RENDER_DEPLOY_HOOK_URL` is set. |
| `nightly-real-model-eval` | schedule | Real-model eval gate. |

Workflow permissions are read-only by default. Only `publish` has `packages: write` and `id-token: write`.
Only `deploy` has `contents: write`. Deploys are serialised (`concurrency: deploy-production`).

### One-time repo setup
1. Settings > Environments > `production`: add required reviewers.
2. Optional: secret `RENDER_DEPLOY_HOOK_URL` (Render service > Settings > Deploy Hook).
3. Render: `autoDeploy: false` (set in `render.yaml`). A push alone never deploys.
4. Kubernetes: point your GitOps tool (or `kubectl apply -f`) at the `release` branch.
   The manifest holds `image@sha256:<digest>`, never a floating tag.

### Verify an image before you run it
```bash
cosign verify ghcr.io/<repo>@sha256:<digest> \
  --certificate-identity-regexp 'https://github.com/<repo>/.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

Model releases are **not** code releases: the weekly CronJob trains and the
registry gates decide promotion. A code deploy never changes the champion.

## Kubernetes

```bash
kubectl create secret generic kairos-secrets \
  --from-literal=KAIROS_ANTHROPIC_API_KEY=... \
  --from-literal=KAIROS_API_KEYS='["key-1","key-2"]'
kubectl apply -f infra/k8s/kairos.yaml
kubectl create job --from=cronjob/kairos-train kairos-train-now   # first champion
kubectl rollout status deploy/kairos-api
```

Readiness gates on `/readyz` (champion exists), so pods join the load
balancer only when they can serve.

## Smoke test (staging and after every deploy)

```bash
curl -fsS $URL/healthz
curl -fsS $URL/readyz
curl -fsS -H "X-API-Key: $KEY" "$URL/v1/forecast/S01/SKU002?horizon_days=7"
curl -fsS -H "X-API-Key: $KEY" -H 'content-type: application/json' \
  -d '{"message":"Should we reorder SKU002 at S01?"}' $URL/v1/agent/chat
```

## Rollback

| What | How | Time |
|---|---|---|
| Bad model | `kubectl exec deploy/kairos-api -- kairos rollback` (pointer swap; pods hot-reload) | seconds |
| Bad code | `kubectl rollout undo deploy/kairos-api` | ~1 min |
| Bad release (pipeline) | Re-run the `deploy` job of the last good `main` run (its digest is in that run's summary), or `git revert` on `main` and let the pipeline publish again. | ~5 min |

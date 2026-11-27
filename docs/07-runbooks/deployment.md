# Runbook: deployment

## Artefacts
One image (`Dockerfile`) runs every role: API (`kairos serve`), training
job (`kairos train`), MCP server (`kairos mcp`), eval (`kairos eval`).

## Release flow

Pull requests run quality checks and build an image without pushing it. A push to
main publishes a SHA-tagged image after the quality and image jobs succeed. The
pipeline scans that digest for high and critical vulnerabilities, signs it with
keyless cosign, and records the digest in the job summary. The production job
records the rendered manifest on a unique `release/production-<run>-<attempt>`
branch, then applies that exact digest to both the API Deployment and training
CronJob. Review the branch and image digest in the job summary.

Configure the GitHub `production` environment with required reviewers and a
`KUBE_CONFIG` secret containing a least-privilege kubeconfig. Configure GHCR
package access and Kubernetes image pull credentials for the cluster. The
workflow waits for the API rollout; inspect the job and cluster on failure.
Render auto-deploy is disabled; Render is a demo target and this workflow does
not deploy to it. The manifest's digest placeholder must be replaced before any
manual apply. Model promotion remains governed by the registry gates.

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
| Bad code | Apply a previously verified release manifest, as below; this restores the Deployment and CronJob together. | ~1 min |

To restore a known-good release, choose the matching `release/production-...`
branch from the prior workflow summary and run:

```bash
git fetch origin <release-branch>
git show FETCH_HEAD:infra/k8s/kairos.yaml > /tmp/kairos-rollback.yaml
kubectl apply -f /tmp/kairos-rollback.yaml
kubectl rollout status deployment/kairos-api --timeout=5m
```

The repository must allow the production job token to create release branches;
protect those branches from other writers. Never manually apply the unresolved
manifest from the main branch.

# Runbook: deployment

## Artefacts
One image (`Dockerfile`) runs every role: API (`kairos serve`), training
job (`kairos train`), MCP server (`kairos mcp`), eval (`kairos eval`).

| Target | Contents | Used by |
|---|---|---|
| `runtime` (default) | Code, locked dependencies, migrations. No data | CI publish, compose, Kubernetes |
| `demo` | `runtime` plus an isolated sample tenant with synthetic data and a trained champion | Render (`BUILD_TARGET=demo`), `make docker-demo` |

A `runtime` container serves a champion only after it can reach one in the artifact store (S3, or
the `/data` volume). Until then `/readyz` returns 503 unless the configured sample champion is available.

## Configuration before the first production start

1. Run `alembic upgrade head` with the Postgres owner role, then create the application and
   backup roles ([tenancy.md](tenancy.md)).
2. Set `KAIROS_PG_DSN` with `sslmode=verify-full`, and `KAIROS_S3_SSE`
   ([encryption-at-rest.md](encryption-at-rest.md)). The process refuses to start otherwise.
3. Prod ignores environment API keys: set `KAIROS_AUTH_BACKEND=database` (then
   `kairos keys create`) or configure OIDC.
4. Set `KAIROS_CORS_ORIGINS` to the web app's origin (default in prod: none).
5. With more than one replica use Redis for the limiter and cache. Idempotency keys and LLM spend
   then follow it. Without Redis, idempotency keys use Postgres when a DSN is set, while rate
   limits and LLM spend are counted per replica.
6. Set `KAIROS_LLM_DAILY_BUDGET_USD`.
7. `kairos doctor` must exit 0. Apply the backup job ([backup-restore.md](backup-restore.md)).

The Render service runs with `KAIROS_ENV=staging` and accepts explicitly configured workspace
keys and Neon OIDC credentials. The Vercel proxy rejects requests without Authorization and forwards
credentials to FastAPI for verification. Vercel uses the hosted Render API origin by default in
production and preview. Set `KAIROS_API_URL` in each Vercel environment that should use a different
backend. The app no longer needs `KAIROS_WEB_API_KEY`.

### Live demo (deployed 2026-12-08 from the CLI)

| Part | Where | How to redeploy |
|---|---|---|
| Web UI | https://kairos-web-mu.vercel.app (Vercel project `kairos-web`) | `cd web && vercel deploy --prod` |
| API | https://kairos-api-s6nz.onrender.com (Render service `kairos-api`, branch `production`) | `render deploys create srv-dbbhc0s9v7es73f8lhjg` |

The Render CLI cannot set env vars; change them in the dashboard or with
`PUT https://api.render.com/v1/services/<id>/env-vars/<KEY>`. Env changes take effect on the next deploy.
The demo keys are not in the repo; the owner keeps them outside it.
The Render service overrides the strong model with `gemini-2.5-flash` (`gemini-3.8-flash` was overloaded on 2026-12-15).
The LLM provider and its key belong on the Render service, not on Vercel (the proxy makes no model calls).
`production` is the deployed branch for Render and Vercel. Work on `main`, then `git push origin main:production` (fast-forward only). Vercel builds on that push; redeploy Render with the command above.
Neon project `still-mouse-69886584` is wired (2026-12-15): `KAIROS_PG_DSN`, `KAIROS_LEDGER_BACKEND=postgres` and `KAIROS_MEMORY_BACKEND=postgres` are Render env vars. Migrations are applied by hand with the direct host; the container does not run alembic.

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

The `deploy` job is skipped until the repository variable `DEPLOY_ENABLED` is `true`
(there is no cluster yet). The nightly real-model eval is likewise skipped without the
`ANTHROPIC_API_KEY` secret.

## Scheduled checks

| Check | Command | Alert |
|---|---|---|
| Ledger chains | `kairos ledger-verify` (exits 1 when broken) | immediately; also `kairos_ledger_chain_valid == 0` |
| Configuration | `kairos doctor` | after every configuration change |
| Backups | CronJob `kairos-pg-backup` | no success for 26 h |

`kairos_ledger_chain_valid` is set inside the process that verifies. For Prometheus to see it,
call `GET /v1/decisions/audit/verify` on the API on a schedule; it is `NaN` until the first check.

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

## Public landing page and private planning workspace

The landing page and sign-in form are public. Authenticated read access is required for all workspace
pages and their APIs. New Neon accounts create a private workspace before uploading their first CSVs.
Existing managed credentials keep their tenant and scopes. Planners need `read` and `plan`, and
approvers need `read` and `approve`. A self-service owner can import and train their tenant. Docker
and Vite forward the caller credential, so sign in with a workspace key for local use.

Hosted private workspaces use the existing Neon Postgres database for workspace names, CSV data,
quarantine, forecast rows, and model artifacts. Apply migration `0011_account_workspaces` using
the direct owner connection before deploying. Configure the pooled application DSN with a role
subject to forced row-level security. See [tenant database roles](tenancy.md). A deployment
without a DSN uses file-backed workspaces and needs a persistent `KAIROS_DATA_DIR` and one API
process. Training jobs run inside the API process. After a restart the upload screen reloads the
stored validation and forecast status. Users can start another run if the interrupted run did
not publish.

The optional sample dataset lives in `KAIROS_DEMO_DATA_DIR/tenants/sample-demo`. The Docker demo
image provides it outside the writable data directory. For a local sample, seed and train with
`KAIROS_DATA_DIR` pointed to that separate sample root and pass `--tenant sample-demo` to both CLI
commands. Then set `KAIROS_DEMO_DATA_DIR` to the sample root when starting the API. Leave it unset
to disable the sample API. To smoke-test the demo, add `X-Kairos-Workspace: demo` to each
authenticated API request above. The header selects the configured sample with read scope only.

For persistent local installs, mount the configured data directory. Docker Compose seeds an empty
warehouse and trains when a champion is missing. With PostgreSQL apply migrations
`0009_order_tracking` and `0010_policy_overrides` before serving the new code, and give the application
role access to the tenant-scoped planning settings table. Local backups include `policy.sqlite` when present.

### Accounts (Neon Auth, ADR-0041)

On the API set `KAIROS_OIDC_ISSUER` and `KAIROS_OIDC_AUDIENCE` to the Neon Auth origin (scheme and host only),
`KAIROS_OIDC_JWKS_URL` to `<auth url>/.well-known/jwks.json`. Account tokens without workspace
claims follow private onboarding. For managed access, use workspace keys or scoped OIDC tokens.
`KAIROS_OIDC_ADMIN_EMAILS` applies to verified emails on tokens with an explicit `tenant_id` and no
`scope` claim. Trust both the production web origin and any Vercel preview origin used for account testing with `neon neon-auth domain add https://<web host>`. The auth URL is written in
`web/api/auth.ts` (override: Vercel env `KAIROS_NEON_AUTH_URL`) and `web/vite.config.ts`; change both if the Neon branch changes.

Build the refreshable synthetic image with `make docker-demo`. It passes the latest completed UTC
day as the Docker build argument, so the seed layer refreshes as the date changes. The deployment
must use the rebuilt image to show the refreshed forecast.

For a private scheduled deployment, the existing `kairos-drift-check` CronJob runs daily and triggers
training after repeated breaches. Training goes through the registry gates. The free-host demo needs
a rebuild schedule of its own.

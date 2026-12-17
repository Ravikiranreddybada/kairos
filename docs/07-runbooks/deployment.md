# Runbook: deployment

## Artefacts
One image (`Dockerfile`) runs every role: API (`kairos serve`), training
job (`kairos train`), MCP server (`kairos mcp`), eval (`kairos eval`).

| Target | Contents | Used by |
|---|---|---|
| `runtime` (default) | Code, locked dependencies, migrations. No data | CI publish, compose, Kubernetes |
| `demo` | `runtime` plus synthetic data and a trained champion | Render (`BUILD_TARGET=demo`), `make docker-demo` |

A `runtime` container serves a champion only after it can reach one in the artifact store (S3, or
the `/data` volume). Until then `/readyz` returns 503.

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

The Render demo runs with `KAIROS_ENV=staging`, not `prod`. Prod ignores environment API keys,
so every authenticated route would return 401. Staging accepts them but still refuses the dev keys,
and `KAIROS_ALLOW_FAKE_LLM=true` lets it serve without an Anthropic key. The web UI is on Vercel
(`web/vercel.json`): `web/api/proxy.ts` forwards `/v1/*` to `KAIROS_API_URL` with
`KAIROS_WEB_API_KEY`, which must be one of the API's `KAIROS_READ_ONLY_API_KEYS`. Set the API's
`KAIROS_CORS_ORIGINS` to `["https://<vercel-domain>"]`.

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

## Public demo and private planning workspace

Use a dedicated `KAIROS_READ_ONLY_API_KEYS` entry as the public proxy's `KAIROS_WEB_API_KEY`.
Change both deployment environments together when migrating the demo. For database-backed auth,
issue the demonstration credential with just `--scope read`. Existing planner database keys
previously issued with only `read` need reissuing with `read` and `plan`. Human OIDC tokens for planners
need both scopes. Approvers use `read` and `approve`.

For a private workspace, run the Docker or Vite web proxy and set a scoped guest read key. For
persistent local installs, mount the configured data directory. Docker Compose seeds an empty
warehouse and trains when a champion is missing. With PostgreSQL apply migrations
`0009_order_tracking` and `0010_policy_overrides` before serving the new code, and give the application
role access to the new tenant-scoped planning settings table. Back up it with the rest of PostgreSQL.
Local backups include `policy.sqlite` when present. Keep the workspace and its credentials behind HTTPS.

Configure `KAIROS_OIDC_SIGNUP_URL`, `KAIROS_OIDC_PASSWORD_RESET_URL` and
`KAIROS_OIDC_MANAGE_USERS_URL` for the identity provider that manages the workspace. The sign-in
screen accepts access tokens issued by that provider and validates them with the existing issuer,
audience and JWKS configuration.

### Accounts (Neon Auth, ADR-0041)

On the API set `KAIROS_OIDC_ISSUER` and `KAIROS_OIDC_AUDIENCE` to the Neon Auth origin (scheme and host only),
`KAIROS_OIDC_JWKS_URL` to `<auth url>/.well-known/jwks.json`, and `KAIROS_OIDC_ADMIN_EMAILS` to a JSON list of the
emails that get write access, for example `["you@example.com"]` (they must sign in with Google, or be otherwise
verified). Trust the web origin with `neon neon-auth domain add https://<web host>`. The auth URL is written in
`web/api/auth.ts` (override: Vercel env `KAIROS_NEON_AUTH_URL`) and `web/vite.config.ts`; change both if the Neon branch changes.

Build the refreshable synthetic image with `make docker-demo`. It passes the latest completed UTC
day as the Docker build argument, so the seed layer refreshes as the date changes. The deployment
must use the rebuilt image to show the refreshed forecast.

For a private scheduled deployment, the existing `kairos-drift-check` CronJob runs daily and triggers
training after repeated breaches. Training goes through the registry gates. The free-host demo needs
a rebuild schedule of its own.

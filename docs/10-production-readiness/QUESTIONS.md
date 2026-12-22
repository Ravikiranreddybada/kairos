# QUESTIONS - decision log

Nothing here blocks work. When a task and the code disagree or a choice is open: pick the simplest option,
record it below, continue. Change a decision later by editing its entry.

Entry format for new entries:

```text
## Q-<n> <date> <agent> task <ID>
Question: <one clear question>
Decision: <option taken and why>
```

## Standing decisions (assumptions made when the plan was written, 2026-11-22)

| # | Decision | Default used | Change it by |
|---|---|---|---|
| D-1 | Cloud provider | Cloud-neutral. Kubernetes + S3-compatible store | Answer here, then adjust P0-08, P0-09, P1-06 |
| D-2 | Managed Postgres vs self-run | Any Postgres 16 with pgvector | Answer here |
| D-3 | Container registry | GHCR (`ghcr.io/your-org/kairos`) | Answer here, then edit P0-08 |
| D-4 | Secrets manager | External Secrets Operator (placeholder) | Answer here, then adjust P1-06 |
| D-5 | RPO / RTO | Ledger RPO 15 min, RTO 1 h. Models RPO 24 h | Answer here, then adjust P0-18 |
| D-6 | Auth for human users | OIDC/JWT (issuer set by config) | Answer here, then adjust P0-06 |
| D-7 | Render free tier | Stays as a demo target only | Answer here, then adjust E-12 |
| D-8 | Lock tool | `uv` | Answer here, then adjust E-09 |

## Open entries

## Q-14 2026-11-29 Codex task E-02
Question: Which distributed lock should production use by default?
Decision: Keep the offline-safe `memory` default; deployments explicitly select Postgres or Redis.
Postgres advisory locks avoid an additional service, while Redis provides a TTL heartbeat where Redis is present.

## Q-1 2026-11-27 Codex task E-05
Question: How should E-05 account for existing HTTP tests, given its baseline says no tests send real HTTP requests?
Evidence: `grep -ln 'TestClient\|httpx' tests -r` identifies `tests/integration/test_decision_layer.py`, `tests/integration/test_system.py`, and `tests/integration/test_decision_tools.py`; these use FastAPI TestClient.
Options: A. Treat existing tests as baseline and add missing contract coverage. B. Revise the task and its red-test requirement.
Answer: Treat existing HTTP tests as baseline and add missing contract coverage.

## Q-2 2026-11-27 Codex task P0-17
Question: May P0-17 update uv.lock along with pyproject.toml so the frozen lock and CI freshness check stay valid?
Evidence: P0-17 requires adding the prod dependencies to pyproject.toml but its allowed list excludes uv.lock. E-09 added uv.lock and `uv lock --check` in CI.
Options: A. Add uv.lock to the task's allowed list. B. Revise the dependency and lock workflow.
Answer: Add uv.lock to P0-17 allowed files and update it with dependency changes.

## Q-3 2026-11-28 Codex task P3-06
Question: Should the 41 existing golden cases be treated as the current baseline and P3-06 add at least 109 cases, or should the five cases added since the task was written be reviewed or removed first?
Evidence: `wc -l src/kairos/evals/golden.jsonl` returned `41 src/kairos/evals/golden.jsonl`; P3-06 Current state says the set has 36 lines.
Options: A. Treat 41 as baseline and add at least 109 cases. B. Review/reconcile the additional five cases before P3-06 resumes.
Decision (2026-11-29): closed without an answer. P3-06 is deferred by the build-first redesign; settle this if it is picked up.

## Q-4 2026-11-29 Claude Code task P0-13
Question: What does a retry get after a failed first request, and are chat routes covered?
Decision: Refusals (HTTPException, ledger conflict, not found, not ready) release the key. Unexpected errors keep it for `idempotency_lock_s`, because work may have happened. Only the six ledger/admin routes take the header; chat appends memory but is not covered.

## Q-5 2026-11-29 Claude Code task P0-11
Question: Which CORS headers?
Decision: The four in the task plus `Authorization`, so an allowed browser origin can use OIDC. GET and POST only, no credentials.

## Q-6 2026-11-29 Claude Code task P0-14
Question: Metric names, tenant labels and a broken budget store?
Decision: `kairos_` prefix like other metrics; no tenant labels because `/metrics` is unauthenticated; an unreadable budget fails closed (degraded answers). Spend can overshoot by calls already in flight. Without Redis, spend and breaker state are per process.

## Q-7 2026-11-29 Claude Code task P0-15
Question: How is the tenant carried, and who may be a tenant?
Decision: One `System` per tenant chosen by the auth dependency (not a per-call argument), so `ToolContext` stays untouched. Local tenants live under `data_dir/tenants/<id>`. `api_keys` and `tenants` have no RLS. Superuser/BYPASSRLS roles are refused in prod and for non-default tenants. Any authenticated tenant id is accepted; there is no registration gate.

## Q-8 2026-11-29 Claude Code task P0-16
Question: Load semantics for real files?
Decision: Dimensions are ingestible too; upsert by natural key; `stockout` and `on_promo` are required; ids must look like `S01` / `SKU001`; rows that disagree about a key are all quarantined; the answer cache is keyed on data revision as well as champion.

## Q-9 2026-11-29 Claude Code task E-12
Question: How does Render choose the demo stage without a build-target field?
Decision: `ARG BUILD_TARGET` plus a final `FROM ${BUILD_TARGET}`; render.yaml sets it as an env var, which Render passes as a build arg. Not yet verified by a real deploy.

## Q-10 2026-11-29 Claude Code task E-01
Question: Which pool runs rollback, and does streaming count against the chat limit?
Decision: Rollback runs on the query pool so it does not queue behind training. Streaming now counts against `llm_max_concurrency` and can return 429.

## Q-11 2026-11-29 Claude Code task P0-12
Question: Where are headers capped?
Decision: In the ASGI middleware, and in h11 for `kairos serve`.

## Q-12 2026-11-29 Claude Code task P0-18
Question: May restore overwrite data?
Decision: No. It only fills an empty data directory. The Postgres dump job needs its own BYPASSRLS read-only role.

## Q-13 2026-11-29 Claude Code task E-14
Question: Change an isolation level recorded in ADR-0025?
Decision: Yes, with ADR-0031 superseding that part.

## Q-15 2026-12-05 Claude Code task P2-03
Question: Where is drift state kept? The task says `job_runs`, which does not exist.
Decision: `drift_state.json` in the artifact store; no new table (ADR-0038).

- Account onboarding (ADR-0042) uses one private workspace per self-service account and
  keeps managed workspace access through keys and scoped tokens. Workspace state uses the
  existing tenant directory on a durable volume.

- **Hosted workspace storage**. Use the existing Neon database for private workspace names, warehouse rows and registry objects, with forced tenant RLS. [ADR-0043](../05-decisions/0043-durable-private-workspaces.md).

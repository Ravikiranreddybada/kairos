# HANDOFF log (newest first)

Each agent adds an entry at the TOP when it stops. The next agent reads it first. Template: [08-handoff-protocol.md](08-handoff-protocol.md).

## 2026-12-05 Claude Code: remaining plan tasks and security tests
Built: P2-03, 05, 06, 07, 08, 09, 11, 12 (63 done, 3 deferred). ADR-0038, migration 0008.
Fixed: row cap bypass in the SQL guard (`LIMIT 10 + 100000`, `LIMIT 50%`); backups omitted data snapshots; CI ran service tests without services.
Left: UI redesign; E-04, P1-14, P3-06; Render demo authentication (needs the owner's choice).
NOT RUN: CI, `kubectl`, real LLM provider, deploys, optimiser benchmarks.

## 2026-12-05 Claude Code: verify Phase 1-4 build
Fixed: lint and type errors; `app` shutdown with partial settings; cross-tenant access in `POST /v1/admin/tenants`, ingest dry-run and job status; stale and order-dependent service tests.
Left: P2-03, 05, 06, 07, 08, 09, 11, 12; tenant-leak, SQL guard and injection tests; UI redesign (later). Cloud work skipped (portfolio project).
RAN: ruff, mypy, pytest (non-service and service), eval gate on a fresh temp data dir. One chat contract test timed out once on a loaded host and passed on rerun.
NOT RUN: CI, deploys, real LLM provider.

## 2026-11-29 Claude Code: Phase 1 build
Built: E-01, E-12, E-14, P0-09, P0-11, P0-12, P0-13, P0-14, P0-15, P0-16, P0-18 (Phase 1 is complete). ADR-0029, 0030, 0031. Migrations 0003-0005. New runbooks: tenancy, encryption-at-rest, backup-restore.
Left: Phase 2 onward. Deferred tests listed in [11-deferred.md](11-deferred.md).
Next: run `make check` and the service tests before merging (CI runs them on push), then `python3 scripts/taskctl.py next`. Nothing is committed.
Gotchas:
- `render.yaml` sets `KAIROS_ENV=prod` with env API keys, which prod ignores (P0-06): authenticated routes on that demo return 401. Not changed; choosing its auth is a security decision.
- Prod now refuses to start without Postgres TLS and S3 SSE. Roles: see the tenancy runbook.
- `uv.lock` was already stale before this work; it is relocked (python-dateutil resolves to 2.9.0.post0).
- Postgres mode: the SQL snapshot refreshes at start, after ingest in the same process, and on chat when the data revision changes. A long-running MCP server keeps its start-time snapshot.
- The training CronJob trains only the default tenant.
- `PgDecisionLedger.lessons` has a plainer observation text than the SQLite ledger (older, unchanged).
- On a heavily loaded host, set `OMP_NUM_THREADS` low or LightGBM training stalls.
RAN: ruff and mypy clean; one-off smoke checks outside the repo (local, and throwaway Postgres, Redis, MinIO); both Docker targets built; `uv lock --check`.
NOT RUN: pytest (all markers), eval gate, CI, any cluster or cloud step, real LLM provider, deploys.

## 2026-11-29 plan redesign (build-first)
Built: no product code. Plan docs, task files and `scripts/taskctl.py` rewritten so tests, reviews, human answers and phase gates no longer block.
Left: 50 build tasks. 3 tasks deferred (E-04, P1-14, P3-06). See [11-deferred.md](11-deferred.md).
Next: `python3 scripts/taskctl.py next`
Gotchas: other worktrees and branches still carry the old plan until they merge this change. CI still tests on push and gates publish/deploy.
NOT RUN: `make check`, pytest, eval, any training, any library install.

## 2026-11-22 plan authored -> any agent
Task: none started. All 66 tasks TODO.
Done: plan docs, 66 task files, `scripts/taskctl.py`, `AGENTS.md`. Baseline recorded in [STATUS.md](STATUS.md): ruff, mypy, 105 tests and the eval gate all green.
Not done: no plan task has been implemented.
Next step: Step 0 - commit the plan files (see the README quick start), then `python3 scripts/taskctl.py show E-05`.
Gotchas: `taskctl start` refuses a dirty tree until the plan is committed. `make check` needs `var/` (`make seed train`). `taskctl` was smoke-tested only on a scratch copy; nothing was committed.
Environment: `docker --version` -> Docker version 29.6.1 (this Mac, 2026-11-22). Record it again if you work elsewhere.
NOT RUN: service tests (no Postgres, Redis or MinIO started), CI workflow, any cluster step.

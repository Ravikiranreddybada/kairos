# 11 - Deferred work

Removed from the build path on 2026-11-29. Nothing here blocks a task or a phase.
Pick it up when you want confidence, or before real client data or traffic.

## Deferred tasks (status DEFERRED)

| Task | What it was |
|---|---|
| [E-04](tasks/E-04-sql-guard-fuzzing-with-property-based-tests.md) | SQL guard fuzzing |
| [P1-14](tasks/P1-14-testing-load-tests-failure-injection-dast-proper.md) | Load, fault-injection, DAST and property tests |
| [P3-06](tasks/P3-06-agent-evaluation-at-scale-nightly-regression-adv.md) | Agent evaluation at scale |

## Deferred parts of build tasks

Each task file has a "Deferred" section: its tests, benchmarks and evaluations. List them all:

```bash
cd docs/10-production-readiness/tasks && grep -A6 '^## Deferred' *.md
```

## Human and cloud work

Skipped as of 2026-12-05: Kairos is a portfolio project. The table is kept for reference.

| Item | Task |
|---|---|
| KMS keys and managed-database disk encryption | P0-09 |
| Restore drill on real infrastructure | P0-18 |
| Real secrets manager and rotation | P1-06 |
| Apply manifests to a cluster; real canary; real Jobs | P1-07, E-13, P1-09 |
| Log stack, collector, paging, on-call rota | E-10, P1-04, P1-05 |
| Triage of dependency and image scan findings | P1-08 |
| Deploy the new image targets | E-12 |
| ERP/WMS connection to a real source | P0-16 |
| SOC 2 / ISO 27001 control matrix, auditor | P3-08 |
| Choose container registry, cloud, issuer (defaults in [QUESTIONS.md](QUESTIONS.md)) | P0-08, P0-06 |

## Before real client data or traffic

Skipping these is a choice about risk, so do them first:

- [x] `make check` steps pass (2026-12-05).
- [x] Service tests pass: `make services-up`, then `.venv/bin/pytest -m service -q`.
- [x] Cross-tenant leak tests (P0-15): `tests/service/test_tenant_isolation_pg.py`.
- [x] SQL guard and prompt-injection suites: deterministic cases only; E-04 property fuzzing stays deferred.
- [x] A local backup was restored (P0-18). No Postgres point-in-time restore was run.
- [ ] Optimiser or model defaults changed in the plan were benchmarked (P2-02, P3-04).

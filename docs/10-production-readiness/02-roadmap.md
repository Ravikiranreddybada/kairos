# 02 - Roadmap

Four phases. Each phase has an exit gate. Per-phase order and gates are in [phases/phase-1.md](phases/phase-1.md),
[phases/phase-2.md](phases/phase-2.md), [phases/phase-3.md](phases/phase-3.md), [phases/phase-4.md](phases/phase-4.md).

| Phase | Window | Tasks | Focus | Exit criteria |
|---|---|---|---|---|
| 1 | Weeks 1-2 | 24 | All P0 + prerequisites: Postgres, Redis and S3 behind the seams; TLS, CORS, limits, idempotency, circuit breaker; CI/CD; migrations; backups; HTTP contract tests | Two replicas serve traffic safely; restore drill passes; deploy only through the pipeline |
| 2 | Weeks 3-6 | 22 | P1: OpenTelemetry, SLOs and alerts, secrets manager, K8s hardening, supply-chain scans, job orchestration, API contract, canary, logs, executors | Dashboards and paging live; zero critical CVEs; load test meets targets |
| 3 | Weeks 7-12 | 12 | P2: tuning, MinT, drift retrain, production accuracy, data versioning, feature skew, lead time, ABC/XYZ, constraints, PII, ingest contracts, docs | Forecast accuracy visible per segment; retrain runs unattended through gates |
| 4 | Q2 and beyond | 8 | P3: ensembles, joint anomalies, causal uplift, optimisation, feedback loop, agent evals, onboarding, compliance | Items scoped per customer demand |

Total effort: about 4-6 engineer-months. Phase 1 is about 2 weeks of focused work and gates ANY client traffic.
"Weeks" assume one engineer-agent pair working one task at a time. Parallel work shortens it (see [08-handoff-protocol.md](08-handoff-protocol.md)).

## Sequencing rule (from the audit)

Start with the `Warehouse` seam (ADR-0003): build a Postgres backend behind it first, because tenancy, migrations, backups and horizontal scaling all depend on it.
Keep every invariant in CLAUDE.md and every eval threshold unchanged while doing it.

## Order inside phase 1 (do these first, in this order)

1. **E-05** HTTP contract tests. The safety net. No production code changes.
2. **P0-17** Alembic migrations + `docker-compose.test.yml` + the `service` marker. ADR: optional backends.
3. **P0-01** Postgres behind `Warehouse`. **E-03**, **E-09**, **P0-08** can run in parallel (no overlap).
4. **P0-02** shared state stores, then **P0-03** Redis cache, **P0-05** limiter, **P0-13** idempotency.
5. **P0-04** async LLM, then **P0-14** circuit breaker, **E-01** executors.
6. **P0-06** auth, **P0-07** injection defence, **P0-10..12** TLS/CORS/limits (small, parallel).
7. **P0-15** tenancy, **P0-16** ingestion, **P0-09** encryption, **P0-18** backups, **E-14**, **E-12**.

## Critical path (longest dependency chain)

`P0-17 -> P0-01 -> P0-06 -> P0-15 -> P2-04 -> P2-03`

Delay on any of these delays the plan. Do them with the strongest agent (Claude Code) and review each result.

## Dependency graph

```mermaid
flowchart LR
  subgraph PH1[Phase 1: Weeks 1-2]
    P0_17["P0-17"]
    P0_01["P0-01"]
    P0_02["P0-02"]
    P0_03["P0-03"]
    P0_04["P0-04"]
    P0_05["P0-05"]
    P0_06["P0-06"]
    P0_07["P0-07"]
    P0_08["P0-08"]
    P0_09["P0-09"]
    P0_10["P0-10"]
    P0_11["P0-11"]
    P0_12["P0-12"]
    P0_13["P0-13"]
    P0_14["P0-14"]
    P0_15["P0-15"]
    P0_16["P0-16"]
    P0_18["P0-18"]
    E_05["E-05"]
    E_03["E-03"]
    E_09["E-09"]
    E_14["E-14"]
    E_12["E-12"]
    E_01["E-01"]
  end
  subgraph PH2[Phase 2: Weeks 3-6]
    P1_01["P1-01"]
    P1_02["P1-02"]
    P1_03["P1-03"]
    P1_04["P1-04"]
    P1_05["P1-05"]
    P1_06["P1-06"]
    P1_07["P1-07"]
    P1_08["P1-08"]
    P1_09["P1-09"]
    P1_10["P1-10"]
    P1_11["P1-11"]
    P1_12["P1-12"]
    P1_13["P1-13"]
    P1_14["P1-14"]
    E_02["E-02"]
    E_04["E-04"]
    E_06["E-06"]
    E_07["E-07"]
    E_08["E-08"]
    E_10["E-10"]
    E_11["E-11"]
    E_13["E-13"]
  end
  subgraph PH3[Phase 3: Weeks 7-12]
    P2_01["P2-01"]
    P2_02["P2-02"]
    P2_03["P2-03"]
    P2_04["P2-04"]
    P2_05["P2-05"]
    P2_06["P2-06"]
    P2_07["P2-07"]
    P2_08["P2-08"]
    P2_09["P2-09"]
    P2_10["P2-10"]
    P2_11["P2-11"]
    P2_12["P2-12"]
  end
  subgraph PH4[Phase 4: Q2 and beyond]
    P3_01["P3-01"]
    P3_02["P3-02"]
    P3_03["P3-03"]
    P3_04["P3-04"]
    P3_05["P3-05"]
    P3_06["P3-06"]
    P3_07["P3-07"]
    P3_08["P3-08"]
  end
  P0_17 --> P0_01
  P0_01 --> P0_02
  P0_17 --> P0_03
  E_05 --> P0_04
  P0_03 --> P0_05
  P0_01 --> P0_06
  P0_17 --> P0_06
  E_05 --> P0_07
  P0_01 --> P0_09
  P0_02 --> P0_09
  E_05 --> P0_11
  E_05 --> P0_12
  P0_03 --> P0_13
  P0_01 --> P0_13
  P0_04 --> P0_14
  P0_01 --> P0_15
  P0_06 --> P0_15
  P0_17 --> P0_15
  P0_01 --> P0_16
  P0_17 --> P0_16
  P0_01 --> P0_18
  P0_02 --> P0_18
  P0_02 --> P1_01
  P0_05 --> P1_02
  P0_13 --> P1_02
  P0_02 --> P1_03
  P1_04 --> P1_05
  E_10 --> P1_05
  P0_08 --> P1_06
  P0_08 --> P1_07
  P0_10 --> P1_07
  E_09 --> P1_08
  P0_08 --> P1_08
  E_02 --> P1_09
  E_05 --> P1_10
  P0_04 --> P1_11
  P0_01 --> P1_12
  P0_08 --> P1_13
  E_05 --> P1_14
  P1_12 --> P1_14
  P0_02 --> E_14
  P0_02 --> E_12
  P0_08 --> E_12
  P0_04 --> E_01
  P0_01 --> E_02
  P1_10 --> E_08
  E_06 --> E_11
  P0_08 --> E_13
  P0_02 --> P2_01
  P1_09 --> P2_03
  P2_04 --> P2_03
  P0_01 --> P2_04
  P0_15 --> P2_04
  P1_03 --> P2_05
  P0_16 --> P2_07
  P2_08 --> P2_09
  P0_16 --> P2_11
  P1_05 --> P2_12
  P2_01 --> P3_01
  P2_04 --> P3_02
  P2_04 --> P3_03
  P2_09 --> P3_04
  P2_07 --> P3_04
  P2_04 --> P3_05
  E_06 --> P3_05
  P0_07 --> P3_06
  P0_15 --> P3_07
  P0_16 --> P3_07
  P2_11 --> P3_07
  P0_09 --> P3_08
  P0_15 --> P3_08
  P1_05 --> P3_08
  P1_08 --> P3_08
```

## Candidate backlog (not yet tasks)

[evidence/candidates-datasets-models-system-design.md](evidence/candidates-datasets-models-system-design.md)
lists real datasets, model candidates, and system-design gaps proposed for
phase 3 and 4 that are not yet on the board. Read it before writing new
P2/P3 task files; pick items from it, then write them in the same strict
format as the other 66 tasks.

## Risks to the plan

| Risk | Effect | Mitigation |
|---|---|---|
| Codex claims done without doing the work | False progress | `taskctl` gates, review protocol, `audit --rerun` in CI |
| Postgres change alters numeric results | Eval or golden drift | Contract tests on both backends; eval gate in `make check` |
| Service tests need Docker | Task cannot be proven | `docker-compose.test.yml` (P0-17). If Docker is missing, the task stays BLOCKED |
| Tenancy touches everything (P0-15) | Large diff, regressions | Do it after P0-01, P0-02, P0-06. Leak test first |
| A task needs a real cloud account | Cannot run | Evidence says NOT RUN; the exit gate box stays unticked |

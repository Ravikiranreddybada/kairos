# 02 - Roadmap

Four phases of build work. No exit gates. Order follows code dependencies only.

| Phase | Theme | To build | Done | Deferred |
|---|---|---|---|---|
| [1](phases/phase-1.md) | Platform safety: finish state, api protection, tenancy, ingestion, backups | 11 | 13 | 0 |
| [2](phases/phase-2.md) | Operability and system design: events, flags, jobs, tracing, alerts, k8s, api contract | 20 | 0 | 2 |
| [3](phases/phase-3.md) | Models and data: tuning, reconciliation, accuracy tracking, drift retrain, policy depth | 12 | 0 | 0 |
| [4](phases/phase-4.md) | Advanced capabilities: neural ensembles, joint anomalies, uplift, optimiser, onboarding | 7 | 0 | 1 |

## Fastest route

1. `python3 scripts/taskctl.py next` and take tasks from the top.
2. Run two or three agents in separate worktrees on tasks of one wave with different files.
3. Tasks that unlock the most: P0-15 and P0-16 (needed by P2-04, P2-07, P2-11, P3-07), then P2-04 (needed by P2-03, P3-02, P3-03, P3-05).
4. Phase 3 tasks with no open dependencies (P2-01, P2-02, P2-06, P2-08, P2-10) can start today.
5. Model work and library installs: [10-ml-and-libraries.md](10-ml-and-libraries.md).

## Open dependencies

```mermaid
flowchart LR
  subgraph PH1[Phase 1: Platform safety]
    E_01["E-01"]
    E_12["E-12"]
    E_14["E-14"]
    P0_09["P0-09"]
    P0_11["P0-11"]
    P0_12["P0-12"]
    P0_13["P0-13"]
    P0_14["P0-14"]
    P0_15["P0-15"]
    P0_16["P0-16"]
    P0_18["P0-18"]
  end
  subgraph PH2[Phase 2: Operability and system design]
    E_02["E-02"]
    E_06["E-06"]
    E_07["E-07"]
    E_08["E-08"]
    E_10["E-10"]
    E_11["E-11"]
    E_13["E-13"]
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
  end
  subgraph PH3[Phase 3: Models and data]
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
  subgraph PH4[Phase 4: Advanced capabilities]
    P3_01["P3-01"]
    P3_02["P3-02"]
    P3_03["P3-03"]
    P3_04["P3-04"]
    P3_05["P3-05"]
    P3_07["P3-07"]
    P3_08["P3-08"]
  end
  P1_10 --> E_08
  E_06 --> E_11
  P0_13 --> P1_02
  P1_04 --> P1_05
  E_10 --> P1_05
  E_02 --> P1_09
  P1_09 --> P2_03
  P2_04 --> P2_03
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
  P0_15 --> P3_07
  P0_16 --> P3_07
  P2_11 --> P3_07
  P0_09 --> P3_08
  P0_15 --> P3_08
  P1_05 --> P3_08
  P1_08 --> P3_08
```

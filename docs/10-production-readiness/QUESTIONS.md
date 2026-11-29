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

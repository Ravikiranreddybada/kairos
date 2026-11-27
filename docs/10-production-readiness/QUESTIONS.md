# QUESTIONS - open questions and spec conflicts

Agents: when a task file and the code disagree, or the spec is unclear, STOP and add an entry here. Do not guess. Do not build around it.
Humans: answer in the `Answer` line, then the agent continues.

Entry format:

```text
## Q-<n> <date> <agent> task <ID>
Question: <one clear question>
Evidence: <command and output that shows the conflict>
Options: <A>, <B>
Answer: Treat existing tests as baseline and add missing contract coverage.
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

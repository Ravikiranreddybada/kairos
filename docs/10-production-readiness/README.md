# 10 - Production-readiness plan

Goal: take Kairos from a strong single-node system to a multi-replica, secure, operable product.
Source: two audits (see [01-audit-findings.md](01-audit-findings.md)). 66 tasks. 4 phases. About 4-6 engineer-months.

This plan is written for TWO agents: **Claude Code** and **Codex**. Codex tends to claim work it did not finish.
So "done" is not a claim here. It is the result of commands. See [06-verification-and-evidence.md](06-verification-and-evidence.md).

## Read in this order

| # | File | Read when |
|---|---|---|
| - | [AGENTS.md](../../AGENTS.md) (repo root) | Always first. Binding rules for Codex. `CLAUDE.md` is the same for Claude. |
| 01 | [01-audit-findings.md](01-audit-findings.md) | You want the why and the full list of findings |
| 02 | [02-roadmap.md](02-roadmap.md) | You want order, dependencies, critical path |
| 03 | [03-target-architecture.md](03-target-architecture.md) | You design or review any infra task |
| 04 | [04-agent-guardrails.md](04-agent-guardrails.md) | Before you code. How agents fail and what stops it |
| 05 | [05-definition-of-done.md](05-definition-of-done.md) | Before you report. Exact report format |
| 06 | [06-verification-and-evidence.md](06-verification-and-evidence.md) | You use `scripts/taskctl.py` |
| 07 | [07-review-protocol.md](07-review-protocol.md) | You check work that another agent did |
| 08 | [08-handoff-protocol.md](08-handoff-protocol.md) | You switch between Claude and Codex |
| 09 | [09-baseline-and-invariants.md](09-baseline-and-invariants.md) | You need the regression baseline and the do-not-break list |
| - | [STATUS.md](STATUS.md) | Live board: one row per task |
| - | [phases/](phases/phase-1.md) | Per-phase order and exit gates |
| - | [tasks/](tasks/) | The 66 task files. One task = one file |
| - | [prompts/](prompts/codex-start.md) | Copy-paste prompts for Codex and Claude |
| - | [QUESTIONS.md](QUESTIONS.md), [HANDOFF.md](HANDOFF.md), [templates/](templates/task-template.md), [evidence/](evidence/README.md) | Working files |
| - | [evidence/candidates-datasets-models-system-design.md](evidence/candidates-datasets-models-system-design.md) | Proposal backlog: real datasets, model candidates, system-design gaps not yet on the board. Read before scoping new phase 3/4 tasks |

## Quick start (human)

**Step 0 - commit the plan first.** The plan files are new and uncommitted. `taskctl start` refuses a dirty tree, so commit them once:
`AGENTS.md`, `scripts/taskctl.py`, `docs/10-production-readiness/`, and the small edits to `CLAUDE.md`, `Makefile`, `docs/README.md`, `docs/01-plan/roadmap.md`.
Also commit or stash your own `web/` edits (the guard ignores `web/`, but keep history clean).
In a fresh checkout or worktree run `make setup seed train` once. `make check` needs `var/`.

```bash
python3 scripts/taskctl.py list --phase 1      # what to do first
python3 scripts/taskctl.py show E-05           # read one task
python3 scripts/taskctl.py audit               # plan files are consistent, no false DONE
```

First task: **E-05** (HTTP contract tests: the safety net). Then **P0-17** (migrations + test services), then **P0-01** (Postgres behind the `Warehouse` seam). See [02-roadmap.md](02-roadmap.md).

## Quick start (agent)

Paste [prompts/codex-start.md](prompts/codex-start.md) into Codex, or [prompts/claude-start.md](prompts/claude-start.md) into Claude Code.
To check Codex's work with Claude, paste [prompts/claude-verify-codex.md](prompts/claude-verify-codex.md).

## Folder map

```text
AGENTS.md                           rules for Codex (repo root)
scripts/taskctl.py                  the verifier: start, red, verify, done, audit, board
docs/10-production-readiness/
  README.md  01..09-*.md            the plan and the protocols
  STATUS.md                         board (generated section)
  QUESTIONS.md  HANDOFF.md          open questions, handoff log
  phases/phase-1..4.md              order + exit gates
  tasks/<ID>-<slug>.md              66 task files
  prompts/*.md                      copy-paste prompts
  templates/task-template.md        template for new tasks
  evidence/                         JSON proofs written by taskctl
```

## Two rules that matter most

1. Default `make check` stays offline. Postgres, Redis and S3 are optional backends behind the existing seams. Service tests use `-m service`.
2. Never change a number in `src/kairos/evals/thresholds.json` to pass. Fix the code or write an ADR.

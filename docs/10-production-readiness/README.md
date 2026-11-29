# 10 - Production-readiness plan (build-first)

Goal: take Kairos from a strong single-node system to a multi-replica, secure, operable product.
Source: two audits ([01-audit-findings.md](01-audit-findings.md)). 66 tasks. 4 phases.

**Redesigned 2026-11-29: the plan is about building.** Architecture, system design, code, libraries and model training.
No test, evaluation run, review, human answer or cloud account blocks a task or a phase.
What was removed from the path is listed in [11-deferred.md](11-deferred.md).

## Rules in five lines

1. A task is DONE when its code is written and wired and its docs are updated ([05](05-definition-of-done.md)).
2. Dependencies are the suggested build order. They warn; they do not block.
3. Unclear spec or code differs from the task: choose the simplest option, log it in [QUESTIONS.md](QUESTIONS.md), continue.
4. Phases have no exit gate. Start any task whenever its code prerequisites exist.
5. The product invariants still apply ([09](09-baseline-and-invariants.md)). They are architecture, not process.

## Start

```bash
make setup seed train                     # once per checkout (libraries, data, champion model)
python3 scripts/taskctl.py next           # what to build now
python3 scripts/taskctl.py start P0-11    # optional: mark it
# ...build...
python3 scripts/taskctl.py done P0-11     # mark it, board refreshes
```

Agents: paste [prompts/claude-start.md](prompts/claude-start.md) or [prompts/codex-start.md](prompts/codex-start.md).
They build a whole phase, task after task, without waiting for you.

## Commands

| Command | What it does |
|---|---|
| `taskctl next [--phase N] [-n 10]` | Open tasks: in progress, then ready, then waiting on a dependency |
| `taskctl list [--phase N] [--status S]` | List tasks |
| `taskctl show <ID>` | Print the task file |
| `taskctl start <ID>` | Set IN_PROGRESS |
| `taskctl done <ID>` | Set DONE. Notes missing planned files; never refuses |
| `taskctl defer <ID> [why]` | Take a task off the build path |
| `taskctl block <ID> "why"` | Park a task that cannot be built; logged in [BLOCKED.md](BLOCKED.md) |
| `taskctl board` | Rewrite the table in [STATUS.md](STATUS.md) |
| `taskctl audit` | Plan files readable and links resolve (CI runs it) |

## What "DONE" tells you

`DONE` means **built**. It does not mean tested. The `Tested` column in [STATUS.md](STATUS.md) shows which
tasks have passing test evidence (the 13 finished before this redesign). Do not read `DONE` as "safe for client data":
check [11-deferred.md](11-deferred.md) first.

CI still runs lint, types, existing tests and the offline eval gate on every push, and publish/deploy depend on it.
That does not block tasks here, but a red CI blocks a release.

## Read when needed

| File | Content |
|---|---|
| [02-roadmap.md](02-roadmap.md) | Build order per phase and dependency graph |
| [03-target-architecture.md](03-target-architecture.md) | Seams, production picture, security layers |
| [04-build-rules.md](04-build-rules.md) | How to build fast without breaking things |
| [05-definition-of-done.md](05-definition-of-done.md) | Done checklist and report format |
| [08-handoff-protocol.md](08-handoff-protocol.md) | Switching agents, parallel work |
| [09-baseline-and-invariants.md](09-baseline-and-invariants.md) | The invariants and repo gotchas |
| [10-ml-and-libraries.md](10-ml-and-libraries.md) | Installing libraries, training models, hardware |
| [11-deferred.md](11-deferred.md) | Tests, evals, human and cloud work to do later |
| [phases/](phases/phase-1.md) | Task tables per phase |
| [tasks/](tasks/) | One file per task |
| [evidence/](evidence/README.md) | Historical test evidence |

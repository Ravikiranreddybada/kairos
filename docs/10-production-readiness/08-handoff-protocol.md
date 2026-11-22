# 08 - Handoff protocol (Claude Code <-> Codex)

You use two agents. They share no memory. The repo is the only shared memory. Keep state in files, not in chat.

## Where state lives

| State | File |
|---|---|
| Which tasks are done | task front matter `status:` + [STATUS.md](STATUS.md) (`taskctl board`) |
| Proof of done | `evidence/*.json` |
| Why something is blocked | [BLOCKED.md](BLOCKED.md) (written by `taskctl block`) |
| Open questions / spec conflicts | [QUESTIONS.md](QUESTIONS.md) |
| What the last agent did and what is next | [HANDOFF.md](HANDOFF.md) |

## Rules

1. **One agent per task, one task at a time.** Never let two agents edit the same files at once.
2. **Branch per task**: `prod/<ID>` (for example `prod/P0-01`). Base it on `main`. One commit per task: `<ID>: <title>`.
3. **End of session = write HANDOFF.md.** Add an entry at the top. Use the template below. Commit it.
4. **Start of session = read HANDOFF.md, STATUS.md, QUESTIONS.md** and run `git status` and `git log -5 --oneline`.
5. **Cross-check.** The agent that did not write the code reviews it with [07-review-protocol.md](07-review-protocol.md). Claude reviews Codex; Codex may review Claude.
6. **Use the same verifier.** Both agents use `scripts/taskctl.py`. Neither may edit it or the evidence files by hand.
7. **Parallel work** is allowed only for tasks in the same wave (see the phase files) whose `allowed` lists do not overlap, each on its own branch.

## Suggested split

- **Claude Code**: design-heavy and cross-cutting tasks (P0-01, P0-02, P0-15, P0-06, P0-04), and all reviews of Codex work.
- **Codex**: well-bounded tasks with clear tests (E-05, E-03, E-09, P0-10..P0-13, P0-17, P1-04..P1-08, P1-10, P1-11, P1-13, E-04, E-07, E-08, E-10).
- Either: the rest. If Codex gets a task wrong twice, move it to Claude.
- **Docker rule.** About 15 tasks have service tests (`-m service`: Postgres, Redis, MinIO). Give them to the agent that has Docker (`docker --version`). Codex cloud usually has no Docker. On this Mac Docker 29.6.1 was found on 2026-11-22. If no agent has Docker, the task stays BLOCKED. Do not skip the tests.
- P0-17 (migrations + test services) needs Docker to prove its service test. Do it where Docker runs, even though it is otherwise well-bounded.

## HANDOFF.md entry template

```text
## <YYYY-MM-DD HH:MM> <agent> -> <next agent or human>
Task: <ID> <status>        Branch: prod/<ID>      Last commit: <sha>
Done: <what is proven, with taskctl lines>
Not done: <what is left>
Next step: <one command or file to open first>
Gotchas: <anything the next agent will trip on>
NOT RUN: <what was not run, why>
```

# 08 - Handoff and parallel work (Claude Code <-> Codex)

Agents share no memory. The repo is the shared memory.

| State | File |
|---|---|
| Task status | task front matter `status:` + [STATUS.md](STATUS.md) |
| Decisions taken | [QUESTIONS.md](QUESTIONS.md) |
| Tasks that cannot be built | [BLOCKED.md](BLOCKED.md) |
| What happened last and what is next | [HANDOFF.md](HANDOFF.md) |

## Rules

1. Start of session: read HANDOFF.md, run `git status`, `git log -5 --oneline` and `taskctl next`.
2. Parallel work is welcome: separate branches or worktrees, tasks whose files do not overlap.
3. One commit per task (`<ID>: <title>`) when the user asks for commits, so any task can be reverted.
4. End of session: add an entry at the top of HANDOFF.md.
5. No cross-review is required. Either agent may take any task.

## Entry template

```text
## <YYYY-MM-DD> <agent>
Built: <task IDs>
Left: <task IDs or parts>
Next: <one command or file>
Gotchas: <what will trip the next agent>
NOT RUN: <what was not run>
```

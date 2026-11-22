# Prompt: start a Claude Code session on one task

Claude Code reads `CLAUDE.md` automatically. The plan rules are the same as for Codex. Copy the block. Replace `<ID>`.

```text
Work on task <ID> of the Kairos production-readiness plan.
Read AGENTS.md (it has the same invariants as CLAUDE.md plus the work protocol), then
docs/10-production-readiness/tasks/<ID>-*.md, 04-agent-guardrails.md and 05-definition-of-done.md.

Follow the protocol: re-check current state with the task's commands, taskctl start, tests first,
taskctl red, code, taskctl verify, taskctl done, taskctl board, commit on prod/<ID>.
Use a task list. Use the ADR rule when the task says "adr: required".
Report in the 05-definition-of-done.md format with pasted command output. Write NOT RUN for anything you did not run.
Before you finish, update docs/10-production-readiness/HANDOFF.md.
```

Tips for Claude Code:
- Ask for plan mode first on P0-01, P0-02, P0-06, P0-15 (large, cross-cutting).
- If a task needs an ADR, write the ADR first. It forces the design decisions into text before code.

# Prompt: build a phase with Claude Code

Copy the block. Replace `<N>` (or name task IDs instead).

```text
Build phase <N> of the Kairos production-readiness plan.
Read AGENTS.md, docs/10-production-readiness/04-build-rules.md and 05-definition-of-done.md.

Loop: `python3 scripts/taskctl.py next --phase <N>` -> `taskctl start <ID>` -> read the task file ->
design (ADR if the task needs one) -> install libraries -> code, train models where the task says ->
update docs -> `taskctl done <ID>` -> next task.

Do not write new tests or run test suites unless I ask. Do not wait for review or approval.
When something is open, choose the simplest option, log it in QUESTIONS.md and continue.
If a task cannot be built, `taskctl block <ID> "why"` and move on.
Report per task in the 05-definition-of-done.md format. Write NOT RUN for what you did not run.
At the end add a HANDOFF.md entry.
```

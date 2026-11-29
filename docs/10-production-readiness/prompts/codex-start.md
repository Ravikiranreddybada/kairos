# Prompt: build a phase with Codex

Copy the block. Replace `<N>` (or name task IDs instead).

```text
You work in the Kairos repo. Read AGENTS.md first; its invariants are binding.
Then read docs/10-production-readiness/04-build-rules.md and 05-definition-of-done.md.

Build every open task of phase <N>. For each:
1. python3 scripts/taskctl.py next --phase <N>
2. python3 scripts/taskctl.py start <ID>, then read the task file.
3. Build it: design, libraries, code, model training where the task says, docs.
4. Check each name you use exists (grep or ls). No stubs. Do not lower eval thresholds.
5. python3 scripts/taskctl.py done <ID>

Do not write new tests or run test suites unless asked. Do not wait for approval.
Open decision: choose the simplest option, log it in QUESTIONS.md, continue.
Cannot build: python3 scripts/taskctl.py block <ID> "<reason>", then continue with another task.
Report per task in the 05-definition-of-done.md format. Write NOT RUN for what you did not run.
At the end add a HANDOFF.md entry.
```

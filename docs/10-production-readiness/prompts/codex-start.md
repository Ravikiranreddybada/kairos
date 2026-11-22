# Prompt: start a Codex session on one task

Copy everything in the block. Replace `<ID>`.

```text
You work in the Kairos repo. Read AGENTS.md first. It is binding.
Then read docs/10-production-readiness/04-agent-guardrails.md and 05-definition-of-done.md.

Your task: <ID>. Open docs/10-production-readiness/tasks/<ID>-*.md and read it fully.

Rules:
1. Work on this one task only. Do not start another.
2. Run the "Re-check" commands in the task. If the output differs from "Current state", stop and write it in docs/10-production-readiness/QUESTIONS.md.
3. Run: python3 scripts/taskctl.py start <ID>
4. Write the tests first. Run: python3 scripts/taskctl.py red <ID>. The tests must FAIL.
5. Write the code. Touch only the files in the task's "allowed" list.
6. Run: python3 scripts/taskctl.py verify <ID>. Fix until it prints VERIFY PASSED. Read the full output.
7. Run: python3 scripts/taskctl.py done <ID> and python3 scripts/taskctl.py board.
8. Commit on branch prod/<ID>: "<ID>: <title>".
9. Do not edit scripts/taskctl.py, evidence files, src/kairos/evals/thresholds.json, or any file outside "allowed".
10. Never use skip, xfail, "# type: ignore", TODO, or NotImplementedError. Never remove asserts.
11. Check that any function, flag or file exists (grep or ls) before you use it. Do not invent names.
12. If you cannot finish, run: python3 scripts/taskctl.py block <ID> "<reason>". Do not say "mostly done".

When you finish, reply in EXACTLY the report format in 05-definition-of-done.md.
Paste real command output. Write NOT RUN for anything you did not run.
```

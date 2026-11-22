# Prompt: Claude Code verifies work that Codex says is done

This is your real check on Codex. Claude re-runs everything. It does not trust the Codex report. Replace `<ID>` and `<commit>`.

```text
Review task <ID> that another agent says is done (commit <commit>). You are the reviewer. Do not trust its report.
Follow docs/10-production-readiness/07-review-protocol.md step by step. Do not edit code. Only check and report.

1. git status --short; git log -3 --oneline; check out <commit> if needed.
2. Read evidence/<ID>.state.json for the base commit.
3. Re-run yourself:
   python3 scripts/taskctl.py guard <ID> --base <base-sha>
   python3 scripts/taskctl.py verify <ID>
   python3 scripts/taskctl.py audit
4. git diff --stat <base-sha>..<commit>. Compare with the task's allowed list.
5. For every "Done when" line in docs/10-production-readiness/tasks/<ID>-*.md, find the proof. Mark PROVEN or UNPROVEN.
6. Read every new or changed test. Look for the red flags in the protocol (no asserts, mocked unit under test, happy path only).
7. Read the new code. Look for stubs, swallowed errors, os.environ outside config.py, invented names (grep each new import and call).
8. Check the 9 invariants in AGENTS.md against the diff.
9. Search: grep -rniE "for now|placeholder|stub|later|temporary|hack" on the changed files.

Reply in the verdict format at the end of 07-review-protocol.md. Quote real output. Write NOT RUN for what you could not run.
End with RESULT: ACCEPT or REJECT, and a numbered fix list for REJECT.
```

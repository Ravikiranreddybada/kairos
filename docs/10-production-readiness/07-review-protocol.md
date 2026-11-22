# 07 - Review protocol: check work that another agent did

Use this when Codex says "task X is done". Claude Code (or you) re-checks it. Do not trust the report. Trust only what you re-run.
Copy-paste prompt: [prompts/claude-verify-codex.md](prompts/claude-verify-codex.md).

## Steps (in order)

1. **Identify.** Get the task ID, the commit, and the base commit (`evidence/<ID>.state.json` -> `base`).
2. **Clean state.** `git status --short`. Note uncommitted files. Check out the commit under review.
3. **Re-run the machine checks yourself.**
   ```bash
   python3 scripts/taskctl.py guard <ID> --base <base-sha>
   python3 scripts/taskctl.py verify <ID>
   python3 scripts/taskctl.py audit
   ```
   Do not read the agent's evidence file as proof. Compare it with your own run.
4. **Scope.** `git diff --stat <base>..HEAD`. Every file must be in the task's `allowed:` list.
5. **Done-when.** Open the task file. For each "Done when" line, find the proof (a test, a file, a command output). Mark it PROVEN or UNPROVEN.
6. **Read the new tests.** Use the red-flag list below.
7. **Read the new code.** Use the red-flag list below.
8. **Invariants.** Check each of the 9 invariants in [AGENTS.md](../../AGENTS.md) against the diff.
9. **Offline default.** `make check` passed with no service running? Confirm no new import of `psycopg`, `redis`, `boto3` at module top level in core paths.
10. **Verdict.** Output the format below.

## Red flags in tests

- A test with no `assert`, or only `assert x is not None` / `assert result`.
- The unit under test is mocked or patched.
- The expected value is computed by the same code under test.
- Only the happy path. No empty input, no error, no boundary.
- A test file that was edited in the same commit to make it pass.
- Names like `test_basic`, `test_works`, `test_it`.
- Hard-coded numbers that were copied from the output instead of computed (CLAUDE.md says use `reference_sql`).
- A fixture that skips when a service is missing (must fail instead).
- `time.sleep` used to wait for a result (flaky).

## Red flags in code

- A function whose body is only `pass`, `...`, `return {}`, or `raise NotImplementedError`.
- A broad `except Exception: pass` or `except Exception: return None` that hides errors.
- A new setting that is read with `os.environ` outside `config.py`.
- A path in `allowed:` that is "touched" only by whitespace.
- A new dependency added to the core `dependencies` list (should be an optional extra).
- Docs that describe behaviour the code does not have.
- A TODO in a comment with a different wording (e.g. "later", "for now", "placeholder", "stub").
  `grep -rniE "for now|placeholder|stub|later|temporary|hack" <changed files>`

## Verdict format

```text
REVIEW OF: <ID> <title>   commit <sha>   reviewer <name>   date <YYYY-MM-DD>
GUARD:     PASS | FAIL   (paste last 3 lines)
VERIFY:    PASS | FAIL   (paste the VERIFY line)
AUDIT:     PASS | FAIL
DONE-WHEN: <line> -> PROVEN (proof) | UNPROVEN (why)   (one line per item)
TEST QUALITY: OK | WEAK (list red flags found, with file:line)
CODE QUALITY: OK | WEAK (list red flags found, with file:line)
INVARIANTS: OK | BROKEN (which)
NOT RUN: <what could not be run and why>
RESULT: ACCEPT | REJECT
REQUIRED FIXES: <numbered list; empty if ACCEPT>
```

A REJECT sets the task back: edit the task `status:` to IN_PROGRESS by running `taskctl start <ID> --base <base-sha>` and send the fix list to the author agent.

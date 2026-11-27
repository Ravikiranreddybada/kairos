# 04 - Agent guardrails (why agents fail, and what stops it)

Read with [AGENTS.md](../../AGENTS.md). This file explains the rules. Codex and other agents often fail in the same ways.
Each failure below has a rule and a detector. The detector is a command, not a promise.

| # | Failure | Rule | Detector |
|---|---|---|---|
| 1 | Says "done" without running anything | Done = `taskctl done` accepted. Nothing else counts. | `taskctl audit` fails on DONE without evidence |
| 2 | Invents functions, flags, paths | `grep` or `ls` before every use of a name | Task "Re-check" block; `make check` (mypy) |
| 3 | Writes tests that pass before the change | Run `taskctl red` first. All task tests must fail | `taskctl verify` refuses without red evidence |
| 4 | Weakens tests to get green | No removed asserts, no deleted tests | `taskctl guard`: assert count, deleted files |
| 5 | Skips or xfails tests | Forbidden | `taskctl guard`: pattern scan |
| 6 | Lowers eval thresholds | Forbidden | `taskctl guard`: protected file |
| 7 | Leaves stubs (`pass`, `NotImplementedError`, TODO) | Forbidden | `taskctl guard`: pattern scan; WARN on bare `pass` |
| 8 | Touches unrelated files | Only the task's `allowed` list | `taskctl guard`: out-of-scope check |
| 9 | Builds half of a task | All "Done when" lines must be true | `NEW` files must exist and have 5+ lines; task `verify` list |
| 10 | Mocks the thing under test | Mock only outside boundaries | Review checklist item (see [07-review-protocol.md](07-review-protocol.md)) |
| 11 | Hides a failing check | Paste the full result; `NOT RUN` if not run | Evidence JSON has exit codes and output tails |
| 12 | Breaks invariants silently | Invariants are in AGENTS.md; `make check` runs the eval gate | `make check` |
| 13 | Adds a service dependency to default tests | Optional backends only; marker `service` | `make check` offline; `-m "not service"` default |
| 14 | Changes behaviour while "refactoring" | Record outputs first (reference test), then change | Task steps ask for a reference test |
| 15 | Claims a cloud or cluster step worked | State "NOT RUN" if no cluster | Evidence must say what was not run |

## How to work without hallucinating

1. Read before write. Open the file. Do not rely on memory of the repo.
2. One task at a time. Small diffs. Commit after each task.
3. When a name is not in the repo, it does not exist. Search first: `grep -rn "name" src tests`.
4. When the task text and the code disagree, the code is the truth for current state. Write the difference in [QUESTIONS.md](QUESTIONS.md) and stop.
5. When a library API is unsure, read its installed source or docs. Do not guess signatures:
   `.venv/bin/python -c "import X, inspect; print(inspect.signature(X.f))"`.
6. Work one task in 3 steps, then test once: **Build** (write the code) → **Write** (write the tests) → **Do everything** (wire it in, fix small issues). Run `taskctl red`, then `taskctl verify` (which runs `make check`) only after step 3. Do not run tests after every small edit inside a task.
7. Never "fix" a failing check by changing the check. Fix the code. If the check is wrong, ask in QUESTIONS.md.
8. Do not summarise from memory. Summarise from the command output you have in front of you.

## Style for agent output (simple, short, checkable)

- Short sentences. Active voice. One fact per line.
- Quote command output in code blocks. Show exit codes.
- Use these words: `PASSED`, `FAILED`, `NOT RUN`, `BLOCKED`. Do not use "should", "probably", "mostly".

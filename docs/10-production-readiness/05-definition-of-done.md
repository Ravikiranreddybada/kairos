# 05 - Definition of Done

A task is DONE only when ALL of these are true. `taskctl done <ID>` checks the machine parts.

## Machine-checked (taskctl)

- [ ] `taskctl start <ID>` was run (base commit recorded).
- [ ] `taskctl red <ID>` showed the new tests FAIL before the change.
- [ ] `taskctl verify <ID>` printed `VERIFY PASSED`. It ran `make check` and every command in the task's `verify:` list.
- [ ] Guard passed: no out-of-scope file, no protected file, no skip/xfail/`type: ignore`/TODO, no weakened or deleted tests.
- [ ] Every `NEW` file exists and has at least 5 non-blank lines.
- [ ] Code did not change between `verify` and `done` (fingerprint match).

## Human-checked (reviewer, see [07-review-protocol.md](07-review-protocol.md))

- [ ] Every line in the task's "Done when" list is true. The reviewer checked each one.
- [ ] New tests assert behaviour. They do not only call code.
- [ ] No outside boundary is missing a test (error path, empty input, boundary value).
- [ ] Docs changed where behaviour changed (ADR, runbook, `docs/README.md` index).
- [ ] If the task needs an ADR: the new ADR exists and the index lists it.
- [ ] Default `make check` still needs no service, key or network.

## Report format (agent must use this exactly)

```text
TASK: <ID> <title>
STATUS: DONE | BLOCKED | IN_PROGRESS
COMMIT: <sha>
RED:    <paste "Red check ok" line>
VERIFY: <paste "VERIFY PASSED -> ..." line>
FILES CHANGED: <paste git diff --stat>
NOT RUN: <list anything you could not run, with the reason; write "none" if none>
DEVIATIONS: <anything you did differently from the task file, with the reason; "none" if none>
OPEN QUESTIONS: <link to QUESTIONS.md entries; "none" if none>
```

A report without real pasted lines is not accepted. Anything not pasted is treated as NOT RUN.

## BLOCKED is a valid result

If a task cannot finish (missing tool, unclear spec, failing dependency), run
`python3 scripts/taskctl.py block <ID> "<reason>"`. Do not claim partial work as done.

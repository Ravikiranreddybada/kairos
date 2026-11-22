---
id: X-00
title: Short imperative title
priority: P1
phase: 2
source: where the finding came from (audit, incident, review)
status: TODO
depends_on: []
effort: 1d
adr: none
allowed:
  - src/kairos/existing_file.py
  - NEW src/kairos/new_file.py
  - NEW tests/unit/test_new_thing.py
tests:
  - .venv/bin/pytest tests/unit/test_new_thing.py -q
verify:
  - .venv/bin/pytest tests/unit/test_new_thing.py -q
---

# X-00 - Short imperative title

Use this template for any new task. Copy it to `tasks/<ID>-<slug>.md`. Fill EVERY section. `taskctl audit` checks the front matter keys.

Front matter rules:
- `depends_on`: task IDs that must be DONE first.
- `allowed`: files the task may touch. Globs allowed. `NEW ` marks a file that must exist (5+ lines) when done.
- `tests`: commands that must FAIL before the change (`taskctl red`) and pass after.
- `verify`: commands run after `make check`. Each must exit 0. Every `tests` command belongs here too.
- Service-backed tests use `-m service`. Default tests need no service.

## Why
One short paragraph. What breaks without this.

## Current state (checked YYYY-MM-DD)
- Facts with `path:line`. Mark PARTIAL when the code already has part of it.

Re-check commands (grep/ls/sed that prove the list above):
```bash
grep -n 'thing' src/kairos/file.py
```

## Goal
What is true when the task is done. Testable.

## Steps (do them in order)
1. Small, concrete steps. Name files and functions.

## Do not
- Things that break invariants or scope.

## Tests to add (must FAIL before the change)
- `command`: what it proves.

## Verify
`taskctl verify <ID>` runs `make check`, then the `verify:` list.

## Done when
- Lines a reviewer can mark PROVEN or UNPROVEN.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:
taskctl verify:
git diff --stat base..HEAD:
```

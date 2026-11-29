---
id: X-00
title: Short imperative title
priority: P1
phase: 2
source: where the finding came from
status: TODO
depends_on: []
adr: none
files:
  - src/kairos/existing_file.py
  - NEW src/kairos/new_file.py
---

# X-00 - Short imperative title

Copy to `tasks/<ID>-<slug>.md`. `taskctl audit` checks the first seven front matter keys.
`files:` lists likely files; `NEW ` marks one that `taskctl done` mentions if absent.

## Why
What breaks without this.

## Current state (checked YYYY-MM-DD)
- Facts with `path:line`.

## Goal
What exists when the task is built.

## Build steps
1. Small, concrete steps.

## Libraries
New dependencies, or delete this section.

## Constraints
- Invariants at risk.

## Done when
- Build outcomes only.

## Deferred (not required to finish this task)
- Tests, evaluations, human or cloud steps.

## Notes
_Decisions taken, files touched, anything NOT RUN._

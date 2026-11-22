# HANDOFF log (newest first)

Each agent adds an entry at the TOP when it stops. The next agent reads it first. Template: [08-handoff-protocol.md](08-handoff-protocol.md).

## 2026-11-22 plan authored -> any agent
Task: none started. All 66 tasks TODO.
Done: plan docs, 66 task files, `scripts/taskctl.py`, `AGENTS.md`. Baseline recorded in [STATUS.md](STATUS.md): ruff, mypy, 105 tests and the eval gate all green.
Not done: no plan task has been implemented.
Next step: Step 0 - commit the plan files (see the README quick start), then `python3 scripts/taskctl.py show E-05`.
Gotchas: `taskctl start` refuses a dirty tree until the plan is committed. `make check` needs `var/` (`make seed train`). `taskctl` was smoke-tested only on a scratch copy; nothing was committed.
Environment: `docker --version` -> Docker version 29.6.1 (this Mac, 2026-11-22). Record it again if you work elsewhere.
NOT RUN: service tests (no Postgres, Redis or MinIO started), CI workflow, any cluster step.

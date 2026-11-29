# 04 - Build rules

Read with [AGENTS.md](../../AGENTS.md). Goal: finish tasks quickly without inventing things or breaking the product.

## Work this way

1. Read before write. Open the files. A name that `grep` cannot find does not exist.
2. Take tasks from `python3 scripts/taskctl.py next`. Finish one, take the next. Do not stop to ask for approval.
3. Touch whatever the task needs. The `files:` list in a task is a starting point, not a limit.
4. Task text and code disagree: the code wins. Adapt, note it in the task's Notes.
5. A decision is open: choose the simplest option that fits [03-target-architecture.md](03-target-architecture.md), log it in [QUESTIONS.md](QUESTIONS.md), continue.
6. A library API is unsure: read the installed source (`.venv/bin/python -c "import X, inspect; print(inspect.signature(X.f))"`).
7. An ADR is required: write a short one first. It is the system design for the task.
8. Missing cluster, cloud account or secret: write the code and manifests, note `NOT RUN`, continue.

## Keep these (cheap, and they save rework)

- Default run stays offline: Postgres, Redis, S3 and heavy ML libraries are optional, imported lazily, wired only in `bootstrap.build()`.
- No stubs presented as finished work: no `NotImplementedError`, fake return values or empty handlers.
- New dependency: add it to `pyproject.toml` and run `make lock` (CI checks the lock).
- Never invent a number. Metrics in docs come from a real run.
- Never lower `src/kairos/evals/thresholds.json`.
- Docs that describe changed behaviour are updated in the same change.

## Not required

Writing new tests, running tests before DONE, review by another agent, evidence files, human sign-off.
Optional 30-second sanity check after a change: `make lint` and `.venv/bin/python -c "import kairos.bootstrap"`.

If a change intentionally breaks an existing test, update that test or record it in [HANDOFF.md](HANDOFF.md).
Do not delete tests to hide a defect.

# 05 - Definition of done

A task is DONE when:

- [ ] Every "Done when" line in the task file is built.
- [ ] The code is wired in (reachable from API, CLI, MCP, a job or a manifest), not just present.
- [ ] New libraries are in `pyproject.toml` and `uv.lock`.
- [ ] A required ADR exists and is listed in `docs/05-decisions/README.md`.
- [ ] Docs match the new behaviour.
- [ ] The 9 invariants still hold ([09](09-baseline-and-invariants.md)).

Then run `python3 scripts/taskctl.py done <ID>`.

Tests, test runs, evals and reviews are **not** on this list. Items under "Deferred" in a task stay open in
[11-deferred.md](11-deferred.md).

## Report format

Short, one block per task:

```text
TASK: <ID> <title>
STATUS: DONE (built) | BLOCKED
CHANGED: <files or git diff --stat>
RAN: <commands actually run, with result; "nothing" is valid>
NOT RUN: <tests, cluster or cloud steps that were not run>
DECISIONS: <choices made without asking; "none">
```

Say "built, not tested" when that is the truth. Never claim something passed that was not run.

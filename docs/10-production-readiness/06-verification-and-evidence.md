# 06 - Verification and evidence (`scripts/taskctl.py`)

`taskctl` turns "I did it" into "the commands passed". Standard library only. Run it from the repo root.

## Task life cycle

```mermaid
stateDiagram-v2
  [*] --> TODO
  TODO --> IN_PROGRESS: taskctl start (deps must be DONE)
  IN_PROGRESS --> IN_PROGRESS: taskctl red (tests must FAIL)
  IN_PROGRESS --> DONE: taskctl verify PASSED, then taskctl done
  IN_PROGRESS --> BLOCKED: taskctl block "reason"
  BLOCKED --> IN_PROGRESS: taskctl start (after the reason is fixed)
```

## Commands

| Command | What it does |
|---|---|
| `taskctl list [--phase N] [--status S]` | List tasks |
| `taskctl show <ID>` | Print the task file |
| `taskctl start <ID>` | Check dependencies are DONE. Record the base commit. Set IN_PROGRESS |
| `taskctl red <ID>` | Run the task's `tests:` commands. They MUST all fail now. Saves `evidence/<ID>.red.json` |
| `taskctl guard <ID>` | Anti-cheat checks only (fast) |
| `taskctl verify <ID>` | Red evidence + guard + `make check` + the task's `verify:` commands. Saves `evidence/<ID>.evidence.json` |
| `taskctl verify <ID> --quick` | Skips `make check`. For fast loops. Can NEVER lead to DONE |
| `taskctl done <ID>` | Sets DONE only if evidence passed and the code did not change since `verify` |
| `taskctl block <ID> "why"` | Sets BLOCKED and logs the reason in `BLOCKED.md` |
| `taskctl board` | Rewrites the table in `STATUS.md` |
| `taskctl audit [--rerun]` | Checks all task files and links. Fails if a DONE task has no passing evidence. `--rerun` re-runs the verify commands of DONE tasks |

## What the guard checks (anti-cheat)

Run against the diff from the base commit to the working tree (including untracked files). `web/`, `var/`, `.venv/` and this plan folder are ignored.

| Check | Fails when |
|---|---|
| Scope | A changed file is not matched by the task's `allowed:` list |
| Protected file | `src/kairos/evals/thresholds.json` changed |
| NEW files | A `NEW` file is missing or has fewer than 5 non-blank lines |
| No changes | Nothing changed since the base commit |
| Deleted tests | Any file under `tests/` was deleted |
| Weakened tests | More `assert` lines removed than added in `tests/` |
| Forbidden patterns in added lines | `# type: ignore`, `NotImplementedError`, TODO/FIXME/XXX/HACK, `skip`/`skipif`/`xfail`, `assert True` |
| Task checks edited | The task file's front matter (`allowed`, `tests`, `verify`, `depends_on`, ...) differs from the base commit. Only `status` may change. An agent cannot rewrite its own checks |
| Warnings (not failures) | bare `pass`, new `# noqa` |

Other safety rules in `taskctl`:
- `start` refuses a dirty working tree (outside `web/`, `var/`, `.venv/`, `Claude outputs/` and this plan folder). Commit or stash first.
- `verify` stops with `PRECHECK FAILED` if `var/` has no warehouse or champion. Run `make seed train` first (`make check` does not seed).
- Paths are read with NUL separators, so names with spaces are safe.

## Evidence files

`evidence/<ID>.state.json` (base commit), `<ID>.red.json` (failing tests before the change), `<ID>.evidence.json` (full run). The evidence file holds: base and head commit, a fingerprint of the change, each command with exit code and output tail, problems, `passed`, and a sha256 of the record.

Honest limits:
- Evidence is local JSON. An agent could edit it. So the real check is to re-run: `taskctl audit --rerun`, and the reviewer protocol in [07-review-protocol.md](07-review-protocol.md). CI runs `taskctl audit` (task P0-08 adds it).
- `taskctl` cannot judge if a test is meaningful. A human or Claude reviewer must read the tests. See the checklist.
- Infra tasks (Ingress, NetworkPolicy, Rollout, CronJob) are checked by parsing the YAML. That proves the file is correct, not that a cluster accepted it. Evidence must say `NOT RUN` for cluster steps.

## Service tests (Postgres, Redis, MinIO)

```bash
docker compose -f docker-compose.test.yml up -d        # created by task P0-17
export KAIROS_TEST_PG_URL=postgresql://...             # see the compose file
.venv/bin/pytest -m service -q
```
If the services are missing, service tests FAIL. They never skip. A task that needs them cannot be DONE without them.

## Make targets

`make plan-audit` runs `python3 scripts/taskctl.py audit`. `make plan-board` runs `python3 scripts/taskctl.py board`.

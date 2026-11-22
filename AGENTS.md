# AGENTS.md - rules for any AI agent (Codex, Claude Code) in the Kairos repo

Kairos = supply-chain decision platform: probabilistic forecasting -> inventory policy -> grounded
LangGraph copilot, over REST and MCP. Docs start at `docs/README.md`. Decisions are in `docs/05-decisions/`.

The production-readiness plan is in `docs/10-production-readiness/`. Start at its `README.md`.
Claude Code reads `CLAUDE.md`. Codex reads this file. The invariants below are the same in both. They are BINDING.

## Commands (run from the repo root)

```bash
make setup                          # .venv + all extras
make seed train                     # FIRST TIME ONLY: creates var/ (warehouse + champion). `make check` needs it
make check                          # ruff + mypy + pytest + eval gate = exactly what CI runs
.venv/bin/pytest -m "not slow" -q   # fast tests
.venv/bin/kairos eval --gate        # golden-set gate, exit 1 on regression
python3 scripts/taskctl.py list     # plan tasks and their status
```

Baseline on 2026-11-22: `make check` is green. ruff clean, mypy clean (52 files), 105 tests pass, eval gate passes.
If you break it, you must fix it. "It was already failing" is false unless you show the failing run from before your change.
`KAIROS_DATA_DIR` picks the state dir. Use a temp dir for experiments. Never clobber `var/`.

## Invariants - never break these

1. No leakage. Lag/rolling features are shifted by at least the horizon (`features.lag_set`). `test_features_do_not_leak_future_target` must pass.
2. Stockout days are censored demand. Mask them in targets, lag features and metrics. Never score against them.
3. Models ship only through gates (`registry.evaluate_gates`). The only writer of `fact_forecast` is `pipeline._publish`. Segments come from data, never from generator labels.
4. Tools are read-only. The decision ledger is written only by `/v1/decisions/*` with human keys (approver is not proposer). Never mutate the shared `ToolContext`; use `Copilot._session_ctx`.
5. All LLM-written SQL goes through `sql_guard.guard` and runs with a timeout. Parse with sqlglot. Never validate SQL with regex. DuckDB external access stays OFF.
6. Numbers in answers come from tools. Keep the grounding verifier. Do not cache ungrounded answers.
7. One tool registry: `agent/tools.py::TOOLS`. Mirror every signature in `mcp_server/server.py`.
8. Prompt-cache stability: `SYSTEM_PROMPT` stays byte-stable. Tool definitions stay sorted. Per-user data goes in the user turn.
9. Config only through `Settings` (`config.py`). No `os.environ` reads elsewhere.

Claude API rules (`src/kairos/llm/client.py`): `tool_choice` stays `{"type": "auto"}`. Never send `budget_tokens` or `thinking: disabled`. Append the full `response.content` in the tool loop. Check `stop_reason == "refusal"`.

Test rules: tests use `FakeLLM`. No API key, no network, no service in the default `make check`. Postgres, Redis and S3 are OPTIONAL backends behind seams. Tests that need them use marker `service` and run with `-m service`. They are deselected by default and must FAIL (not skip) when the service is missing.
Never lower `src/kairos/evals/thresholds.json`. Fix the change or write an ADR.

## Work protocol - follow it in this order, for ONE task at a time

0. The working tree must be clean (commit or stash first). `taskctl start` refuses a dirty tree. In a fresh checkout or worktree run `make setup seed train` once.
1. Pick a task from `docs/10-production-readiness/STATUS.md`. Check its `depends_on` are DONE.
2. Read the task file fully. Read `docs/10-production-readiness/04-agent-guardrails.md`.
3. Run the task's "Re-check" commands. Compare with "Current state". If they differ, stop and write it in `QUESTIONS.md`.
4. `python3 scripts/taskctl.py start <ID>`
5. Write the tests listed in the task. Run `python3 scripts/taskctl.py red <ID>`. The tests MUST fail first.
6. Write the code. Touch only files in the task's `allowed` list.
7. `python3 scripts/taskctl.py verify <ID>`. Read every line of the output. Fix until `VERIFY PASSED`.
8. `python3 scripts/taskctl.py done <ID>` then `python3 scripts/taskctl.py board`.
9. Paste the real command output into the task's Evidence section. Commit one task per commit: `<ID>: <title>`.
10. Report in the format of `docs/10-production-readiness/05-definition-of-done.md`.

If you cannot finish: `python3 scripts/taskctl.py block <ID> "<reason>"`. Never write "mostly done", "should work", or "implemented" without a passing `verify`.

## Forbidden (the guard in `taskctl` detects these)

- Editing `src/kairos/evals/thresholds.json`.
- Adding `skip`, `skipif`, `xfail`, `# type: ignore`, `assert True`, `NotImplementedError`, or TODO/FIXME markers.
- Deleting a test file, or removing asserts from existing tests.
- Mocking the unit under test. Mock only the outside boundary (network, clock, provider).
- Changing a file that is not in the task's `allowed` list.
- Writing evidence by hand, or claiming a command passed that you did not run.
- Inventing a function, flag, file or API. Check it exists with `grep` or `ls` before you use it.
- Starting a second task before the first is DONE or BLOCKED.

## Honesty rules

- Write "NOT RUN" for anything you did not run. Write the exact reason.
- If a tool is missing (Docker, kubectl, cloud access), say so. Do not simulate the result.
- Quote real output. Do not paraphrase numbers.

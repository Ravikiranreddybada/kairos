# AGENTS.md - rules for any AI agent (Codex, Claude Code) in the Kairos repo

Kairos = supply-chain decision platform: probabilistic forecasting -> inventory policy -> grounded
LangGraph copilot, over REST and MCP. Docs start at `docs/README.md`. Decisions are in `docs/05-decisions/`.

The production-readiness plan is in `docs/10-production-readiness/`. Start at its `README.md`.
Claude Code reads `CLAUDE.md`. Codex reads this file. The invariants below are the same in both. They are BINDING.

## Commands (run from the repo root)

```bash
make setup                          # .venv + all extras
make seed train                     # FIRST TIME ONLY: creates var/ (warehouse + champion). `make check` needs it
make check                          # ruff + mypy + pytest (no service tests) + eval gate; CI also runs the service tests
.venv/bin/pytest -m "not slow" -q   # fast tests
.venv/bin/kairos eval --gate        # golden-set gate, exit 1 on regression
python3 scripts/taskctl.py list     # plan tasks and their status
.venv/bin/kairos ingest csv <dir>   # load real files; bad rows go to quarantine
.venv/bin/kairos drift-check        # retrain after repeated drift (gates still decide)
.venv/bin/kairos reproduce <run_id> # retrain from the run's data snapshot
.venv/bin/kairos --tenant acme train # act for another tenant
make doctor restore-drill           # check settings; backup -> restore -> verify
```

Tenancy rules: every Postgres statement runs in `infra.pg.tenant_transaction`; a new tenant table needs `tenant_id`,
forced RLS and an entry in `ops/doctor.RLS_TABLES`. A new `/v1` route takes its `System` from an auth dependency, a
mutating route also takes an `IdempotentCall`, and blocking work goes to a pool in `api/executors.py`.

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

## Work protocol (build-first, since 2026-11-29)

The goal is to build: architecture, system design, code, libraries, model training, docs.

1. In a fresh checkout or worktree run `make setup seed train` once.
2. `python3 scripts/taskctl.py next`, then `python3 scripts/taskctl.py start <ID>`.
3. Read the task file and `docs/10-production-readiness/04-build-rules.md`.
4. Build it. Write the ADR first if the task needs one. Libraries and training: `docs/10-production-readiness/10-ml-and-libraries.md`.
5. Update the docs that describe the changed behaviour.
6. `python3 scripts/taskctl.py done <ID>`, then take the next task.
7. Report in the format of `docs/10-production-readiness/05-definition-of-done.md`.

No test writing, test run, review, human answer or phase gate is required for plan tasks. Open decision: pick the
simplest option, log it in `QUESTIONS.md`, continue. Cannot build at all: `taskctl block <ID> "<reason>"` and move on.
The test rules above apply when you do write or run tests. `DONE` means built, not tested.

## Never

- Lower `src/kairos/evals/thresholds.json`.
- Leave stubs presented as finished work.
- Delete tests to hide a defect.
- Invent a function, flag, file or API. Check it exists with `grep` or `ls` before you use it.
- Claim a command passed that you did not run. Write "NOT RUN" with the reason. Do not simulate cloud or cluster results.

## Hosted environments

Live targets (Vercel web, Render API+LLM, Neon project) `main` = production branch, `next-level` = working branch, and the standing release rule are in `CLAUDE.md` under "Hosted environments". Keep that table current; never commit `.env`.

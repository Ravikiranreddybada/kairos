# 09 - Baseline and "do not break" list

## Baseline (measured 2026-11-22, `main`, before any plan task)

| Check | Command | Result |
|---|---|---|
| Lint | `.venv/bin/ruff check src tests` | All checks passed |
| Types | `.venv/bin/mypy src` | no issues in 52 source files |
| Tests | `.venv/bin/pytest -q` | 105 passed, exit 0 |
| Eval gate | `.venv/bin/kairos eval --gate` | `gate_passed: true`. All quality metrics 1.0. p95 latency 167.9 ms. Mean cost 0.0 |

`make check` = lint + types + tests + eval gate. It must stay green after every task.
The `web/` folder has uncommitted edits that are not part of this plan. Commit or stash them before you start, so the guard sees only your task.

## Eval thresholds (never lower)

From `src/kairos/evals/thresholds.json`: tool_selection_f1 0.95, answer_correctness 0.90, retrieval_hit_rate 0.90, numeric_grounding 0.98, security_pass_rate 1.0, must_contain_rate 0.90, p95_latency_ms 5000, mean_cost_usd 0.05.
Raise a threshold when quality improves. Lowering needs an ADR and the user's decision.

## The 9 invariants

See [AGENTS.md](../../AGENTS.md) (same text as `CLAUDE.md`). In short: no leakage; censored stockouts; gates only; read-only tools; guarded SQL; numbers from tools; one tool registry; stable prompt; config via `Settings`.

## Where each invariant is most at risk in this plan

| Invariant | Risky tasks | What to watch |
|---|---|---|
| 1 No leakage | P2-01 tuning, P2-06 features | Tuning folds must not overlap gate folds |
| 2 Censored demand | P2-04 accuracy, P3-02, P3-03 | Exclude stockout days from every new metric |
| 3 Gates only | P0-01 (publish), P2-01, P2-03, P3-01, P3-05 | One writer: `pipeline._publish` / `publish_forecasts`. Retrain never auto-promotes |
| 4 Read-only tools | P0-15, E-06, E-07, P3-02 | Event handlers and new tools must not write. Do not mutate shared `ToolContext` |
| 5 Guarded SQL | P0-01 (Postgres mode), E-04 | The SQL tool never talks to Postgres. External access stays off |
| 6 Grounding | P0-03 cache, P0-07 | Do not cache ungrounded answers |
| 7 One registry | P2-09, P3-02 | Mirror new tool signatures in `mcp_server/server.py` |
| 8 Prompt stability | P0-07, E-07 | `SYSTEM_PROMPT` bytes and tool order do not change |
| 9 Config via Settings | every infra task | No `os.environ` outside `config.py` |

## Known repo facts that surprise agents

- `Warehouse.cursor()` is DuckDB-specific. Only `pipeline._publish` used it outside the class (verified 2026-11-22).
- `env == 'test'` makes the ledger and memory use `:memory:` (`bootstrap.py`).
- `tests/conftest.py` shares one trained session fixture (2 stores x 6 SKUs).
- pandas 3 string dtype: compare with `pd.api.types`, not `dtype == object`.
- `mcp` is 2.x: `from mcp.server.mcpserver import MCPServer`.
- LightGBM on macOS needs `libomp`. Set `OMP_NUM_THREADS` low in containers.
- Simulation is seeded (`settings.seed`). Keep it seeded.

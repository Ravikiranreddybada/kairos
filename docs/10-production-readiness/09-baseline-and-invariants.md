# 09 - Invariants and baseline

## The 9 invariants

Full text in [AGENTS.md](../../AGENTS.md) (same as `CLAUDE.md`). In short: no leakage; censored stockouts; models ship
through gates; read-only tools; guarded SQL; numbers from tools; one tool registry; stable prompt; config via `Settings`.

These describe how the product behaves (including the automatic model-promotion gates and the four-eyes decision
approval). They are not plan gates and stay in force. Check your change against them while writing it.

| Invariant | Risky tasks | What to watch |
|---|---|---|
| 1 No leakage | P2-01 tuning, P2-06 features | Tuning folds must not overlap gate folds |
| 2 Censored demand | P2-04, P3-02, P3-03 | Exclude stockout days from every new metric |
| 3 Gates only | P2-01, P2-03, P3-01, P3-05 | One writer: `pipeline._publish`. Retrain never auto-promotes around the gates |
| 4 Read-only tools | P0-15, E-06, E-07, P3-02 | Handlers and tools must not write. Do not mutate shared `ToolContext` |
| 5 Guarded SQL | E-04 | The SQL tool never talks to Postgres. External access stays off |
| 6 Grounding | P0-14 | Do not cache ungrounded answers |
| 7 One registry | P2-09, P3-02 | Mirror new tool signatures in `mcp_server/server.py` |
| 8 Prompt stability | E-07 | `SYSTEM_PROMPT` bytes and tool order do not change |
| 9 Config via Settings | every infra task | No `os.environ` outside `config.py` |

## Baseline (historical, measured 2026-11-22 before any plan task)

ruff clean, mypy clean (52 files), 105 tests passed, eval gate passed (quality metrics 1.0, p95 167.9 ms).
The current state of the tree has not been re-measured by this redesign.

## Eval thresholds

`src/kairos/evals/thresholds.json`. Never lower them. Running the eval is optional for plan tasks; CI runs it on push.

## Repo facts that surprise agents

- `Warehouse.cursor()` is DuckDB-specific.
- `env == 'test'` makes the ledger and memory use `:memory:` (`bootstrap.py`).
- pandas 3 string dtype: compare with `pd.api.types`, not `dtype == object`.
- `mcp` is 2.x: `from mcp.server.mcpserver import MCPServer`.
- LightGBM on macOS needs `libomp`. Set `OMP_NUM_THREADS` low in containers.
- Simulation is seeded (`settings.seed`). Keep it seeded.
- DuckDB is single-writer: stop the API before `kairos train` on the same file.

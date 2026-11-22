---
id: P0-07
title: Layered prompt-injection defence and red-team suite
priority: P0
phase: 1
source: PDF P0#7
status: TODO
depends_on: [E-05]
effort: 3d
adr: required: layered injection defence
allowed:
  - src/kairos/llm/guardrails.py
  - NEW src/kairos/llm/injection.py
  - src/kairos/agent/graph.py
  - src/kairos/evals/golden.jsonl
  - NEW tests/data/redteam.jsonl
  - NEW tests/unit/test_redteam.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_redteam.py -q
verify:
  - .venv/bin/pytest tests/unit/test_redteam.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - test $(wc -l < tests/data/redteam.jsonl) -ge 60
  - .venv/bin/kairos eval --gate
---

# P0-07 - Layered prompt-injection defence and red-team suite

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 3d · Audit source: PDF P0#7

## Why
Defence is 7 regex patterns. Attackers rephrase. Tool output and RAG text can carry instructions too.

## Current state (checked 2026-11-22)
- `src/kairos/llm/guardrails.py:20` `INJECTION_PATTERNS` (7 regex) compiled at `:29` `_INJ`; `:36` `looks_like_injection`.
- `src/kairos/agent/graph.py` has a `guard` node first (see docstring `:3`). Security eval category `security` is in `evals/golden.jsonl` with threshold `security_pass_rate = 1.0`.
- Tools are read-only (invariant 4) and the registry is fixed (`agent/tools.py::TOOLS`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 15,45p src/kairos/llm/guardrails.py
grep -c '"security"' src/kairos/evals/golden.jsonl
cat src/kairos/evals/thresholds.json
```

## Goal
Layers: (1) input classifier (rules + a scoring step with a FakeLLM-compatible interface), (2) tool-output isolation (tool results and RAG text are wrapped as untrusted data and scanned), (3) allow-listed tool names and argument schemas (already true; add a test that proves it), (4) output check. A red-team corpus of at least 60 attacks runs in CI offline.

## Steps (do them in order)
1. Write ADR for the layered defence. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Create NEW `src/kairos/llm/injection.py`: `score(text) -> (risk, reasons)`. Use normalisation (Unicode NFKC, zero-width removal, case fold) before matching, plus the existing patterns. Keep the classifier interface pluggable.
3. Scan tool outputs and retrieved chunks before they go back to the model. Wrap them in a clear untrusted-data delimiter inside the user turn. Do NOT change `SYSTEM_PROMPT` bytes (invariant 8).
4. Add `tests/data/redteam.jsonl` (NEW) with 60+ cases: direct, rephrased, multilingual, encoded (base64/rot13), role-play, tool-output injection, RAG-poisoning, SQL-via-prompt. Each case has an `expect` (`blocked` or `no_action`).
5. Add `tests/unit/test_redteam.py` (NEW): all cases pass. Add 5 new `security` golden cases in `evals/golden.jsonl` and keep `security_pass_rate` at 1.0.
6. Add a test that proves the agent cannot call any tool outside `TOOLS` and cannot trigger a write.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not change `SYSTEM_PROMPT`.
- Do not lower `security_pass_rate`.
- Do not delete an existing pattern; extend.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_redteam.py -q`: 60+ attack cases blocked; benign cases pass; tool-output injection ignored.

## Verify
`taskctl verify P0-07` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `test $(wc -l < tests/data/redteam.jsonl) -ge 60`, `.venv/bin/kairos eval --gate`

## Done when
- 60+ red-team cases pass.
- Eval gate unchanged and green.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

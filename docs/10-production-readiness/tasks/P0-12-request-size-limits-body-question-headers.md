---
id: P0-12
title: Request size limits (body, question, headers)
priority: P0
phase: 1
source: PDF P0#12; MD §5
status: DONE
depends_on: [E-05]
effort: 0.5d
adr: none
allowed:
  - src/kairos/api/main.py
  - src/kairos/api/schemas.py
  - src/kairos/config.py
  - NEW tests/integration/test_body_limits.py
tests:
  - .venv/bin/pytest tests/integration/test_body_limits.py -q
verify:
  - .venv/bin/pytest tests/integration/test_body_limits.py -q
  - grep -q 'max_body_bytes' src/kairos/config.py
---

# P0-12 - Request size limits (body, question, headers)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 0.5d · Audit source: PDF P0#12; MD §5

## Why
A huge body can exhaust memory. Only `ChatRequest.message` has a cap.

## Current state (checked 2026-11-22)
- `src/kairos/api/schemas.py:11` `message: str = Field(..., min_length=1, max_length=2000)` already exists (partial). Other request models have field limits only for some fields.
- No body-size middleware in `api/main.py`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,69p src/kairos/api/schemas.py
grep -n 'content-length\|max_body' -ri src | head
```

## Goal
A middleware rejects bodies larger than `Settings.max_body_bytes` (default 64 KiB) with `413`, based on `Content-Length` AND on streamed bytes. Every request model has bounded string and list lengths. Header size is capped by the server settings (documented).

## Steps (do them in order)
1. Add the setting. Add a pure ASGI middleware that counts bytes while reading and returns 413 early.
2. Review all models in `schemas.py`: add `max_length` to every free-text field and `max_length` to lists.
3. Tests: oversize body with and without Content-Length gets 413; boundary size passes; message of 2001 chars gets 422.

## Do not
- Do not buffer the whole body in memory to measure it.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_body_limits.py -q`: 413 for big body (with and without header); 422 for long message; boundary passes.

## Verify
`taskctl verify P0-12` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'max_body_bytes' src/kairos/config.py`

## Done when
- Limit tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: NOT RUN (the task commit is created immediately after this evidence block)
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/P0-12.evidence.json
git diff --stat base..HEAD: 9 files changed, 177 insertions(+), 4 deletions(-)
```

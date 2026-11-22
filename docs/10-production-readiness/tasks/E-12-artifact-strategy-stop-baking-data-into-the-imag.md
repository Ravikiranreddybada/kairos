---
id: E-12
title: Artifact strategy: stop baking data into the image
priority: P1
phase: 1
source: MD §7 (extra)
status: TODO
depends_on: [P0-02, P0-08]
effort: 1.5d
adr: none
allowed:
  - Dockerfile
  - render.yaml
  - .github/workflows/ci.yml
  - NEW tests/unit/test_dockerfile.py
tests:
  - .venv/bin/pytest tests/unit/test_dockerfile.py -q
verify:
  - .venv/bin/pytest tests/unit/test_dockerfile.py -q
---

# E-12 - Artifact strategy: stop baking data into the image

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 1 · Effort 1.5d · Audit source: MD §7 (extra)

## Why
The Dockerfile seeds data and trains at image build. Every deploy ships synthetic data and a fresh model.

## Current state (checked 2026-11-22)
- `Dockerfile:19-21` `ARG BAKE_DATA=1` then `kairos seed && kairos train`. Render demo relies on it (`render.yaml` comment).
- `docker-compose.yml` uses a named volume and `BAKE_DATA: "0"`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 15,24p Dockerfile
```

## Goal
Production images build with `BAKE_DATA=0` by default. The demo image is a separate build target (`--target demo`) that bakes data. Models are loaded from the artifact store (P0-02) at start. Readiness stays false until a champion is reachable.

## Steps (do them in order)
1. Add a `demo` stage to the `Dockerfile`; make `runtime` not bake.
2. Point `render.yaml` at the `demo` target.
3. CI `publish` job builds the runtime target.
4. Test: parse the Dockerfile; assert the default target has no `kairos seed`.

## Do not
- Do not break the Render free-tier demo.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_dockerfile.py -q`: runtime stage has no seed/train; demo stage does; render uses demo.

## Verify
`taskctl verify E-12` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Two targets exist.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

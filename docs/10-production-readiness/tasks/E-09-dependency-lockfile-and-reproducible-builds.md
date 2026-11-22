---
id: E-09
title: Dependency lockfile and reproducible builds
priority: P1
phase: 1
source: MD §9 (extra)
status: DONE
depends_on: []
effort: 1d
adr: none
allowed:
  - Dockerfile
  - Makefile
  - .github/workflows/ci.yml
  - NEW uv.lock
  - requirements*.lock
  - NEW docs/07-runbooks/dependencies.md
tests:
  - test -s uv.lock -o -s requirements.lock
verify:
  - test -s uv.lock -o -s requirements.lock
  - docker build --check . >/dev/null 2>&1 || true
  - grep -q 'lock' Dockerfile
---

# E-09 - Dependency lockfile and reproducible builds

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 1 · Effort 1d · Audit source: MD §9 (extra)

## Why
`pyproject.toml` uses ranges (`numpy>=2.0`, `pandas>=2.2`...). Two builds can differ.

## Current state (checked 2026-11-22)
- `pyproject.toml` dependencies are all `>=` ranges. No `requirements*.txt`, no `uv.lock`. `Dockerfile` builds wheels from `pyproject.toml` (`:6-8`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n '>=' pyproject.toml | head -20
ls *.lock requirements* 2>&1 | head -2
```

## Goal
A lock file (`uv.lock` or `pip-compile` output `requirements.lock`) for the runtime and dev sets, used by the Dockerfile and by CI (`pip install --require-hashes` or `uv sync --frozen`). A `make lock` target. A CI step fails if the lock is out of date.

## Steps (do them in order)
1. Pick the tool (`uv` recommended); write the reason in `docs/07-runbooks/dependencies.md` (NEW).
2. Generate the lock with Python 3.12 (the Dockerfile Python).
3. Change the Dockerfile build stage to install from the lock.
4. Add the CI freshness check.

## Do not
- Do not change dependency ranges in `pyproject.toml` (that is a separate decision).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `test -s uv.lock -o -s requirements.lock`: a non-empty lock file exists.

## Verify
`taskctl verify E-09` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `docker build --check . >/dev/null 2>&1 || true`, `grep -q 'lock' Dockerfile`

## Done when
- Lock exists and Dockerfile uses it.
- Evidence pasted. If Docker is not installed, say so in the evidence.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: NOT RUN (the task commit is created immediately after this evidence block)
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/E-09.evidence.json
git diff --stat base..HEAD: 10 files changed, 6468 insertions(+), 20 deletions(-)
docker build --check: FAILED before task verification because the Docker daemon socket was unavailable; the task's `docker build --check . >/dev/null 2>&1 || true` command ran and returned [ok].
```

---
id: E-08
title: API versioning and deprecation policy
priority: P2
phase: 2
source: MD §8 (extra)
status: TODO
depends_on: [P1-10]
effort: 1d
adr: none
allowed:
  - src/kairos/api/main.py
  - NEW src/kairos/api/versioning.py
  - NEW docs/03-system-design/api-versioning.md
  - NEW tests/integration/test_versioning.py
tests:
  - .venv/bin/pytest tests/integration/test_versioning.py -q
verify:
  - .venv/bin/pytest tests/integration/test_versioning.py -q
  - test -f docs/03-system-design/api-versioning.md
---

# E-08 - API versioning and deprecation policy

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 2 · Effort 1d · Audit source: MD §8 (extra)

## Why
Routes are `/v1/...` but there is no way to run v1 and v2 or to warn clients.

## Current state (checked 2026-11-22)
- All routes are declared on one `app` with `/v1` in each path (`api/main.py:120-290`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -c '/v1/' src/kairos/api/main.py
```

## Goal
Routes live on `APIRouter(prefix='/v1')` so `/v2` can be mounted beside it. A `deprecated(...)` helper adds `Deprecation`, `Sunset` and `Link` headers. Policy doc: how long a version lives, how changes are announced.

## Steps (do them in order)
1. Move routes to a router (no path changes).
2. Add the helper and one test route using it.
3. Write `docs/03-system-design/api-versioning.md` (NEW).
4. Tests: OpenAPI snapshot from P1-10 is unchanged; deprecated route carries the headers.

## Do not
- Do not change any existing path.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_versioning.py -q`: deprecation headers; paths unchanged.

## Verify
`taskctl verify E-08` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test -f docs/03-system-design/api-versioning.md`

## Done when
- Snapshot unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

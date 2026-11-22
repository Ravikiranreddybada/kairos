---
id: P2-05
title: Data versioning (DVC or lakeFS) so any model is reproducible
priority: P2
phase: 3
source: PDF P2 ML#5
status: TODO
depends_on: [P1-03]
effort: 2d
adr: none
allowed:
  - NEW src/kairos/data/snapshot.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/cli.py
  - NEW tests/unit/test_reproduce.py
tests:
  - .venv/bin/pytest tests/unit/test_reproduce.py -q
verify:
  - .venv/bin/pytest tests/unit/test_reproduce.py -q
---

# P2-05 - Data versioning (DVC or lakeFS) so any model is reproducible

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 2d · Audit source: PDF P2 ML#5

## Why
PARTIAL: synthetic data is seeded (bit-for-bit). Real data changes. A model must point to the exact data.

## Current state (checked 2026-11-22)
- P1-03 adds a data fingerprint to the manifest.
- `docs/README.md` says numbers are reproducible from seed 7 (synthetic only).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'data_fingerprint' -r src | head -3
```

## Goal
Training reads a pinned snapshot id (lakeFS commit or DVC hash or a Parquet snapshot path + sha256). The manifest stores it. `kairos reproduce <run_id>` re-trains from the recorded snapshot and compares metrics within a stated tolerance.

## Steps (do them in order)
1. Add `DataSnapshot` abstraction with a local-Parquet implementation first (DVC/lakeFS plug in behind it).
2. Add `kairos reproduce`.
3. Test on synthetic data: reproduce gives identical metrics.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_reproduce.py -q`: reproduce equals original metrics.

## Verify
`taskctl verify P2-05` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Reproduce test passes.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

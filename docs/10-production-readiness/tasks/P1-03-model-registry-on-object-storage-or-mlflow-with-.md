---
id: P1-03
title: Model registry on object storage (or MLflow) with immutable versions and lineage
priority: P1
phase: 2
source: PDF P1#3
status: TODO
depends_on: [P0-02]
effort: 2d
adr: none
allowed:
  - src/kairos/forecasting/registry.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/forecasting/s3_store.py
  - src/kairos/cli.py
  - NEW tests/unit/test_registry_lineage.py
tests:
  - .venv/bin/pytest tests/unit/test_registry_lineage.py -q
verify:
  - .venv/bin/pytest tests/unit/test_registry_lineage.py -q
  - grep -q 'lineage' src/kairos/cli.py
---

# P1-03 - Model registry on object storage (or MLflow) with immutable versions and lineage

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 2d · Audit source: PDF P1#3

## Why
P0-02 adds the S3 store. This task adds immutability and lineage so any model can be traced to its data and code.

## Current state (checked 2026-11-22)
- `src/kairos/forecasting/registry.py:55 save_run`, `:86 promote`, `:98 rollback`; manifest is a JSON dict (`pipeline.py:~192-225`). `_mirror_mlflow` at `:114` is optional.
- Manifest lineage today: check which keys exist (`data_version`, seed, git sha?).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 55,125p src/kairos/forecasting/registry.py
grep -n 'manifest' src/kairos/forecasting/pipeline.py | head -12
```

## Goal
Run folders are write-once (S3 object lock or a refusal to overwrite). The manifest records: code git SHA, config hash, data fingerprint (row counts + sha256 of the training frame), library versions, seed, parent champion. `kairos lineage <run_id>` prints it. A test refuses to overwrite an existing run.

## Steps (do them in order)
1. Add lineage fields in `pipeline.py` when building the manifest.
2. Make `save_run` raise if the run id exists (both stores).
3. Add `kairos lineage`.
4. Tests for the refusal and for lineage fields presence.

## Do not
- Do not change promotion gates (invariant 3).
- Do not write `fact_forecast` outside `pipeline._publish`.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_registry_lineage.py -q`: overwrite refused; manifest has git_sha, data_fingerprint, config_hash, seed, parent.

## Verify
`taskctl verify P1-03` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'lineage' src/kairos/cli.py`

## Done when
- Lineage visible via CLI.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

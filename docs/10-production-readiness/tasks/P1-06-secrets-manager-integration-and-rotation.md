---
id: P1-06
title: Secrets manager integration and rotation
priority: P1
phase: 2
source: PDF P1#6
status: TODO
depends_on: [P0-08]
effort: 2d
adr: none
allowed:
  - src/kairos/config.py
  - NEW infra/k8s/external-secrets.yaml
  - .github/workflows/ci.yml
  - NEW docs/07-runbooks/secrets.md
  - NEW tests/unit/test_secret_files.py
tests:
  - .venv/bin/pytest tests/unit/test_secret_files.py -q
verify:
  - .venv/bin/pytest tests/unit/test_secret_files.py -q
  - grep -q gitleaks .github/workflows/ci.yml
---

# P1-06 - Secrets manager integration and rotation

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 2d · Audit source: PDF P1#6

## Why
Secrets come from `.env` and plain env vars. They need a manager, rotation and no copy in images.

## Current state (checked 2026-11-22)
- `infra/k8s/kairos.yaml:~34` uses `secretRef: kairos-secrets`. `Dockerfile` has no secret. `Settings` reads env only (`config.py:~15`, `env_file='.env'`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'secret' -ri infra Dockerfile | head
grep -n 'env_file' src/kairos/config.py
```

## Goal
K8s manifests use External Secrets (ExternalSecret CRD) or CSI driver with placeholders. `Settings` supports reading secret values from files (`*_FILE` env pattern) so rotation needs no rebuild. CI has a secret scanner (gitleaks) step. A doc lists every secret, owner and rotation period.

## Steps (do them in order)
1. Add `*_file` support in `Settings` for each secret field (Pydantic `secrets_dir` is fine).
2. Add `infra/k8s/external-secrets.yaml` (NEW) with placeholders.
3. Add gitleaks step to CI (`.github/workflows/ci.yml`).
4. Write `docs/07-runbooks/secrets.md` (NEW): inventory, owners, rotation steps.
5. Tests: a secret file value overrides env and is not printed by `repr(Settings())`.

## Do not
- Do not put any real secret in any file.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_secret_files.py -q`: file-based secret overrides env; repr hides secret values.

## Verify
`taskctl verify P1-06` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q gitleaks .github/workflows/ci.yml`

## Done when
- Secret inventory exists.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

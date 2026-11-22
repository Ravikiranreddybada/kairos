---
id: P1-08
title: Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing
priority: P1
phase: 2
source: PDF P1#8; MD §9
status: TODO
depends_on: [E-09, P0-08]
effort: 1.5d
adr: none
allowed:
  - .github/workflows/ci.yml
  - NEW .github/dependabot.yml
  - NEW docs/07-runbooks/vulnerability-policy.md
  - NEW tests/unit/test_supply_chain_config.py
tests:
  - .venv/bin/pytest tests/unit/test_supply_chain_config.py -q
verify:
  - .venv/bin/pytest tests/unit/test_supply_chain_config.py -q
---

# P1-08 - Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: PDF P1#8; MD §9

## Why
No dependency, image or secret scanning.

## Current state (checked 2026-11-22)
- `.github/` has only `workflows/ci.yml`. No `dependabot.yml`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls .github
grep -n 'pip-audit\|trivy\|syft\|cosign' .github/workflows/ci.yml
```

## Goal
CI runs `pip-audit` (fail on known vulnerabilities, with a documented allow-list file), Trivy on the image (fail on HIGH/CRITICAL fixed vulns), generates an SBOM (syft), and signs the image (cosign keyless). `.github/dependabot.yml` covers pip, docker, github-actions and npm (`web/`).

## Steps (do them in order)
1. Create `.github/dependabot.yml` (NEW).
2. Add scanning, SBOM and sign steps to `ci.yml` (sign only on `main`).
3. Add `docs/07-runbooks/vulnerability-policy.md` (NEW): severity SLAs and allow-list rules.
4. Test: parse `ci.yml` and `dependabot.yml` and assert the steps and ecosystems exist.

## Do not
- Do not add an allow-list entry without a reason and an expiry date.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_supply_chain_config.py -q`: ci.yml has pip-audit, trivy, sbom and cosign steps; dependabot has four ecosystems.

## Verify
`taskctl verify P1-08` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Config test passes.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

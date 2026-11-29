---
id: P1-08
title: Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing
priority: P1
phase: 2
source: PDF P1#8; MD §9
status: TODO
depends_on: [E-09, P0-08]
adr: none
files:
  - .github/workflows/ci.yml
  - NEW .github/dependabot.yml
  - NEW docs/07-runbooks/vulnerability-policy.md
---

# P1-08 - Supply-chain security: Dependabot, pip-audit, Trivy, SBOM, signing

> Priority P1 · Phase 2 · Source: PDF P1#8; MD §9  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
No dependency, image or secret scanning.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `.github/` has only `workflows/ci.yml`. No `dependabot.yml`.

## Goal
CI runs `pip-audit` (fail on known vulnerabilities, with a documented allow-list file), Trivy on the image (fail on HIGH/CRITICAL fixed vulns), generates an SBOM (syft), and signs the image (cosign keyless). `.github/dependabot.yml` covers pip, docker, github-actions and npm (`web/`).

## Build steps
1. Create `.github/dependabot.yml` (NEW).
2. Add the pip-audit and SBOM steps to `ci.yml`. Trivy and cosign signing already exist in the `publish` job: extend, do not duplicate.
3. Add `docs/07-runbooks/vulnerability-policy.md` (NEW).

## Constraints
- Do not add an allow-list entry without a reason and an expiry date.

## Done when
- Dependabot, pip-audit, Trivy, SBOM and signing steps are in CI; vulnerability policy written.

## Deferred (not required to finish this task)
- CI config test.
- Triage of scan findings.

## Notes
_Decisions taken, files touched, anything NOT RUN._

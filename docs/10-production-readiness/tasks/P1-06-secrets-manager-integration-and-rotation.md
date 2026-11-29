---
id: P1-06
title: Secrets manager integration and rotation
priority: P1
phase: 2
source: PDF P1#6
status: TODO
depends_on: [P0-08]
adr: none
files:
  - src/kairos/config.py
  - NEW infra/k8s/external-secrets.yaml
  - .github/workflows/ci.yml
  - NEW docs/07-runbooks/secrets.md
---

# P1-06 - Secrets manager integration and rotation

> Priority P1 · Phase 2 · Source: PDF P1#6  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Secrets come from `.env` and plain env vars. They need a manager, rotation and no copy in images.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `infra/k8s/kairos.yaml:~34` uses `secretRef: kairos-secrets`. `Dockerfile` has no secret. `Settings` reads env only (`config.py:~15`, `env_file='.env'`).

## Goal
K8s manifests use External Secrets (ExternalSecret CRD) or CSI driver with placeholders. `Settings` supports reading secret values from files (`*_FILE` env pattern) so rotation needs no rebuild. CI has a secret scanner (gitleaks) step. A doc lists every secret, owner and rotation period.

## Build steps
1. Add `*_file` support in `Settings` for each secret field (Pydantic `secrets_dir` is fine).
2. Add `infra/k8s/external-secrets.yaml` (NEW) with placeholders.
3. Add gitleaks step to CI (`.github/workflows/ci.yml`).
4. Write `docs/07-runbooks/secrets.md` (NEW): inventory, owners, rotation steps.

## Constraints
- Do not put any real secret in any file.

## Done when
- `*_FILE` secrets supported; ExternalSecret manifest and secret inventory written.

## Deferred (not required to finish this task)
- Settings tests.
- Creating a real secrets manager and rotating secrets.

## Notes
_Decisions taken, files touched, anything NOT RUN._

---
id: P1-07
title: Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs)
priority: P1
phase: 2
source: PDF P1#7
status: DONE
depends_on: [P0-08, P0-10]
adr: none
files:
  - infra/k8s/kairos.yaml
  - NEW infra/k8s/network-policy.yaml
---

# P1-07 - Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs)

> Priority P1 · Phase 2 · Source: PDF P1#7  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
The manifest has no disruption budget, spreading rules or network policy. It uses `:latest`.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `infra/k8s/kairos.yaml:~24` has `securityContext: {runAsNonRoot: true, runAsUser: 10001}` only at pod level. No `readOnlyRootFilesystem`, no `capabilities.drop`, no PDB, no `topologySpreadConstraints`, no NetworkPolicy, `image: ...:latest` (fixed in P0-08).

## Goal
Add: PodDisruptionBudget (`minAvailable: 1`), `topologySpreadConstraints` (zone/host), default-deny NetworkPolicy + allow rules (ingress from the ingress controller, egress to Postgres, Redis, S3, DNS and the LLM API), `readOnlyRootFilesystem: true` with an `emptyDir` for `/tmp`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`, resource limits on the CronJob.

## Build steps
1. Edit `infra/k8s/kairos.yaml` and add `infra/k8s/network-policy.yaml` (NEW).

## Constraints
- Do not break `/data` mounts needed in default mode; document the switch to external state.

## Done when
- Hardening rules are in the manifests.

## Deferred (not required to finish this task)
- Manifest test.
- Applying to a real cluster.

## Notes
_Decisions taken, files touched, anything NOT RUN._

---
id: P1-07
title: Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs)
priority: P1
phase: 2
source: PDF P1#7
status: TODO
depends_on: [P0-08, P0-10]
effort: 1.5d
adr: none
allowed:
  - infra/k8s/kairos.yaml
  - NEW infra/k8s/network-policy.yaml
  - NEW tests/unit/test_k8s_hardening.py
tests:
  - .venv/bin/pytest tests/unit/test_k8s_hardening.py -q
verify:
  - .venv/bin/pytest tests/unit/test_k8s_hardening.py -q
---

# P1-07 - Kubernetes hardening (PDB, anti-affinity, NetworkPolicy, digests, read-only rootfs)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: PDF P1#7

## Why
The manifest has no disruption budget, spreading rules or network policy. It uses `:latest`.

## Current state (checked 2026-11-22)
- `infra/k8s/kairos.yaml:~24` has `securityContext: {runAsNonRoot: true, runAsUser: 10001}` only at pod level. No `readOnlyRootFilesystem`, no `capabilities.drop`, no PDB, no `topologySpreadConstraints`, no NetworkPolicy, `image: ...:latest` (fixed in P0-08).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'securityContext\|PodDisruption\|NetworkPolicy\|affinity\|topologySpread' infra/k8s/kairos.yaml
```

## Goal
Add: PodDisruptionBudget (`minAvailable: 1`), `topologySpreadConstraints` (zone/host), default-deny NetworkPolicy + allow rules (ingress from the ingress controller, egress to Postgres, Redis, S3, DNS and the LLM API), `readOnlyRootFilesystem: true` with an `emptyDir` for `/tmp`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`, resource limits on the CronJob.

## Steps (do them in order)
1. Edit `infra/k8s/kairos.yaml` and add `infra/k8s/network-policy.yaml` (NEW).
2. Test file parses every document and asserts each rule above exists on the Deployment and CronJob.

## Do not
- Do not break `/data` mounts needed in default mode; document the switch to external state.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_k8s_hardening.py -q`: PDB, spread, NetworkPolicy, readOnlyRootFilesystem, drop ALL, seccomp, limits on both workloads.

## Verify
`taskctl verify P1-07` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Hardening test passes.
- Evidence pasted. Say clearly that no cluster run was done.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

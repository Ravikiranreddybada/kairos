---
id: P1-11
title: Graceful shutdown; readiness vs liveness split
priority: P1
phase: 2
source: PDF P1#11
status: TODO
depends_on: [P0-04]
effort: 1.5d
adr: none
allowed:
  - src/kairos/api/main.py
  - src/kairos/config.py
  - infra/k8s/kairos.yaml
  - NEW tests/integration/test_graceful_shutdown.py
tests:
  - .venv/bin/pytest tests/integration/test_graceful_shutdown.py -q
verify:
  - .venv/bin/pytest tests/integration/test_graceful_shutdown.py -q
  - grep -q 'terminationGracePeriodSeconds' infra/k8s/kairos.yaml
---

# P1-11 - Graceful shutdown; readiness vs liveness split

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: PDF P1#11

## Why
On SIGTERM, in-flight chats and training can be cut. `/healthz` and `/readyz` exist but readiness does not reflect draining.

## Current state (checked 2026-11-22)
- `api/main.py:102-117` `/healthz` always ok; `/readyz` checks only a champion exists. `lifespan` (`:50`) has no shutdown logic. K8s probes at `infra/k8s/kairos.yaml:~40-41`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 100,118p src/kairos/api/main.py
```

## Goal
On SIGTERM: readiness returns 503 immediately, new requests get 503 with `Retry-After`, in-flight requests finish up to `Settings.shutdown_grace_s`, SSE streams end with a final `event: shutdown`, a running training is left to its job (not killed by the API). `terminationGracePeriodSeconds` and a `preStop` sleep are set in the manifest.

## Steps (do them in order)
1. Add a `draining` flag in `app.state` set by lifespan shutdown.
2. Track in-flight count with middleware; wait until zero or timeout.
3. Update `/readyz`. Update the manifest.
4. Tests: start a slow request, trigger shutdown, assert it completes and new requests are refused.

## Do not
- Do not make `/healthz` depend on external services.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_graceful_shutdown.py -q`: slow request finishes during drain; readiness 503; new requests refused.

## Verify
`taskctl verify P1-11` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'terminationGracePeriodSeconds' infra/k8s/kairos.yaml`

## Done when
- Drain test passes.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

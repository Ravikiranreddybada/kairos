---
id: P3-08
title: Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency
priority: P3
phase: 4
source: PDF P3#8
status: TODO
depends_on: [P0-09, P0-15, P1-05, P1-08]
effort: 2w
adr: none
allowed:
  - NEW docs/11-compliance/controls.md
  - NEW src/kairos/ops/audit_export.py
  - src/kairos/cli.py
  - src/kairos/config.py
  - NEW tests/unit/test_audit_export.py
  - NEW tests/unit/test_controls_links.py
tests:
  - .venv/bin/pytest tests/unit/test_audit_export.py -q
  - .venv/bin/pytest tests/unit/test_controls_links.py -q
verify:
  - .venv/bin/pytest tests/unit/test_audit_export.py -q
  - .venv/bin/pytest tests/unit/test_controls_links.py -q
---

# P3-08 - Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 2w · Audit source: PDF P3#8

## Why
Enterprise buyers ask for evidence.

## Current state (checked 2026-11-22)
- Audit chain exists (`ledger.verify_chain`). Controls are not mapped anywhere.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls docs/03-system-design | head -20
```

## Goal
A control matrix (`docs/11-compliance/controls.md`, NEW) mapping each SOC 2 criterion and ISO 27001 Annex A control to the code, config or runbook that implements it, with a test or command as evidence. Audit export (`kairos audit-export --from --to`) with signed manifest. Data-residency setting (region per tenant) documented and enforced for storage config.

## Steps (do them in order)
1. Build the matrix from real artefacts (link files that exist).
2. Implement the audit export + signature check.
3. Add a test that every file linked from the matrix exists.

## Do not
- Do not claim certification. Say 'readiness'.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_audit_export.py -q`: export + signature verifies; tampering detected.
- `.venv/bin/pytest tests/unit/test_controls_links.py -q`: every path linked in controls.md exists.

## Verify
`taskctl verify P3-08` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

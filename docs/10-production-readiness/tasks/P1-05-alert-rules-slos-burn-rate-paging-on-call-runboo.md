---
id: P1-05
title: Alert rules, SLOs, burn-rate paging, on-call runbooks
priority: P1
phase: 2
source: PDF P1#5; MD §7
status: TODO
depends_on: [P1-04, E-10]
effort: 2d
adr: none
allowed:
  - NEW infra/alerts.yml
  - infra/prometheus.yml
  - docs/07-runbooks/incident-playbook.md
  - src/kairos/observability.py
  - src/kairos/api/main.py
  - NEW tests/unit/test_alert_rules.py
tests:
  - .venv/bin/pytest tests/unit/test_alert_rules.py -q
verify:
  - .venv/bin/pytest tests/unit/test_alert_rules.py -q
  - grep -q 'rule_files' infra/prometheus.yml
---

# P1-05 - Alert rules, SLOs, burn-rate paging, on-call runbooks

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 2d · Audit source: PDF P1#5; MD §7

## Why
Metrics exist but nothing pages a human. SLO targets are in `docs/02-requirements/non-functional-slos.md` but not enforced.

## Current state (checked 2026-11-22)
- `infra/prometheus.yml` and `infra/grafana/` exist. No `alerts.yml`.
- SLO text: `docs/02-requirements/non-functional-slos.md`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls infra infra/grafana
sed -n 1,60p docs/02-requirements/non-functional-slos.md
```

## Goal
`infra/alerts.yml` (NEW) with multi-window burn-rate alerts for availability and latency, plus alerts for: 5xx rate, LLM breaker open, ledger chain broken, drift, queue saturation, backup age. Each alert has a runbook link. Prometheus loads the file. A test validates the rules with `promtool` if present or with a YAML schema check.

## Steps (do them in order)
1. Write the rules and annotate with `runbook_url` pointing to anchors in `docs/07-runbooks/incident-playbook.md`.
2. Add runbook sections for each alert (symptom, check, fix, escalate).
3. Add `rule_files` to `infra/prometheus.yml`.
4. Add a metric for chain verification (`ledger_chain_valid` gauge, set by a periodic verifier).

## Do not
- Do not page on every error; use burn rate.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_alert_rules.py -q`: every alert has expr, for, severity and a runbook_url whose anchor exists in the playbook.

## Verify
`taskctl verify P1-05` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'rule_files' infra/prometheus.yml`

## Done when
- Each alert maps to a runbook section.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

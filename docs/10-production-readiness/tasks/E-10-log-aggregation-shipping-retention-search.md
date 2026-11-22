---
id: E-10
title: Log aggregation (shipping, retention, search)
priority: P1
phase: 2
source: MD §7, §10 (extra)
status: TODO
depends_on: []
effort: 1.5d
adr: none
allowed:
  - docker-compose.yml
  - NEW infra/loki.yml
  - NEW infra/promtail.yml
  - infra/grafana/datasources/*.yml
  - NEW infra/k8s/logging.yaml
  - NEW docs/07-runbooks/logging.md
  - NEW tests/unit/test_log_format.py
tests:
  - .venv/bin/pytest tests/unit/test_log_format.py -q
verify:
  - .venv/bin/pytest tests/unit/test_log_format.py -q
  - .venv/bin/python -c "import yaml;yaml.safe_load(open('docker-compose.yml'))"
  - grep -qi loki docker-compose.yml
---

# E-10 - Log aggregation (shipping, retention, search)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: MD §7, §10 (extra)

## Why
Structured logs go to stderr and are lost with the pod.

## Current state (checked 2026-11-22)
- `observability.configure_logging` writes JSON to stderr (`CLAUDE.md` gotcha). `docker-compose.yml` has Prometheus and Grafana but no log store.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'def configure_logging' -A15 src/kairos/observability.py
grep -n 'services:' -A3 docker-compose.yml
```

## Goal
Compose and K8s examples ship logs (Promtail+Loki or Fluent Bit) with a Grafana datasource and a saved log query by `trace_id`. Retention and PII rules documented. Log lines carry `tenant_id` (after P0-15) and never raw keys.

## Steps (do them in order)
1. Add Loki + Promtail to `docker-compose.yml` and a Grafana datasource under `infra/grafana/datasources/`.
2. Add `infra/k8s/logging.yaml` (NEW) (DaemonSet example).
3. Write `docs/07-runbooks/logging.md` (NEW).
4. Test: log output is valid JSON with `trace_id`, `level`, `ts`; no field named like a key.

## Do not
- Do not log request bodies.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_log_format.py -q`: JSON shape and no secret-like fields.

## Verify
`taskctl verify E-10` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/python -c "import yaml;yaml.safe_load(open('docker-compose.yml'))"`, `grep -qi loki docker-compose.yml`

## Done when
- Compose has a log store.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

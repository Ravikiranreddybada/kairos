---
id: P0-10
title: TLS ingress, cert-manager, HSTS
priority: P0
phase: 1
source: PDF P0#10
status: DONE
depends_on: []
effort: 1d
adr: none
allowed:
  - NEW infra/k8s/ingress.yaml
  - src/kairos/api/main.py
  - NEW tests/unit/test_tls_config.py
tests:
  - .venv/bin/pytest tests/unit/test_tls_config.py -q
verify:
  - .venv/bin/pytest tests/unit/test_tls_config.py -q
  - .venv/bin/python -c "import yaml;k={d['kind'] for d in yaml.safe_load_all(open('infra/k8s/ingress.yaml')) if d};assert {'Ingress','Certificate','ClusterIssuer'}<=k"
---

# P0-10 - TLS ingress, cert-manager, HSTS

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 1d · Audit source: PDF P0#10

## Why
`infra/k8s/kairos.yaml` has a Service on port 80 and no Ingress or certificate.

## Current state (checked 2026-11-22)
- `infra/k8s/kairos.yaml` ends with a `Service` (port 80 -> 8000). No `Ingress`, no `Certificate`.
- `api/main.py` has no HSTS or security headers.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'kind:' infra/k8s/kairos.yaml
grep -n 'Strict-Transport\|add_middleware' src/kairos/api/main.py
```

## Goal
A new manifest `infra/k8s/ingress.yaml` with Ingress (TLS), a cert-manager `ClusterIssuer` + `Certificate`, HTTP->HTTPS redirect. The API adds security headers (HSTS, `X-Content-Type-Options`, `Referrer-Policy`) when `env == 'prod'`.

## Steps (do them in order)
1. Create `infra/k8s/ingress.yaml` with `Ingress` (class nginx, `ssl-redirect: true`, host placeholder `kairos.example.com`), `ClusterIssuer` (letsencrypt) and `Certificate`.
2. Add a small ASGI middleware in `api/main.py`: in prod add `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
3. Test: TestClient in prod settings sees the headers; dev does not need them.
4. Test: YAML parses and contains an Ingress with `tls`, a Certificate and a ClusterIssuer.

## Do not
- Do not put real domain names or secrets in the manifest.
- Do not disable HTTP health probes used inside the cluster.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_tls_config.py -q`: manifest parses with Ingress+tls+Certificate+ClusterIssuer; prod responses carry HSTS.

## Verify
`taskctl verify P0-10` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/python -c "import yaml;k={d['kind'] for d in yaml.safe_load_all(open('infra/k8s/ingress.yaml')) if d};assert {'Ingress','Certificate','ClusterIssuer'}<=k"`

## Done when
- Manifest and header tests pass.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: this commit
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/P0-10.evidence.json
git diff --cached --stat (before adding this evidence):
 docs/10-production-readiness/STATUS.md             |  4 +-
 .../evidence/P0-10.evidence.json                   | 34 +++++++++++++++
 .../evidence/P0-10.red.json                        | 12 ++++++
 .../evidence/P0-10.state.json                      |  5 +++
 .../tasks/P0-10-tls-ingress-cert-manager-hsts.md   |  2 +-
 infra/k8s/ingress.yaml                             | 50 ++++++++++++++++++++++
 src/kairos/api/main.py                             |  4 ++
 tests/unit/test_tls_config.py                      | 39 +++++++++++++++++
 8 files changed, 147 insertions(+), 3 deletions(-)
```

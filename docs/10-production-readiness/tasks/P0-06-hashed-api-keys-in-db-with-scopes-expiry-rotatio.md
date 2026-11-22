---
id: P0-06
title: Hashed API keys in DB with scopes, expiry, rotation; OIDC/JWT for users
priority: P0
phase: 1
source: PDF P0#6, P1#6; MD §5
status: TODO
depends_on: [P0-01, P0-17]
effort: 4d
adr: required: authentication model
allowed:
  - src/kairos/api/security.py
  - NEW src/kairos/api/keystore.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - src/kairos/cli.py
  - pyproject.toml
  - uv.lock
  - .env.example
  - migrations/versions/*.py
  - NEW tests/unit/test_keystore.py
  - NEW tests/unit/test_jwt_auth.py
  - NEW tests/service/test_keystore_pg.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_keystore.py -q
  - .venv/bin/pytest tests/unit/test_jwt_auth.py -q
  - .venv/bin/pytest -m service tests/service/test_keystore_pg.py -q
verify:
  - .venv/bin/pytest tests/unit/test_keystore.py -q
  - .venv/bin/pytest tests/unit/test_jwt_auth.py -q
  - .venv/bin/pytest -m service tests/service/test_keystore_pg.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - ! grep -n 'dev-key\|dev-admin-key' .env.example
---

# P0-06 - Hashed API keys in DB with scopes, expiry, rotation; OIDC/JWT for users

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 4d · Audit source: PDF P0#6, P1#6; MD §5

## Why
API keys are plain strings in env vars. No rotation, no expiry, no scopes, no per-user identity. `.env.example` ships dev keys.

## Current state (checked 2026-11-22)
- `src/kairos/config.py:~76-83` `api_keys`, `admin_api_keys`, `approver_api_keys` are `list[str]`; defaults are dev keys; validator at `:85-91` blocks dev keys when `env=prod`.
- `src/kairos/api/security.py:34-70` compares with `hmac.compare_digest` against all plain keys. Three dependencies: `require_api_key`, `require_admin_key`, `require_approver_key`.
- `.env.example:12-15` holds `dev-key`, `dev-admin-key`. Four-eyes rule: approver is not the proposer (ledger uses `actor`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 34,71p src/kairos/api/security.py
grep -n 'api_keys' src/kairos/config.py
cat .env.example | grep -n KEY
```

## Goal
Keys live as SHA-256/HMAC hashes in a table (`api_keys`: id, hash, prefix, scopes, tenant_id, created_at, expires_at, revoked_at, last_used_at). Scopes: `read`, `admin`, `approve`. Rotation = create new, overlap, revoke old. Env-var keys still work in `dev`/`test` only. A JWT (OIDC) verifier is supported for human users (`sub`, `scope` claims, JWKS URL). Four-eyes uses the verified identity.

## Steps (do them in order)
1. Write ADR for the authentication model. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add migration for `api_keys`. Add `src/kairos/api/keystore.py` (NEW): create (returns the secret once), verify (constant-time on hash), revoke, rotate, touch `last_used_at`.
3. Add `kairos keys create|revoke|rotate|list` CLI commands in `cli.py`. List never prints secrets.
4. Rework `security.py` to resolve an `Principal(id, tenant_id, scopes, subject)`. Keep dependency names. Env-keys path allowed only when `env != 'prod'`.
5. Add JWT verification (`pyjwt[crypto]`, optional `prod` extra): issuer, audience, expiry, JWKS cache. Reject `alg=none`.
6. Tests: expired key is 401; revoked key is 401; wrong scope is 403; secret never stored or logged; rotation overlap works; JWT bad signature/audience/expiry rejected; in prod env-keys are refused.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not log or store a raw key after creation.
- Do not remove the four-eyes check.
- Do not accept `alg=none` or unsigned tokens.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_keystore.py -q`: hash-only storage, expiry, revoke, scopes, rotation overlap.
- `.venv/bin/pytest tests/unit/test_jwt_auth.py -q`: JWT accept/reject matrix with a locally generated key pair.
- `.venv/bin/pytest -m service tests/service/test_keystore_pg.py -q`: keystore on Postgres.

## Verify
`taskctl verify P0-06` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `! grep -n 'dev-key\|dev-admin-key' .env.example`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- No plain key is stored anywhere.
- Rotation and revoke tested.
- `.env.example` has no real or dev secret values (use placeholders).
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```

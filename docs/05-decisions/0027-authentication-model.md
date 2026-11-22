# ADR-0027: Authentication model (hashed API keys with scopes, OIDC/JWT for people)

Status: Accepted · Date: 2026-11-22 · Extends ADR-0021 (four-eyes), ADR-0023 (optional backends)

## Context

API keys were plain strings in env vars (`KAIROS_API_KEYS`, `..._ADMIN_...`, `..._APPROVER_...`).
No expiry, no rotation, no revoke without a redeploy, no per-person identity, and a dev key
was shown in `.env.example`. A leaked env file leaked every key.

## Decision

* **One identity object.** `Principal(id, tenant_id, scopes, subject, source)`. Scopes are
  `read`, `admin`, `approve`. The three FastAPI dependencies keep their names
  (`require_api_key`, `require_admin_key`, `require_approver_key`) and still return the actor
  string, so no route changes. `admin` needs scope `admin`; `approver` needs `approve`;
  every other route needs any scope. The principal is also placed on `request.state.principal`.
* **Keys live as hashes.** Table `api_keys` (migration 0003): `id, prefix, key_hash, scopes,
  tenant_id, subject, created_at, expires_at, revoked_at, last_used_at`. The secret has the form
  `kai_<8 hex prefix>_<256-bit random>`. It is shown once, at creation. The store keeps only
  `sha256(secret)`; verification looks up by prefix and compares hashes with
  `hmac.compare_digest`. A plain SHA-256 is enough because the secret is 256 bits of
  randomness (no dictionary attack); a slow KDF would only add latency to every request.
  `last_used_at` is written at most once per minute per key (no write per request).
* **Rotation = create new, overlap, expire old.** `rotate` mints a replacement with the same
  scopes, tenant and subject, and sets the old key's `expires_at` to now + overlap (never later
  than it already was). `revoke` is immediate.
* **Backends.** `memory` (default; dev, tests) and `postgres` (`KAIROS_KEYSTORE_BACKEND`,
  needs `KAIROS_PG_DSN`). One SQLAlchemy Core implementation serves Postgres and, in unit tests,
  SQLite. Keys are managed with `kairos keys create|list|revoke|rotate`; `list` never prints a
  secret or a hash.
* **Env-var keys are a dev/test convenience.** Outside `env=prod` the old lists still work and
  map to scopes (`api_keys`→read, `admin_api_keys`→read+admin, `approver_api_keys`→read+approve).
  When `env=prod` they are ignored: only the key store and JWT can authenticate.
* **People use OIDC/JWT.** `Authorization: Bearer <jwt>` is verified with PyJWT: signature
  against the issuer's JWKS (cached), `iss`, `aud`, `exp` and `sub` are all required, leeway 30 s.
  Only asymmetric algorithms are accepted (`RS*`, `PS*`, `ES*`, `EdDSA`); `none` and `HS*` are
  rejected by configuration validation and again before key lookup (no algorithm confusion).
  Scopes come from the `scope` claim (space separated) or a list; unknown values are ignored.
  Tenant comes from `tenant_id`. Verification returns `None` on any fault and the API answers 401.
* **Four-eyes uses the verified identity.** The ledger `actor` is `Principal.subject`: the JWT
  `sub`, or the key's `subject` (kept across rotation), or the key id hash for env keys. A person
  cannot approve their own proposal by rotating a key.

## Consequences

* `pyjwt[crypto]` joins the `prod` extra (already in the lock through `mcp`).
* Tenant id is carried but not yet enforced; P0-15 does that.
* `Idempotency-Key` scoping (ADR in P0-13) hashes the `X-API-Key` header. A bearer-only caller
  therefore shares one scope with other bearer callers. Tracked as Q-6 in
  `docs/10-production-readiness/QUESTIONS.md`; the fix is in `api/idempotency.py`, outside this task.
* Scope checks are per route class (read/admin/approve). Finer scopes are a later change.

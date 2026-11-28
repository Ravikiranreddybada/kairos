# ADR-0027: Database API keys and OIDC identities

**Status:** Accepted

## Context

Environment API keys provide no expiry, revocation, rotation, tenant identity, or durable audit
metadata. Human users also need federated identity so decision-ledger actors represent people rather
than shared secrets.

## Decision

Production authenticates machine clients with randomly generated API keys stored in PostgreSQL as
SHA-256 digests. A short prefix narrows lookup candidates; digest comparison remains constant-time.
Records carry tenant, scopes, creation, expiry, revocation, and last-use timestamps. Rotation creates
a replacement and either revokes the old key immediately or gives it a bounded overlap window. The
raw replacement is returned once and is never listed.

Human users authenticate with signed OIDC JWTs. Kairos validates the signature through a cached JWKS,
issuer, audience, expiry, and an explicit RS256/ES256 algorithm allow-list. Both mechanisms resolve
the same principal shape, and authorization checks the `read`, `admin`, or `approve` scope. Decision
events use the verified principal subject for four-eyes enforcement. Plain environment keys remain a
local development and test compatibility path and are refused in production.

## Consequences

- Machine credentials can be scoped, expired, revoked, and rotated without redeploying Kairos.
- Human activity is attributable to an OIDC subject and shares the existing authorization boundary.
- PostgreSQL and identity-provider availability become production authentication dependencies.
- SHA-256 is appropriate because generated keys have high entropy; weak user-chosen secrets are not
  accepted by the key creation interface.

## Alternatives

- Keeping environment keys cannot provide independent lifecycle management or per-tenant metadata.
- Storing reversible secrets would make database compromise immediately disclose live credentials.
- Supporting arbitrary JWT algorithms expands the verification surface without a current need.

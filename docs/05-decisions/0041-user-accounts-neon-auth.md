# ADR-0041: User accounts through Neon Auth

Status: Accepted (2026-12-17)

## Context
Sign-in only accepted a pasted API key or token. People need to create an account, log in, use Google and reset a
password. The database is already on Neon.

## Decision
Use Neon Auth (managed Better Auth, on the Neon production branch). The web app calls it on its own origin
(`/neon-auth/*`: the function `web/api/auth.ts` on Vercel, the dev proxy in Vite) so the session cookie is
first-party. A plain Vercel rewrite is not enough: it adds `X-Forwarded-Host`, which Neon rejects. It sends the 15-minute EdDSA
token as `Authorization: Bearer`; the API verifies it with the existing OIDC settings, and the Vercel proxy forwards
it. The landing page, bundled synthetic walkthrough and account endpoints are public. The walkthrough
reads no live data and can render while the hosted API is asleep. The workspace renders only after FastAPI validates a
session. All browser API requests require an explicit credential. Vercel, Vite and nginx never inject a shared
guest key. The hosted Vercel project defaults to the public Render API origin for production and previews;
`KAIROS_API_URL` can override that destination.

A token without a `scope` claim gets `read`. `plan`, `approve` and `admin` are added only for an email listed in
`KAIROS_OIDC_ADMIN_EMAILS` whose token says `emailVerified` (Google sign-in does). Tokens that carry `scope` behave
as before. Banned accounts are refused.

## Consequences
- Anyone can register. A new account has read access to the sample workspace after signing in. Each account has its own rate-limit bucket, and the
  daily LLM budget remains the spend cap.
- Email sign-ups are not verified, so they never get write access, even with a listed email.
- Google uses Neon's shared development credentials (Neon branding on the consent screen). Before real use, add your
  own Google OAuth client.
- The reset form uses Neon's native password-reset email link. The callback returns to `/?reset=1`. The web app
  holds the token in memory and removes it from the browser address before mounting. The provider enforces
  token expiry and redemption. Production currently uses Neon's shared email sender.
- The Docker/nginx web image has no `/neon-auth` route: there, sign in with a key or token.

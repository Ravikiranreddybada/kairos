# 0040 Application permissions and order tracking

Status accepted.

Anonymous browser traffic uses a public credential with the `read` scope. Private installations accept
an explicitly supplied planner or approver credential, or an OIDC access token with the equivalent
scopes. The browser retains the credential in memory until logout or refresh. The Vercel demo proxy
strips visitor credentials and forwards only read and calculation requests.

Creating proposals, recording outcomes and marking orders placed or received require `plan`.
Approvals and rejections require `approve` and a principal distinct from the proposer.
CSV export creates a file in the browser. A planner records when they place the order externally and
when it arrives. The warehouse inventory feed remains the source of stock balances.

New proposals store the policy inputs used at proposal time. Once demand is recorded for the coverage
window, Kairos replays the same policy with actual average demand, applying the same quantity and
capacity rules. The score is distance from a hindsight policy quantity in units. Older proposals that
lack these inputs are visible and excluded from scoring.

Per-series planning settings use a tenant-scoped table under forced RLS on PostgreSQL and a tenant-local
SQLite database for the single-node backend. Identity-provider onboarding links are deployment
configuration. Account credentials, invitations and password recovery belong to the identity provider.

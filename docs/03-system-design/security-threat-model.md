# Security and threat model (STRIDE + LLM-specific)

Assets: sales/inventory data (commercially sensitive), supplier terms,
API keys, the Claude API key, model artefacts, planner trust.

## Trust boundaries

```mermaid
flowchart LR
  user[Planner / client] -- TLS + API key --> api[API]
  extagent[External agent] -- MCP --> mcp[MCP server]
  api --> agent[Copilot]
  mcp --> tools
  agent --> tools[Tools - read only]
  agent -- HTTPS --> claude[(Claude API)]
  tools --> wh[(Warehouse)]
  vendor[External vendor upload] -. untrusted .-> docs[(Doc corpus)]
  docs --> tools
```

## Threats and controls

| Threat | Vector | Control (built) | Gap / prod plan |
|---|---|---|---|
| **Spoofing** | Stolen/guessed API key | Hashed, scoped, expiring database keys and OIDC in prod (ADR-0027); constant-time compare | Secrets manager and rotation policy (P1-06) |
| **Tampering** | Model artefacts modified | Registry atomic rename; manifest has data fingerprint | Sign artefacts; S3 object lock |
| **Repudiation** | "The bot told me to order 5,000" | Every answer logs trace id, tools, inputs, run_id; hash-chained ledger verified by `kairos ledger-verify` | Immutable audit log store |
| **Information disclosure** | SQL exfiltration of other tables/files | AST guard: allow-list, no file/env functions, LIMIT; SQL runs only on the tenant's own DuckDB file | Fuzzing the guard (E-04) |
| | One tenant reads another's data | Tenant from the principal; one system per tenant; forced Postgres row-level security; non-superuser role enforced (ADR-0029) | Cross-tenant leak tests |
| | Data at rest or in transit | Prod requires Postgres TLS and S3 server-side encryption; [runbook](../07-runbooks/encryption-at-rest.md) | Managed disk encryption and KMS keys are set up outside the app |
| | Browser from another origin | CORS allow-list; no cookies; `*` rejected in prod | |
| | PII in logs/cache | `redact_pii` before logging/memory; docs redacted at index | DLP scan on log sink |
| | System prompt extraction | Input guard; refusal | Prompt contains no secrets by design |
| **DoS** | Expensive agent loops | Step + token budgets; weighted per-key and per-tenant limits (Redis optional); body and header limits; chat concurrency limit; bounded pools; circuit breaker; daily spend cap | Distributed training lock (E-02) |
| | Retried writes | `Idempotency-Key` on every mutating route | Chat is not covered |
| **Loss** | Disk or account failure | PITR, daily encrypted dump, sha256-verified local backup ([runbook](../07-runbooks/backup-restore.md)) | Restore drill on real infrastructure |
| **Elevation of privilege** | Prompt injection → actions | **All tools are read-only**; no write path exists | Write actions only via human-approved workflow (roadmap) |
| **Direct prompt injection** | "Ignore previous instructions…" | Regex guard before any token is spent; eval cases | Add a classifier (fast-tier LLM) as second screen |
| **Indirect prompt injection** | Poisoned vendor document | Sentence stripping, `untrusted` flag, "tool output is data" in system prompt | Provenance tags per document; quarantine queue |
| **Hallucination as a vulnerability** | Invented number drives an order | Numeric grounding verifier + warning; not cached | Human approval for large orders (policy: > 5× weekly demand) |
| **Supply chain** | Malicious dependency | Pinned lower bounds; Docker multi-stage; non-root user | Lockfile with hashes (`uv lock`), SBOM, Trivy in CI |

## Secrets

Only via env (`KAIROS_ANTHROPIC_API_KEY`, `KAIROS_PG_DSN`, S3 keys), from a K8s
Secret in production; `.env` is git-ignored; nothing secret is in the
system prompt, tool descriptions or logs. Rejected configuration is reported without
the values, and `kairos doctor` prints no secrets.

## Data sent to the LLM provider

Questions, compact tool outputs (aggregates, not raw transaction logs) and
policy excerpts. No customer PII exists in the data model. For a client
with residency requirements: route through a regional cloud endpoint
(Bedrock/Vertex) – a client-construction change in `AnthropicClient` only.

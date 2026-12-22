# Portfolio verification

## What the hosted demo runs

```mermaid
flowchart LR
  Main[GitHub main] --> CI[Push CI and dependency audits]
  CI --> Release[Fast-forward production after checks]
  Release --> Web[Vercel web]
  Release --> API[Render FastAPI]
  Web -->|API proxy| API
  Web -->|Account proxy| Auth[Neon Auth]
  API --> DuckDB[(Synthetic serving warehouse)]
  API --> Neon[(Neon ledger and memory)]
  API --> Gemini[Gemini configured on Render]
```

The public walkthrough at `/#/demo` ships a synthetic forecast and the corresponding policy snapshot. It can run
while Render is starting. Its example order lifecycle leaves the hosted ledger untouched. The signed-in
workspace depends on Render. Session validation retries a transient gateway failure once, and the workspace
connection screen links to the walkthrough.

The Kubernetes manifests are a deployment option. The GitHub image pipeline and
the Vercel/Render release path are documented separately in the
[deployment runbook](deployment.md). The
[architecture guide](../03-system-design/architecture.md) includes the tenant
and copilot request flows. The [data-flow guide](../03-system-design/data-model-and-flow.md)
shows how data reach training and serving.

## Account and write checks

Use a disposable workspace for writes. Run self-service onboarding checks on a deployment with
durable workspace storage. A workspace owner can upload and generate forecasts for their tenant.
A workspace administrator must provision distinct planner and approver identities.

| Check | Expected result |
|---|---|
| Guest opens the walkthrough while the workspace API is unavailable | Forecast, reorder recommendation and example order lifecycle still work. No account or workspace API call is made. |
| Guest opens Inventory and a SKU | Sign-in appears before workspace data or navigation. A returning user with a published forecast opens the requested page. |
| Guest calls a workspace read, proposal or chat endpoint | The API returns 401. |
| Create an email account and sign in | The app recognizes the Neon session and offers to create a private workspace. |
| Reload a signed-in page | The application restores the account and reads its scopes from the API. |
| Sign out and reload | The sign-in screen stays signed out. |
| Continue with Google and complete consent | The browser returns to Kairos and the app restores the Neon session. |
| Request a password reset using the test inbox | Open the emailed reset link, choose a new password, sign in with the new password, and verify the old password fails. |
| Planner proposes and tries to approve with the same identity | The proposal is recorded, and self-approval is refused. A distinct approver can approve. |
| Create a workspace and upload a fixture with valid and invalid rows | The workspace starts empty. Valid rows load and invalid rows appear in quarantine. |
| Generate the first forecast | The app opens Forecasts after publication. The store and SKU come from the imported data. |
| Choose Explore sample data and then return to your workspace | The sample dashboard is labeled and has read-only access. Your workspace resumes with its own data. |

To validate the upload flow in a disposable workspace, unzip the five files from the landing page and upload
them together. Run `python scripts/build-demo-upload-sample.py` to refresh the sample before its latest data
falls outside the 120-day ingestion freshness limit. The script requires the installed Kairos environment.

The browser suite covers the account lifecycle with a controlled provider
response and exercises the separate planner and approver workflow with local
workspace keys. Run the checks above on the deployed app to validate Neon,
Google, reset email delivery and live role provisioning.

## Resume wording you can verify

- **Forecasting:** Built rolling-origin demand forecasting with censored stockouts,
  conformal intervals, and promotion gates. The locked synthetic benchmark
  measured WAPE **0.323**, MASE **0.724**, and **83.0%** coverage for 80% intervals.
- **Inventory:** Built a risk-ranked reorder worklist and a two-person approval
  ledger. Exercised 2,000 synthetic SKUs and 56,000 forecast rows with 32 local
  requests at concurrency four. Cite the run and environment if quoting latency.
- **Copilot:** Built a LangGraph copilot with 16 read-only tools and numeric
  grounding. A 42-case offline FakeLLM gate runs in CI. Provider results are
  reported separately in the [delivery record](../12-next-level/DELIVERY.md).
- **Engineering:** Built a React planner workspace, FastAPI/MCP interfaces, and
  optional Postgres/Redis/S3 backends. Separate the hosted demo, CI-verified
  configuration, and optional Kubernetes manifests in any deployment claim.

The [README](../../README.md#quick-start) gives the locked benchmark command.
The nightly job reports a missing Actions credential as a failure. To run it,
set `ANTHROPIC_API_KEY` as a GitHub Actions secret and start the ci workflow
manually. The job charges real model usage and writes an evaluation artifact.

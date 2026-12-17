# December product-readiness work

This report records changes as first made in the local `next-level` checkout. Its table and verification
notes are from that point.

**Since then.** The work was released to `main` and the hosted services (2026-12-15): Render now runs a
Gemini provider with the ledger and chat memory on Neon Postgres (see "Hosted environments" in `CLAUDE.md`),
so the "needs a provider credential and redeploy" note under F02 and the persistence note under F18 are
partly overtaken. Status of the later audit findings N01–N31 is in `AUDIT.md`.

| Finding | Status | Evidence or remaining work |
|---|---|---|
| F01 | Fixed for the audited stock and sales questions | Typed stock and sales tools distinguish on-hand, sales periods, categories and store rankings. Regression questions compare values with the warehouse. |
| F02 | Partial | Offline comparisons, explicit write refusals and store/SKU follow-ups are wired. The real-provider clients remain configurable, and the hosted demo still needs a provider credential and redeploy. |
| F03 | Fixed locally | Read-only API credentials cannot propose orders. The public proxy retains its write allowlist. Browser test checked the API denial through the dev proxy. |
| F04 | Fixed locally | Synthetic builds use the latest completed UTC day. The app always shows the champion's data date and flags stale advice. The hosted data needs a fresh build. |
| F05 | Fixed locally | Browser runs exercised the workspace at 375, 768 and 1440 px, including dark mode at desktop width. |
| F06 | Fixed for the audited routes | The browser tested navigation, keyboard filters, contrast, phone layout and recovery from rate limits and a training-status interruption. A manual screen-reader audit remains. |
| F07 | Fixed | The ledger records approval locally. Shipment and receipt buttons confirm events the planner performed externally. |
| F08 | Fixed locally | Planner and approver sign-in, approval, rejection and outcome controls are wired. The browser exercised separate sign-ins, approval, export, placement, receipt and outcome. PostgreSQL tests reopened the ledger and verified order and planning settings persistence. |
| F09 | Fixed | Worklist answers distinguish class targets when no global service level is supplied. |
| F10 | Fixed locally | The UI, API and copilot share one observational promotion estimate with a confidence interval. Sparse or unidentifiable history reports unavailable. |
| F11 | Partial | The repo's daily drift-check CronJob is wired to the promotion gates. No deployment or long-running scheduler was exercised. |
| F12 | Fixed locally | The explanation identifies the served method and its published rate. LightGBM components show pre-reconciliation feature effects. New stacked runs retain blend weights. |
| F13 | Fixed | Removed the uncalled DC optimization prototype. The working safety-stock pooling analysis is still served. |
| F14 | Fixed for the evaluated configurations | Ran Optuna, N-HiTS, TFT and a held-out WLS/MinT comparison. Kept default settings. |
| F15 | Partial | Redaction matched 26 labelled synthetic cases after adding support for explicitly labelled names and common English street addresses. Live-provider outage testing remains. |
| F16 | Run, FAILED | 2026-12-17, Gemini (`gemini-2.5-flash` strong), paced. Answer correctness, retrieval and numeric grounding 1.00. Below threshold: tool-selection F1 0.72 (0.95), must-contain 0.48 (0.90), security pass 0.82 (1.0), p95 latency 11.0 s (5 s). 4 of 42 cases hit provider 429, so the run is incomplete. The two security cases read as correct refusals made without calling a tool. It found answers with ordinary advice being refused by the output screen (since fixed, checked offline only). The free-tier daily quota ran out afterwards. |
| F17 | Partial | A browser uploaded six CSVs to a blank workspace with custom store and SKU IDs, trained the first champion, opened the worklist and queried stock in Copilot. The UCI sales sample is downloadable. ERP and WMS connectors remain open. |
| F18 | Partial | Self-hosted Compose retains data across restarts, and PostgreSQL migrations were tested locally. The free hosted instance still needs persistent services. |
| F19 | Fixed locally | Added a CI web job and Playwright coverage. The hosted GitHub workflow did not run in this checkout. |
| F20 | Partial | Added product regressions and defensive input tests. Full targeted coverage of every model, anomaly and telemetry feature remains. |
| F21 | Partial | Ran the local HTTP worklist benchmark and defensive generated-input checks. No live penetration, cluster fault or PITR drill was performed. |
| F22 | Partial | Provider calls reserve an estimated upper cost against the daily budget. The public deployment still shares a single demo identity. |
| F23 | Fixed | Split administrative, decision and copilot delivery routes out of the app assembly module. |
| F24 | Fixed locally | Landing and explicit demo entry added. |
| F25 | Partial | Upgraded checkout, setup-python and upload-artifact to Node 24 versions and used Node 24 for web CI. Third-party workflow actions were not audited exhaustively. |
| F26 | Fixed for simulation | Per-SKU comparison estimates holding, order and lost-margin costs on the same simulated paths. Realized customer savings need customer data and outcomes. |
| F27 | Partial | Approved orders export to CSV and track manual placement and receipt. The inventory feed remains authoritative for stock balances. |
| F28 | Fixed locally | Series settings persist lead time, minimum order, pack size, capacity and service level. Null restores inherited defaults. |
| F29 | Partial | Workspace identity-provider enrolment, invitation administration and password-reset links are configurable. No identity provider was provisioned or live account lifecycle exercised. |
| F30 | Partial | The CLI builds and can send an SMTP stockout digest. The digest was rendered locally. SMTP delivery and a live schedule were not run. |
| F31 | Partial | Configurable calendar dates are saved with model metadata. The SKU settings can exclude one expiring batch during its lead time. Full multi-lot expiry tracking remains. |
| F32 | Fixed for a single currency per workspace | Settings control currency labels. The dataset's monetary values must already be denominated in that currency. |
| F33 | Measured | 2,000 SKUs and 56,000 forecast rows. 32 HTTP worklist requests at concurrency four returned successfully. Local p95 was 3.88 s after batching reads and reusing quantiles. |

## Model trials

- Fresh synthetic training used 35,040 rows through 13 December 2026 and promoted LightGBM for regular
  series and ETS for intermittent series. WAPE 32.853%, MASE 0.677 and daily interval coverage 84.32%.
- With 20 Optuna trials on inner folds, the selected tuned model produced 32.631% outer-fold WAPE
  against 32.853% for the default. The roughly 0.67% relative improvement was below the 2% release
  gate. Trials were saved locally without promotion.
- N-HiTS and TFT completed all three CPU folds. On the intermittent segment N-HiTS scored 99.94% WAPE
  and TFT 100.41%, against 103.20% for ETS. The best neural-containing blend had 32.841% overall WAPE.
  The default run had 32.853% WAPE. The comparison used the separate neural environment and was not
  promoted. Regular-segment LightGBM had lower error than either neural candidate.
- WLS scored 34.76% WAPE and MinT 35.30% on the later two folds using only earlier residuals for
  MinT. MinT had lower MASE on this sample. WLS stays the default because WAPE is the promotion metric.
- The redaction sample yielded 14 correctly detected labels, zero false positive labels and two missed
  labels. Precision was 100%, recall 87.5% and 18 of 20 rendered sentences exactly matched. Names and
  street addresses were the misses. A second pass corrected both examples and added six examples,
  including business-text controls. All 26 matched. This measures the synthetic fixture only.

## Public dataset

`web/public/data/uci-online-retail-weekly.csv` aggregates five UK product codes from the Online Retail
workbook. The script excludes cancellations, returns and non-product records, and aggregates positive
gross units to Monday-start weeks. It does not retain customer identifiers. The source contains sales
transactions rather than inventory balances, suppliers or lead times. Use the sample for sales
analysis and supply actual planning inputs before making inventory recommendations.
[Chen, Online Retail, UCI Machine Learning Repository, CC BY 4.0](https://archive.ics.uci.edu/dataset/352/online-retail).

## Operations

`kairos alerts S01` renders the risk digest. Configure `KAIROS_SMTP_HOST`, `KAIROS_SMTP_PORT`,
`KAIROS_SMTP_USER`, `KAIROS_SMTP_PASSWORD_FILE`, `KAIROS_ALERT_FROM` and `KAIROS_ALERT_TO` before
using `--send`. Wire that command into the host scheduler for each desired store.

Use `KAIROS_HOLIDAY_DATES` as a JSON list of ISO dates before training. Each run records its training
calendar and the LightGBM artifact uses those same dates on explanation. Configure `KAIROS_CURRENCY`
to match the uploaded costs and prices.

The offline evaluation and real-provider evaluation share the golden set. To run the latter with
credentials supplied securely, select the provider, configure its current model pricing and a positive
daily budget, and run `kairos eval --gate --require-real`. Real-provider reservations use the configured
rates and estimated token bound. Use provider-side billing controls for a billing ceiling.

## Local verification

- `make check` passed Ruff, mypy, 227 offline tests and the 42-case golden-set gate. Held-out
  forecast tests preserve the stockout masking and leakage checks.
- All 14 service tests passed against disposable PostgreSQL, Redis and MinIO containers. They include
  the new PostgreSQL migrations and close/reopen coverage.
- `npm run build` and `npm test` ran against the local web app. The five browser cases include
  guest authorization, keyboard navigation, mobile layout, separate human roles, CSV export,
  ordering and receipt, the landing page's automated accessibility scan and CSV upload.
- A separate empty workspace loaded 5,840 sales rows and the accompanying master data, inventory and receipts, then trained its first champion and served a reorder worklist with eight SKUs.
- The first baseline evaluation wrote the generated `var/eval_report.json` because the original
  output default ignored `KAIROS_DATA_DIR`. The CLI now defaults to the configured data directory.

## Browser follow-up

- Forecast cards now load up to 24 SKUs per API request. The inventory worklist filters the complete
  store before paging. Store totals and quantities stay consistent across pages.
- The SKU view distinguishes saved policy from service-level previews, and the history chart aligns
  actuals and forecasts on the same date. Both values are readable from the chart with the arrow keys.
- Phone layout, keyboard navigation and contrast were checked after data loaded across Overview,
  Forecasts, Inventory, Decisions, Copilot, SKU detail and Sign in. The browser also covered the
  landing page and authenticated upload. Screenshots were inspected locally. Pixel comparison against
  a versioned baseline was inconclusive because no baseline is available.
- A local Chromium Overview sample at 375 px measured 120 ms LCP, 0.056 cumulative layout shift and
  16 ms for the slowest recorded store-picker interaction. These are lab measurements from one run.
- Empty-workspace onboarding loaded 5,840 sales rows across two stores, plus store, SKU, supplier,
  inventory and receipt CSVs. The new champion served the eight-SKU worklist at `NORTH1`. Copilot read
  a stock snapshot for `DRINK-7` from the imported data.
- The production build passed 14 Chromium cases. Firefox and WebKit passed six cases each for the
  responsive page matrix, keyboard navigation and Copilot. `make check` passed the 233 offline tests
  and the 42-case offline evaluation gate.

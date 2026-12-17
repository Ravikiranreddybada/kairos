# 12 - Flaws and next-level plan

Audit of 2026-12-10: the code, the resume claims and their caveats, the "NOT RUN / PARTIAL" notes in
`10-production-readiness/tasks/`, and the live demo (desktop and mobile screenshots, read-only requests).
This table preserves the original audit findings. See the [delivery report](DELIVERY.md) for current implementation and verification. Session prompts: [BUILD_PROMPT.md](BUILD_PROMPT.md), [AUDIT_PROMPT.md](AUDIT_PROMPT.md). **Seen** = observed directly. **Code** = read in code or notes, not triggered.

Severity: **S1** wrong or unsafe in front of a visitor · **S2** a claim or feature that does not hold up ·
**S3** polish and proof.

## Flaws

| ID | Sev | Flaw | Basis |
|---|---|---|---|
| F01 | S1 | "Total units sold last month by category?" runs `SELECT SUM(units_sold) FROM fact_sales`: all history, no categories. Grounding scores 1.0, because it checks that numbers came from a tool, not that the tool answered the question | Seen |
| F02 | S1 | The live copilot is `FakeLLM` (keyword rules). "Compare SKU001 and SKU002", "And what about S02?" and "Create a purchase order" all get the same fallback text | Seen |
| F03 | S1 | The public Vercel proxy adds an API key to every `/v1` request, and proposal and outcome routes accept that key: any visitor can write to the ledger | Code |
| F04 | S1 | Data ends 30 Sep. On 10 Dec the app says "order today", and the 28-day forecast is entirely in the past. No staleness warning | Seen |
| F05 | S1 | Mobile: Decisions and SKU page headers collapse to one word per line | Seen |
| F06 | S1 | Mobile: Overview says the worklist "is empty or did not load" while it is still loading; copilot suggestion cards are cut off; the Copilot tab is off screen | Seen |
| F07 | S2 | Decisions page says approved orders are "Released to the supplier". Nothing is sent anywhere | Seen |
| F08 | S2 | Nobody can approve in the UI: no sign-in, no approve button. The four-eyes flow cannot be shown, so ledger, lessons and value-add are empty | Seen |
| F09 | S2 | Copilot worklist answer prints "service level None" | Seen |
| F10 | S2 | Promo what-if shows 77% uplift; the causal estimator returns 0% with an interval spanning zero. Two answers to one question | Seen |
| F11 | S2 | 15 of 48 series drift (health "watch"); drift retraining is a manual command | Seen |
| F12 | S2 | SHAP explains the LightGBM view while regular SKUs are served by the stacked blend | Code |
| F13 | S2 | Two-echelon optimiser (`optimise_replenishment`) has no caller | Code |
| F14 | S2 | Neural candidates never installed or trained; Optuna never run to completion; MinT never compared with WLS | Code |
| F15 | S2 | PII redaction has no labelled precision/recall set; real-provider outage path never tested | Code |
| F16 | S2 | No real-model eval has ever run, so quality, cost and latency on Claude are unknown | Code |
| F17 | S2 | Only synthetic data; no ERP/WMS adapter; no upload screen in the UI | Code |
| F18 | S2 | The demo host has no persistent disk and Redis is disabled: ledger, memory and cache reset on restart | Code (Redis: Seen) |
| F19 | S3 | Web app: no tests, no lint, not built in CI | Seen |
| F20 | S3 | No tests for joint anomaly, uplift, stacking, MinT, ABC/XYZ, OIDC, OpenTelemetry | Code |
| F21 | S3 | Kubernetes never applied; no load, penetration or fault testing; PITR never run; SQL guard fuzzing deferred | Code |
| F22 | S3 | All public visitors share one API key, so one rate limit and spend budget | Code |
| F23 | S3 | `api/main.py` is 937 lines with business logic in routes (for example anomalies), against the "delivery is thin" rule | Code |
| F24 | S3 | No landing page: `/` opens the dashboard | Seen |
| F25 | S3 | CI actions run on deprecated Node 20 | Seen |

## Product gaps (added 2026-12-14)

What would stop someone adopting it, beyond the defects above and N01-N31 in [AUDIT.md](AUDIT.md).

| ID | Sev | Gap | Basis | Phase |
|---|---|---|---|---|
| F26 | S2 | No screen shows money or stock saved against a simple reorder rule, so there is no reason to switch | Judgment | 5 |
| F27 | S2 | An approved order never becomes an open order: no tracking to receipt, no effect on stock position | Code | 3 |
| F28 | S2 | Lead times, MOQ, pack sizes, capacity and service level cannot be saved from the UI (data and env settings only) | Code | 3 |
| F29 | S2 | No accounts or user management: no sign-up, invite or password reset (F08 covers demo sign-in only) | Code | 3 |
| F30 | S2 | No notifications (email, Slack or webhook): a planner has to open the app to learn of a risk | Code | 5 |
| F31 | S2 | No shelf life or expiry, and no holiday or event calendar | Code | 4 |
| F32 | S3 | Currency is fixed to USD | Code | 5 |
| F33 | S3 | Only run at 48 series; behaviour at thousands of SKUs is unknown | Code | 6 |

## Progress (2026-12-14, branch `next-level`)

Snapshot from before the 2026-12-15 release to the hosted services; for later state see `DELIVERY.md` and
the N01–N31 status table in `AUDIT.md`.

| ID | State |
|---|---|
| F03 | Part done: public proxy refuses writes. The API still has no read-only key type |
| F04 | Done in code: seeded data ends yesterday and the app warns past 7 days. The hosted demo needs a rebuild |
| F05, N18 | Done: checked at 390 and 1440 px |
| F06 | Part done: chart and Forecasts cards show placeholders while loading. Copilot cards and tab strip not looked at |
| F07, F09 | Done |
| Gemini | Client built and unit tested (ADR-0039). Not run against the live API |

## Build plan

Order: stop being wrong, then become usable, then prove it. Size: S under half a day, M 1-2 days, L 3+.

| Phase | Work | Fixes | Size | Done when |
|---|---|---|---|---|
| 1. Trust | Public key becomes read-only; seed data rolls to today and the UI shows "data as of"; mobile layouts and loading states; honest ledger wording; "service level" text | F03-F07, F09 | M | Visitor writes get 403; no broken mobile page; forecast starts after today |
| 2. Real copilot | Claude behind a daily spend cap, stub as fallback; real-model golden run; question-answers-the-question check; comparisons and follow-ups; typed analytics tool for common group-bys | F01, F02, F16, F22 | L | The audit questions answer correctly; real-model scores recorded |
| 3. Close the loop | Demo sign-in with planner and approver roles; approve/reject/outcome in UI; "draft this order" button from chat (a user click: tools stay read-only); PO export to CSV; persistent Postgres and Redis | F08, F18 | L | Propose, approve, record outcome, see lesson, all in the browser, surviving a restart |
| 4. Honest science | One uplift method with its interval shown; explain the served model; wire the optimiser into the DC view or delete it; scheduled drift retrain; measure neural, tuning and MinT and keep only winners | F10-F14 | L | Each has a recorded comparison or is removed |
| 5. Next level | Landing page; CSV upload with data-quality report; public real dataset (M5 or similar) beside synthetic; daily "what needs attention" brief | F17, F24 | L | A stranger can upload sales and get a reorder list |
| 6. Proof | Web tests and build in CI; tests for untested features; PII set; load test; SQL guard fuzzing; split `main.py`; Node 24 actions | F15, F19-F21, F23, F25 | L | CI covers web and API; load test results written down |

## Decisions needed

1. ~~Anthropic API key~~ Decided 2026-12-14: Gemini key available; Claude stays optional. Gemini client built (ADR-0039), not yet run live. Spend cap still unset.
2. Whether the live demo gets free persistent Postgres and Redis (phase 3). Real cluster deployment is out of scope
   (portfolio project), so that part of F21 stays open.
3. Whether phase 5 comes before phase 4.

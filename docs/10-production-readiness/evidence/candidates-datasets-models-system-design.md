# Candidates: datasets, models, system design

Status: proposal only. Not yet turned into taskctl tasks. Goal: real production
system AND strongest FAANG interview piece at 4 years experience. Pick items
below, then we write them as proper tasks (ADR + allowed files + verify
commands) like the existing 66.

## 1. Datasets (feed real data through the P0-16 connectors)

Kairos row contract: store_id x sku_id x date, units_sold, price, on_promo,
stockout. Hierarchy comes from dim_sku.category / dim_store.region.

| Dataset | Good for | Gap | License |
|---|---|---|---|
| **M5 (Walmart, Kaggle)** | True hierarchy (item->dept->cat->store->state), heavy intermittent demand | No stockout flag — zeros are not censored demand, must be marked `stockout=false` and documented, never faked | Kaggle rules, no commercial reuse |
| **Favorita Grocery (Kaggle)** | Clean promo flag, store open/closed as a real censoring proxy | No price column, needs external join | Kaggle rules |
| **Online Retail II (UCI)** | Clean qty/price map, genuinely intermittent | Weak hierarchy, no promo/stockout | CC BY 4.0 — the one you can show in a live demo with no license asterisk |
| **Rossmann Store Sales (Kaggle)** | Real promo flags, honest Open=0 closure flag | Store-level only, no SKU, no hierarchy | Kaggle rules |
| Dunnhumby Complete Journey | Promo uplift (P3-03) stretch | Registration-gated | ambiguous, secondary pick |

Pick: **M5 + Favorita together** (hierarchy + promo + a censoring proxy).
Online Retail II as the one you demo live without a license caveat.

Lead-time gap: no public dataset ships supplier PO/receipt timestamps.
Synthesize `fact_receipts` per supplier from a Gamma distribution (3-21 days,
CV 0.2-0.5), seeded, tagged `source='synthetic'` — never `'estimated'`. This
is P2-07's job already; just be explicit about it.

## 2. Model candidates (not yet shipped — cross-checked against models.py)

**Forecasting**
- N-HiTS/N-BEATS (neuralforecast) — global deep model, same slot as
  LightGBMGlobal, catches nonlinear cross-series seasonality. New optional
  extra, torch, lazy-imported like foundation.py.
- TFT — only candidate with native quantile output + attention over known
  covariates (promo/price). Heaviest cost, GPU-leaning, CPU-serving
  tradeoff is itself a good interview story.
- Stacked ensemble (P3-01 already scoping this) — meta-learner blending
  ETS+TSB+LightGBM+Chronos, weights learned on inner CV folds only. No new
  heavy dep. Best leakage-trap talking point.
- Optuna tuning (P2-01) — rolling-origin CV, not k-fold, so it can't peek
  at future folds.

**Inventory / policy**
- MinT hierarchical reconciliation (P2-02) — covariance-weighted, fixes the
  bias naive bottom-up summation has.
- Empirical lead-time distribution (P2-07) — replace Normal assumption with
  fitted gamma/log-normal from supplier history.
- ABC/XYZ-differentiated service levels (P2-08) — already have
  segmentation.py, just wire it to policy's service_level input.
- Order constraints as a small LP (P2-09) — pack size/MOQ/capacity via
  scipy.optimize, not a new solver. P3-04 multi-echelon stays scoped to "LP
  on the existing Monte-Carlo twin," not a new simulation engine.

**Anomaly / causal**
- Robust Mahalanobis joint detector (P3-02) — multivariate residual vector
  (demand, price, promo, on-hand ratio), MCD-estimated covariance. Keeps
  the no-black-box principle that the current detector already states.
- Double ML / log-log elasticity (P3-03) — separates promo/price uplift
  from baseline with CIs; must state the no-unobserved-confounders
  assumption, never claim bare causality.
- Decision-ledger feedback loop (P3-05) — label source for a future
  order/no-order classifier. Must be an offline batch job reading the
  ledger, never a tool that writes it (invariant 4).

None of these need torch at module top level outside the existing
foundation.py pattern. All go through registry.evaluate_gates. MinT and
uplift modelling each need a new ADR.

## 3. System design gaps (not already a TODO on the 66-task board)

Ranked by interview + production leverage:

1. **Model-plane multi-tenancy.** P0-15 adds tenant_id + RLS on rows, but
   there's one global champion model. Pooled training leaks tenant B's
   promo calendar into tenant A's forecast. Needs a per-tenant/cohort
   champion registry and per-tenant promotion gates. This is the real
   distributed-ML tradeoff (pooling for accuracy/cold-start vs siloing for
   isolation) — lead with this one in interviews.
2. **Per-tenant cost attribution / FinOps.** P0-14 has global budget caps
   only. Add tenant_id on cost metrics, per-tenant $ budgets, cost-per-
   decision. One noisy tenant can eat the margin silently otherwise.
3. **Durable async via transactional outbox.** E-06's event bus is
   in-process — events die on pod crash. Ledger write + outbox row in one
   transaction, relay at-least-once with idempotency. Not Kafka — that's
   gold-plating at current ~1 qps.
4. **Per-tenant concurrency fairness.** P0-15's quotas cap volume, not
   in-flight concurrency. One tenant's slow agent loops can occupy every
   slot in the bounded executor / LLM semaphore (E-01). Needs weighted
   fair-queuing per tenant.
5. **Read-path scaling.** scaling.md names a read replica but nothing
   covers PgBouncer pooling, replica routing, or read-your-writes after a
   decision write. Small task, good interview surface.
6. **Cache stampede protection.** Latent at ~1 qps, becomes real at scale.
   Single-flight / probabilistic early expiration, cheap insurance.

Deliberately deferred (say why, don't build): multi-region DR + streaming
CDC ingestion (weekly/daily cadence doesn't justify it yet); API
gateway/BFF (single client surface, auth/rate-limit already in-app).

## Next step

Tell me which of these you want as real taskctl tasks (new IDs, e.g.
P2-13, P3-09, P3-10) and I'll write them in the existing rigorous format
(ADR requirement, allowed files, verify commands) so they go on the board
next to the other 66.

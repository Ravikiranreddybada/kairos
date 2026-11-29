# Phase 3 - Models and data

Tuning, reconciliation, accuracy tracking, drift retrain, policy depth.

To build: 12. Done before this list: 0. Deferred: 0.

Tasks in the same wave can run in parallel if their files do not overlap. Status lives in [STATUS.md](../STATUS.md).
There is no exit gate: the phase is complete when its tasks are DONE, and later tasks may start before that.

| Wave | Task | Title | ADR | Build first |
|---|---|---|---|---|
| 1 | [P2-01](../tasks/P2-01-hyperparameter-tuning-with-optuna-and-time-serie.md) | Hyperparameter tuning with Optuna and time-series CV inside the gates | yes | - |
| 1 | [P2-02](../tasks/P2-02-hierarchical-reconciliation-with-mint-covariance.md) | Hierarchical reconciliation with MinT (covariance-based) | - | - |
| 1 | [P2-04](../tasks/P2-04-forecast-accuracy-in-production-log-served-forec.md) | Forecast accuracy in production (log served forecasts, realised WAPE) | - | P0-15 |
| 1 | [P2-05](../tasks/P2-05-data-versioning-dvc-or-lakefs-so-any-model-is-re.md) | Data versioning (DVC or lakeFS) so any model is reproducible | - | P1-03 |
| 1 | [P2-06](../tasks/P2-06-feature-store-discipline-one-definition-skew-tes.md) | Feature store discipline: one definition, skew test | - | - |
| 1 | [P2-07](../tasks/P2-07-lead-time-variability-from-data-used-in-policy-a.md) | Lead-time variability from data, used in policy and worklist | - | P0-16 |
| 1 | [P2-08](../tasks/P2-08-service-level-differentiation-by-abc-xyz-class.md) | Service-level differentiation by ABC/XYZ class | - | - |
| 1 | [P2-10](../tasks/P2-10-proper-pii-detection-beyond-email-and-phone.md) | Proper PII detection beyond email and phone | - | - |
| 1 | [P2-11](../tasks/P2-11-data-contracts-at-ingest-schema-freshness-volume.md) | Data contracts at ingest: schema, freshness, volume checks that block bad loads | - | P0-16 |
| 1 | [P2-12](../tasks/P2-12-documentation-runbooks-on-call-guide-model-cards.md) | Documentation: runbooks, on-call guide, model cards, data dictionary | - | P1-05 |
| 2 | [P2-03](../tasks/P2-03-drift-triggered-retraining-through-the-gates.md) | Drift-triggered retraining through the gates | - | P1-09, P2-04 |
| 2 | [P2-09](../tasks/P2-09-order-constraints-pack-size-capacity-budget-moq-.md) | Order constraints: pack size, capacity, budget (MOQ exists) | - | P2-08 |

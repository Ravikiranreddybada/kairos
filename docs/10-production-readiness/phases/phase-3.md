# Phase 3 - Weeks 7-12: Mature it: ML depth, accuracy tracking, inventory domain

12 tasks. About 31 engineer-days. Work top to bottom. A task may start only when every dependency is DONE (`taskctl start` checks this).

Run order = dependency wave, then ID. Tasks in the same wave do not depend on each other. One agent should still do ONE task at a time. Two agents may do two tasks of the same wave, but only on separate branches and only if their `allowed` lists do not overlap.

| Wave | Task | Title | Effort | Depends on |
|---|---|---|---|---|
| 1 | [P2-02](../tasks/P2-02-hierarchical-reconciliation-with-mint-covariance.md) | Hierarchical reconciliation with MinT (covariance-based) | 2d | - |
| 1 | [P2-06](../tasks/P2-06-feature-store-discipline-one-definition-skew-tes.md) | Feature store discipline: one definition, skew test | 2d | - |
| 1 | [P2-08](../tasks/P2-08-service-level-differentiation-by-abc-xyz-class.md) | Service-level differentiation by ABC/XYZ class | 2d | - |
| 1 | [P2-10](../tasks/P2-10-proper-pii-detection-beyond-email-and-phone.md) | Proper PII detection beyond email and phone | 2d | - |
| 2 | [P2-09](../tasks/P2-09-order-constraints-pack-size-capacity-budget-moq-.md) | Order constraints: pack size, capacity, budget (MOQ exists) | 3d | P2-08 |
| 3 | [P2-12](../tasks/P2-12-documentation-runbooks-on-call-guide-model-cards.md) | Documentation: runbooks, on-call guide, model cards, data dictionary | 3d | P1-05 |
| 4 | [P2-01](../tasks/P2-01-hyperparameter-tuning-with-optuna-and-time-serie.md) | Hyperparameter tuning with Optuna and time-series CV inside the gates | 4d | P0-02 |
| 4 | [P2-07](../tasks/P2-07-lead-time-variability-from-data-used-in-policy-a.md) | Lead-time variability from data, used in policy and worklist | 3d | P0-16 |
| 4 | [P2-11](../tasks/P2-11-data-contracts-at-ingest-schema-freshness-volume.md) | Data contracts at ingest: schema, freshness, volume checks that block bad loads | 2d | P0-16 |
| 5 | [P2-04](../tasks/P2-04-forecast-accuracy-in-production-log-served-forec.md) | Forecast accuracy in production (log served forecasts, realised WAPE) | 3d | P0-01, P0-15 |
| 5 | [P2-05](../tasks/P2-05-data-versioning-dvc-or-lakefs-so-any-model-is-re.md) | Data versioning (DVC or lakeFS) so any model is reproducible | 2d | P1-03 |
| 6 | [P2-03](../tasks/P2-03-drift-triggered-retraining-through-the-gates.md) | Drift-triggered retraining through the gates | 3d | P1-09, P2-04 |

## Exit gate for phase 3

Do not start the next phase until every box is true. Paste real command output as proof in `HANDOFF.md`.

- [ ] Forecast accuracy is visible per segment (`GET /v1/forecast/accuracy`).
- [ ] A drift-triggered retrain runs unattended and goes through the gates (test + one logged run).
- [ ] `make check` green; `taskctl audit --rerun` passes.

Anything that needs a real cluster or cloud account that you do not have: write `NOT RUN` and the reason. Do not tick the box.

# Phase 4 - Q2 and beyond: Evolve it: strategic items, scoped per customer

8 tasks. About 60 engineer-days. Work top to bottom. A task may start only when every dependency is DONE (`taskctl start` checks this).

Run order = dependency wave, then ID. Tasks in the same wave do not depend on each other. One agent should still do ONE task at a time. Two agents may do two tasks of the same wave, but only on separate branches and only if their `allowed` lists do not overlap.

| Wave | Task | Title | Effort | Depends on |
|---|---|---|---|---|
| 3 | [P3-06](../tasks/P3-06-agent-evaluation-at-scale-nightly-regression-adv.md) | Agent evaluation at scale: nightly regression, adversarial suites, budgets | 1w | P0-07 |
| 5 | [P3-01](../tasks/P3-01-ensemble-and-neural-candidates-tft-n-hits-founda.md) | Ensemble and neural candidates (TFT, N-HiTS, foundation ensembles) | 1w | P2-01 |
| 5 | [P3-04](../tasks/P3-04-stochastic-optimisation-for-multi-echelon-replen.md) | Stochastic optimisation for multi-echelon replenishment | 2w | P2-09, P2-07 |
| 5 | [P3-07](../tasks/P3-07-self-serve-onboarding-tenants-connectors-data-qu.md) | Self-serve onboarding: tenants, connectors, data-quality report | 2w | P0-15, P0-16, P2-11 |
| 5 | [P3-08](../tasks/P3-08-compliance-posture-soc-2-and-iso-27001-readiness.md) | Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency | 2w | P0-09, P0-15, P1-05, P1-08 |
| 6 | [P3-02](../tasks/P3-02-multivariate-anomaly-detection-across-demand-pri.md) | Multivariate anomaly detection across demand, price, promo and supply | 1w | P2-04 |
| 6 | [P3-03](../tasks/P3-03-causal-and-promotion-uplift-modelling.md) | Causal and promotion uplift modelling | 2w | P2-04 |
| 6 | [P3-05](../tasks/P3-05-feedback-loop-learn-from-accepted-and-rejected-r.md) | Feedback loop: learn from accepted and rejected recommendations | 1w | P2-04, E-06 |

## Exit gate for phase 4

Do not start the next phase until every box is true. Paste real command output as proof in `HANDOFF.md`.

- [ ] Each item is scoped per customer demand. Pick the items with the customer; do not build all at once.
- [ ] `make check` green; `taskctl audit --rerun` passes.

Anything that needs a real cluster or cloud account that you do not have: write `NOT RUN` and the reason. Do not tick the box.

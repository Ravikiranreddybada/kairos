# 0036 - Observational promotion uplift estimates

Status: Accepted

## Decision

Kairos reports a log-log OLS price elasticity with weekday and series controls
and HC3 confidence intervals. It labels this as an observational estimate,
not causal proof: unmeasured promotion selection, competitor activity and
weather can confound it. The existing GBM simulation remains available.

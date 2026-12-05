# Model card: demand forecaster

Numbers come from one `kairos train` run (`20261205T113052232406Z`, 2026-12-05) on the synthetic
data of `kairos seed`. They say nothing about real retail data.

## Use

Daily demand per store and SKU, 28 days ahead, with 80% intervals. It feeds safety stock, reorder
point and order quantity. A person approves every order. Not for pricing or for series without history.

## Data

35,040 rows, 4 stores x 12 SKUs, 2024-10-01 to 2026-09-30, fingerprint `8755c308e9a7a747`.
40 of 48 series are smooth, 8 intermittent. Stockout days are censored and never scored.

## Served model

`stacked` for regular series, `lightgbm` for intermittent ones, MinT reconciliation, conformal intervals.

| Metric (backtest) | Value |
|---|---|
| WAPE | 0.324 |
| MASE | 0.725 |
| Bias | -0.010 |
| Interval coverage (nominal 0.80) | 0.830 |

## Candidates (WAPE)

| Model | Regular | Intermittent |
|---|---|---|
| seasonal_naive | 0.528 | 1.097 |
| ets | 0.352 | 0.959 |
| croston_tsb | 0.385 | 0.960 |
| lightgbm | 0.322 | 0.942 |
| ensemble | 0.327 | 0.950 |
| stacked | 0.322 | 0.944 |

## Top LightGBM features (importance share)

Same-weekday mean of 8 weeks 34%, 28-day mean 27%, SKU 11%, zero-demand share 8%, 91-day mean 6%.

## Limits

- Intermittent series are poorly forecast (WAPE near 0.94) and `stacked` and `lightgbm` there carry
  negative bias. Treat their order quantities with caution.
- Promotion effects are observational, not causal (ADR-0036).
- Served inputs outside the training range are logged and counted, not blocked.

## Release and monitoring

Promotion only through the gates (data quality, calibration, beats naive, bias, beats champion with a
Diebold-Mariano test). `kairos drift-check` may start a retrain; the same gates decide.

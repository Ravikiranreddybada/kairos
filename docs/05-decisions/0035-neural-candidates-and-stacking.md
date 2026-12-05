# 0035 - Neural candidates and out-of-fold stacking

Status: Accepted

## Context

Neural forecasters can improve difficult demand series, but are costly optional
dependencies and a stacker can leak if trained on the promotion observations.

## Decision

N-HiTS and TFT are lazy optional candidates. A non-negative ensemble is fitted
only from rolling-origin out-of-fold predictions and competes as another
candidate through the existing calibration, significance and promotion gates.

## Consequences

Default installs remain lightweight and no model receives promotion privilege.
Neural training is slower and must be explicitly enabled.

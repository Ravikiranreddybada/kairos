# 0037 - Seeded SAA multi-echelon optimiser

Status: Retired

## Decision

Use SciPy HiGHS to solve a seeded sample-average linear programme for DC and
store orders under capacity and budget. The prototype had no production callers, and each store constraint could count the same DC units. The product retains the DC pooling analysis. The prototype was removed in the December 2026 product-readiness work.

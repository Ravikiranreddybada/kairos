# 0037 - Seeded SAA multi-echelon optimiser

Status: Accepted

## Decision

Use SciPy HiGHS to solve a seeded sample-average linear programme for DC and
store orders under capacity and budget. It is callable alongside pooling and
does not replace the current replenishment policy without a benchmark.

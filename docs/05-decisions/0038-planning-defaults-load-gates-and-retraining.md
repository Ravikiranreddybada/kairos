# ADR-0038: planning defaults, load gates, snapshots and drift retraining

Status: accepted (2026-12-05)

## Decisions

1. **Service level by ABC/XYZ class.** When the caller and the session give none, the series' class
   picks the target (`Settings.service_level_matrix`). This replaces the fixed 95% default. Classes
   come from sales only. DC pooling uses the highest target among the stores.
2. **Lead time from receipts.** `fact_receipts` gives mean and spread per supplier once there are
   `lead_time_min_samples` rows (8); otherwise master data. Policy output names the source.
3. **Order constraints** are off by default: pack size per SKU, capacity per store (a ceiling on one
   SKU line's inventory position), and a worklist budget funded greedily by stockout cost avoided.
4. **Load contracts are data** (`data/contract_specs/*.yaml`). Freshness (120 days) and volume
   (0.2x to 5x of the median of recent loads) block a whole file; bad rows are still quarantined.
   `--force` skips both, for deliberate backfills.
5. **Snapshots** are content-addressed Parquet files in the model registry. `kairos reproduce`
   retrains from them without promoting or publishing.
6. **Drift retraining** starts a normal train run after K breaching checks, with a cooldown. State is
   `drift_state.json` in the artifact store rather than a job table. Gates decide promotion.

## Consequences

- Answers without a stated service level now differ by SKU.
- The synthetic generator adds receipts, so seeded policy numbers use estimated lead times.
- Range checks run on what-if and explanation features; they log and count, never block.

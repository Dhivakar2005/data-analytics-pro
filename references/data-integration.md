# Data Integration, Relationship Discovery & Drift Monitoring (Modules 14 & 19)

## 1. Relationship Discovery (Module 14)
When multiple tables or Excel sheets are supplied:
1. Identify candidate primary keys per table (`unique_ratio == 1.0`, non-null, non-float).
2. Compare column names (exact and normalized, e.g., `cust_id` vs `customer_id`) and value-set overlap (Jaccard & containment ratios).
3. Classify relationship cardinality before merging:
   - `1:1` (unique on both sides)
   - `1:N` / `N:1` (unique on one side, repeated on the other)
   - `M:N` (non-unique on both sides — **high risk of Cartesian row multiplication!**)

## 2. Join Safeguards
- Never silently execute an `M:N` join without explicit approval.
- Before and after any join, verify:
  - `left_rows`, `right_rows`, `joined_rows`
  - `row_multiplication_factor = joined_rows / max(left_rows, 1)`
  - `unmatched_left_count`, `unmatched_right_count`
  - Key-level aggregation reconciliation (e.g., sum of measure before vs. after join).
- Check union/append compatibility (column alignment, dtype compatibility, schema mismatches) before concatenating periodic files.

## 3. Schema & Data Drift Monitoring (Module 19)
When comparing baseline vs. current snapshots or time periods:
- **Schema drift**: added/removed columns, dtype changes, nullability changes.
- **Category drift**: new unseen categories, disappeared categories.
- **Numeric distribution drift**: Kolmogorov-Smirnov test / Population Stability Index (PSI) / mean-median shift, always reporting sample sizes and noting that small-sample variation is not confirmed drift.
- **Missingness drift**: absolute percentage-point change in null rates.

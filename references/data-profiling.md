# Data Profiling Specification (Module 3)

## 1. Required Profile Metrics
Produce both machine-readable JSON (`profile.json`) and a concise human-readable Markdown summary (`profile_summary.md`):
- **Dataset-level**: row count, column count, memory footprint (bytes & MB), exact duplicate row count & percentage, estimated total missing cells & percentage, sampled vs. full-scan flag.
- **Per-column**:
  - `dtype` and inferred semantic type
  - `non_null_count`, `missing_count`, `missing_pct`
  - `unique_count`, `cardinality_ratio` (`unique_count / non_null_count`)
  - `is_constant` (`unique_count <= 1`), `is_near_constant` (top frequency `>= 98%`)
  - **Numeric columns**: `min`, `max`, `mean`, `median`, `mode`, `std`, `variance`, `q25`, `q75`, `iqr`, `p05`, `p95`, `skewness`, `kurtosis`, `zero_count`, `negative_count`.
  - **Categorical / text columns**: top-K value frequencies (redacted if sensitive), average string length, min/max string length, whitespace-padded count.
  - **Date/Time columns**: `min_date`, `max_date`, `span_days`, inferred granularity/frequency, invalid/unparseable count.

## 2. Large Dataset Handling
- For files exceeding `large_file_threshold_mb` (default 50 MB), use chunked streaming or DuckDB/Polars when available.
- If a metric requires sampling (e.g., exact quantiles on multi-million-row text), disclose the exact sample size and sampling seed.

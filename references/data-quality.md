# Data Quality Assessment & Scoring Methodology (Module 4)

## 1. Diagnostic Quality Score Disclaimer
Any numeric score emitted by this framework is a **Project-Specific Diagnostic Data Quality Score**, NOT a universal industry standard. Always present the underlying metrics, weights, and thresholds alongside the composite score. If required evidence is unavailable (e.g., empty dataset or unread file), return `null` rather than fabricating a score.

## 2. Dimensions & Default Weights
Configurable in `config/default_settings.json`:
1. **Completeness (`0.30`)**: `100 * (1 - total_missing_cells / total_cells)`
2. **Uniqueness (`0.20`)**: `100 * (1 - duplicate_rows / total_rows)` (adjusted if duplicate key violations exist)
3. **Validity & Types (`0.25`)**: `100 * (1 - invalid_or_mixed_type_cells / checked_cells)` (includes unparseable dates, numeric strings failing coercion, negative values in non-negative-expected domains when configured)
4. **Consistency (`0.15`)**: `100 * (1 - format_and_case_inconsistency_rate)` (trailing spaces, mixed casing in low-cardinality categories, schema drift across files)
5. **Timeliness / Temporal Integrity (`0.10`)**: `100 * (1 - temporal_anomaly_rate)` (implausible future dates or reversed start/end dates; set weight proportionally redistributed if dataset has no date columns and disclose)

## 3. Severity & Issue Taxonomy
Every detected issue includes: `issue_id`, `dimension`, `severity` (`critical`, `high`, `medium`, `low`), `column_or_scope`, `affected_count`, `affected_pct`, `evidence`, and `recommended_action`.

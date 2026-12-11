# Data Quality Report: retail_orders_demo

> **Run ID:** `uda-1670b122e9` | **Generated:** `2026-12-11T06:15:13.447242+00:00`
> **Diagnostic Score:** 99.48/100 (excellent) *(Project-specific diagnostic metric; not a universal standard)*

## 1. Original Dataset Condition & Ingestion Findings
Files ingested: 1. Diagnostic rows: 183.

## 2. Diagnostic Quality Score Methodology & Breakdown
Weights: `{"completeness": 0.3, "uniqueness": 0.2, "validity_and_types": 0.25, "consistency": 0.15, "timeliness_or_temporal_integrity": 0.1}`

Dimension Scores: `{"completeness": 99.62, "uniqueness": 98.36, "validity_and_types": 100.0, "consistency": 99.45, "timeliness_or_temporal_integrity": 100.0}`

_Evaluated against detected date/time columns._

## 3. Missing-Value Analysis
Original missing cells: 7 (0.38%).

## 4. Duplicate Record Analysis
Original exact duplicate rows: 3 (1.64%).

## 5. Outlier & Implausible Value Analysis
No numeric IQR outliers flagged.

## 6. Schema, Data Type & Format Consistency Issues
| ID | Severity | Dimension | Column | Affected | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| DQ-001 | **low** | completeness | `revenue` | 5 (2.73%) | 5 missing values (2.73%) |
| DQ-002 | **low** | completeness | `cost` | 2 (1.09%) | 2 missing values (1.09%) |
| DQ-003 | **medium** | uniqueness | `__row__` | 3 (1.64%) | 3 exact duplicate rows (1.64%) |
| DQ-004 | **medium** | consistency | `order_date` | 2 (1.09%) | Mixed date delimiters ('/' in 2, '-' in 181 rows). |
| DQ-005 | **low** | consistency | `region` | 3 (1.64%) | 3 values with leading/trailing whitespace. |
| DQ-006 | **medium** | consistency | `region` | 1 (0.55%) | 1 categorical casing variant collisions (e.g., 'Sales' vs 'sales'). |
| DQ-007 | **medium** | validity_and_types | `revenue` | 178 (97.27%) | Stored as string/object despite 100.0% numeric-like values (0 unparseable). |

## 7. Cleaning Operations & Before/After Comparison
Before/After: `{"rows_before": 183, "rows_after": 180, "rows_removed": 3, "columns_before": 10, "columns_after": 13, "indicator_columns_added": 3, "missing_cells_original_cols_before": 7, "missing_cells_original_cols_after": 7, "duplicate_rows_before": 3, "duplicate_rows_after": 0}`

- **Step 1** (`region` — `text_whitespace_normalization`): Trimmed and normalized whitespace. (rows: 183 -> 183, cells: 3)
- **Step 2** (`order_date` — `standardize_datetime`): Parsed mixed date/time strings to datetime64 (success rate 100.0%). (rows: 183 -> 183, cells: 183)
- **Step 3** (`region` — `categorical_case_standardization`): Merged case-only variants to most frequent canonical label. (rows: 183 -> 183, cells: 3)
- **Step 4** (`revenue` — `coerce_numeric_string`): Parsed numeric/currency strings (success rate 100.0%). (rows: 183 -> 183, cells: 178)
- **Step 5** (`__row__` — `remove_exact_duplicates`): Removed exact full-row duplicates (first occurrence kept). (rows: 183 -> 180, cells: 3)
- **Step 6** (`revenue` — `add_missing_indicator`): Recorded missingness indicator for 5 missing values (2.78%). (rows: 180 -> 180, cells: 5)
- **Step 7** (`cost` — `add_missing_indicator`): Recorded missingness indicator for 2 missing values (1.11%). (rows: 180 -> 180, cells: 2)
- **Step 8** (`revenue` — `flag_iqr_outliers`): Flagged 3 IQR outliers outside [99.245, 345.285] without removing rows. (rows: 180 -> 180, cells: 3)

## 8. Unresolved Issues & Recommended Stewardship Actions
- `revenue`: 5 missing values (2.78%) preserved with 'revenue__was_missing' flag (conservative default).
- `cost`: 2 missing values (1.11%) preserved with 'cost__was_missing' flag (conservative default).
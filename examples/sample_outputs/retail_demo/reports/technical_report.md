# Technical Analytical Report: retail_orders_demo

> **Run ID:** `uda-1670b122e9` | **Mode:** `complete` | **Generated:** `2026-12-11T06:15:13.447242+00:00`

## 1. Objective, Methodology & Runtime Environment
Hybrid Claude + Python execution on Python 3.12.10. Fallbacks: `{"excel_xlsx": "stdlib_ooxml_fallback", "large_data": "pandas_chunked", "static_charts": "pillow_raster_fallback", "statistics_advanced": "scipy_numpy_fallback", "pdf_export": "unavailable"}`.

## 2. Dataset Structure & Data Dictionary
| Column | Dtype | Semantic Type | Missing % | Unique | Safe Sample | Provisional Meaning |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- |
| `order_id` | `str` | text | 0.0% | 180 | ORD-1000, ORD-1001 | Provisional unstructured text field (order id) |
| `customer_id` | `str` | categorical | 0.0% | 60 | CUST-001, CUST-002 | Provisional categorical/grouping dimension (customer id) |
| `customer_email` | `str` | categorical | 0.0% | 60 | [REDACTED - SENSITIVE] | Provisional categorical/grouping dimension (customer email) |
| `order_date` | `str` | datetime_string | 0.0% | 180 | 2025-01-01, 2025-01-03 | Provisional timestamp/date attribute (order date) |
| `region` | `str` | categorical | 0.0% | 5 | North, East | Provisional categorical/grouping dimension (region) |
| `channel` | `str` | categorical | 0.0% | 3 | MobileApp, MobileApp | Provisional categorical/grouping dimension (channel) |
| `units` | `int64` | numeric | 0.0% | 7 | 3, 7 | Provisional numeric measure representing units |
| `revenue` | `str` | numeric_string | 2.73% | 174 | $254.23, $208.99 | Provisional numeric measure representing revenue (probable unit: currency) |
| `cost` | `float64` | numeric | 1.09% | 177 | 126.69, 132.17 | Provisional numeric measure representing cost (probable unit: currency) |
| `is_returned` | `int64` | boolean_numeric | 0.0% | 2 | 0, 0 | Provisional categorical/grouping dimension (is returned) |

## 3. Data Profiling Summary
| Metric | Value | Notes |
| :--- | :--- | :--- |
| Rows (Original -> Cleaned) | **183 -> 180** | 3 duplicates removed |
| Columns (Orig / Added Flags) | **10 / +3** | Memory: 0.026 MB |
| Diagnostic Quality Score | **99.48/100** | Rating: excellent (project-specific) |
| Missing Cells (Original) | **0.38%** | 7 cells |
| units (Mean / Median) | **4.25 / 4.00** | Range: [1.00, 7.00] |

## 4. Data Quality Assessment
Score: **99.48/100 (excellent)**. Dimension scores: `{"completeness": 99.62, "uniqueness": 98.36, "validity_and_types": 100.0, "consistency": 99.45, "timeliness_or_temporal_integrity": 100.0}`.

## 5. Cleaning & Transformation Audit Summary
- **Step 1** (`region` — `text_whitespace_normalization`): Trimmed and normalized whitespace. (rows: 183 -> 183, cells: 3)
- **Step 2** (`order_date` — `standardize_datetime`): Parsed mixed date/time strings to datetime64 (success rate 100.0%). (rows: 183 -> 183, cells: 183)
- **Step 3** (`region` — `categorical_case_standardization`): Merged case-only variants to most frequent canonical label. (rows: 183 -> 183, cells: 3)
- **Step 4** (`revenue` — `coerce_numeric_string`): Parsed numeric/currency strings (success rate 100.0%). (rows: 183 -> 183, cells: 178)
- **Step 5** (`__row__` — `remove_exact_duplicates`): Removed exact full-row duplicates (first occurrence kept). (rows: 183 -> 180, cells: 3)
- **Step 6** (`revenue` — `add_missing_indicator`): Recorded missingness indicator for 5 missing values (2.78%). (rows: 180 -> 180, cells: 5)
- **Step 7** (`cost` — `add_missing_indicator`): Recorded missingness indicator for 2 missing values (1.11%). (rows: 180 -> 180, cells: 2)
- **Step 8** (`revenue` — `flag_iqr_outliers`): Flagged 3 IQR outliers outside [99.245, 345.285] without removing rows. (rows: 180 -> 180, cells: 3)

## 6. Exploratory Data Analysis (EDA)
Notable correlations: 7; grouped comparisons: 12.

## 7. Statistical Analysis & Assumption Checks
- **Kruskal-Wallis H test (non-parametric)** on `units`: stat=1.3841, p=0.709262, FDR p=0.966281, epsilon_squared=0.0
- **Kruskal-Wallis H test (non-parametric)** on `revenue`: stat=77.9555, p=0.000000, FDR p=0.0, epsilon_squared=0.43833652403526424
- **One-way ANOVA** on `cost`: stat=43.2807, p=0.000000, FDR p=0.0, eta_squared=0.4273339252189232
- **Kruskal-Wallis H test (non-parametric)** on `order_date__month`: stat=3.1062, p=0.375539, FDR p=0.762998, epsilon_squared=0.000603406959085211
- **Kruskal-Wallis H test (non-parametric)** on `units`: stat=3.7886, p=0.150421, FDR p=0.451264, epsilon_squared=0.010105244389557585
- **Kruskal-Wallis H test (non-parametric)** on `revenue`: stat=0.6441, p=0.724653, FDR p=0.966281, epsilon_squared=0.0
- **Kruskal-Wallis H test (non-parametric)** on `cost`: stat=1.6246, p=0.443826, FDR p=0.762998, epsilon_squared=0.0
- **Kruskal-Wallis H test (non-parametric)** on `order_date__month`: stat=0.4987, p=0.779315, FDR p=0.966281, epsilon_squared=0.0
- **Mann-Whitney U test (non-parametric)** on `units`: stat=1750.5000, p=0.957726, FDR p=0.966281, rank_biserial_r=-0.0071921749136938384
- **Mann-Whitney U test (non-parametric)** on `revenue`: stat=2033.0000, p=0.115722, FDR p=0.433958, rank_biserial_r=-0.207961972667855
- **Student's independent t-test** on `cost`: stat=1.5973, p=0.111992, FDR p=0.433958, cohens_d=0.37114019582994584
- **Mann-Whitney U test (non-parametric)** on `order_date__month`: stat=1718.5000, p=0.933637, FDR p=0.966281, rank_biserial_r=0.011219792865362455
- **Chi-square test of independence** on `['region', 'channel']`: stat=5.6985, p=0.457799, FDR p=0.762998, cramers_v=0.12581384294079515
- **Chi-square test of independence** on `['region', 'is_returned']`: stat=4.4077, p=0.220670, FDR p=0.551674, cramers_v=0.15648450181354776
- **Chi-square test of independence** on `['channel', 'is_returned']`: stat=0.0686, p=0.966281, FDR p=0.966281, cramers_v=0.019522341740231076

## 8. Advanced Analytics, Modeling & Time-Series
Clustering: `completed`; Anomaly detection: `completed`; Predictive ML: `completed`; Time-Series: `completed`.

## 9. Validation & Reconciliation Results
Validation summary: `{"cleaning_reconciliation_passed": true, "charts_validation_passed": true, "transformation_validation_passed": true}`

## 10. Visualizations & Dashboard Manifest
- **Distribution of units** (`chart_retail_orders_demo_dist_units.png` — renderer: `pillow_raster_fallback`): Distribution shape of units (median 4.00, IQR 3.00).
- **Record Count by region** (`chart_retail_orders_demo_cat_region.png` — renderer: `pillow_raster_fallback`): 'North' is the largest region category with 62 records (34.4%).
- **Mean units by region** (`chart_retail_orders_demo_grp_region_units.png` — renderer: `pillow_raster_fallback`): Highest mean units occurs in South (n=47) (4.40) vs lowest East (n=46) (4.00).
- **units Trend Over Time (order_date)** (`chart_retail_orders_demo_ts_units.png` — renderer: `pillow_raster_fallback`): units moved from 70.00 (2025-01) to 73.00 (2025-12).
- **units vs revenue** (`chart_retail_orders_demo_scatter_units_revenue.png` — renderer: `pillow_raster_fallback`): Observed relationship between units and revenue (r=0.008, n=175).
- **Numeric Correlation Matrix (Pearson r)** (`chart_retail_orders_demo_corr_heatmap.png` — renderer: `pillow_raster_fallback`): Pairwise linear correlations across numeric measures.

## 11. Analysis Coverage Checklist & Limitations
| Module / Stage | Status | Details |
| :--- | :--- | :--- |
| Module 1-2: Ingestion & Understanding | `Completed` | Ingested 1 table(s) cleanly. |
| Module 14: Relationship Discovery & Integration | `Skipped — not applicable` | Single table provided. |
| Module 19: Data Drift & Schema Monitoring | `Skipped — not applicable` | Requires >= 2 snapshots/tables. |
| Module 3 & 15: Profiling & Data Dictionary | `Completed` | Profiled 183 rows × 10 columns. |
| Module 4: Data Quality Assessment | `Completed` | Diagnostic score: 99.48/100 (excellent). |
| Module 5: Advanced Data Cleaning | `Completed` | Applied 8 audited steps; originals untouched. |
| Module 13: Transformation & Feature Engineering | `Completed` | Applied 2 feature transformations. |
| Module 6 & 18: EDA & Automated Insight Discovery | `Completed` | Discovered 10 ranked insights. |
| Module 7: Statistical Analysis | `Completed` | Executed 15 hypothesis tests and 6 correlation tests. |
| Module 8 & 17: Advanced Analytics & Business Modules | `Completed` | Clustering=completed, Predictive=completed. |
| Module 16: Time-Series Analytics | `Completed` | Analyzed 180 periods. |
| Module 9: Visualization Engine | `Completed` | Generated 6 validated PNG charts (pillow_raster_fallback). |
| Module 12 (PDF Export) | `Unavailable — dependency/runtime limitation` | reportlab package not installed; Markdown, HTML, CSV, JSON, and XLSX reports generated instead. |

## 12. Reproducibility & Lineage
Run ID: `uda-1670b122e9`. Input SHA-256 hashes recorded in `lineage_manifest.json`.
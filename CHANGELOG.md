# Changelog

All notable changes to **Data Analytics Pro** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-10

### Added
- **Claude Skill Package:** Specification-compliant `SKILL.md` with YAML frontmatter, 15 modular `references/*.md` guides, `config/` rules, and `templates/*.md` report templates.
- **Ingestion & Understanding (`scripts/inspect_dataset.py`):** Format/signature detection, encoding & delimiter inference, malformed-row tracking, and support for CSV, TSV, XLSX/XLS, Parquet, JSON/nested JSON/NDJSON, XML, HTML tables, TXT/logs, PDF, and DOCX, plus provisional domain inference across 15 domains.
- **Profiling & Data Dictionary (`scripts/profile_dataset.py`):** Comprehensive numeric, categorical, and temporal profiling with privacy-safe PII redaction in generated data dictionaries.
- **Data Quality & Validation (`scripts/validate_data.py`):** 5-dimension Project-Specific Diagnostic Data Quality Score, cleaning row/sum reconciliation, and artifact integrity checks.
- **Safe Cleaning & Feature Engineering (`scripts/clean_dataset.py`, `scripts/transform_data.py`):** Non-destructive cleaning with audit logs, >10% duplicate-drop safeguard, outlier flagging without auto-deletion, and leakage-aware feature engineering.
- **Integration & Drift Monitoring (`scripts/integrate_datasets.py`):** Candidate key & cardinality discovery (`1:1`, `1:N`, `N:1`, `M:N`), M:N join protection, union compatibility checks, and schema/KS-test drift monitoring.
- **Analytics Suite (`scripts/exploratory_analysis.py`, `scripts/statistical_analysis.py`, `scripts/advanced_analysis.py`, `scripts/time_series_analysis.py`):** Purpose-driven EDA, ranked insight discovery, assumption-checked hypothesis tests with BH-FDR adjustment, leakage-guarded Scikit-learn pipelines against Dummy baselines, Pareto/RFM/Cohort analytics, and backtested time-series forecasting.
- **Visualization, Reporting & Lineage (`scripts/generate_charts.py`, `scripts/generate_dashboard.py`, `scripts/generate_report.py`, `scripts/export_results.py`, `scripts/run_analysis.py`):** Validated PNG charts (Matplotlib or Pillow fallback), interactive HTML dashboard, Executive/Technical/Data-Quality reports (Markdown, HTML, optional ReportLab PDF), 9-sheet Excel workbook (OpenPyXL or stdlib OOXML fallback), SHA-256 lineage manifest, and 3 operating modes (`quick`, `complete`, `custom`) with a 7-status coverage checklist.
- **Automated Tests & Demo:** 26 unit and end-to-end tests in `tests/` and a synthetic retail demonstration in `examples/`.

# Data Analytics Pro Architecture

## Hybrid Claude + Python Design

Data Analytics Pro separates **analytical reasoning and narrative synthesis** (handled by Claude using `SKILL.md` and `references/*.md`) from **exact, deterministic computation** (handled by modular Python CLI scripts in `scripts/`).

## Processing Pipeline

```text
Input Files (CSV, TSV, XLSX, XLS, Parquet, JSON, NDJSON, XML, Logs, PDF, DOCX, HTML)
  │
  ▼
1. inspect_dataset.py       (Modules 1 & 2: Format/encoding detection, safe ingestion, schema & domain inference)
  │
  ▼
2. profile_dataset.py       (Modules 3 & 15: Statistical profiling + privacy-safe data dictionary)
  │
  ▼
3. validate_data.py         (Modules 4 & 11: Diagnostic quality scoring + data/pipeline validation)
  │
  ▼
4. clean_dataset.py         (Module 5: Conservative, auditable cleaning; preserves originals)
  │
  ▼
5. transform_data.py        (Module 13: Feature engineering, encoding, reshaping, leakage guards)
  │
  ├──▶ integrate_datasets.py (Modules 14 & 19: Key discovery, join cardinality checks, schema/data drift)
  │
  ▼
6. exploratory_analysis.py  (Modules 6 & 18: Univariate/bivariate/multivariate EDA + insight ranking)
  │
  ├──▶ statistical_analysis.py  (Module 7: Assumption checks, hypothesis tests, CIs, effect sizes, FDR)
  ├──▶ advanced_analysis.py     (Modules 8 & 17: Clustering, anomaly detection, ML with leak guards, RFM/Pareto)
  └──▶ time_series_analysis.py  (Module 16: Frequency/gap checks, decomposition, backtested forecasting)
  │
  ▼
7. generate_charts.py & generate_dashboard.py (Module 9: Validated PNG charts + interactive HTML dashboard)
  │
  ▼
8. generate_report.py & export_results.py (Modules 10, 12, 20: Executive/Technical/DQ reports, XLSX/PDF/HTML/MD/JSON, lineage)
  │
  ▲
  └── run_analysis.py       (End-to-end orchestrator supporting Quick, Complete, and Custom modes + Coverage Checklist)
```

## Runtime Resilience & Fallbacks

`scripts/common.py` probes the active Python environment and selects primary libraries (`openpyxl`, `duckdb`, `polars`, `statsmodels`, `matplotlib`, `seaborn`, `plotly`, `reportlab`) when available, falling back gracefully (with explicit metadata disclosure) to core dependencies (`pandas`, `numpy`, `scipy`, `scikit-learn`, `Pillow`, `Jinja2`, stdlib OOXML).

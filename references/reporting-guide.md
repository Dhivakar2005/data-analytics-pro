# Professional Reporting & Export Guide (Modules 11 & 12)

## 1. Three Core Reports
1. **Executive Report (`executive_report.md` / `.html` / `.pdf`)**: Audience = decision-makers. Concise summary, coverage/confidence disclaimer, KPIs, top ranked insights (7-part format), key charts, prioritized recommendations, and critical limitations.
2. **Technical Analytical Report (`technical_report.md` / `.html` / `.pdf`)**: Audience = analysts/engineers. Methodology, schema & profiling tables, quality methodology, cleaning audit summary, EDA, statistical tests with assumptions/CIs/effect sizes, ML/time-series diagnostics, validation reconciliation, and reproducibility info.
3. **Data-Quality Report (`data_quality_report.md` / `.html` / `.pdf`)**: Audience = data stewards/engineers. Original condition, diagnostic score breakdown, missingness/duplicate/outlier/schema tables, cleaning before-and-after comparison, and unresolved issues.

## 2. Export Formats & Traceability
- Always generate **Markdown, HTML, JSON, CSV, and PNG** (using core/fallback engines).
- Generate **Excel (`.xlsx`)** multi-sheet workbooks via `openpyxl` (or disclosed stdlib OOXML writer fallback).
- Generate **PDF (`.pdf`)** via `reportlab` when installed; if absent, explicitly mark PDF as `Unavailable — dependency/runtime limitation` in the coverage checklist and export manifest.
- Every figure quoted in prose or tables must pass `validate_data.py` report reconciliation against the underlying JSON artifacts.

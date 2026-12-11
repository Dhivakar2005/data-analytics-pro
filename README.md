# Data Analytics Pro

**Data Analytics Pro** is a modular, auditable, hybrid **Claude + Python** Agent Skill that transforms Claude into a structured, end-to-end data analysis assistant. Once installed and enabled, Claude follows the skill's analytical workflows to inspect unfamiliar datasets, assess data quality, clean and transform records safely, conduct exploratory, statistical, time-series, and justified machine-learning analyses, generate validated visualizations and interactive dashboards, and produce professional analytical reports.

> **Core Principle:** Python performs exact, repeatable computation (`pandas`, `numpy`, `scipy`, `scikit-learn`); Claude handles analytical planning, context interpretation, uncertainty framing, and narrative reporting. Language-model estimation is never substituted for programmatic calculations.

---

## Using Data Analytics Pro as a Claude Skill

Data Analytics Pro follows the official Agent Skills / Claude Skills specification (`SKILL.md` with matching parent directory name `data-analytics-pro`). You can use it in **Claude.ai / Claude Desktop** or **Claude Code**.

### Installation

#### Option 1: Install in Claude.ai / Claude Desktop

1. Download or clone this repository.
2. Locate the `data-analytics-pro/` skill folder containing `SKILL.md`, `scripts/`, `references/`, `templates/`, and `config/`.
3. Package the complete `data-analytics-pro/` folder into a `.zip` archive, preserving the folder structure.
4. Open [Claude](https://claude.ai/).
5. Navigate to **Customize → Skills**.
6. Select **Create Skill (+) → Upload a Skill**.
7. Upload the `.zip` archive and enable the **Data Analytics Pro** skill.

> **Prerequisite:** Enable **Code execution and file creation** in Claude settings. Skill availability depends on your Claude plan and workspace permissions.

#### Option 2: Install in Claude Code

1. Clone the repository and enter it:
   ```bash
   git clone YOUR_REPOSITORY_URL
   cd data-analytics-pro
   ```
2. Install the skill for a specific project:
   ```bash
   mkdir -p /path/to/project/.claude/skills
   cp -r . /path/to/project/.claude/skills/data-analytics-pro
   ```
   Or install it globally for your user account:
   ```bash
   mkdir -p ~/.claude/skills
   cp -r . ~/.claude/skills/data-analytics-pro
   ```
   On Windows PowerShell (from the parent folder containing `data-analytics-pro`):
   ```powershell
   New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills" | Out-Null
   Copy-Item -Recurse ".\data-analytics-pro" "$env:USERPROFILE\.claude\skills\data-analytics-pro"
   ```
3. Restart or reopen Claude Code if necessary. Claude Code automatically discovers skills from its configured skill directories.

---

## How to Use the Skill

After installation, enable the skill in Claude.ai or allow Claude Code to discover it. Attach or provide your dataset and describe the analysis you want—Claude will use the skill's instructions and Python modules as appropriate.

### Example 1: Complete Dataset Analysis
> *"Analyze my uploaded dataset completely using Data Analytics Pro. Understand the dataset, profile all columns, assess data quality, clean the data safely, perform EDA and statistical analysis, and generate charts, an interactive dashboard, an Excel workbook, and professional reports."*

### Example 2: Data Quality Assessment
> *"Perform a complete data quality assessment. Identify missing values, duplicate records, invalid values, inconsistent data, unusual distributions, and potential data quality problems. Generate a detailed data quality report."*

### Example 3: Exploratory Data Analysis
> *"Perform exploratory data analysis on my dataset. Analyze important variables, distributions, relationships, correlations, trends, and meaningful patterns. Generate suitable visualizations and explain the findings."*

### Example 4: Machine Learning Analysis
> *"Analyze my dataset for predictive modeling. Identify a suitable target variable, perform necessary preprocessing, check for data leakage, build appropriate baseline models, evaluate performance, and explain the results and limitations."*

### Example 5: Multi-Dataset Analysis
> *"Analyze these multiple datasets. Identify possible join keys, check relationship cardinality, validate compatibility, integrate the datasets safely, and identify useful combined insights."*

### Example 6: Report Generation
> *"Generate a complete analytical deliverable containing: 1. Executive Report, 2. Technical Analysis Report, 3. Data Quality Assessment Report, 4. Interactive HTML Dashboard, 5. Excel Analytical Workbook, and 6. Visualizations and supporting outputs."*

---

## What Will You Get?

Depending on the selected operating mode and dataset, Data Analytics Pro generates:

- **Dataset overview and privacy-safe data dictionary** (observed metadata separated from provisional semantic inferences).
- **Data profiling and quality assessment** (structured JSON + Markdown with a transparent, project-specific diagnostic score).
- **Cleaned datasets and transformation audit logs** (with before/after row reconciliation; originals never overwritten).
- **Exploratory and assumption-checked statistical analysis** (parametric/non-parametric routing, effect sizes, 95% CIs, and Benjamini-Hochberg FDR adjustment).
- **Machine learning and time-series results when justified** (leakage-guarded pipelines vs. dummy baselines; chronological checks and backtested forecasts).
- **Static PNG visualizations and interactive HTML dashboards** (with chart-to-data validation).
- **Executive, Technical, and Data-Quality reports** (Markdown, standalone HTML, and ReportLab PDF when installed).
- **Multi-sheet Excel analytical workbooks** (`.xlsx` via `openpyxl` or disclosed stdlib OOXML fallback).
- **Reproducibility lineage and coverage checklist** (SHA-256 input/output hashes and explicit status for every module).

> **Note:** Actual outputs depend on the dataset, selected operating mode, available Python dependencies, and execution environment. Claude.ai and Claude Code have different execution environments; local CLI execution may be required for some workflows.

---

## Operating Modes & 20 Analytical Modules

| Mode | CLI Flag | Scope |
| :--- | :--- | :--- |
| **Complete Analysis** *(Default)* | `--mode complete` | All applicable modules (1–20), cleaning, transforms, EDA, assumption-checked statistics, justified ML/business analytics, time-series, charts, HTML dashboard, 3 reports, 9-sheet Excel workbook, coverage checklist, and SHA-256 lineage manifest. |
| **Quick Analysis** | `--mode quick` | Ingestion, understanding, profiling, data-quality score, core EDA, initial insights, and static PNG charts without modifying values. |
| **Custom Analysis** | `--mode custom` | Targeted `--columns`, `--target`, `--date-col`, `--value-col`, or `--steps` (`clean`, `transform`, `stats`, `advanced`, `timeseries`) while preserving safety and validation checks. |

| Modules | Capability | Script(s) |
| :--- | :--- | :--- |
| **1–2** | Multi-format ingestion (CSV, TSV, XLSX/XLS, Parquet, JSON/nested/NDJSON, XML, HTML tables, TXT/logs, PDF/DOCX text), encoding/delimiter/signature detection, provisional domain inference | `scripts/inspect_dataset.py` |
| **3 & 15** | Statistical profiling (JSON + Markdown) and privacy-safe Data Dictionary | `scripts/profile_dataset.py` |
| **4 & 11** | 5-dimension Project-Specific Diagnostic Data Quality Score, cleaning reconciliation, invariant & artifact validation | `scripts/validate_data.py` |
| **5** | Conservative, auditable cleaning (never overwrites originals, >10% duplicate-drop safeguard, outlier & missingness flags) | `scripts/clean_dataset.py` |
| **13** | Leakage-aware feature engineering (datetime parts, derived ratios, optional z-scores, binning, one-hot encoding) | `scripts/transform_data.py` |
| **14 & 19** | Candidate key & cardinality discovery (`1:1`, `1:N`, `N:1`, `M:N`), M:N join protection, union checks, schema & KS-test drift monitoring | `scripts/integrate_datasets.py` |
| **6 & 18** | Purpose-driven univariate/bivariate/multivariate/temporal EDA and ranked evidence-based insight discovery | `scripts/exploratory_analysis.py` |
| **7** | Assumption-first hypothesis testing (Shapiro-Wilk/D'Agostino, Levene, Student/Welch t, Mann-Whitney U, ANOVA, Kruskal-Wallis, Chi-square, Fisher exact, effect sizes, 95% CIs, BH-FDR) | `scripts/statistical_analysis.py` |
| **8 & 17** | Justification-gated KMeans clustering, IsolationForest anomaly detection, leakage-guarded Scikit-learn `Pipeline` vs. Dummy baselines, Pareto/ABC, RFM, cohort retention, keyword summaries | `scripts/advanced_analysis.py` |
| **16** | Chronological checks, gap detection, trend slope, ACF, seasonal decomposition, backtested Holt forecasting with 95% prediction intervals | `scripts/time_series_analysis.py` |
| **9** | Validated static PNG charts, optional interactive Plotly HTML, and standalone HTML executive dashboard | `scripts/generate_charts.py`, `scripts/generate_dashboard.py` |
| **10, 12, 20** | 7-part BI insight synthesis, Executive/Technical/Data-Quality reports (MD, HTML, optional ReportLab PDF), 9-sheet Excel workbook, CSVs, coverage checklist, and SHA-256 lineage manifest | `scripts/generate_report.py`, `scripts/export_results.py`, `scripts/run_analysis.py` |

---

## Safety, Privacy & Dependency Resilience

- **Original Data Preservation:** Input files are never overwritten; cleaned outputs are written to a separate output directory.
- **Untrusted Data Boundary:** Dataset cells, comments, logs, and documents are treated as untrusted data (`eval`, macros, and embedded scripts are never executed; formula characters `=`, `+`, `-`, `@` are neutralized in stdlib `.xlsx` exports).
- **PII Redaction:** Columns matching sensitive name or value patterns (email, phone, SSN, credentials, patient/account IDs) are redacted as `[REDACTED - SENSITIVE]` in dictionaries, profiles, and reports.
- **Disclosed Fallbacks:** Core packages (`pandas`, `numpy`, `scipy`, `scikit-learn`, `pyarrow`, `Jinja2`, `PyYAML`, `Pillow`, `charset-normalizer`) run the full pipeline out of the box. Missing optional packages fall back gracefully and are disclosed in output metadata (`stdlib_ooxml_fallback` for `.xlsx` without `openpyxl`, `pillow_raster_fallback` for PNGs without `matplotlib`, `scipy_numpy_fallback` without `statsmodels`, and `Unavailable — dependency/runtime limitation` for PDF without `reportlab`).

---

## Quick Verification & Standalone CLI

```bash
# 1. Inspect Python runtime capabilities and active fallbacks
python scripts/run_analysis.py --check-runtime

# 2. Run all 26 automated unit & end-to-end tests
python -m unittest discover -s tests -p "test_*.py" -v

# 3. Generate the synthetic retail demonstration dataset and run Complete Analysis
python examples/generate_demo_data.py
python scripts/run_analysis.py \
  --input examples/sample_data/retail_orders_demo.csv \
  --output-dir examples/sample_outputs/retail_demo \
  --mode complete \
  --target is_returned
```

---

## Repository Structure

```text
data-analytics-pro/
├── SKILL.md                  # Claude Skill entry point & YAML frontmatter
├── references/               # 15 domain & methodology reference guides
├── scripts/                  # 15 modular CLI scripts + shared common.py
├── templates/                # Executive, Technical, Data-Quality & Excel templates
├── config/                   # default_settings.json & cleaning_rules.json
├── tests/                    # 9 automated test suites (26 tests)
├── examples/                 # Synthetic demo generator, sample CSV & outputs
├── docs/                     # installation.md, usage.md, architecture.md
├── .github/workflows/        # GitHub Actions CI (tests.yml)
├── CHANGELOG.md
├── CONTRIBUTING.md
├── SECURITY.md
├── requirements.txt
├── pyproject.toml
└── LICENSE
```

## Documentation & Governance

- [Installation & Packaging Guide](docs/installation.md)
- [CLI Usage & Module Reference](docs/usage.md)
- [System Architecture](docs/architecture.md)
- [Contributing Guidelines](CONTRIBUTING.md) | [Security Policy](SECURITY.md) | [Changelog](CHANGELOG.md)

## License

MIT — see [LICENSE](LICENSE).

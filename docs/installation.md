# Installation & Packaging Guide

## 1. Prerequisites
- Python **3.10+** (tested on Python 3.12.10)
- Core dependencies: `pandas`, `numpy`, `scipy`, `scikit-learn`, `pyarrow`, `Jinja2`, `PyYAML`, `Pillow`, `charset-normalizer`

## 2. Installing Dependencies

### Core Only (minimum footprint with built-in fallbacks)
```bash
pip install pandas numpy scipy scikit-learn pyarrow Jinja2 PyYAML Pillow charset-normalizer
```

### Full Feature Stack (recommended for Excel styling, DuckDB/Polars, Matplotlib/Seaborn, Statsmodels, ReportLab PDF)
```bash
pip install -r requirements.txt
```
Or via `pyproject.toml`:
```bash
pip install -e ".[full,docs,dev]"
```

## 3. Installing as a Claude Skill
Follow the official Agent Skills / Claude Skills directory convention (`data-analytics-pro/SKILL.md` with matching parent directory name `data-analytics-pro`):

- **Project-scoped skill:** Copy `data-analytics-pro/` to `.claude/skills/data-analytics-pro/`
- **User-global skill:** Copy `data-analytics-pro/` to `~/.claude/skills/data-analytics-pro/`

Verify runtime readiness inside the skill folder:
```bash
python scripts/run_analysis.py --check-runtime
```

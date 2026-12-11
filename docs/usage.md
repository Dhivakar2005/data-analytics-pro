# Usage Guide

## 1. Quick Start (Complete Analysis — Default)
```bash
python scripts/run_analysis.py \
  --input examples/sample_data/retail_orders_demo.csv \
  --output-dir examples/sample_outputs/retail_demo \
  --mode complete
```

## 2. Operating Modes

### Quick Analysis
Fast overview, profile, diagnostic quality score, core EDA, and charts without modifying/cleaning values:
```bash
python scripts/run_analysis.py --input data.csv --output-dir ./out_quick --mode quick
```

### Complete Analysis with Predictive Target
Includes assumption-checked statistics, time-series analysis, clustering, anomaly detection, leakage-guarded ML modeling, HTML dashboard, 3 reports, and Excel workbook:
```bash
python scripts/run_analysis.py --input data.csv --output-dir ./out_full --mode complete --target churned
```

### Custom Analysis
Target specific columns or analytical stages:
```bash
python scripts/run_analysis.py \
  --input data.csv \
  --output-dir ./out_custom \
  --mode custom \
  --columns region revenue order_date \
  --steps clean stats
```

### Multi-Dataset Integration & Drift Comparison
```bash
python scripts/run_analysis.py --input orders.csv customers.csv --output-dir ./out_joined --auto-join
python scripts/run_analysis.py --input jan_snapshot.csv feb_snapshot.csv --output-dir ./out_drift --drift
```

## 3. Running Individual Modules
Every stage can be invoked standalone:
- `python scripts/inspect_dataset.py --input data.xlsx --output-dir ./out`
- `python scripts/profile_dataset.py --input data.csv --output-dir ./out`
- `python scripts/validate_data.py --input data.csv --output-dir ./out`
- `python scripts/clean_dataset.py --input data.csv --output-dir ./out`
- `python scripts/transform_data.py --input data.csv --output-dir ./out --zscores`
- `python scripts/integrate_datasets.py --inputs a.csv b.csv --output-dir ./out --drift`
- `python scripts/exploratory_analysis.py --input data.csv --output-dir ./out`
- `python scripts/statistical_analysis.py --input data.csv --output-dir ./out`
- `python scripts/advanced_analysis.py --input data.csv --output-dir ./out --target churn`
- `python scripts/time_series_analysis.py --input data.csv --output-dir ./out --date-col date --value-col revenue`
- `python scripts/generate_charts.py --input data.csv --output-dir ./out`

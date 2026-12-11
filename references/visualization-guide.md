# Intelligent Visualization Guide (Module 9)

## 1. Chart Selection Matrix
- **Numeric distribution**: Histogram (+ KDE/median marker) or Box plot (for outlier spread).
- **Categorical frequency**: Horizontal bar chart (top N + "Other" bucket when cardinality > 12). Avoid pie/donut charts unless `<= 5` clean part-to-whole categories with non-negative shares summing to 100%.
- **Numeric over time**: Line chart (with gap markers if irregular) or Area chart for cumulative/stacked composition.
- **Numeric vs. Numeric**: Scatter plot with trendline (sample or hexbin/alpha if `n > 5000`).
- **Numeric vs. Categorical**: Grouped box plot or horizontal bar chart of means/medians with sample size annotations `(n=...)`.
- **Multivariate correlations**: Annotated correlation heatmap (`<= 15` numeric variables).
- **Dashboard**: Interactive HTML executive summary combining KPI cards, top charts, and filterable/hoverable Plotly views (when `plotly` is installed).

## 2. Visual Integrity & Validation Rules
- Start bar chart quantity axes at zero (do not truncate bars to exaggerate small differences).
- Always label axes, units (if known), sample sizes (`n`), and chart title/subtitle takeaway.
- **Chart-to-data validation**: Verify that plotted aggregates and counts match the underlying computed analysis tables before finalizing.
- **Renderer disclosure**: Use `matplotlib`/`seaborn` for static PNGs when installed; fall back to the built-in `Pillow` high-DPI chart renderer when `matplotlib` is absent and disclose the renderer in `charts_manifest.json`.

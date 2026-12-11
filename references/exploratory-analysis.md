# Exploratory Data Analysis & Automated Insight Discovery (Modules 6 & 18)

## 1. Purpose-Driven EDA
Select analyses based on variable types, sample size, and user objective rather than dumping every possible pairwise combination:
- **Univariate**: Numeric distribution shape (skewness, quartiles, zero inflation, outliers), categorical top-K frequencies + long-tail share, missingness concentration.
- **Bivariate**:
  - Numeric vs. Numeric: Pearson and Spearman correlations (report both when non-linear or skewed).
  - Numeric vs. Categorical: Group mean, median, IQR, count, and dispersion across top categories.
  - Categorical vs. Categorical: Contingency tables and normalized row/column proportions.
- **Multivariate**: Correlation matrix across numeric measures, multi-factor group breakdowns, collinearity flags (`|r| >= 0.85`).
- **Time-Series Exploration**: Aggregated period totals/means, period-over-period change, rolling averages, gap/irregularity checks.

## 2. Automated Insight Discovery & Ranking (Module 18)
Rank candidate findings by **relevance + statistical/practical strength**, NOT sensational phrasing:
- Check minimum sample size (`n >= 10` per subgroup where applicable) before highlighting a segment difference.
- Apply multiple-testing awareness (note when scanning many pairs increases false-positive risk).
- Require every surfaced insight to carry its exact metric, denominator/sample size, comparison baseline, and plausible alternative explanation.

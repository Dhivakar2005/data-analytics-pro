# Statistical Analysis Standards (Module 7)

## 1. Assumption-First Test Selection
Never run a parametric test blindly:
1. Check sample size (`n`), independence notes, normality (Shapiro-Wilk for `n <= 5000` or D'Agostino-Pearson / skewness check), and variance homogeneity (Levene's test).
2. **Two-group numeric comparison**:
   - Normal & equal variance -> Student's t-test + Cohen's `d`
   - Normal & unequal variance -> Welch's t-test + Hedges' `g` / Cohen's `d`
   - Non-normal or small/ordinal -> Mann-Whitney U test + rank-biserial correlation `r`
3. **Multi-group numeric comparison (3+ groups)**:
   - Assumptions met -> One-way ANOVA + eta-squared ($\eta^2$)
   - Assumptions violated -> Kruskal-Wallis H test + epsilon-squared ($\epsilon^2$)
4. **Categorical association**:
   - Expected cell counts `>= 5` in `>= 80%` of cells -> Chi-square test of independence + Cramér's `V`
   - `2x2` with low expected counts -> Fisher's exact test + odds ratio
5. **Correlation**:
   - Linear & approximately normal -> Pearson `r` with 95% CI
   - Monotonic / skewed / outliers -> Spearman $\rho$ (always check both when skewed)
6. **Multiple testing**: Apply Benjamini-Hochberg FDR or Bonferroni adjustment when running families of tests and report both raw and adjusted p-values.

## 2. Reporting Rules
- **P-value interpretation**: A p-value is the probability of observing a test statistic at least as extreme as the sample result *assuming the null hypothesis is true*. Never describe it as "the probability the null hypothesis is true".
- **Practical vs. statistical significance**: Always pair p-values with effect sizes, confidence intervals, and sample sizes. Large `n` can yield tiny p-values for negligible effects.
- **No causal claims**: Observational tests establish association, not causation.

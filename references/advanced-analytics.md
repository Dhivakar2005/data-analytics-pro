# Advanced Analytics & Machine Learning Standards (Module 8)

## 1. Justification Gate (Do Not Build ML Blindly)
Run supervised or unsupervised ML **only** when justified:
- **Sample volume**: At least `min_rows_for_ml` (default `50`) valid rows after cleaning (prefer `>=200` for complex models).
- **Target availability (supervised)**: Clear, non-constant target variable aligned with the user's objective, with no post-outcome leakage columns.
- **Unsupervised (Clustering / Anomaly Detection)**: At least 2 numeric/encoded features with meaningful variance and a segmentation or anomaly objective.

If not justified, mark `Skipped — not applicable` or `Skipped — insufficient data` and explain why.

## 2. Mandatory Leakage & Evaluation Safeguards
1. **Split before fitting preprocessing**: Perform `train_test_split` (or time-aware split) *before* fitting scalers, imputers, or encoders. Use `sklearn.pipeline.Pipeline` + `ColumnTransformer`.
2. **Identifier exclusion**: Drop ID/hash/UUID/timestamp-leak columns from feature matrices.
3. **Baseline comparison**: Always compare against a `DummyClassifier` (most frequent / stratified) or `DummyRegressor` (mean / median). A model that fails to beat the dummy baseline has zero predictive lift.
4. **Class imbalance**: Check target class balance; report balanced accuracy, F1-macro, ROC-AUC/PR-AUC where appropriate rather than raw accuracy alone.
5. **Reproducibility**: Fix `random_state` (`42` by default) and record CV fold metrics + held-out test metrics.
6. **Honesty**: Never present high training accuracy or a small-sample fit as production-ready reliability.

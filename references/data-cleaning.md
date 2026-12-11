# Advanced Data Cleaning & Safeguards (Module 5)

## 1. Mandatory Non-Negotiable Safeguards
1. **Never overwrite the original dataset.** Write cleaned outputs to a new file (e.g., `cleaned_<name>.parquet` / `.csv`).
2. **Never delete or modify records silently.** Every change must be logged in `cleaning_audit_log.json` with `step`, `column`, `operation`, `reason`, `rows_before`, `rows_after`, `cells_modified`, and `reversible_flag`.
3. **Never auto-drop outliers.** By default, flag outliers with boolean indicator columns (`<col>_is_outlier`) rather than deleting or winsorizing them.
4. **Never apply one imputation method blindly to every column.** Numeric low-skew vs. skewed vs. categorical vs. datetime columns require distinct, justified rules; high-missingness columns (`>30%`) should generally be flagged rather than imputed without user approval.
5. **Separate detected issues from approved corrections.** Report unresolved/ambiguous issues explicitly.
6. **Stop/Ask Thresholds**: If a rule would drop `>10%` of rows or drop a column with `<80%` missingness, hold and request confirmation or require an explicit CLI override flag (`--approve-destructive`).

## 2. Standard Safe Cleaning Pipeline
1. Standardize known null tokens (`"NA"`, `"N/A"`, `"null"`, `""`, etc.) to true `NaN`/`None`.
2. Trim leading/trailing whitespace and collapse repeated internal spaces in string columns.
3. Coerce numeric/currency/boolean string columns only when `>=90%` of non-null values parse cleanly (preserving failed raw values in an audit note or side column if needed).
4. Standardize parseable date columns to ISO-8601 (`YYYY-MM-DD` or timestamp) while recording unparseable entries.
5. Normalize categorical casing/whitespace where exact variants differ only by case/spacing (recording mapping table).
6. Flag (and optionally remove only exact full-row duplicates when configured).
7. Add outlier indicator flags (IQR 1.5x or Z-score > 3.0) without removing records.
8. Emit before/after comparison metrics (`rows_before`, `rows_after`, `missing_before`, `missing_after`, `duplicates_removed`, `columns_modified`).

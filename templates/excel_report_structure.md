# Excel Workbook Report Structure Specification

When exporting the analytical workbook (`analysis_workbook.xlsx`), create the following standardized worksheets:

1. **`Executive_Summary`**: Run metadata, dataset overview, diagnostic quality score, KPIs, and top ranked insights.
2. **`Coverage_Checklist`**: Module-by-module execution status, reason, and analytical impact.
3. **`Data_Dictionary`**: Column name, observed dtype, semantic role, missing %, unique count, redacted sample values, provisional meaning, and validation notes.
4. **`Profile_Stats`**: Numeric and categorical summary metrics per column.
5. **`Data_Quality_Issues`**: Detected issues sorted by severity, dimension, affected counts, and recommendations.
6. **`Cleaning_Audit_Log`**: Step-by-step cleaning actions with before/after row counts and reasons.
7. **`EDA_and_Stats`**: Key correlations, group comparisons, and statistical hypothesis test results.
8. **`Insights_Register`**: Full 7-part structured insights register.
9. **`Validation_Checks`**: Automated reconciliation checks with pass/fail status.

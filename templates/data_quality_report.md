# Data Quality Report: {{ dataset_title }}

> **Run ID:** `{{ run_id }}` | **Generated:** `{{ generated_at }}`
> **Diagnostic Score:** {{ quality_score_display }} *(Project-specific diagnostic metric; not a universal standard)*

## 1. Original Dataset Condition & Ingestion Findings
{{ ingestion_condition_md }}

## 2. Diagnostic Quality Score Methodology & Breakdown
{{ score_breakdown_md }}

## 3. Missing-Value Analysis
{{ missing_analysis_md }}

## 4. Duplicate Record Analysis
{{ duplicate_analysis_md }}

## 5. Outlier & Implausible Value Analysis
{{ outlier_analysis_md }}

## 6. Schema, Data Type & Format Consistency Issues
{{ schema_issues_md }}

## 7. Cleaning Operations & Before/After Comparison
{{ cleaning_comparison_md }}

## 8. Unresolved Issues & Recommended Stewardship Actions
{{ unresolved_issues_md }}

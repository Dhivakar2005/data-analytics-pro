# Executive Analytical Report: {{ dataset_title }}

> **Run ID:** `{{ run_id }}` | **Mode:** `{{ mode }}` | **Generated:** `{{ generated_at }}`
> **Analysis Coverage:** {{ coverage_summary }}

## 1. Executive Summary
{{ executive_summary }}

## 2. Objective, Scope & Dataset Overview
- **Source(s):** {{ sources_summary }}
- **Inferred Domain:** {{ domain_label }} *(provisional inference based on schema)*
- **Dimensions:** {{ rows_original }} rows × {{ cols_original }} columns (cleaned: {{ rows_cleaned }} rows × {{ cols_cleaned }} columns)
- **Diagnostic Data Quality Score:** {{ quality_score_display }}

## 3. Key Performance Indicators & Core Metrics
{{ kpi_table_md }}

## 4. Major Evidence-Based Discoveries
{{ insights_md }}

## 5. Important Trends & Segment Highlights
{{ trends_and_segments_md }}

## 6. Visualizations
{{ charts_md }}

## 7. Prioritized Recommendations
{{ recommendations_md }}

## 8. Key Limitations, Uncertainty & Coverage Notes
{{ limitations_md }}

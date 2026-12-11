"""End-to-End Orchestrator for Data Analytics Pro (Modes: quick, complete, custom; Modules 1-20)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import traceback
import uuid
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from advanced_analysis import run_advanced_analysis
from clean_dataset import clean_dataframe
from common import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SKIPPED_DATA,
    STATUS_SKIPPED_NA,
    STATUS_SKIPPED_REQ,
    STATUS_UNAVAILABLE,
    detect_runtime_capabilities,
    ensure_dir,
    load_settings,
    safe_json_dump,
    sanitize_filename,
    to_json_safe,
    utc_now_iso,
)
from exploratory_analysis import run_eda_dataframe
from export_results import export_tabular_and_excel, write_lineage_manifest
from generate_charts import generate_charts_for_dataframe
from generate_dashboard import build_dashboard
from generate_report import generate_all_reports
from inspect_dataset import inspect_inputs
from integrate_datasets import check_union_compatibility, compare_drift_and_schema, discover_relationships, safe_join_tables
from profile_dataset import profile_dataframe, render_profile_markdown
from statistical_analysis import run_statistical_suite
from time_series_analysis import analyze_time_series
from transform_data import engineer_features
from validate_data import assess_data_quality, validate_exported_artifacts


def build_analysis_plan(
    mode: str,
    inspection_report: dict[str, Any],
    frames: dict[str, pd.DataFrame],
    target_col: str | None = None,
    custom_steps: list[str] | None = None,
    drift_mode: bool = False,
) -> dict[str, Any]:
    """Section 8: Formulate a transparent analytical plan before execution."""
    runtime = inspection_report.get("runtime", {})
    table_names = list(frames.keys())
    primary_name = table_names[0] if table_names else None
    primary_summary = inspection_report.get("tables", {}).get(primary_name, {}) if primary_name else {}

    planned_ops = [
        {"stage": "1-2. Ingestion & Understanding", "planned": True, "reason": "Identify format, encoding, schema, keys, and domain."},
        {"stage": "3 & 15. Profiling & Data Dictionary", "planned": True, "reason": "Compute distributions, missingness, and privacy-safe semantics."},
        {"stage": "4. Data Quality Assessment", "planned": True, "reason": "Score completeness, uniqueness, validity, consistency, and timeliness."},
        {"stage": "5. Safe Data Cleaning", "planned": mode != "quick" or (custom_steps is not None and "clean" in custom_steps), "reason": "Standardize types/whitespace/dates and flag issues without mutating originals."},
        {"stage": "13. Transformation & Feature Engineering", "planned": mode == "complete" or (custom_steps is not None and "transform" in custom_steps), "reason": "Derive date parts and safe domain ratios when applicable."},
        {"stage": "14 & 19. Multi-Dataset Integration / Drift", "planned": len(frames) >= 2 or drift_mode, "reason": "Evaluate join cardinality, union compatibility, or period drift across tables."},
        {"stage": "6 & 18. EDA & Insight Discovery", "planned": True, "reason": "Explore univariate/bivariate/multivariate patterns and rank evidence."},
        {"stage": "7. Statistical Analysis", "planned": mode != "quick" or (custom_steps is not None and "stats" in custom_steps), "reason": "Run assumption-checked hypothesis tests and correlations with FDR adjustment."},
        {"stage": "8 & 17. Advanced ML & Business Analytics", "planned": mode == "complete" or bool(target_col), "reason": "Run clustering/anomaly detection/Pareto/RFM and predictive modeling if justified."},
        {"stage": "16. Time-Series Analytics", "planned": bool(primary_summary.get("time_columns")) and mode != "quick", "reason": "Evaluate temporal trend, seasonality, and backtested forecasts if >= 12 periods."},
        {"stage": "9. Visualization & Dashboard", "planned": True, "reason": "Generate validated PNG charts and interactive HTML dashboard."},
        {"stage": "10, 11, 12, 20. Reporting, Validation & Lineage", "planned": True, "reason": "Synthesize BI insights, reconcile metrics, export multi-format reports and SHA-256 lineage."},
    ]

    return {
        "mode": mode,
        "tables_discovered": table_names,
        "primary_table": primary_name,
        "inferred_domain_provisional": primary_summary.get("domain_inference", {}),
        "runtime_fallbacks": runtime.get("fallbacks_active", {}),
        "planned_operations": planned_ops,
        "risks_and_limitations": [
            "Diagnostic quality score is project-specific.",
            "Observational associations do not establish causality.",
            "Missing optional libraries fall back to disclosed core/stdlib implementations.",
        ],
    }


def run_pipeline(
    input_paths: list[str | Path],
    output_dir: str | Path,
    mode: str = "complete",
    target_col: str | None = None,
    date_col: str | None = None,
    value_col: str | None = None,
    selected_columns: list[str] | None = None,
    custom_steps: list[str] | None = None,
    approve_destructive: bool = False,
    impute_low_missing: bool = False,
    auto_join: bool = False,
    drift_mode: bool = False,
    plan_only: bool = False,
) -> dict[str, Any]:
    """Execute end-to-end Data Analytics Pro workflow with graceful partial execution."""
    started_at = utc_now_iso()
    run_id = f"uda-{uuid.uuid4().hex[:10]}"
    settings = load_settings()
    out = ensure_dir(output_dir)
    charts_dir = ensure_dir(out / "charts")
    reports_dir = ensure_dir(out / "reports")
    data_dir = ensure_dir(out / "data")

    coverage: list[dict[str, Any]] = []

    def add_cov(module: str, status: str, reason: str, impact: str = "None") -> None:
        coverage.append({"module": module, "status": status, "reason": reason, "impact_on_conclusions": impact})

    # 1. Ingestion & Understanding
    insp_bundle = inspect_inputs(input_paths, out)
    inspection = insp_bundle["report"]
    frames: dict[str, pd.DataFrame] = insp_bundle["frames"]

    failed_files = [f for f in inspection["files"] if f["status"] != "ingested"]
    if not frames:
        add_cov("Module 1-2: Ingestion & Understanding", STATUS_FAILED, "No tabular datasets could be ingested.", "Analysis halted.")
        safe_json_dump({"run_id": run_id, "inspection": inspection, "coverage_checklist": coverage}, out / "run_summary.json")
        return {"status": "failed", "run_id": run_id, "inspection": inspection, "coverage_checklist": coverage}

    if failed_files:
        add_cov(
            "Module 1-2: Ingestion & Understanding", STATUS_COMPLETED,
            f"Ingested {len(frames)} table(s); {len(failed_files)} file(s) non-tabular/failed/unsupported.",
            "Results exclude failed or document-only files.",
        )
    else:
        add_cov("Module 1-2: Ingestion & Understanding", STATUS_COMPLETED, f"Ingested {len(frames)} table(s) cleanly.")

    # Plan
    plan = build_analysis_plan(mode, inspection, frames, target_col, custom_steps, drift_mode)
    safe_json_dump(plan, out / "analysis_plan.json")
    if plan_only:
        return {"status": "plan_only", "run_id": run_id, "analysis_plan": plan, "inspection": inspection}

    # Select primary table (or integrate multiple tables when requested)
    table_names = list(frames.keys())
    primary_name = table_names[0]
    raw_df = frames[primary_name].copy()

    # Optional column subsetting for Custom Mode
    if mode == "custom" and selected_columns:
        keep_cols = [c for c in selected_columns if c in raw_df.columns]
        if keep_cols:
            raw_df = raw_df[keep_cols].copy()

    # Multi-dataset relationship discovery & optional integration / drift
    integration_info: dict[str, Any] = {}
    if len(frames) >= 2:
        try:
            rels = discover_relationships(frames)
            union_chk = check_union_compatibility(frames)
            integration_info = {"relationships": rels, "union_compatibility": union_chk}
            if drift_mode:
                integration_info["drift_report"] = compare_drift_and_schema(
                    frames[table_names[0]], frames[table_names[1]], table_names[0], table_names[1]
                )
                add_cov("Module 19: Data Drift & Schema Monitoring", STATUS_COMPLETED, f"Compared '{table_names[0]}' vs '{table_names[1]}'.")
            else:
                add_cov("Module 19: Data Drift & Schema Monitoring", STATUS_SKIPPED_REQ, "Drift comparison not requested (--drift not set).")

            if auto_join and rels and rels[0]["safe_auto_join"]:
                r0 = rels[0]
                jres = safe_join_tables(frames[r0["left_table"]], frames[r0["right_table"]], r0["left_key"], r0["right_key"], how="left")
                integration_info["auto_join_result"] = {k: v for k, v in jres.items() if k != "joined_df"}
                if jres.get("joined_df") is not None:
                    raw_df = jres["joined_df"]
                    primary_name = f"{r0['left_table']}_joined_{r0['right_table']}"
            safe_json_dump(integration_info, out / "integration_and_drift.json")
            add_cov("Module 14: Relationship Discovery & Integration", STATUS_COMPLETED, f"Evaluated {len(frames)} tables; found {len(rels)} candidate key relationship(s).")
        except Exception as exc:
            add_cov("Module 14: Relationship Discovery & Integration", STATUS_FAILED, str(exc), "Multi-table relationships unverified.")
    else:
        add_cov("Module 14: Relationship Discovery & Integration", STATUS_SKIPPED_NA, "Single table provided.")
        add_cov("Module 19: Data Drift & Schema Monitoring", STATUS_SKIPPED_NA, "Requires >= 2 snapshots/tables.")

    understanding = inspection["tables"].get(table_names[0], {})

    # 2. Profiling & Data Dictionary
    profile_bundle = profile_dataframe(raw_df, primary_name, settings)
    safe_json_dump(profile_bundle["profile"], out / "profile.json")
    safe_json_dump(profile_bundle["data_dictionary"], out / "data_dictionary.json")
    (out / "profile_summary.md").write_text(
        render_profile_markdown(profile_bundle["profile"], profile_bundle["data_dictionary"]),
        encoding="utf-8",
    )
    add_cov("Module 3 & 15: Profiling & Data Dictionary", STATUS_COMPLETED, f"Profiled {raw_df.shape[0]} rows × {raw_df.shape[1]} columns.")

    # 3. Data Quality Assessment
    primary_file_meta = inspection["files"][0] if inspection.get("files") else None
    quality = assess_data_quality(raw_df, primary_name, settings, ingestion_meta=primary_file_meta)
    safe_json_dump(quality, out / "data_quality.json")
    add_cov("Module 4: Data Quality Assessment", STATUS_COMPLETED, f"Diagnostic score: {quality.get('diagnostic_score')}/100 ({quality.get('rating')}).")

    # 4. Safe Data Cleaning
    cleaning: dict[str, Any]
    run_clean = mode != "quick" or (custom_steps is not None and "clean" in custom_steps)
    if run_clean:
        clean_res = clean_dataframe(raw_df, primary_name, settings=settings, approve_destructive=approve_destructive, impute_low_missing=impute_low_missing)
        work_df = clean_res.pop("cleaned_df")
        cleaned_csv = data_dir / f"cleaned_{sanitize_filename(primary_name)}.csv"
        work_df.to_csv(cleaned_csv, index=False)
        clean_res["cleaned_file"] = str(cleaned_csv)
        cleaning = clean_res
        safe_json_dump(cleaning, out / "cleaning_audit.json")
        if cleaning.get("pending_decisions"):
            add_cov("Module 5: Advanced Data Cleaning", STATUS_PENDING, "Cleaned non-destructive fields; high-volume duplicates preserved pending user confirmation.", "Duplicate rows remain flagged in cleaned output.")
        else:
            add_cov("Module 5: Advanced Data Cleaning", STATUS_COMPLETED, f"Applied {len(cleaning['audit_log'])} audited steps; originals untouched.")
    else:
        work_df = raw_df.copy()
        cleaning = {
            "table_name": primary_name, "audit_log": [], "unresolved_issues": [], "pending_decisions": [],
            "before_after_comparison": {"rows_before": len(raw_df), "rows_after": len(raw_df), "rows_removed": 0, "columns_before": len(raw_df.columns), "columns_after": len(raw_df.columns), "indicator_columns_added": 0},
            "reconciliation": {"validation_passed": True, "checks": []},
        }
        add_cov("Module 5: Advanced Data Cleaning", STATUS_SKIPPED_REQ, "Quick mode omits data cleaning modifications.", "EDA ran directly on raw ingested values.")

    # 5. Feature Transformation
    transform_info: dict[str, Any] = {}
    if mode == "complete" or (custom_steps is not None and "transform" in custom_steps):
        tr_res = engineer_features(work_df, primary_name)
        work_df = tr_res.pop("transformed_df")
        tr_csv = data_dir / f"transformed_{sanitize_filename(primary_name)}.csv"
        work_df.to_csv(tr_csv, index=False)
        tr_res["transformed_file"] = str(tr_csv)
        transform_info = tr_res
        safe_json_dump(transform_info, out / "transformations.json")
        add_cov("Module 13: Transformation & Feature Engineering", STATUS_COMPLETED, f"Applied {len(transform_info['transformations'])} feature transformations.")
    else:
        add_cov("Module 13: Transformation & Feature Engineering", STATUS_SKIPPED_REQ, f"Skipped in {mode} mode.")

    # 6. EDA & Insight Discovery
    eda = run_eda_dataframe(work_df, primary_name, settings)
    safe_json_dump(eda, out / "eda_results.json")
    add_cov("Module 6 & 18: EDA & Automated Insight Discovery", STATUS_COMPLETED, f"Discovered {len(eda['discovered_insights'])} ranked insights.")

    # 7. Statistical Analysis
    stats_res: dict[str, Any] = {"hypothesis_tests": [], "correlation_tests": []}
    if mode != "quick" or (custom_steps is not None and "stats" in custom_steps):
        stats_res = run_statistical_suite(work_df, primary_name, settings)
        safe_json_dump(stats_res, out / "statistical_results.json")
        add_cov("Module 7: Statistical Analysis", STATUS_COMPLETED, f"Executed {len(stats_res['hypothesis_tests'])} hypothesis tests and {len(stats_res['correlation_tests'])} correlation tests.")
    else:
        add_cov("Module 7: Statistical Analysis", STATUS_SKIPPED_REQ, "Skipped in quick mode.")

    # 8. Advanced Analytics & ML + Business Analytics
    adv_res: dict[str, Any] = {"clustering": {"status": "skipped_not_requested"}, "anomaly_detection": {"status": "skipped_not_requested"}, "predictive_modeling": {"status": "skipped_not_requested"}, "business_analytics": {}}
    if mode == "complete" or target_col or (custom_steps is not None and "advanced" in custom_steps):
        adv_res = run_advanced_analysis(work_df, primary_name, target_col=target_col, settings=settings)
        safe_json_dump(adv_res, out / "advanced_results.json")
        c_st = adv_res["clustering"]["status"]
        p_st = adv_res["predictive_modeling"]["status"]
        if c_st == "completed" or p_st == "completed":
            add_cov("Module 8 & 17: Advanced Analytics & Business Modules", STATUS_COMPLETED, f"Clustering={c_st}, Predictive={p_st}.")
        else:
            add_cov("Module 8 & 17: Advanced Analytics & Business Modules", STATUS_SKIPPED_DATA, f"Clustering={c_st}, Predictive={p_st}.", "No ML model forced on insufficient/untargeted data.")
    else:
        add_cov("Module 8 & 17: Advanced Analytics & Business Modules", STATUS_SKIPPED_REQ, f"Skipped in {mode} mode.")

    # 9. Time-Series Analysis
    ts_res: dict[str, Any] = {"status": "skipped_not_requested"}
    if (mode == "complete" or date_col or (custom_steps is not None and "timeseries" in custom_steps)) and (understanding.get("time_columns") or date_col):
        ts_res = analyze_time_series(work_df, date_col=date_col, value_col=value_col, table_name=primary_name, settings=settings)
        safe_json_dump(ts_res, out / "time_series_results.json")
        ts_status = STATUS_COMPLETED if ts_res["status"] == "completed" else STATUS_SKIPPED_DATA
        add_cov("Module 16: Time-Series Analytics", ts_status, ts_res.get("reason", f"Analyzed {ts_res.get('periods_count')} periods."))
    else:
        add_cov("Module 16: Time-Series Analytics", STATUS_SKIPPED_NA if not understanding.get("time_columns") else STATUS_SKIPPED_REQ, "No eligible time column or skipped in quick mode.")

    # 10. Visualization & Dashboard
    charts_manifest = generate_charts_for_dataframe(work_df, charts_dir, primary_name, settings)
    add_cov("Module 9: Visualization Engine", STATUS_COMPLETED, f"Generated {charts_manifest['charts_generated']} validated PNG charts ({charts_manifest['renderer_used']}).")

    # 11. Validation Summary
    validation_summary = {
        "cleaning_reconciliation_passed": cleaning["reconciliation"]["validation_passed"],
        "charts_validation_passed": charts_manifest["all_validations_passed"],
        "transformation_validation_passed": transform_info.get("validation", {}).get("passed", True),
    }

    # Check PDF dependency honestly in coverage
    if importlib.util.find_spec("reportlab") is None:
        add_cov("Module 12 (PDF Export)", STATUS_UNAVAILABLE, "reportlab package not installed; Markdown, HTML, CSV, JSON, and XLSX reports generated instead.", "PDF deliverable unavailable without installing reportlab.")
    else:
        add_cov("Module 12 (PDF Export)", STATUS_COMPLETED, "PDF reports generated via reportlab.")

    # 12. Reports, Dashboard & Exports
    rep_bundle = generate_all_reports(
        reports_dir, primary_name, run_id, mode, inspection, understanding,
        profile_bundle, quality, cleaning, transform_info, integration_info,
        eda, stats_res, adv_res, ts_res, charts_manifest, coverage, validation_summary,
    )
    add_cov("Module 10 & 12: BI Insights & Reports", STATUS_COMPLETED, f"Generated Executive, Technical, and Data-Quality reports with {len(rep_bundle['insights'])} structured insights.")

    dash_path = build_dashboard(
        reports_dir / "dashboard.html",
        f"{primary_name} — Analytical Dashboard",
        run_id, mode,
        understanding.get("domain_inference", {}).get("inferred_domain", "general_purpose"),
        f"{sum(1 for c in coverage if c['status'] == STATUS_COMPLETED)}/{len(coverage)} stages completed",
        rep_bundle["kpis"], charts_manifest, rep_bundle["insights"],
    )

    exp_bundle = export_tabular_and_excel(
        out / "exports",
        rep_bundle["kpis"],
        coverage,
        profile_bundle["data_dictionary"],
        profile_bundle["profile"],
        quality,
        cleaning,
        eda,
        stats_res,
        rep_bundle["insights"],
        cleaning["reconciliation"]["checks"] + rep_bundle["report_validation"]["checks"],
    )

    # Collect artifacts for Module 11 & 20 validation
    artifact_paths: list[Path] = [
        Path(exp_bundle["xlsx_file"]),
        dash_path,
        reports_dir / "executive_report.md",
        reports_dir / "executive_report.html",
        reports_dir / "technical_report.md",
        reports_dir / "data_quality_report.md",
    ] + [Path(p) for p in exp_bundle["csv_files"].values()] + [Path(c["png_path"]) for c in charts_manifest["charts"]]

    reproduce_cmd = f"python scripts/run_analysis.py --input {' '.join(str(p) for p in input_paths)} --output-dir {output_dir} --mode {mode}"
    lineage = write_lineage_manifest(
        out, run_id, started_at, mode, input_paths, settings, reproduce_cmd, artifact_paths, validation_summary
    )
    add_cov("Module 11 & 20: Validation & Reproducibility Lineage", STATUS_COMPLETED if lineage["artifact_integrity"]["validation_passed"] else STATUS_FAILED, f"Validated {lineage['artifact_integrity']['total_checked']} exported artifacts with SHA-256 hashes.")

    # Save Coverage Checklist in JSON & MD
    safe_json_dump(coverage, out / "coverage_checklist.json")
    cov_md = ["# Analysis Coverage Checklist", "", "| Module | Status | Reason | Impact |", "| :--- | :--- | :--- | :--- |"]
    for c in coverage:
        cov_md.append(f"| {c['module']} | `{c['status']}` | {c['reason']} | {c['impact_on_conclusions']} |")
    (out / "coverage_checklist.md").write_text("\n".join(cov_md), encoding="utf-8")

    final_summary = {
        "status": "completed",
        "run_id": run_id,
        "mode": mode,
        "primary_table": primary_name,
        "diagnostic_quality_score": quality.get("diagnostic_score"),
        "insights_count": len(rep_bundle["insights"]),
        "charts_generated": charts_manifest["charts_generated"],
        "dashboard_html": str(dash_path),
        "reports": rep_bundle["reports"],
        "excel_workbook": exp_bundle["xlsx_file"],
        "excel_engine": exp_bundle["xlsx_engine"],
        "lineage_manifest": str(out / "lineage_manifest.json"),
        "coverage_checklist": coverage,
        "validation_passed": lineage["artifact_integrity"]["validation_passed"] and rep_bundle["report_validation"]["validation_passed"],
    }
    safe_json_dump(final_summary, out / "run_summary.json")
    return final_summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Data Analytics Pro End-to-End Pipeline Orchestrator.")
    parser.add_argument("--input", nargs="+", help="One or more input dataset paths.")
    parser.add_argument("--output-dir", default="./analysis_output", help="Output directory.")
    parser.add_argument("--mode", choices=["quick", "complete", "custom"], default="complete", help="Operating mode.")
    parser.add_argument("--target", default=None, help="Optional target column for predictive modeling.")
    parser.add_argument("--date-col", default=None, help="Optional explicit date column for time-series.")
    parser.add_argument("--value-col", default=None, help="Optional explicit measure column for time-series.")
    parser.add_argument("--columns", nargs="+", default=None, help="Optional subset of columns (custom mode).")
    parser.add_argument("--steps", nargs="+", default=None, help="Optional subset of steps for custom mode (clean transform stats advanced timeseries).")
    parser.add_argument("--approve-destructive", action="store_true", help="Approve >10%% exact duplicate deletion.")
    parser.add_argument("--impute-low-missing", action="store_true", help="Conservatively impute numeric columns with <=5%% missingness.")
    parser.add_argument("--auto-join", action="store_true", help="Auto-join safe 1:1 / 1:N / N:1 multi-file relationships.")
    parser.add_argument("--drift", action="store_true", help="Compare schema and data drift between first two inputs.")
    parser.add_argument("--plan-only", action="store_true", help="Inspect dataset and emit analysis plan without executing full pipeline.")
    parser.add_argument("--check-runtime", action="store_true", help="Inspect Python runtime capabilities and exit.")
    args = parser.parse_args()

    if args.check_runtime:
        print(json.dumps(to_json_safe(detect_runtime_capabilities()), indent=2))
        return

    if not args.input:
        parser.error("--input is required unless --check-runtime is passed.")

    res = run_pipeline(
        input_paths=args.input,
        output_dir=args.output_dir,
        mode=args.mode,
        target_col=args.target,
        date_col=args.date_col,
        value_col=args.value_col,
        selected_columns=args.columns,
        custom_steps=args.steps,
        approve_destructive=args.approve_destructive,
        impute_low_missing=args.impute_low_missing,
        auto_join=args.auto_join,
        drift_mode=args.drift,
        plan_only=args.plan_only,
    )
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

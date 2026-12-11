"""Modules 10 & 12: Business Intelligence Synthesis & Executive/Technical/Data-Quality Report Generation."""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from jinja2 import Template

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TEMPLATES_DIR, ensure_dir, safe_json_dump, to_json_safe, utc_now_iso


def build_bi_insights(
    understanding: dict[str, Any],
    quality: dict[str, Any],
    eda: dict[str, Any],
    stats_res: dict[str, Any],
    adv_res: dict[str, Any],
    ts_res: dict[str, Any],
) -> list[dict[str, Any]]:
    """Module 10: Assemble 7-part evidence-based insights strictly from computed artifacts."""
    insights: list[dict[str, Any]] = []
    domain = understanding.get("domain_inference", {}).get("inferred_domain", "general_purpose")

    # 1. Insights from ranked EDA discoveries
    for item in eda.get("discovered_insights", [])[:6]:
        insights.append({
            "category": item["category"],
            "finding": item["finding"],
            "evidence": item["evidence"],
            "metric_and_denominator": item["metric_and_denominator"],
            "interpretation": item["interpretation"],
            "implication": f"Relevant to {domain.replace('_', ' ')} performance monitoring and segmentation.",
            "recommendation": "Validate whether observed pattern persists across sub-cohorts or operational controls before intervening.",
            "limitation": item["limitation"],
        })

    # 2. Significant hypothesis tests (post-FDR)
    for ht in stats_res.get("hypothesis_tests", []):
        if ht.get("significant_after_fdr"):
            insights.append({
                "category": "statistical_difference",
                "finding": f"Statistically significant difference detected for '{ht.get('metric', ht.get('columns'))}' using {ht['test_selected']}.",
                "evidence": f"Statistic={ht['statistic']:.4f}, raw p={ht['p_value']:.6f}, BH-FDR p={ht['p_value_fdr_bh']:.6f}, {ht.get('effect_size_name')}={ht.get('effect_size')}.",
                "metric_and_denominator": f"Sample sizes: {ht.get('sample_sizes', ht.get('n'))}",
                "interpretation": "Observed difference is unlikely under the null hypothesis alone after multiple-testing adjustment.",
                "implication": "Evaluate practical effect size alongside statistical significance before operational changes.",
                "recommendation": "Review confounding variables and consider controlled validation if actionable.",
                "limitation": "Observational hypothesis test cannot establish causality.",
            })

    # 3. Pareto concentration insight
    pareto = adv_res.get("business_analytics", {}).get("pareto_analysis")
    if pareto and pareto.get("status") == "completed":
        insights.append({
            "category": "concentration_pareto",
            "finding": f"Top {pareto['top_categories_for_80pct']} of {pareto['total_categories']} '{pareto['dimension']}' categories drive ~80% of total '{pareto['measure']}'.",
            "evidence": f"Top 20% categories account for {pareto['top_20pct_share']}% of total {pareto['total_value']:,.2f}.",
            "metric_and_denominator": f"{pareto['top_categories_for_80pct']}/{pareto['total_categories']} categories",
            "interpretation": "Outcome volume is concentrated rather than uniformly distributed across segments.",
            "implication": "Prioritizing top-tier segments yields disproportionate analytical leverage, while single-segment concentration creates risk.",
            "recommendation": "Monitor top-segment retention and diversification separately.",
            "limitation": "Reflects gross aggregate share without cost-to-serve or margin weighting unless separately modeled.",
        })

    # 4. Time-series forecast & trend insight
    if ts_res.get("status") == "completed":
        lt = ts_res["linear_trend"]
        bt = ts_res["backtesting"]
        insights.append({
            "category": "time_series_dynamics",
            "finding": f"'{ts_res['value_column']}' shows a linear trend slope of {lt['slope_per_period']:+.3f} per period over {ts_res['periods_count']} periods.",
            "evidence": f"Trend R²={lt['r_squared']:.3f} (p={lt['p_value']:.4f}); holdout Holt RMSE={bt['holt_model_metrics']['rmse']} vs naive RMSE={bt['naive_baseline_metrics']['rmse']}.",
            "metric_and_denominator": f"{ts_res['periods_count']} time periods ({ts_res['date_range']['start'][:10]} to {ts_res['date_range']['end'][:10]})",
            "interpretation": "Captures directional movement across observed chronological windows.",
            "implication": "Useful for short-horizon baseline planning within reported uncertainty bounds.",
            "recommendation": "Use the 95% prediction interval rather than point forecasts alone and monitor irregular gaps.",
            "limitation": ts_res["limitations"],
        })

    # 5. Data quality risk insight
    dq_score = quality.get("diagnostic_score")
    if dq_score is not None and dq_score < 85.0:
        um = quality.get("underlying_metrics", {})
        insights.append({
            "category": "data_quality_risk",
            "finding": f"Diagnostic Data Quality Score is {dq_score}/100 ({quality.get('rating')}), indicating material data hygiene gaps.",
            "evidence": f"Missing cells={um.get('missing_cells', 0)}, duplicate rows={um.get('duplicate_rows', 0)}, validity issues={um.get('invalid_cells_detected', 0)}.",
            "metric_and_denominator": f"{um.get('rows', 0)} rows × {um.get('columns', 0)} columns",
            "interpretation": "Downstream metrics may be sensitive to unresolved missingness or unparsed entries.",
            "implication": "Conclusions relying on affected columns carry elevated uncertainty.",
            "recommendation": "Remediate high-severity issues in the Data Quality Report prior to automated production reporting.",
            "limitation": "Diagnostic score uses project-specific weights; not a universal external standard.",
        })

    return insights


def extract_kpis(
    understanding: dict[str, Any],
    profile: dict[str, Any],
    quality: dict[str, Any],
    cleaning: dict[str, Any],
) -> list[dict[str, str]]:
    """Extract clean KPI summary cards strictly from calculated profile/quality/cleaning figures."""
    ds = profile.get("dataset_summary", {})
    comp = cleaning.get("before_after_comparison", {})
    kpis = [
        {"label": "Rows (Original -> Cleaned)", "value": f"{ds.get('rows', 0):,} -> {comp.get('rows_after', ds.get('rows', 0)):,}", "subtext": f"{comp.get('rows_removed', 0)} duplicates removed"},
        {"label": "Columns (Orig / Added Flags)", "value": f"{ds.get('columns', 0)} / +{comp.get('indicator_columns_added', 0)}", "subtext": f"Memory: {ds.get('memory_mb', 0):.3f} MB"},
        {"label": "Diagnostic Quality Score", "value": f"{quality.get('diagnostic_score', 'N/A')}/100", "subtext": f"Rating: {quality.get('rating', 'unavailable')} (project-specific)"},
        {"label": "Missing Cells (Original)", "value": f"{ds.get('total_missing_pct', 0)}%", "subtext": f"{ds.get('total_missing_cells', 0):,} cells"},
    ]
    # Add top 2 numeric measure totals/means
    for m in understanding.get("candidate_measures", [])[:2]:
        cprof = profile.get("columns", {}).get(m, {}).get("numeric_summary")
        if cprof:
            kpis.append({
                "label": f"{m} (Mean / Median)",
                "value": f"{cprof['mean']:,.2f} / {cprof['median']:,.2f}",
                "subtext": f"Range: [{cprof['min']:,.2f}, {cprof['max']:,.2f}]",
            })
    return kpis


def _md_to_simple_html(title: str, md_text: str) -> str:
    """Convert Markdown report cleanly to styled standalone HTML."""
    try:
        import markdown_it
        body_html = markdown_it.MarkdownIt("commonmark").enable("table").render(md_text)
    except Exception:
        body_html = f"<pre style='white-space:pre-wrap;font-family:inherit;'>{html.escape(md_text)}</pre>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(title)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 980px; margin: 36px auto; padding: 0 24px; color: #0f172a; line-height: 1.6; }}
  h1, h2, h3 {{ color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }}
  table {{ border-collapse: collapse; width: 100%; margin: 16px 0; font-size: 13px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
  th {{ background: #f1f5f9; }}
  blockquote {{ border-left: 4px solid #2563eb; margin: 12px 0; padding: 8px 16px; background: #eff6ff; color: #1e3a8a; }}
  code {{ background: #f1f5f9; padding: 2px 5px; border-radius: 4px; font-size: 90%; }}
</style>
</head>
<body>{body_html}</body>
</html>"""


def _try_render_pdf(md_text: str, pdf_path: Path) -> dict[str, Any]:
    """Render PDF via reportlab when installed; otherwise report Unavailable honestly."""
    if importlib.util.find_spec("reportlab") is None:
        return {
            "status": "Unavailable — dependency/runtime limitation",
            "reason": "reportlab is not installed in the active Python environment. Install with `pip install reportlab` to enable PDF export.",
            "path": None,
        }
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    width, height = letter
    y = height - 48
    for raw_line in md_text.splitlines():
        line = raw_line.replace("**", "").replace("`", "")
        while len(line) > 95:
            c.drawString(42, y, line[:95])
            line = line[95:]
            y -= 14
            if y < 48:
                c.showPage()
                y = height - 48
        c.drawString(42, y, line)
        y -= 14
        if y < 48:
            c.showPage()
            y = height - 48
    c.save()
    return {"status": "Completed", "path": str(pdf_path)}


def validate_report_consistency(
    executive_md: str,
    technical_md: str,
    dq_md: str,
    profile: dict[str, Any],
    quality: dict[str, Any],
) -> dict[str, Any]:
    """Module 11: Verify key computed numbers appear consistently in generated reports."""
    rows_str = f"{profile['dataset_summary']['rows']:,}"
    dq_score = str(quality.get("diagnostic_score"))
    checks = [
        {"check": "executive_has_row_count", "passed": rows_str in executive_md or str(profile["dataset_summary"]["rows"]) in executive_md},
        {"check": "technical_has_row_count", "passed": rows_str in technical_md or str(profile["dataset_summary"]["rows"]) in technical_md},
        {"check": "dq_report_has_score", "passed": (dq_score in dq_md) if quality.get("diagnostic_score") is not None else ("unavailable" in dq_md.lower())},
    ]
    return {"validation_passed": all(c["passed"] for c in checks), "checks": checks}


def generate_all_reports(
    output_dir: str | Path,
    dataset_title: str,
    run_id: str,
    mode: str,
    inspection: dict[str, Any],
    understanding: dict[str, Any],
    profile_bundle: dict[str, Any],
    quality: dict[str, Any],
    cleaning: dict[str, Any],
    transform_info: dict[str, Any],
    integration_info: dict[str, Any],
    eda: dict[str, Any],
    stats_res: dict[str, Any],
    adv_res: dict[str, Any],
    ts_res: dict[str, Any],
    charts_manifest: dict[str, Any],
    coverage_checklist: list[dict[str, Any]],
    validation_summary: dict[str, Any],
) -> dict[str, Any]:
    """Generate Executive, Technical, and Data-Quality reports in MD, HTML, and optional PDF."""
    out = ensure_dir(output_dir)
    profile = profile_bundle["profile"]
    dictionary = profile_bundle["data_dictionary"]
    now_str = utc_now_iso()
    domain = understanding.get("domain_inference", {}).get("inferred_domain", "general_purpose")
    kpis = extract_kpis(understanding, profile, quality, cleaning)
    insights = build_bi_insights(understanding, quality, eda, stats_res, adv_res, ts_res)

    completed_cnt = sum(1 for c in coverage_checklist if c["status"] == "Completed")
    coverage_summary = f"{completed_cnt}/{len(coverage_checklist)} analytical modules completed"

    # Helper Markdown blocks
    kpi_rows = ["| Metric | Value | Notes |", "| :--- | :--- | :--- |"]
    for k in kpis:
        kpi_rows.append(f"| {k['label']} | **{k['value']}** | {k['subtext']} |")
    kpi_table_md = "\n".join(kpi_rows)

    insights_lines = []
    for idx, ins in enumerate(insights, start=1):
        insights_lines.extend([
            f"### {idx}. {ins['finding']}",
            f"- **Supporting Evidence:** {ins['evidence']}",
            f"- **Metric & Denominator:** {ins['metric_and_denominator']}",
            f"- **Interpretation:** {ins['interpretation']}",
            f"- **Implication:** {ins['implication']}",
            f"- **Recommendation:** {ins['recommendation']}",
            f"- **Limitation / Alternative Explanation:** {ins['limitation']}",
            "",
        ])
    insights_md = "\n".join(insights_lines) or "_No major findings exceeded relevance thresholds._"

    charts_lines = []
    for ch in charts_manifest.get("charts", []):
        rel_png = Path(ch["png_path"]).name
        charts_lines.append(f"- **{ch['title']}** (`{rel_png}` — renderer: `{ch['renderer']}`): {ch['key_message']}")
    charts_md = "\n".join(charts_lines) or "_No charts generated._"

    comp = cleaning.get("before_after_comparison", {})
    dq_score_disp = f"{quality.get('diagnostic_score')}/100 ({quality.get('rating')})" if quality.get("diagnostic_score") is not None else "Unavailable"

    exec_summary = (
        f"Analyzed `{dataset_title}` ({profile['dataset_summary']['rows']:,} raw rows × {profile['dataset_summary']['columns']} columns; "
        f"{comp.get('rows_after', profile['dataset_summary']['rows']):,} rows after conservative cleaning). "
        f"Inferred provisional domain: **{domain.replace('_', ' ')}**. "
        f"Project-specific Diagnostic Data Quality Score: **{dq_score_disp}**. "
        f"Generated {len(insights)} evidence-backed insights and {charts_manifest.get('charts_generated', 0)} validated charts."
    )

    cov_lines = ["| Module / Stage | Status | Details |", "| :--- | :--- | :--- |"]
    for c in coverage_checklist:
        cov_lines.append(f"| {c['module']} | `{c['status']}` | {c['reason']} |")
    cov_md = "\n".join(cov_lines)

    # Render Executive Report
    exec_tpl = Template((TEMPLATES_DIR / "executive_report.md").read_text(encoding="utf-8"))
    exec_md = exec_tpl.render(
        dataset_title=dataset_title,
        run_id=run_id,
        mode=mode,
        generated_at=now_str,
        coverage_summary=coverage_summary,
        executive_summary=exec_summary,
        sources_summary=", ".join(f["file_name"] for f in inspection.get("files", [])),
        domain_label=domain,
        rows_original=f"{profile['dataset_summary']['rows']:,}",
        cols_original=profile["dataset_summary"]["columns"],
        rows_cleaned=f"{comp.get('rows_after', profile['dataset_summary']['rows']):,}",
        cols_cleaned=comp.get("columns_after", profile["dataset_summary"]["columns"]),
        quality_score_display=dq_score_disp,
        kpi_table_md=kpi_table_md,
        insights_md=insights_md,
        trends_and_segments_md=f"Detected {len(eda.get('grouped_comparisons', []))} multi-group segment comparisons and {len(eda.get('temporal_exploration', []))} temporal trend series.",
        charts_md=charts_md,
        recommendations_md="\n".join(f"- {rec}" for rec in list(dict.fromkeys(ins["recommendation"] for ins in insights))[:6]) or "- Review data-quality checklist before operational decisions.",
        limitations_md=f"1. Diagnostic quality score is project-specific.\n2. Observational patterns do not prove causation.\n\n### Coverage Checklist\n\n{cov_md}",
    )

    # Render Technical Report
    dict_lines = ["| Column | Dtype | Semantic Type | Missing % | Unique | Safe Sample | Provisional Meaning |", "| :--- | :--- | :--- | ---: | ---: | :--- | :--- |"]
    for d in dictionary:
        samp = ", ".join(str(x) for x in d["example_values_safe"][:2]) or "-"
        dict_lines.append(f"| `{d['column_name']}` | `{d['observed_dtype']}` | {d['semantic_type']} | {d['missing_pct']}% | {d['unique_count']} | {samp} | {d['inferred_meaning_provisional']} |")

    clean_lines = [f"- **Step {s['step']}** (`{s['column']}` — `{s['operation']}`): {s['reason']} (rows: {s['rows_before']} -> {s['rows_after']}, cells: {s['cells_modified']})" for s in cleaning.get("audit_log", [])]
    stat_lines = []
    for ht in stats_res.get("hypothesis_tests", []):
        if ht.get("test_selected"):
            stat_lines.append(f"- **{ht['test_selected']}** on `{ht.get('metric', ht.get('columns'))}`: stat={ht['statistic']:.4f}, p={ht['p_value']:.6f}, FDR p={ht.get('p_value_fdr_bh')}, {ht.get('effect_size_name')}={ht.get('effect_size')}")

    tech_tpl = Template((TEMPLATES_DIR / "technical_report.md").read_text(encoding="utf-8"))
    tech_md = tech_tpl.render(
        dataset_title=dataset_title,
        run_id=run_id,
        mode=mode,
        generated_at=now_str,
        methodology_md=f"Hybrid Claude + Python execution on Python {inspection.get('runtime', {}).get('python_version')}. Fallbacks: `{json.dumps(inspection.get('runtime', {}).get('fallbacks_active', {}))}`.",
        structure_and_dictionary_md="\n".join(dict_lines),
        profiling_md=kpi_table_md,
        quality_md=f"Score: **{dq_score_disp}**. Dimension scores: `{json.dumps(quality.get('dimension_scores', {}))}`.",
        cleaning_and_transform_md="\n".join(clean_lines) or "_No cleaning modifications applied._",
        eda_md=f"Notable correlations: {len(eda.get('notable_correlations', []))}; grouped comparisons: {len(eda.get('grouped_comparisons', []))}.",
        statistical_md="\n".join(stat_lines) or "_No eligible hypothesis tests executed._",
        advanced_and_ts_md=f"Clustering: `{adv_res.get('clustering', {}).get('status')}`; Anomaly detection: `{adv_res.get('anomaly_detection', {}).get('status')}`; Predictive ML: `{adv_res.get('predictive_modeling', {}).get('status')}`; Time-Series: `{ts_res.get('status')}`.",
        validation_md=f"Validation summary: `{json.dumps(to_json_safe(validation_summary))}`",
        charts_md=charts_md,
        coverage_and_limitations_md=cov_md,
        reproducibility_md=f"Run ID: `{run_id}`. Input SHA-256 hashes recorded in `lineage_manifest.json`.",
    )

    # Render Data Quality Report
    issue_lines = ["| ID | Severity | Dimension | Column | Affected | Evidence |", "| :--- | :--- | :--- | :--- | ---: | :--- |"]
    for iss in quality.get("issues", []):
        issue_lines.append(f"| {iss['issue_id']} | **{iss['severity']}** | {iss['dimension']} | `{iss['column']}` | {iss['affected_count']} ({iss['affected_pct']}%) | {iss['evidence']} |")

    dq_tpl = Template((TEMPLATES_DIR / "data_quality_report.md").read_text(encoding="utf-8"))
    dq_md = dq_tpl.render(
        dataset_title=dataset_title,
        run_id=run_id,
        generated_at=now_str,
        quality_score_display=dq_score_disp,
        ingestion_condition_md=f"Files ingested: {len(inspection.get('files', []))}. Diagnostic rows: {profile['dataset_summary']['rows']:,}.",
        score_breakdown_md=f"Weights: `{json.dumps(quality.get('effective_weights', {}))}`\n\nDimension Scores: `{json.dumps(quality.get('dimension_scores', {}))}`\n\n_{quality.get('timeliness_note', '')}_",
        missing_analysis_md=f"Original missing cells: {profile['dataset_summary']['total_missing_cells']:,} ({profile['dataset_summary']['total_missing_pct']}%).",
        duplicate_analysis_md=f"Original exact duplicate rows: {profile['dataset_summary']['duplicate_rows']:,} ({profile['dataset_summary']['duplicate_rows_pct']}%).",
        outlier_analysis_md="\n".join(f"- {iss['column']}: {iss['evidence']}" for iss in quality.get("issues", []) if "outlier" in iss["evidence"].lower()) or "No numeric IQR outliers flagged.",
        schema_issues_md="\n".join(issue_lines),
        cleaning_comparison_md=f"Before/After: `{json.dumps(comp)}`\n\n" + ("\n".join(clean_lines) or "_None_"),
        unresolved_issues_md="\n".join(f"- `{u['column']}`: {u['issue']}" for u in cleaning.get("unresolved_issues", [])) or "No unresolved issues.",
    )

    # Write Markdown + HTML + optional PDF
    files_written: dict[str, Any] = {}
    for slug, title_str, md_body in [
        ("executive_report", f"Executive Report — {dataset_title}", exec_md),
        ("technical_report", f"Technical Report — {dataset_title}", tech_md),
        ("data_quality_report", f"Data Quality Report — {dataset_title}", dq_md),
    ]:
        md_p = out / f"{slug}.md"
        html_p = out / f"{slug}.html"
        pdf_p = out / f"{slug}.pdf"
        md_p.write_text(md_body, encoding="utf-8")
        html_p.write_text(_md_to_simple_html(title_str, md_body), encoding="utf-8")
        pdf_res = _try_render_pdf(md_body, pdf_p)
        files_written[slug] = {"markdown": str(md_p), "html": str(html_p), "pdf": pdf_res}

    rep_val = validate_report_consistency(exec_md, tech_md, dq_md, profile, quality)
    safe_json_dump(insights, out / "insights_register.json")
    safe_json_dump(kpis, out / "kpi_summary.json")
    safe_json_dump(rep_val, out / "report_validation.json")

    return {
        "reports": files_written,
        "kpis": kpis,
        "insights": insights,
        "report_validation": rep_val,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Executive, Technical, and Data-Quality reports from saved JSON bundle.")
    parser.add_argument("--bundle", required=True, help="Path to saved analysis bundle JSON.")
    parser.add_argument("--output-dir", default="./reports_out", help="Output directory.")
    args = parser.parse_args()
    bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    res = generate_all_reports(
        args.output_dir,
        bundle.get("dataset_title", "Dataset"),
        bundle.get("run_id", "manual"),
        bundle.get("mode", "custom"),
        bundle.get("inspection", {}),
        bundle.get("understanding", {}),
        bundle.get("profile_bundle", {}),
        bundle.get("quality", {}),
        bundle.get("cleaning", {}),
        bundle.get("transform", {}),
        bundle.get("integration", {}),
        bundle.get("eda", {}),
        bundle.get("statistics", {}),
        bundle.get("advanced", {}),
        bundle.get("time_series", {}),
        bundle.get("charts", {}),
        bundle.get("coverage_checklist", []),
        bundle.get("validation_summary", {}),
    )
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

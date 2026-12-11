"""Modules 12 & 20: Multi-Format Export (CSV, XLSX, JSON), Reproducibility & Analytical Lineage Manifest."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    compute_file_sha256,
    detect_runtime_capabilities,
    ensure_dir,
    safe_json_dump,
    to_json_safe,
    utc_now_iso,
    write_xlsx_stdlib,
)
from validate_data import validate_exported_artifacts


def export_tabular_and_excel(
    output_dir: str | Path,
    kpis: list[dict[str, str]],
    coverage_checklist: list[dict[str, Any]],
    data_dictionary: list[dict[str, Any]],
    profile: dict[str, Any],
    quality: dict[str, Any],
    cleaning: dict[str, Any],
    eda: dict[str, Any],
    stats_res: dict[str, Any],
    insights: list[dict[str, Any]],
    validation_checks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Export CSV summary tables and a 9-sheet Excel workbook following templates/excel_report_structure.md."""
    out = ensure_dir(output_dir)
    csv_files: dict[str, str] = {}

    df_kpi = pd.DataFrame(kpis)
    df_cov = pd.DataFrame(coverage_checklist)
    df_dict = pd.DataFrame(data_dictionary)
    df_issues = pd.DataFrame(quality.get("issues", []))
    df_audit = pd.DataFrame(cleaning.get("audit_log", []))
    df_ins = pd.DataFrame(insights)
    df_val = pd.DataFrame(validation_checks)

    prof_rows = []
    for cname, cp in profile.get("columns", {}).items():
        ns = cp.get("numeric_summary", {})
        prof_rows.append({
            "column": cname,
            "dtype": cp.get("observed_dtype"),
            "semantic_type": cp.get("semantic_type"),
            "missing_pct": cp.get("missing_pct"),
            "unique_count": cp.get("unique_count"),
            "mean": ns.get("mean"),
            "median": ns.get("median"),
            "min": ns.get("min"),
            "max": ns.get("max"),
        })
    df_prof = pd.DataFrame(prof_rows)
    df_stats = pd.DataFrame(stats_res.get("hypothesis_tests", []))

    for name, frame in [
        ("kpi_summary", df_kpi),
        ("data_dictionary", df_dict),
        ("quality_issues", df_issues),
        ("insights_register", df_ins),
        ("coverage_checklist", df_cov),
    ]:
        p = out / f"{name}.csv"
        frame.to_csv(p, index=False)
        csv_files[name] = str(p)

    # Excel workbook (openpyxl if installed, else disclosed stdlib OOXML fallback)
    sheets = {
        "Executive_Summary": df_kpi,
        "Coverage_Checklist": df_cov,
        "Data_Dictionary": df_dict,
        "Profile_Stats": df_prof,
        "Data_Quality_Issues": df_issues,
        "Cleaning_Audit_Log": df_audit,
        "EDA_and_Stats": df_stats if not df_stats.empty else pd.DataFrame(eda.get("notable_correlations", [])),
        "Insights_Register": df_ins,
        "Validation_Checks": df_val,
    }
    xlsx_path = out / "analysis_workbook.xlsx"
    if importlib.util.find_spec("openpyxl") is not None:
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            for sname, sframe in sheets.items():
                (sframe if not sframe.empty else pd.DataFrame({"info": ["No rows"]})).to_excel(writer, sheet_name=sname[:31], index=False)
        xlsx_engine = "openpyxl"
    else:
        write_xlsx_stdlib(sheets, xlsx_path)
        xlsx_engine = "stdlib_ooxml_fallback"

    return {
        "csv_files": csv_files,
        "xlsx_file": str(xlsx_path),
        "xlsx_engine": xlsx_engine,
    }


def write_lineage_manifest(
    output_dir: str | Path,
    run_id: str,
    started_at: str,
    mode: str,
    input_paths: list[str | Path],
    config_snapshot: dict[str, Any],
    reproduce_cmd: str,
    output_artifacts: list[str | Path],
    validation_summary: dict[str, Any],
) -> dict[str, Any]:
    """Module 20: Write cryptographic file hashes, runtime versions, and reproducibility manifest."""
    out = ensure_dir(output_dir)
    runtime = detect_runtime_capabilities()

    input_entries = []
    for raw in input_paths:
        p = Path(raw)
        input_entries.append({
            "file_name": p.name,
            "exists": p.exists(),
            "size_bytes": p.stat().st_size if p.exists() else 0,
            "sha256": compute_file_sha256(p) if p.exists() else None,
        })

    artifact_check = validate_exported_artifacts(output_artifacts)
    output_entries = []
    for raw in output_artifacts:
        p = Path(raw)
        if p.exists() and p.is_file():
            output_entries.append({
                "file_name": p.name,
                "path": str(p),
                "size_bytes": p.stat().st_size,
                "sha256": compute_file_sha256(p),
            })

    manifest = {
        "run_id": run_id,
        "started_at_utc": started_at,
        "completed_at_utc": utc_now_iso(),
        "timezone": "UTC",
        "mode": mode,
        "random_seed": config_snapshot.get("random_seed", 42),
        "input_files": input_entries,
        "runtime": runtime,
        "reproduce_command": reproduce_cmd,
        "validation_summary": validation_summary,
        "artifact_integrity": artifact_check,
        "output_files": output_entries,
    }
    manifest_path = out / "lineage_manifest.json"
    safe_json_dump(manifest, manifest_path)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and summarize exported output artifacts (Modules 12 & 20).")
    parser.add_argument("--files", nargs="+", required=True, help="Paths to exported artifacts to validate.")
    parser.add_argument("--output-dir", default="./export_out", help="Output directory.")
    args = parser.parse_args()
    chk = validate_exported_artifacts(args.files)
    out = ensure_dir(args.output_dir)
    safe_json_dump(chk, out / "export_validation.json")
    print(json.dumps(to_json_safe(chk), indent=2))


if __name__ == "__main__":
    main()

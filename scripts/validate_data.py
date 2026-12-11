"""Modules 4 & 11: Data Quality Assessment & Pipeline Validation Engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, load_settings, safe_json_dump, to_json_safe
from inspect_dataset import infer_column_metadata, ingest_file


def assess_data_quality(
    df: pd.DataFrame,
    table_name: str = "main",
    settings: dict[str, Any] | None = None,
    ingestion_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assess data quality across 5 transparent dimensions (Module 4)."""
    cfg = settings or load_settings()
    q_cfg = cfg.get("quality_scoring", {})
    weights = dict(q_cfg.get("weights", {
        "completeness": 0.30,
        "uniqueness": 0.20,
        "validity_and_types": 0.25,
        "consistency": 0.15,
        "timeliness_or_temporal_integrity": 0.10,
    }))
    thresholds = q_cfg.get("thresholds", {"excellent": 90.0, "good": 75.0, "fair": 60.0, "poor": 0.0})

    n_rows, n_cols = df.shape
    if n_rows == 0 or n_cols == 0:
        return {
            "table_name": table_name,
            "diagnostic_score": None,
            "score_label": q_cfg.get("label", "Project-Specific Diagnostic Data Quality Score"),
            "rating": "unavailable",
            "reason": "Dataset is empty; insufficient evidence to compute a diagnostic score.",
            "issues": [{"issue_id": "DQ-000", "dimension": "completeness", "severity": "critical", "column": "*", "affected_count": 0, "affected_pct": 100.0, "evidence": "0 rows or 0 columns"}],
        }

    issues: list[dict[str, Any]] = []
    issue_seq = 1

    def add_issue(dim: str, sev: str, col: str, count: int, total: int, evidence: str, action: str) -> None:
        nonlocal issue_seq
        issues.append({
            "issue_id": f"DQ-{issue_seq:03d}",
            "dimension": dim,
            "severity": sev,
            "column": col,
            "affected_count": int(count),
            "affected_pct": round(100.0 * count / max(total, 1), 2),
            "evidence": evidence,
            "recommended_action": action,
        })
        issue_seq += 1

    # 1. Completeness
    total_cells = n_rows * n_cols
    missing_cells = int(df.isna().sum().sum())
    completeness_score = 100.0 * (1.0 - missing_cells / total_cells)
    for col in df.columns:
        miss = int(df[col].isna().sum())
        if miss > 0:
            pct = 100.0 * miss / n_rows
            sev = "high" if pct >= 30 else ("medium" if pct >= 5 else "low")
            add_issue(
                "completeness", sev, str(col), miss, n_rows,
                f"{miss} missing values ({pct:.2f}%)",
                "Investigate missingness mechanism; apply column-specific rule or preserve missing flag.",
            )

    # 2. Uniqueness
    dup_rows = int(df.duplicated().sum())
    uniqueness_score = 100.0 * (1.0 - dup_rows / n_rows)
    if dup_rows > 0:
        add_issue(
            "uniqueness", "high" if (dup_rows / n_rows) >= 0.05 else "medium",
            "__row__", dup_rows, n_rows,
            f"{dup_rows} exact duplicate rows ({100.0 * dup_rows / n_rows:.2f}%)",
            "Verify whether duplicates represent true repeated events or ingestion/logging duplication.",
        )

    # 3. Validity & Types + Outliers + 4. Consistency + 5. Timeliness
    cols_meta = infer_column_metadata(df, cfg)
    invalid_cells = 0
    checked_validity_cells = 0
    inconsistent_cells = 0
    checked_consistency_cells = 0
    temporal_anomalies = 0
    checked_temporal_cells = 0

    iqr_mult = float(cfg.get("analytics", {}).get("outlier_iqr_multiplier", 1.5))
    now_ts = pd.Timestamp.now("UTC").tz_localize(None)

    for cmeta in cols_meta:
        col = cmeta["column_name"]
        s = df[col]
        non_null = s.dropna()
        if len(non_null) == 0:
            continue

        stype = cmeta["semantic_type"]
        col_low = col.lower()

        if stype == "numeric_string":
            checked_validity_cells += len(non_null)
            cleaned = non_null.astype(str).str.replace(r"[$€£¥,\s]", "", regex=True)
            parsed = pd.to_numeric(cleaned, errors="coerce")
            bad = int(parsed.isna().sum())
            invalid_cells += bad
            add_issue(
                "validity_and_types", "medium", col, len(non_null), n_rows,
                f"Stored as string/object despite {100.0 * (len(non_null) - bad) / len(non_null):.1f}% numeric-like values ({bad} unparseable).",
                "Coerce cleanly parseable currency/numeric strings to numeric type; audit unparseable tokens.",
            )
        elif stype == "numeric":
            checked_validity_cells += len(non_null)
            num = pd.to_numeric(non_null, errors="coerce")
            # Check non-negative domain rule hints
            if any(k in col_low for k in ("age", "price", "revenue", "qty", "quantity", "salary", "tenure", "duration")):
                neg = int((num < 0).sum())
                if neg > 0:
                    invalid_cells += neg
                    add_issue(
                        "validity_and_types", "high", col, neg, n_rows,
                        f"{neg} negative values in typically non-negative field '{col}'.",
                        "Inspect whether negative values represent refunds/credits or data entry errors.",
                    )
            # Outlier detection (IQR) - flagged as advisory, not automatically invalid
            if len(num) >= 10:
                q1, q3 = num.quantile(0.25), num.quantile(0.75)
                iqr = q3 - q1
                if iqr > 0:
                    outliers = int(((num < (q1 - iqr_mult * iqr)) | (num > (q3 + iqr_mult * iqr))).sum())
                    if outliers > 0:
                        add_issue(
                            "validity_and_types", "low", col, outliers, n_rows,
                            f"{outliers} potential IQR outliers detected (threshold {iqr_mult}x IQR).",
                            "Investigate extreme values; do not remove without domain justification.",
                        )

        elif stype in ("datetime", "datetime_string"):
            checked_temporal_cells += len(non_null)
            parsed_dt = pd.to_datetime(non_null, errors="coerce", format="mixed")
            bad_dt = int(parsed_dt.isna().sum())
            if bad_dt > 0:
                invalid_cells += bad_dt
                temporal_anomalies += bad_dt
                add_issue(
                    "timeliness_or_temporal_integrity", "high", col, bad_dt, n_rows,
                    f"{bad_dt} unparseable date/time entries.",
                    "Inspect malformed date formats and standardize to ISO-8601.",
                )
            valid_dt = parsed_dt.dropna()
            if len(valid_dt) > 0 and any(k in col_low for k in ("birth", "dob", "hire", "created", "order", "event", "admission", "date")):
                # Normalize tz if tz-aware
                if getattr(valid_dt.dt, "tz", None) is not None:
                    valid_dt = valid_dt.dt.tz_localize(None)
                fut = int((valid_dt > now_ts + pd.Timedelta(days=1)).sum())
                if fut > 0:
                    temporal_anomalies += fut
                    add_issue(
                        "timeliness_or_temporal_integrity", "medium", col, fut, n_rows,
                        f"{fut} future timestamps beyond current date.",
                        "Verify if future dates are scheduled events or date entry errors.",
                    )
            if stype == "datetime_string":
                checked_consistency_cells += len(non_null)
                # Detect mixed date format styles (e.g. '-' vs '/')
                str_vals = non_null.astype(str)
                has_slash = int(str_vals.str.contains("/", regex=False).sum())
                has_dash = int(str_vals.str.contains("-", regex=False).sum())
                if has_slash > 0 and has_dash > 0:
                    inconsistent_cells += min(has_slash, has_dash)
                    add_issue(
                        "consistency", "medium", col, min(has_slash, has_dash), n_rows,
                        f"Mixed date delimiters ('/' in {has_slash}, '-' in {has_dash} rows).",
                        "Standardize all timestamps to ISO-8601 format.",
                    )

        elif stype in ("categorical", "text", "boolean_string"):
            checked_consistency_cells += len(non_null)
            str_s = non_null.astype(str)
            ws_issues = int((str_s != str_s.str.strip()).sum())
            if ws_issues > 0:
                inconsistent_cells += ws_issues
                add_issue(
                    "consistency", "low", col, ws_issues, n_rows,
                    f"{ws_issues} values with leading/trailing whitespace.",
                    "Trim leading/trailing whitespace safely.",
                )
            if cmeta["unique_count"] <= 50:
                lower_map = str_s.str.strip().str.lower()
                case_variants = int(cmeta["unique_count"] - lower_map.nunique())
                if case_variants > 0:
                    inconsistent_cells += case_variants
                    add_issue(
                        "consistency", "medium", col, case_variants, n_rows,
                        f"{case_variants} categorical casing variant collisions (e.g., 'Sales' vs 'sales').",
                        "Normalize categorical casing after verifying variants represent identical labels.",
                    )

    if ingestion_meta and ingestion_meta.get("malformed_rows_detected", 0) > 0:
        bad_r = int(ingestion_meta["malformed_rows_detected"])
        invalid_cells += bad_r
        checked_validity_cells += n_rows + bad_r
        add_issue(
            "validity_and_types", "high", "__file__", bad_r, n_rows + bad_r,
            f"{bad_r} malformed rows skipped during delimited/JSONL ingestion.",
            "Inspect source file quoting and delimiters for skipped lines.",
        )

    validity_score = 100.0 * (1.0 - invalid_cells / max(checked_validity_cells, 1)) if checked_validity_cells > 0 else 100.0
    consistency_score = 100.0 * (1.0 - inconsistent_cells / max(checked_consistency_cells, 1)) if checked_consistency_cells > 0 else 100.0

    # If no date columns exist, redistribute timeliness weight proportionally and disclose
    has_temporal = checked_temporal_cells > 0
    if has_temporal:
        timeliness_score = 100.0 * (1.0 - temporal_anomalies / max(checked_temporal_cells, 1))
        eff_weights = weights
        timeliness_note = "Evaluated against detected date/time columns."
    else:
        timeliness_score = None
        base_sum = sum(v for k, v in weights.items() if k != "timeliness_or_temporal_integrity")
        eff_weights = {k: (v / base_sum if k != "timeliness_or_temporal_integrity" else 0.0) for k, v in weights.items()}
        timeliness_note = "No temporal columns detected; timeliness weight redistributed proportionally."

    dim_scores = {
        "completeness": round(completeness_score, 2),
        "uniqueness": round(uniqueness_score, 2),
        "validity_and_types": round(validity_score, 2),
        "consistency": round(consistency_score, 2),
        "timeliness_or_temporal_integrity": round(timeliness_score, 2) if timeliness_score is not None else None,
    }

    composite = sum(
        (dim_scores[k] or 0.0) * eff_weights.get(k, 0.0)
        for k in dim_scores
        if dim_scores[k] is not None
    )
    composite = round(composite, 2)

    rating = "poor"
    for label, thresh in sorted(thresholds.items(), key=lambda kv: kv[1], reverse=True):
        if composite >= thresh:
            rating = label
            break

    return {
        "table_name": table_name,
        "diagnostic_score": composite,
        "rating": rating,
        "score_label": q_cfg.get("label", "Project-Specific Diagnostic Data Quality Score (not a universal standard)"),
        "formula_description": "Weighted average of dimension scores in [0, 100]; weights normalized over applicable dimensions.",
        "effective_weights": {k: round(v, 4) for k, v in eff_weights.items()},
        "dimension_scores": dim_scores,
        "timeliness_note": timeliness_note,
        "underlying_metrics": {
            "rows": n_rows,
            "columns": n_cols,
            "missing_cells": missing_cells,
            "duplicate_rows": dup_rows,
            "invalid_cells_detected": invalid_cells,
            "inconsistent_cells_detected": inconsistent_cells,
            "temporal_anomalies_detected": temporal_anomalies,
        },
        "issue_counts_by_severity": {
            sev: sum(1 for i in issues if i["severity"] == sev)
            for sev in ("critical", "high", "medium", "low")
        },
        "issues": issues,
    }


def validate_cleaning_reconciliation(
    before_df: pd.DataFrame,
    after_df: pd.DataFrame,
    audit_log: list[dict[str, Any]],
) -> dict[str, Any]:
    """Module 11: Validate row/column counts and invariants before and after cleaning."""
    checks: list[dict[str, Any]] = []
    expected_removed = sum(
        max(0, int(step.get("rows_before", 0)) - int(step.get("rows_after", 0)))
        for step in audit_log
    )
    actual_removed = len(before_df) - len(after_df)
    checks.append({
        "check_name": "row_count_reconciliation",
        "passed": expected_removed == actual_removed,
        "expected_rows_after": len(before_df) - expected_removed,
        "actual_rows_after": len(after_df),
        "details": f"Before={len(before_df)}, After={len(after_df)}, AuditLoggedRemoved={expected_removed}",
    })

    # Verify numeric column sums were not corrupted unexpectedly when row count unchanged
    if len(before_df) == len(after_df):
        for col in before_df.columns:
            if col in after_df.columns and pd.api.types.is_numeric_dtype(before_df[col]) and pd.api.types.is_numeric_dtype(after_df[col]):
                s_before = float(before_df[col].sum(skipna=True))
                s_after = float(after_df[col].sum(skipna=True))
                checks.append({
                    "check_name": f"numeric_sum_preservation:{col}",
                    "passed": np.isclose(s_before, s_after, rtol=1e-6, atol=1e-6),
                    "before_sum": s_before,
                    "after_sum": s_after,
                })

    all_passed = all(c["passed"] for c in checks)
    return {"validation_passed": all_passed, "checks": checks}


def validate_exported_artifacts(artifact_paths: list[str | Path]) -> dict[str, Any]:
    """Module 11: Verify output files exist, are non-empty, and parse cleanly where structured."""
    checks: list[dict[str, Any]] = []
    for raw_p in artifact_paths:
        p = Path(raw_p)
        exists = p.exists() and p.is_file()
        size = p.stat().st_size if exists else 0
        parse_ok = exists and size > 0
        err = None
        if exists and size > 0:
            try:
                if p.suffix.lower() == ".json":
                    json.loads(p.read_text(encoding="utf-8"))
                elif p.suffix.lower() == ".csv":
                    pd.read_csv(p, nrows=5)
            except Exception as exc:
                parse_ok = False
                err = str(exc)
        checks.append({
            "file": str(p),
            "exists": exists,
            "size_bytes": size,
            "passed": bool(exists and size > 0 and parse_ok),
            "error": err,
        })
    return {
        "validation_passed": all(c["passed"] for c in checks) if checks else False,
        "total_checked": len(checks),
        "checks": checks,
    }


def run_quality_assessment(input_path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Run Module 4 quality assessment on an input file and write JSON report."""
    ing = ingest_file(input_path)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot assess quality for '{input_path}': {ing.get('error', ing.get('status'))}")

    out = ensure_dir(output_dir)
    results: dict[str, Any] = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(input_path).stem
        dq = assess_data_quality(df, label, ingestion_meta=ing)
        results[label] = dq
        safe_json_dump(dq, out / f"quality_{label}.json")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Assess data quality and run validation checks (Modules 4 & 11).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./quality_out", help="Output directory.")
    args = parser.parse_args()
    res = run_quality_assessment(args.input, args.output_dir)
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

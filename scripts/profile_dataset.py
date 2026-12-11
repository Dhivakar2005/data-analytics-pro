"""Modules 3 & 15: Comprehensive Data Profiling & Privacy-Safe Data Dictionary."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, is_sensitive_column, load_settings, redact_examples, safe_json_dump, to_json_safe
from inspect_dataset import infer_column_metadata, ingest_file


def _infer_column_description(col_name: str, semantic_type: str, role: str, unit: str | None) -> tuple[str, str]:
    """Generate a provisional semantic meaning and confidence level from metadata."""
    pretty = col_name.replace("_", " ").replace(".", " ").strip()
    if role == "candidate_primary_key":
        return f"Provisional unique identifier for {pretty}", "medium"
    if role == "candidate_foreign_key":
        return f"Provisional reference key linking to {pretty}", "low"
    if semantic_type in ("datetime", "datetime_string"):
        return f"Provisional timestamp/date attribute ({pretty})", "medium"
    if role == "measure":
        unit_txt = f" (probable unit: {unit})" if unit else ""
        return f"Provisional numeric measure representing {pretty}{unit_txt}", "medium" if unit else "low"
    if role == "dimension":
        return f"Provisional categorical/grouping dimension ({pretty})", "medium"
    if role == "free_text":
        return f"Provisional unstructured text field ({pretty})", "low"
    return f"Provisional attribute ({pretty})", "low"


def _suggested_validation_rules(col_meta: dict[str, Any], col_profile: dict[str, Any]) -> list[str]:
    """Suggest sensible, non-fabricated validation rules based on observed data."""
    rules: list[str] = []
    if col_meta["missing_pct"] == 0.0:
        rules.append("non_null_observed (check NOT NULL invariant)")
    if col_meta["provisional_role"] == "candidate_primary_key":
        rules.append("unique_identifier (check zero duplicates & non-null)")
    name_low = col_meta["column_name"].lower()
    if col_meta["semantic_type"] == "numeric":
        mn = col_profile.get("min")
        if mn is not None and mn >= 0 and any(k in name_low for k in ("age", "price", "revenue", "qty", "quantity", "count", "amount", "salary", "duration", "tenure")):
            rules.append("non_negative_expected (>= 0)")
        if "pct" in name_low or "percent" in name_low:
            if mn is not None and mn >= 0 and (col_profile.get("max") or 0) <= 100:
                rules.append("percentage_range [0, 100]")
    if col_meta["semantic_type"] in ("datetime", "datetime_string"):
        rules.append("valid_iso_datetime_parse")
    return rules


def profile_dataframe(
    df: pd.DataFrame,
    table_name: str = "main",
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute Module 3 profile and Module 15 privacy-safe data dictionary."""
    cfg = settings or load_settings()
    n_rows, n_cols = df.shape
    mem_bytes = int(df.memory_usage(deep=True).sum())
    dup_count = int(df.duplicated().sum()) if n_rows > 0 else 0
    total_cells = max(n_rows * n_cols, 1)
    total_missing = int(df.isna().sum().sum()) if n_rows > 0 and n_cols > 0 else 0
    near_const_thresh = float(cfg.get("analytics", {}).get("near_constant_threshold", 0.98))
    max_preview = int(cfg.get("runtime", {}).get("max_unique_preview_values", 5))

    cols_meta = infer_column_metadata(df, cfg)
    meta_by_name = {c["column_name"]: c for c in cols_meta}

    column_profiles: dict[str, Any] = {}
    data_dictionary: list[dict[str, Any]] = []
    constant_cols: list[str] = []
    near_constant_cols: list[str] = []

    for col in df.columns:
        cname = str(col)
        s = df[col]
        cmeta = meta_by_name[cname]
        non_null_s = s.dropna()
        n_non_null = len(non_null_s)
        n_unique = int(non_null_s.nunique()) if n_non_null > 0 else 0
        is_const = n_unique <= 1 and n_non_null > 0
        top_freq_ratio = 0.0
        if n_non_null > 0:
            top_cnt = int(non_null_s.value_counts().iloc[0])
            top_freq_ratio = round(top_cnt / n_non_null, 4)
        is_near_const = (not is_const) and (top_freq_ratio >= near_const_thresh) and n_non_null >= 5

        if is_const:
            constant_cols.append(cname)
        if is_near_const:
            near_constant_cols.append(cname)

        sens = cmeta["is_sensitive"]
        examples_raw = non_null_s.head(max_preview).tolist()
        examples_safe = redact_examples(examples_raw, sens)

        col_prof: dict[str, Any] = {
            "observed_dtype": cmeta["observed_dtype"],
            "semantic_type": cmeta["semantic_type"],
            "provisional_role": cmeta["provisional_role"],
            "non_null_count": n_non_null,
            "missing_count": cmeta["missing_count"],
            "missing_pct": cmeta["missing_pct"],
            "unique_count": n_unique,
            "cardinality_ratio": cmeta["cardinality_ratio"],
            "is_constant": is_const,
            "is_near_constant": is_near_const,
            "top_value_share": top_freq_ratio,
            "is_sensitive": sens,
            "example_values_safe": examples_safe,
        }

        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s) and n_non_null > 0:
            num = pd.to_numeric(non_null_s, errors="coerce").dropna()
            if len(num) > 0:
                q25 = float(num.quantile(0.25))
                q75 = float(num.quantile(0.75))
                mode_series = num.mode()
                col_prof["numeric_summary"] = {
                    "min": float(num.min()),
                    "max": float(num.max()),
                    "mean": float(num.mean()),
                    "median": float(num.median()),
                    "mode": float(mode_series.iloc[0]) if len(mode_series) > 0 else None,
                    "std": float(num.std(ddof=1)) if len(num) > 1 else 0.0,
                    "variance": float(num.var(ddof=1)) if len(num) > 1 else 0.0,
                    "q25": q25,
                    "q75": q75,
                    "iqr": q75 - q25,
                    "p05": float(num.quantile(0.05)),
                    "p95": float(num.quantile(0.95)),
                    "skewness": float(num.skew()) if len(num) > 2 else None,
                    "kurtosis": float(num.kurt()) if len(num) > 3 else None,
                    "zero_count": int((num == 0).sum()),
                    "negative_count": int((num < 0).sum()),
                }
        elif cmeta["semantic_type"] in ("datetime", "datetime_string") and n_non_null > 0:
            dt_parsed = pd.to_datetime(non_null_s, errors="coerce", format="mixed")
            valid_dt = dt_parsed.dropna()
            if len(valid_dt) > 0:
                col_prof["datetime_summary"] = {
                    "min": valid_dt.min().isoformat(),
                    "max": valid_dt.max().isoformat(),
                    "span_days": int((valid_dt.max() - valid_dt.min()).days),
                    "unparseable_count": int(dt_parsed.isna().sum()),
                }
        elif n_non_null > 0:
            str_s = non_null_s.astype(str)
            vc = str_s.value_counts().head(10)
            if sens:
                top_cats = [{"value": "[REDACTED]", "count": int(cnt), "pct": round(100.0 * cnt / n_non_null, 2)} for cnt in vc.values]
            else:
                top_cats = [
                    {"value": str(k)[:80], "count": int(cnt), "pct": round(100.0 * cnt / n_non_null, 2)}
                    for k, cnt in vc.items()
                ]
            lengths = str_s.str.len()
            col_prof["categorical_summary"] = {
                "top_frequencies": top_cats,
                "min_length": int(lengths.min()),
                "max_length": int(lengths.max()),
                "avg_length": round(float(lengths.mean()), 2),
                "leading_trailing_whitespace_count": int((str_s != str_s.str.strip()).sum()),
            }

        column_profiles[cname] = col_prof
        inferred_meaning, confidence = _infer_column_description(
            cname, cmeta["semantic_type"], cmeta["provisional_role"], cmeta["provisional_unit"]
        )
        data_dictionary.append({
            "column_name": cname,
            "observed_dtype": cmeta["observed_dtype"],
            "semantic_type": cmeta["semantic_type"],
            "inferred_meaning_provisional": inferred_meaning,
            "confidence_in_inference": confidence,
            "example_values_safe": examples_safe,
            "unique_count": n_unique,
            "missing_pct": cmeta["missing_pct"],
            "potential_unit": cmeta["provisional_unit"],
            "identifier_classification": cmeta["provisional_role"] if "key" in cmeta["provisional_role"] else "non_identifier",
            "analytical_relevance": cmeta["provisional_role"],
            "is_sensitive": sens,
            "suggested_validation_rules": _suggested_validation_rules(cmeta, col_prof.get("numeric_summary", {})),
        })

    profile = {
        "table_name": table_name,
        "dataset_summary": {
            "rows": int(n_rows),
            "columns": int(n_cols),
            "memory_bytes": mem_bytes,
            "memory_mb": round(mem_bytes / (1024 * 1024), 4),
            "duplicate_rows": dup_count,
            "duplicate_rows_pct": round(100.0 * dup_count / max(n_rows, 1), 2),
            "total_missing_cells": total_missing,
            "total_missing_pct": round(100.0 * total_missing / total_cells, 2),
            "constant_columns": constant_cols,
            "near_constant_columns": near_constant_cols,
        },
        "columns": column_profiles,
    }
    return {"profile": profile, "data_dictionary": data_dictionary}


def render_profile_markdown(profile: dict[str, Any], dictionary: list[dict[str, Any]]) -> str:
    """Create human-readable Markdown summaries for profile and data dictionary."""
    ds = profile["dataset_summary"]
    lines = [
        f"# Data Profile Summary: `{profile['table_name']}`",
        "",
        f"- **Rows:** {ds['rows']:,} | **Columns:** {ds['columns']} | **Memory:** {ds['memory_mb']:.3f} MB",
        f"- **Duplicate Rows:** {ds['duplicate_rows']:,} ({ds['duplicate_rows_pct']}%)",
        f"- **Missing Cells:** {ds['total_missing_cells']:,} ({ds['total_missing_pct']}%)",
        f"- **Constant Columns:** {ds['constant_columns'] or 'None'}",
        f"- **Near-Constant Columns:** {ds['near_constant_cols'] if 'near_constant_cols' in ds else ds['near_constant_columns'] or 'None'}",
        "",
        "## Column Summary",
        "",
        "| Column | Dtype | Semantic Type | Missing % | Unique | Mean / Top Value |",
        "| :--- | :--- | :--- | ---: | ---: | :--- |",
    ]
    for cname, cp in profile["columns"].items():
        summary_val = "-"
        if "numeric_summary" in cp:
            ns = cp["numeric_summary"]
            summary_val = f"mean={ns['mean']:.2f}, median={ns['median']:.2f}, range=[{ns['min']:.2f}, {ns['max']:.2f}]"
        elif "datetime_summary" in cp:
            dts = cp["datetime_summary"]
            summary_val = f"{dts['min'][:10]} to {dts['max'][:10]} ({dts['span_days']}d)"
        elif "categorical_summary" in cp and cp["categorical_summary"]["top_frequencies"]:
            tf = cp["categorical_summary"]["top_frequencies"][0]
            summary_val = f"top='{tf['value']}' ({tf['pct']}%)"
        lines.append(
            f"| `{cname}` | `{cp['observed_dtype']}` | {cp['semantic_type']} | {cp['missing_pct']}% | {cp['unique_count']} | {summary_val} |"
        )

    lines.extend([
        "",
        "## Privacy-Safe Data Dictionary (Provisional Meanings Separated from Observed Metadata)",
        "",
        "| Column | Observed Type | Role | Safe Samples | Provisional Meaning (Confidence) |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for entry in dictionary:
        samples = ", ".join(str(x) for x in entry["example_values_safe"][:3]) or "-"
        lines.append(
            f"| `{entry['column_name']}` | `{entry['observed_dtype']}` | {entry['analytical_relevance']} | {samples} | {entry['inferred_meaning_provisional']} ({entry['confidence_in_inference']}) |"
        )
    return "\n".join(lines)


def run_profiling(input_path: str | Path, output_dir: str | Path, table_name: str | None = None) -> dict[str, Any]:
    """Ingest file, profile all loaded tables, and write profile + dictionary artifacts."""
    ing = ingest_file(input_path)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot profile '{input_path}': {ing.get('error', ing.get('status'))}")

    out = ensure_dir(output_dir)
    results: dict[str, Any] = {}
    for tname, df in ing["tables"].items():
        label = table_name or (tname if len(ing["tables"]) > 1 else Path(input_path).stem)
        prof_res = profile_dataframe(df, label)
        results[label] = prof_res
        safe_json_dump(prof_res["profile"], out / f"profile_{label}.json")
        safe_json_dump(prof_res["data_dictionary"], out / f"data_dictionary_{label}.json")
        (out / f"profile_summary_{label}.md").write_text(
            render_profile_markdown(prof_res["profile"], prof_res["data_dictionary"]),
            encoding="utf-8",
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile a dataset and generate a privacy-safe data dictionary (Modules 3 & 15).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./profile_out", help="Output directory.")
    args = parser.parse_args()
    res = run_profiling(args.input, args.output_dir)
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

"""Modules 14 & 19: Relationship Discovery, Safe Data Integration & Drift Monitoring."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, safe_json_dump, to_json_safe
from inspect_dataset import ingest_file


def discover_relationships(tables: dict[str, pd.DataFrame]) -> list[dict[str, Any]]:
    """Discover candidate join keys and relationship cardinality across multiple tables."""
    names = list(tables.keys())
    relationships: list[dict[str, Any]] = []

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            t1, t2 = names[i], names[j]
            df1, df2 = tables[t1], tables[t2]
            if df1.empty or df2.empty:
                continue

            for c1 in df1.columns:
                for c2 in df2.columns:
                    n1 = str(c1).lower().replace("_", "")
                    n2 = str(c2).lower().replace("_", "")
                    name_match = (n1 == n2) or (n1.endswith("id") and n2.endswith("id") and (n1 in n2 or n2 in n1))
                    if not name_match:
                        continue
                    # Skip floating point continuous columns
                    if pd.api.types.is_float_dtype(df1[c1]) or pd.api.types.is_float_dtype(df2[c2]):
                        continue

                    s1 = df1[c1].dropna().astype(str)
                    s2 = df2[c2].dropna().astype(str)
                    set1, set2 = set(s1.unique()), set(s2.unique())
                    if not set1 or not set2:
                        continue
                    overlap = len(set1 & set2)
                    if overlap == 0:
                        continue

                    jaccard = overlap / len(set1 | set2)
                    u1 = s1.nunique() == len(s1)
                    u2 = s2.nunique() == len(s2)
                    if u1 and u2:
                        cardinality = "1:1"
                    elif u1 and not u2:
                        cardinality = "1:N"
                    elif not u1 and u2:
                        cardinality = "N:1"
                    else:
                        cardinality = "M:N"

                    relationships.append({
                        "left_table": t1,
                        "right_table": t2,
                        "left_key": str(c1),
                        "right_key": str(c2),
                        "cardinality": cardinality,
                        "overlap_distinct_keys": overlap,
                        "jaccard_similarity": round(jaccard, 4),
                        "left_coverage_pct": round(100.0 * overlap / len(set1), 2),
                        "right_coverage_pct": round(100.0 * overlap / len(set2), 2),
                        "safe_auto_join": cardinality != "M:N",
                        "warning": "Many-to-many join risks Cartesian row multiplication; require explicit approval." if cardinality == "M:N" else None,
                    })

    relationships.sort(key=lambda r: (r["safe_auto_join"], r["jaccard_similarity"]), reverse=True)
    return relationships


def safe_join_tables(
    left_df: pd.DataFrame,
    right_df: pd.DataFrame,
    left_key: str,
    right_key: str,
    how: str = "left",
    allow_many_to_many: bool = False,
) -> dict[str, Any]:
    """Execute a cardinality-validated join with unmatched record & multiplication diagnostics."""
    u_left = left_df[left_key].dropna().nunique() == len(left_df[left_key].dropna())
    u_right = right_df[right_key].dropna().nunique() == len(right_df[right_key].dropna())

    if u_left and u_right:
        cardinality = "1:1"
    elif u_left and not u_right:
        cardinality = "1:N"
    elif not u_left and u_right:
        cardinality = "N:1"
    else:
        cardinality = "M:N"

    if cardinality == "M:N" and not allow_many_to_many:
        return {
            "status": "blocked_many_to_many",
            "cardinality": cardinality,
            "error": f"Join on '{left_key}' = '{right_key}' is M:N and risks row multiplication. Pass allow_many_to_many=True to override.",
            "joined_df": None,
        }

    # Align key dtype to string if mixed object/int
    l_copy = left_df.copy()
    r_copy = right_df.copy()
    if l_copy[left_key].dtype != r_copy[right_key].dtype:
        l_copy[left_key] = l_copy[left_key].astype(str)
        r_copy[right_key] = r_copy[right_key].astype(str)

    joined = pd.merge(l_copy, r_copy, left_on=left_key, right_on=right_key, how=how, suffixes=("", "_right"), indicator="_merge_status")
    unmatched_left = int((joined["_merge_status"] == "left_only").sum())
    unmatched_right = int(len(set(r_copy[right_key].dropna()) - set(l_copy[left_key].dropna())))
    joined_clean = joined.drop(columns=["_merge_status"])

    mult_factor = round(len(joined_clean) / max(len(left_df), 1), 4)
    return {
        "status": "joined",
        "how": how,
        "left_key": left_key,
        "right_key": right_key,
        "cardinality": cardinality,
        "left_rows": int(len(left_df)),
        "right_rows": int(len(right_df)),
        "joined_rows": int(len(joined_clean)),
        "row_multiplication_factor": mult_factor,
        "unmatched_left_rows": unmatched_left,
        "unmatched_right_keys": unmatched_right,
        "joined_df": joined_clean,
    }


def check_union_compatibility(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Check whether multiple tables share compatible schemas for vertical union/append."""
    if len(tables) < 2:
        return {"compatible": False, "reason": "Fewer than 2 tables supplied."}
    names = list(tables.keys())
    col_sets = {nm: set(df.columns) for nm, df in tables.items()}
    common = set.intersection(*col_sets.values())
    union = set.union(*col_sets.values())
    missing_by_table = {nm: sorted(list(union - cols)) for nm, cols in col_sets.items() if union - cols}
    dtype_conflicts = []
    for col in sorted(common):
        dtypes = {nm: str(tables[nm][col].dtype) for nm in names}
        if len(set(dtypes.values())) > 1:
            dtype_conflicts.append({"column": col, "dtypes": dtypes})
    return {
        "tables": names,
        "common_columns_count": len(common),
        "total_union_columns_count": len(union),
        "exact_schema_match": len(missing_by_table) == 0 and len(dtype_conflicts) == 0,
        "missing_columns_by_table": missing_by_table,
        "dtype_conflicts": dtype_conflicts,
    }


def compare_drift_and_schema(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    baseline_label: str = "baseline",
    current_label: str = "current",
) -> dict[str, Any]:
    """Module 19: Compare schema changes, missingness shifts, category changes, and distribution drift."""
    base_cols = set(baseline_df.columns)
    curr_cols = set(current_df.columns)
    added_cols = sorted(list(curr_cols - base_cols))
    removed_cols = sorted(list(base_cols - curr_cols))
    common_cols = sorted(list(base_cols & curr_cols))

    dtype_changes = []
    missing_shifts = []
    category_drift = []
    numeric_drift = []

    for col in common_cols:
        b_s, c_s = baseline_df[col], current_df[col]
        if str(b_s.dtype) != str(c_s.dtype):
            dtype_changes.append({"column": col, "baseline_dtype": str(b_s.dtype), "current_dtype": str(c_s.dtype)})

        b_miss = round(100.0 * b_s.isna().mean(), 2) if len(b_s) > 0 else 0.0
        c_miss = round(100.0 * c_s.isna().mean(), 2) if len(c_s) > 0 else 0.0
        if abs(c_miss - b_miss) >= 2.0:
            missing_shifts.append({
                "column": col, "baseline_missing_pct": b_miss, "current_missing_pct": c_miss,
                "delta_pp": round(c_miss - b_miss, 2),
            })

        if pd.api.types.is_numeric_dtype(b_s) and pd.api.types.is_numeric_dtype(c_s) and not pd.api.types.is_bool_dtype(b_s):
            b_num, c_num = b_s.dropna(), c_s.dropna()
            if len(b_num) >= 10 and len(c_num) >= 10:
                ks_stat, ks_p = stats.ks_2samp(b_num, c_num)
                numeric_drift.append({
                    "column": col,
                    "baseline_n": int(len(b_num)),
                    "current_n": int(len(c_num)),
                    "baseline_mean": float(b_num.mean()),
                    "current_mean": float(c_num.mean()),
                    "ks_statistic": round(float(ks_stat), 4),
                    "ks_p_value": round(float(ks_p), 6),
                    "potential_drift_flag": bool(ks_p < 0.01 and ks_stat >= 0.15),
                    "note": "KS test compares empirical distributions; small-sample fluctuations are not definitive operational drift.",
                })
        elif b_s.nunique(dropna=True) <= 50 or c_s.nunique(dropna=True) <= 50:
            b_cats = set(b_s.dropna().astype(str).unique())
            c_cats = set(c_s.dropna().astype(str).unique())
            new_cats = sorted(list(c_cats - b_cats))
            gone_cats = sorted(list(b_cats - c_cats))
            if new_cats or gone_cats:
                category_drift.append({
                    "column": col,
                    "new_categories": new_cats[:20],
                    "removed_categories": gone_cats[:20],
                })

    return {
        "comparison": f"{baseline_label} ({len(baseline_df)} rows) vs {current_label} ({len(current_df)} rows)",
        "schema_changes": {
            "added_columns": added_cols,
            "removed_columns": removed_cols,
            "dtype_changes": dtype_changes,
        },
        "missingness_shifts_gte_2pp": missing_shifts,
        "category_drift": category_drift,
        "numeric_distribution_drift": numeric_drift,
    }


def run_integration(input_paths: list[str | Path], output_dir: str | Path, drift_mode: bool = False) -> dict[str, Any]:
    """Discover relationships across multiple files/sheets and optionally compare drift between first two tables."""
    tables: dict[str, pd.DataFrame] = {}
    for raw in input_paths:
        ing = ingest_file(raw)
        if ing.get("status") == "ingested":
            stem = Path(raw).stem
            for tname, df in ing["tables"].items():
                key = stem if len(ing["tables"]) == 1 else f"{stem}__{tname}"
                tables[key] = df

    out = ensure_dir(output_dir)
    rels = discover_relationships(tables)
    union_compat = check_union_compatibility(tables)
    res: dict[str, Any] = {
        "tables_evaluated": list(tables.keys()),
        "relationships": rels,
        "union_compatibility": union_compat,
    }
    if drift_mode and len(tables) >= 2:
        keys = list(tables.keys())
        res["drift_report"] = compare_drift_and_schema(tables[keys[0]], tables[keys[1]], keys[0], keys[1])

    safe_json_dump(res, out / "integration_report.json")
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover relationships, validate joins, and monitor drift (Modules 14 & 19).")
    parser.add_argument("--inputs", nargs="+", required=True, help="Two or more dataset paths (or multi-sheet workbook).")
    parser.add_argument("--output-dir", default="./integration_out", help="Output directory.")
    parser.add_argument("--drift", action="store_true", help="Run baseline vs. current drift comparison on first two tables.")
    args = parser.parse_args()
    res = run_integration(args.inputs, args.output_dir, args.drift)
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

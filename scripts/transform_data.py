"""Module 13: Data Transformation & Feature Engineering Engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, safe_json_dump, to_json_safe
from inspect_dataset import ingest_file


def engineer_features(
    df: pd.DataFrame,
    table_name: str = "main",
    extract_datetime_parts: bool = True,
    add_ratios: bool = True,
    add_zscores: bool = False,
    bin_skewed: bool = False,
    one_hot_low_card: bool = False,
    max_one_hot_card: int = 8,
    exclude_cols: list[str] | None = None,
) -> dict[str, Any]:
    """Apply documented, leakage-aware feature transformations while preserving source columns."""
    transformed = df.copy(deep=True)
    excluded = set(exclude_cols or [])
    transform_log: list[dict[str, Any]] = []

    def record(col: str, new_cols: list[str], op: str, purpose: str, formula: str, leakage_note: str = "No target leakage") -> None:
        transform_log.append({
            "source_column": col,
            "generated_columns": new_cols,
            "operation": op,
            "purpose": purpose,
            "formula_or_params": formula,
            "leakage_note": leakage_note,
        })

    # 1. Datetime part extraction
    if extract_datetime_parts:
        for col in list(df.columns):
            if col in excluded or col.endswith("__is_outlier") or col.endswith("__was_missing"):
                continue
            if pd.api.types.is_datetime64_any_dtype(transformed[col]):
                s_dt = transformed[col]
                new_names = [f"{col}__year", f"{col}__month", f"{col}__quarter", f"{col}__dayofweek"]
                transformed[new_names[0]] = s_dt.dt.year
                transformed[new_names[1]] = s_dt.dt.month
                transformed[new_names[2]] = s_dt.dt.quarter
                transformed[new_names[3]] = s_dt.dt.dayofweek
                record(col, new_names, "datetime_feature_extraction", "Enable temporal trend and seasonality grouping.", "year, month, quarter, dayofweek (0=Mon)")

    # 2. Domain-neutral derived ratios when clear additive/multiplicative pairs exist
    if add_ratios:
        col_map = {str(c).lower(): str(c) for c in df.columns if c not in excluded}
        if "revenue" in col_map and "cost" in col_map:
            r_col, c_col = col_map["revenue"], col_map["cost"]
            if pd.api.types.is_numeric_dtype(transformed[r_col]) and pd.api.types.is_numeric_dtype(transformed[c_col]):
                transformed["calc_profit"] = transformed[r_col] - transformed[c_col]
                denom = transformed[r_col].replace(0, np.nan)
                transformed["calc_margin_pct"] = (transformed["calc_profit"] / denom) * 100.0
                record(f"{r_col},{c_col}", ["calc_profit", "calc_margin_pct"], "derived_financial_metrics", "Measure unit/order profitability.", f"calc_profit = {r_col} - {c_col}; calc_margin_pct = calc_profit / {r_col} * 100")
        if "clicks" in col_map and "impressions" in col_map:
            cl_col, imp_col = col_map["clicks"], col_map["impressions"]
            if pd.api.types.is_numeric_dtype(transformed[cl_col]) and pd.api.types.is_numeric_dtype(transformed[imp_col]):
                transformed["calc_ctr_pct"] = (transformed[cl_col] / transformed[imp_col].replace(0, np.nan)) * 100.0
                record(f"{cl_col},{imp_col}", ["calc_ctr_pct"], "derived_ctr", "Measure click-through rate.", f"{cl_col} / {imp_col} * 100")

    # 3. Optional standardization (z-score) — explicitly flagged with leakage warning for ML
    if add_zscores:
        for col in list(df.columns):
            if col in excluded or str(col).endswith(("__was_missing", "__is_outlier")):
                continue
            if pd.api.types.is_numeric_dtype(transformed[col]) and not pd.api.types.is_bool_dtype(transformed[col]):
                s = transformed[col].dropna()
                if len(s) > 1 and s.std(ddof=1) > 0 and s.nunique() > 5:
                    mean_v, std_v = float(s.mean()), float(s.std(ddof=1))
                    out_c = f"{col}__zscore"
                    transformed[out_c] = (transformed[col] - mean_v) / std_v
                    record(
                        str(col), [out_c], "zscore_standardization",
                        "Scale numeric variable to zero mean and unit variance for EDA/clustering.",
                        f"mean={mean_v:.4f}, std={std_v:.4f}",
                        leakage_note="Computed on full table; ML pipelines must recompute inside CV/train splits.",
                    )

    # 4. Optional quantile binning
    if bin_skewed:
        for col in list(df.columns):
            if col in excluded or str(col).endswith(("__was_missing", "__is_outlier")):
                continue
            if pd.api.types.is_numeric_dtype(transformed[col]) and not pd.api.types.is_bool_dtype(transformed[col]):
                s = transformed[col].dropna()
                if len(s) >= 20 and s.nunique() >= 8:
                    try:
                        out_c = f"{col}__quartile_bin"
                        transformed[out_c] = pd.qcut(transformed[col], q=4, labels=["Q1_Low", "Q2", "Q3", "Q4_High"], duplicates="drop")
                        record(str(col), [out_c], "quantile_binning", "Segment continuous distribution into 4 quartile buckets.", "q=4 quartile cut")
                    except Exception:
                        pass

    # 5. Optional low-cardinality one-hot encoding
    if one_hot_low_card:
        for col in list(df.columns):
            if col in excluded:
                continue
            s = transformed[col]
            if (pd.api.types.is_string_dtype(s) or s.dtype == object) and 2 <= s.nunique(dropna=True) <= max_one_hot_card:
                dummies = pd.get_dummies(s, prefix=f"{col}__is", dtype=int)
                for dcol in dummies.columns:
                    transformed[dcol] = dummies[dcol]
                record(str(col), list(dummies.columns), "one_hot_encoding", "Convert low-cardinality category into binary indicator columns.", f"max_cardinality={max_one_hot_card}")

    # Validate generated numeric features contain no unexpected infinities
    inf_cols = []
    for col in transformed.columns:
        if pd.api.types.is_numeric_dtype(transformed[col]) and not pd.api.types.is_bool_dtype(transformed[col]):
            if np.isinf(transformed[col].dropna()).any():
                inf_cols.append(str(col))

    return {
        "table_name": table_name,
        "transformed_df": transformed,
        "rows": int(len(transformed)),
        "columns_before": int(len(df.columns)),
        "columns_after": int(len(transformed.columns)),
        "transformations": transform_log,
        "validation": {
            "row_count_preserved": len(transformed) == len(df),
            "infinite_value_columns": inf_cols,
            "passed": (len(transformed) == len(df)) and (len(inf_cols) == 0),
        },
    }


def reshape_aggregate(
    df: pd.DataFrame,
    group_by: list[str],
    agg_col: str,
    agg_func: str = "sum",
) -> pd.DataFrame:
    """Perform validated group-by aggregation."""
    return df.groupby(group_by, dropna=False)[agg_col].agg(agg_func).reset_index()


def run_transformations(
    input_path: str | Path,
    output_dir: str | Path,
    add_zscores: bool = False,
    bin_skewed: bool = False,
    one_hot_low_card: bool = False,
) -> dict[str, Any]:
    """Ingest and transform dataset, exporting transformed CSV and log."""
    ing = ingest_file(input_path)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot transform '{input_path}': {ing.get('error', ing.get('status'))}")

    out = ensure_dir(output_dir)
    summaries: dict[str, Any] = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(input_path).stem
        res = engineer_features(df, label, add_zscores=add_zscores, bin_skewed=bin_skewed, one_hot_low_card=one_hot_low_card)
        t_df = res.pop("transformed_df")
        out_csv = out / f"transformed_{label}.csv"
        t_df.to_csv(out_csv, index=False)
        res["transformed_file"] = str(out_csv)
        safe_json_dump(res, out / f"transform_log_{label}.json")
        summaries[label] = res
    return summaries


def main() -> None:
    parser = argparse.ArgumentParser(description="Transform data and engineer features safely (Module 13).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./transformed_out", help="Output directory.")
    parser.add_argument("--zscores", action="store_true", help="Add z-score standardized columns.")
    parser.add_argument("--bin-skewed", action="store_true", help="Add quartile buckets for continuous columns.")
    parser.add_argument("--one-hot", action="store_true", help="Add one-hot columns for low-cardinality categories.")
    args = parser.parse_args()
    res = run_transformations(args.input, args.output_dir, args.zscores, args.bin_skewed, args.one_hot)
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

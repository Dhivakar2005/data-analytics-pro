"""Modules 6 & 18: Purpose-Driven Exploratory Data Analysis & Automated Insight Discovery."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, is_sensitive_column, load_settings, safe_json_dump, to_json_safe
from inspect_dataset import infer_column_metadata, ingest_file


def _filter_analytical_columns(df: pd.DataFrame, settings: dict[str, Any]) -> dict[str, list[str]]:
    """Select meaningful numeric measures, categorical dimensions, and time columns (excluding flags/IDs)."""
    cols_meta = infer_column_metadata(df, settings)
    measures: list[str] = []
    dimensions: list[str] = []
    time_cols: list[str] = []

    for c in cols_meta:
        cname = c["column_name"]
        if cname.endswith(("__was_missing", "__is_outlier", "__raw_unparsed", "__raw_unparsed_date")) or cname == "__is_exact_duplicate":
            continue
        if c["is_sensitive"]:
            continue
        if c["provisional_role"] == "measure" and pd.api.types.is_numeric_dtype(df[cname]):
            if df[cname].dropna().nunique() > 1:
                measures.append(cname)
        elif c["provisional_role"] == "dimension" and 2 <= c["unique_count"] <= 30:
            dimensions.append(cname)
        elif c["provisional_role"] == "time_index":
            time_cols.append(cname)

    return {"measures": measures, "dimensions": dimensions, "time_cols": time_cols}


def run_eda_dataframe(
    df: pd.DataFrame,
    table_name: str = "main",
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform univariate, bivariate, multivariate, and temporal EDA + Module 18 ranked insights."""
    cfg = settings or load_settings()
    roles = _filter_analytical_columns(df, cfg)
    measures = roles["measures"]
    dimensions = roles["dimensions"]
    time_cols = roles["time_cols"]

    n_rows = len(df)
    univariate_numeric: dict[str, Any] = {}
    for m in measures:
        s = pd.to_numeric(df[m], errors="coerce").dropna()
        if len(s) == 0:
            continue
        q1, q3 = float(s.quantile(0.25)), float(s.quantile(0.75))
        iqr = q3 - q1
        out_cnt = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum()) if iqr > 0 else 0
        univariate_numeric[m] = {
            "n": int(len(s)),
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": float(s.std(ddof=1)) if len(s) > 1 else 0.0,
            "iqr": iqr,
            "skewness": float(s.skew()) if len(s) > 2 else 0.0,
            "iqr_outlier_count": out_cnt,
            "iqr_outlier_pct": round(100.0 * out_cnt / len(s), 2),
        }

    univariate_categorical: dict[str, Any] = {}
    for d in dimensions[:12]:
        s = df[d].dropna().astype(str)
        if len(s) == 0:
            continue
        vc = s.value_counts()
        univariate_categorical[d] = {
            "n": int(len(s)),
            "unique": int(vc.shape[0]),
            "top_categories": [
                {"category": str(k), "count": int(v), "pct": round(100.0 * v / len(s), 2)}
                for k, v in vc.head(10).items()
            ],
        }

    # Missingness co-occurrence summary
    missing_cols = {str(c): round(100.0 * df[c].isna().mean(), 2) for c in df.columns if df[c].isna().any()}

    # Bivariate & Multivariate numeric correlations
    corr_pearson: dict[str, dict[str, float]] = {}
    corr_spearman: dict[str, dict[str, float]] = {}
    strong_pairs: list[dict[str, Any]] = []
    if len(measures) >= 2:
        num_df = df[measures].apply(pd.to_numeric, errors="coerce")
        p_mat = num_df.corr(method="pearson")
        s_mat = num_df.corr(method="spearman")
        corr_pearson = {c: {c2: float(p_mat.loc[c, c2]) for c2 in p_mat.columns} for c in p_mat.index}
        corr_spearman = {c: {c2: float(s_mat.loc[c, c2]) for c2 in s_mat.columns} for c in s_mat.index}

        for i in range(len(measures)):
            for j in range(i + 1, len(measures)):
                c1, c2 = measures[i], measures[j]
                pair_df = num_df[[c1, c2]].dropna()
                if len(pair_df) < 5:
                    continue
                r_val = float(p_mat.loc[c1, c2]) if pd.notna(p_mat.loc[c1, c2]) else 0.0
                rho_val = float(s_mat.loc[c1, c2]) if pd.notna(s_mat.loc[c1, c2]) else 0.0
                if abs(r_val) >= 0.35 or abs(rho_val) >= 0.35:
                    strong_pairs.append({
                        "var_1": c1,
                        "var_2": c2,
                        "n": int(len(pair_df)),
                        "pearson_r": round(r_val, 4),
                        "spearman_rho": round(rho_val, 4),
                        "direction": "positive" if (r_val + rho_val) >= 0 else "negative",
                        "collinear_flag": abs(r_val) >= 0.85,
                    })
        strong_pairs.sort(key=lambda x: max(abs(x["pearson_r"]), abs(x["spearman_rho"])), reverse=True)

    # Numeric vs Categorical grouped summaries (top 5 dimensions x top 4 measures)
    grouped_summaries: list[dict[str, Any]] = []
    for dim in dimensions[:5]:
        for meas in measures[:4]:
            sub = df[[dim, meas]].dropna()
            if len(sub) < 10:
                continue
            sub[meas] = pd.to_numeric(sub[meas], errors="coerce")
            sub = sub.dropna()
            grp = sub.groupby(dim)[meas].agg(["count", "mean", "median", "std"]).reset_index()
            grp = grp[grp["count"] >= 3].sort_values("mean", ascending=False)
            if len(grp) >= 2:
                grouped_summaries.append({
                    "dimension": dim,
                    "measure": meas,
                    "total_n": int(len(sub)),
                    "groups": [
                        {
                            "group": str(row[dim]),
                            "count": int(row["count"]),
                            "mean": round(float(row["mean"]), 4),
                            "median": round(float(row["median"]), 4),
                            "std": round(float(row["std"]), 4) if pd.notna(row["std"]) else 0.0,
                        }
                        for _, row in grp.head(10).iterrows()
                    ],
                })

    # Temporal exploration
    temporal_trends: list[dict[str, Any]] = []
    if time_cols and measures:
        tcol = time_cols[0]
        dt_s = pd.to_datetime(df[tcol], errors="coerce", format="mixed")
        valid_mask = dt_s.notna()
        if valid_mask.sum() >= 6:
            tmp = df.loc[valid_mask, measures[:3]].copy()
            tmp["__period"] = dt_s.loc[valid_mask].dt.to_period("M").astype(str)
            if tmp["__period"].nunique() < 3:
                tmp["__period"] = dt_s.loc[valid_mask].dt.to_period("D").astype(str)
            if tmp["__period"].nunique() >= 3:
                agg = tmp.groupby("__period")[measures[:3]].agg(["count", "sum", "mean"]).sort_index()
                primary_m = measures[0]
                periods = list(agg.index)
                series_vals = [float(v) for v in agg[(primary_m, "sum")].values]
                first_v, last_v = series_vals[0], series_vals[-1]
                pct_chg = ((last_v - first_v) / abs(first_v) * 100.0) if first_v != 0 else None
                temporal_trends.append({
                    "time_column": tcol,
                    "primary_measure": primary_m,
                    "periods_count": len(periods),
                    "first_period": periods[0],
                    "last_period": periods[-1],
                    "first_period_sum": round(first_v, 4),
                    "last_period_sum": round(last_v, 4),
                    "first_to_last_pct_change": round(pct_chg, 2) if pct_chg is not None else None,
                    "period_series": [
                        {"period": p, "count": int(agg.loc[p, (primary_m, "count")]), "sum": round(float(agg.loc[p, (primary_m, "sum")]), 4), "mean": round(float(agg.loc[p, (primary_m, "mean")]), 4)}
                        for p in periods
                    ],
                })

    # Module 18: Automated Evidence-Based Insight Discovery (ranked by evidence strength)
    discovered_insights: list[dict[str, Any]] = []

    for sp in strong_pairs[:5]:
        strength = max(abs(sp["pearson_r"]), abs(sp["spearman_rho"]))
        discovered_insights.append({
            "category": "relationship",
            "relevance_score": round(strength * min(1.0, sp["n"] / 50.0), 4),
            "finding": f"Strong {sp['direction']} association observed between '{sp['var_1']}' and '{sp['var_2']}'.",
            "evidence": f"Pearson r={sp['pearson_r']}, Spearman rho={sp['spearman_rho']} across n={sp['n']} paired records.",
            "metric_and_denominator": f"r={sp['pearson_r']} (n={sp['n']})",
            "interpretation": "Values of the two measures move together consistently across observed records.",
            "limitation": "Correlation reflects observational co-movement only; does not establish causation and may reflect confounding.",
        })

    for gs in grouped_summaries[:5]:
        grps = gs["groups"]
        if len(grps) >= 2 and grps[-1]["mean"] != 0:
            top_g, low_g = grps[0], grps[-1]
            if top_g["count"] >= 5 and low_g["count"] >= 5:
                spread_ratio = abs(top_g["mean"] - low_g["mean"]) / max(abs(low_g["mean"]), 1e-9)
                if spread_ratio >= 0.15:
                    discovered_insights.append({
                        "category": "segment_difference",
                        "relevance_score": round(min(1.0, spread_ratio / 2.0) * min(1.0, gs["total_n"] / 60.0), 4),
                        "finding": f"'{gs['measure']}' varies substantially across '{gs['dimension']}' segments.",
                        "evidence": f"Highest group '{top_g['group']}' mean={top_g['mean']:.2f} (n={top_g['count']}) vs. lowest '{low_g['group']}' mean={low_g['mean']:.2f} (n={low_g['count']}).",
                        "metric_and_denominator": f"Group means over n={gs['total_n']} total records",
                        "interpretation": f"Segment '{top_g['group']}' outperforms '{low_g['group']}' on average {gs['measure']}.",
                        "limitation": "Unadjusted group comparison; differences may reflect segment mix, outliers, or unmeasured covariates.",
                    })

    for m, stats_m in univariate_numeric.items():
        if stats_m["iqr_outlier_pct"] >= 3.0 and stats_m["n"] >= 20:
            discovered_insights.append({
                "category": "unusual_pattern",
                "relevance_score": round(min(0.8, stats_m["iqr_outlier_pct"] / 20.0), 4),
                "finding": f"'{m}' exhibits heavy skew or elevated outlier concentration.",
                "evidence": f"{stats_m['iqr_outlier_count']} IQR outliers ({stats_m['iqr_outlier_pct']}% of n={stats_m['n']}), skewness={stats_m['skewness']:.2f}, mean={stats_m['mean']:.2f} vs. median={stats_m['median']:.2f}.",
                "metric_and_denominator": f"{stats_m['iqr_outlier_count']}/{stats_m['n']} observations",
                "interpretation": "Mean is pulled by extreme values relative to the median; non-parametric summaries are safer.",
                "limitation": "Outliers may represent valid high-value records rather than measurement errors.",
            })

    for tt in temporal_trends:
        if tt["first_to_last_pct_change"] is not None and abs(tt["first_to_last_pct_change"]) >= 10.0:
            discovered_insights.append({
                "category": "temporal_trend",
                "relevance_score": round(min(0.95, abs(tt["first_to_last_pct_change"]) / 100.0), 4),
                "finding": f"'{tt['primary_measure']}' changed by {tt['first_to_last_pct_change']:+.1f}% from {tt['first_period']} to {tt['last_period']}.",
                "evidence": f"Period sum moved from {tt['first_period_sum']:,.2f} to {tt['last_period_sum']:,.2f} across {tt['periods_count']} observed periods.",
                "metric_and_denominator": f"{tt['periods_count']} time periods",
                "interpretation": "Indicates a directional shift between start and end periods; inspect intermediate periods for seasonality or partial period cutoffs.",
                "limitation": "Endpoint comparisons can be distorted by partial boundary periods or seasonal timing.",
            })

    discovered_insights.sort(key=lambda x: x["relevance_score"], reverse=True)

    return {
        "table_name": table_name,
        "rows_analyzed": int(n_rows),
        "selected_roles": roles,
        "univariate_numeric": univariate_numeric,
        "univariate_categorical": univariate_categorical,
        "missingness_summary": missing_cols,
        "correlation_pearson": corr_pearson,
        "correlation_spearman": corr_spearman,
        "notable_correlations": strong_pairs,
        "grouped_comparisons": grouped_summaries,
        "temporal_exploration": temporal_trends,
        "discovered_insights": discovered_insights,
    }


def run_eda(input_path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Run EDA on ingested dataset and save structured JSON output."""
    ing = ingest_file(input_path)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot run EDA on '{input_path}': {ing.get('error', ing.get('status'))}")
    out = ensure_dir(output_dir)
    results: dict[str, Any] = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(input_path).stem
        res = run_eda_dataframe(df, label)
        results[label] = res
        safe_json_dump(res, out / f"eda_{label}.json")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Exploratory Data Analysis & Insight Discovery (Modules 6 & 18).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./eda_out", help="Output directory.")
    args = parser.parse_args()
    res = run_eda(args.input, args.output_dir)
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

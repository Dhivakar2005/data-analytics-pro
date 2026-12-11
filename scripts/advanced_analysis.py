"""Modules 8 & 17: Justified Advanced Analytics, ML (with Leakage Guards) & Business/Customer Analytics."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.cluster import KMeans
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
    silhouette_score,
)
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, load_settings, safe_json_dump, to_json_safe
from exploratory_analysis import _filter_analytical_columns
from inspect_dataset import infer_column_metadata, ingest_file

STOPWORDS = {"the", "a", "an", "and", "or", "to", "of", "in", "for", "on", "with", "is", "was", "are", "be", "this", "that", "it", "at", "by", "from", "as"}


def run_clustering_and_anomalies(df: pd.DataFrame, measures: list[str], seed: int = 42) -> dict[str, Any]:
    """Run justified KMeans clustering and IsolationForest anomaly detection on numeric measures."""
    if len(df) < 50 or len(measures) < 2:
        return {
            "clustering": {"status": "skipped_insufficient_data", "reason": "Requires >= 50 rows and >= 2 distinct numeric measures."},
            "anomaly_detection": {"status": "skipped_insufficient_data", "reason": "Requires >= 50 rows and >= 2 distinct numeric measures."},
        }

    X = df[measures[:8]].apply(pd.to_numeric, errors="coerce")
    valid_mask = X.notna().all(axis=1)
    X_clean = X.loc[valid_mask]
    if len(X_clean) < 50:
        return {
            "clustering": {"status": "skipped_insufficient_data", "reason": f"Only {len(X_clean)} complete rows across numeric measures (< 50)."},
            "anomaly_detection": {"status": "skipped_insufficient_data", "reason": f"Only {len(X_clean)} complete rows across numeric measures (< 50)."},
        }

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_clean)

    # Choose optimal k via silhouette score across 2..5
    best_k, best_sil, best_labels = 2, -1.0, None
    max_k = min(5, len(X_clean) - 1)
    for k in range(2, max_k + 1):
        km = KMeans(n_clusters=k, random_state=seed, n_init=10)
        labels = km.fit_predict(X_scaled)
        sil = float(silhouette_score(X_scaled, labels))
        if sil > best_sil:
            best_k, best_sil, best_labels = k, sil, labels

    cluster_profiles = []
    if best_labels is not None:
        prof_df = X_clean.copy()
        prof_df["__cluster"] = best_labels
        for cid, grp in prof_df.groupby("__cluster"):
            cluster_profiles.append({
                "cluster_id": int(cid),
                "size": int(len(grp)),
                "pct": round(100.0 * len(grp) / len(prof_df), 2),
                "feature_means": {c: round(float(grp[c].mean()), 4) for c in X_clean.columns},
            })

    iso = IsolationForest(contamination=0.05, random_state=seed)
    preds = iso.fit_predict(X_scaled)
    anom_mask = preds == -1
    anom_indices = X_clean.index[anom_mask].tolist()[:20]

    return {
        "clustering": {
            "status": "completed",
            "features_used": list(X_clean.columns),
            "n_rows_clustered": int(len(X_clean)),
            "optimal_k": best_k,
            "silhouette_score": round(best_sil, 4),
            "cluster_quality_note": "Silhouette > 0.50 suggests strong separation; < 0.25 indicates weak/overlapping clusters.",
            "clusters": cluster_profiles,
            "random_seed": seed,
        },
        "anomaly_detection": {
            "status": "completed",
            "method": "IsolationForest (contamination=0.05)",
            "features_used": list(X_clean.columns),
            "n_evaluated": int(len(X_clean)),
            "anomalies_flagged": int(anom_mask.sum()),
            "anomaly_pct": round(100.0 * anom_mask.sum() / len(X_clean), 2),
            "sample_anomalous_row_indices": [int(i) if isinstance(i, (int, np.integer)) else str(i) for i in anom_indices],
            "limitation": "Flagged anomalies reflect multivariate isolation score only and require domain review before treatment.",
            "random_seed": seed,
        },
    }


def run_predictive_model(
    df: pd.DataFrame,
    target_col: str,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Train & evaluate a leakage-guarded predictive model against a dummy baseline."""
    cfg = settings or load_settings()
    seed = int(cfg.get("random_seed", 42))
    min_rows = int(cfg.get("analytics", {}).get("min_rows_for_ml", 50))
    test_size = float(cfg.get("analytics", {}).get("test_size", 0.2))
    cv_folds = int(cfg.get("analytics", {}).get("cv_folds", 5))

    if target_col not in df.columns:
        return {"status": "failed", "reason": f"Target column '{target_col}' not found."}

    work = df[df[target_col].notna()].copy()
    if len(work) < min_rows:
        return {"status": "skipped_insufficient_data", "reason": f"Only {len(work)} non-null target rows (< {min_rows})."}

    cols_meta = infer_column_metadata(work, cfg)
    exclude_cols = {target_col}
    for c in cols_meta:
        cname = c["column_name"]
        if (
            c["provisional_role"] in ("candidate_primary_key", "empty", "free_text")
            or c["is_sensitive"]
            or cname.endswith(("__was_missing", "__is_outlier", "__raw_unparsed", "__raw_unparsed_date"))
            or cname == "__is_exact_duplicate"
        ):
            exclude_cols.add(cname)

    feature_cols = [c for c in work.columns if c not in exclude_cols]
    # Also drop datetime columns (or extract numeric epoch? Better: exclude raw datetime to avoid leak, keep engineered parts)
    feature_cols = [c for c in feature_cols if not pd.api.types.is_datetime64_any_dtype(work[c])]
    if not feature_cols:
        return {"status": "skipped_insufficient_data", "reason": "No valid non-identifier, non-leaky feature columns remaining."}

    y = work[target_col]
    X = work[feature_cols]

    is_classification = (not pd.api.types.is_numeric_dtype(y)) or pd.api.types.is_bool_dtype(y) or (y.nunique() <= 10 and pd.api.types.is_integer_dtype(y))
    if is_classification and y.nunique() < 2:
        return {"status": "skipped_insufficient_data", "reason": "Target column has < 2 distinct classes."}
    if (not is_classification) and float(pd.to_numeric(y, errors="coerce").std()) == 0:
        return {"status": "skipped_insufficient_data", "reason": "Numeric target has zero variance."}

    num_feats = [c for c in feature_cols if pd.api.types.is_numeric_dtype(X[c]) and not pd.api.types.is_bool_dtype(X[c])]
    cat_feats = [c for c in feature_cols if c not in num_feats and X[c].nunique(dropna=True) <= 30]
    if not num_feats and not cat_feats:
        return {"status": "skipped_insufficient_data", "reason": "No usable numeric or bounded-cardinality categorical features."}

    X = X[num_feats + cat_feats]

    transformers = []
    if num_feats:
        transformers.append(("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_feats))
    if cat_feats:
        transformers.append(("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), cat_feats))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")

    if is_classification:
        le = LabelEncoder()
        y_enc = pd.Series(le.fit_transform(y.astype(str)), index=y.index)
        min_cls = int(y_enc.value_counts().min())
        stratify_arg = y_enc if min_cls >= 2 else None
        X_tr, X_te, y_tr, y_te = train_test_split(X, y_enc, test_size=test_size, random_state=seed, stratify=stratify_arg)

        baseline = Pipeline([("prep", preprocessor), ("clf", DummyClassifier(strategy="most_frequent"))])
        model = Pipeline([("prep", preprocessor), ("clf", RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=seed))])

        baseline.fit(X_tr, y_tr.to_numpy())
        model.fit(X_tr, y_tr.to_numpy())

        base_pred = baseline.predict(X_te)
        mod_pred = model.predict(X_te)
        n_splits = min(cv_folds, max(2, min_cls))
        cv_scores = cross_val_score(model, X_tr, y_tr.to_numpy(), cv=n_splits, scoring="f1_macro") if min_cls >= 2 else np.array([])

        # Feature importances
        feat_names = model.named_steps["prep"].get_feature_names_out()
        importances = model.named_steps["clf"].feature_importances_
        top_feats = sorted(
            [{"feature": str(fn), "importance": round(float(imp), 4)} for fn, imp in zip(feat_names, importances)],
            key=lambda d: d["importance"],
            reverse=True,
        )[:10]

        mod_f1 = float(f1_score(y_te, mod_pred, average="macro", zero_division=0))
        base_f1 = float(f1_score(y_te, base_pred, average="macro", zero_division=0))

        return {
            "status": "completed",
            "task_type": "classification",
            "target": target_col,
            "train_rows": int(len(X_tr)),
            "test_rows": int(len(X_te)),
            "features_used": num_feats + cat_feats,
            "excluded_columns": sorted(list(exclude_cols)),
            "baseline_model": "DummyClassifier(most_frequent)",
            "baseline_metrics": {
                "accuracy": round(float(accuracy_score(y_te, base_pred)), 4),
                "f1_macro": round(base_f1, 4),
            },
            "model_name": "RandomForestClassifier(class_weight='balanced')",
            "test_metrics": {
                "accuracy": round(float(accuracy_score(y_te, mod_pred)), 4),
                "balanced_accuracy": round(float(balanced_accuracy_score(y_te, mod_pred)), 4),
                "f1_macro": round(mod_f1, 4),
            },
            "beats_baseline": bool(mod_f1 > base_f1),
            "cv_f1_macro_mean": round(float(cv_scores.mean()), 4) if len(cv_scores) > 0 else None,
            "top_feature_importances": top_feats,
            "leakage_safeguards": "Train/test split performed prior to fitting SimpleImputer/StandardScaler/OneHotEncoder; identifier & audit columns excluded.",
            "limitations": "Model metrics reflect exploratory holdout performance on observed features; verify temporal/domain leakage before operational use.",
            "random_seed": seed,
        }

    # Regression
    y_num = pd.to_numeric(y, errors="coerce")
    X_tr, X_te, y_tr, y_te = train_test_split(X, y_num, test_size=test_size, random_state=seed)
    baseline = Pipeline([("prep", preprocessor), ("reg", DummyRegressor(strategy="median"))])
    model = Pipeline([("prep", preprocessor), ("reg", RandomForestRegressor(n_estimators=100, random_state=seed))])

    baseline.fit(X_tr, y_tr)
    model.fit(X_tr, y_tr)
    base_pred = baseline.predict(X_te)
    mod_pred = model.predict(X_te)

    n_splits = min(cv_folds, max(2, len(X_tr) // 10))
    cv_scores = cross_val_score(model, X_tr, y_tr, cv=n_splits, scoring="r2") if len(X_tr) >= 20 else np.array([])

    feat_names = model.named_steps["prep"].get_feature_names_out()
    importances = model.named_steps["reg"].feature_importances_
    top_feats = sorted(
        [{"feature": str(fn), "importance": round(float(imp), 4)} for fn, imp in zip(feat_names, importances)],
        key=lambda d: d["importance"],
        reverse=True,
    )[:10]

    mod_rmse = float(root_mean_squared_error(y_te, mod_pred))
    base_rmse = float(root_mean_squared_error(y_te, base_pred))

    return {
        "status": "completed",
        "task_type": "regression",
        "target": target_col,
        "train_rows": int(len(X_tr)),
        "test_rows": int(len(X_te)),
        "features_used": num_feats + cat_feats,
        "excluded_columns": sorted(list(exclude_cols)),
        "baseline_model": "DummyRegressor(median)",
        "baseline_metrics": {
            "mae": round(float(mean_absolute_error(y_te, base_pred)), 4),
            "rmse": round(base_rmse, 4),
            "r2": round(float(r2_score(y_te, base_pred)), 4),
        },
        "model_name": "RandomForestRegressor",
        "test_metrics": {
            "mae": round(float(mean_absolute_error(y_te, mod_pred)), 4),
            "rmse": round(mod_rmse, 4),
            "r2": round(float(r2_score(y_te, mod_pred)), 4),
        },
        "beats_baseline": bool(mod_rmse < base_rmse),
        "cv_r2_mean": round(float(cv_scores.mean()), 4) if len(cv_scores) > 0 else None,
        "top_feature_importances": top_feats,
        "leakage_safeguards": "Train/test split performed prior to fitting SimpleImputer/StandardScaler/OneHotEncoder; identifier & audit columns excluded.",
        "limitations": "Exploratory regression fit; check residual diagnostics and potential collinearity before deployment.",
        "random_seed": seed,
    }


def run_business_analytics(df: pd.DataFrame, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Module 17: Pareto/ABC analysis, RFM segmentation, Cohort retention, and Text summary where applicable."""
    cfg = settings or load_settings()
    roles = _filter_analytical_columns(df, cfg)
    cols_meta = infer_column_metadata(df, cfg)
    results: dict[str, Any] = {}

    # 1. Pareto / ABC Analysis (dimension + positive numeric measure)
    pos_measures = [m for m in roles["measures"] if (pd.to_numeric(df[m], errors="coerce").dropna() >= 0).all() and pd.to_numeric(df[m], errors="coerce").sum() > 0]
    if roles["dimensions"] and pos_measures:
        dim = roles["dimensions"][0]
        meas = pos_measures[0]
        agg = df.groupby(dim, dropna=False)[meas].sum().sort_values(ascending=False)
        total = float(agg.sum())
        if total > 0 and len(agg) >= 3:
            cum_pct = (agg.cumsum() / total) * 100.0
            n_80 = int((cum_pct <= 80.0).sum()) + 1
            results["pareto_analysis"] = {
                "status": "completed",
                "dimension": dim,
                "measure": meas,
                "total_value": round(total, 4),
                "total_categories": int(len(agg)),
                "top_categories_for_80pct": min(n_80, len(agg)),
                "top_20pct_share": round(float(agg.head(max(1, int(0.2 * len(agg)))).sum() / total * 100.0), 2),
                "abc_breakdown": [
                    {"category": str(k), "value": round(float(v), 4), "share_pct": round(float(v / total * 100.0), 2), "cum_pct": round(float(cum_pct.loc[k]), 2)}
                    for k, v in agg.head(10).items()
                ],
            }

    # 2. RFM & Cohort Retention (requires customer/entity ID + date + monetary measure)
    cust_cols = [c["column_name"] for c in cols_meta if any(k in c["column_name"].lower() for k in ("customer", "client", "user", "member", "account"))]
    if cust_cols and roles["time_cols"] and pos_measures:
        cid = cust_cols[0]
        tcol = roles["time_cols"][0]
        mcol = pos_measures[0]
        tmp = df[[cid, tcol, mcol]].copy()
        tmp[tcol] = pd.to_datetime(tmp[tcol], errors="coerce", format="mixed")
        tmp[mcol] = pd.to_numeric(tmp[mcol], errors="coerce")
        tmp = tmp.dropna()
        if len(tmp) >= 10 and tmp[cid].nunique() >= 5:
            ref_date = tmp[tcol].max() + pd.Timedelta(days=1)
            rfm = tmp.groupby(cid).agg(
                recency_days=(tcol, lambda s: int((ref_date - s.max()).days)),
                frequency=(tcol, "count"),
                monetary=(mcol, "sum"),
            )
            results["rfm_summary"] = {
                "status": "completed",
                "customer_column": cid,
                "unique_customers": int(len(rfm)),
                "recency_days_median": round(float(rfm["recency_days"].median()), 2),
                "frequency_mean": round(float(rfm["frequency"].mean()), 2),
                "monetary_median": round(float(rfm["monetary"].median()), 2),
                "monetary_mean": round(float(rfm["monetary"].mean()), 2),
            }

            # Cohort retention by first activity month
            tmp["__period"] = tmp[tcol].dt.to_period("M")
            if tmp["__period"].nunique() >= 2:
                first_p = tmp.groupby(cid)["__period"].transform("min")
                tmp["__cohort"] = first_p.astype(str)
                tmp["__cohort_idx"] = (tmp["__period"].dt.year - first_p.dt.year) * 12 + (tmp["__period"].dt.month - first_p.dt.month)
                coh = tmp.groupby(["__cohort", "__cohort_idx"])[cid].nunique().unstack(fill_value=0)
                if 0 in coh.columns and (coh[0] > 0).all():
                    ret = coh.div(coh[0], axis=0).round(4) * 100.0
                    results["cohort_retention"] = {
                        "status": "completed",
                        "cohorts_count": int(len(ret)),
                        "month_1_avg_retention_pct": round(float(ret[1].mean()), 2) if 1 in ret.columns else None,
                    }

    # 3. Free-text keyword summary (non-sensitive free_text columns)
    text_cols = [c["column_name"] for c in cols_meta if c["provisional_role"] == "free_text" and not c["is_sensitive"]]
    if text_cols:
        tc = text_cols[0]
        tokens: Counter[str] = Counter()
        for txt in df[tc].dropna().astype(str).head(1000):
            words = re.findall(r"[a-zA-Z]{3,}", txt.lower())
            tokens.update(w for w in words if w not in STOPWORDS)
        results["text_keyword_summary"] = {
            "status": "completed",
            "column": tc,
            "top_keywords": [{"token": tok, "count": cnt} for tok, cnt in tokens.most_common(15)],
        }

    return results


def run_advanced_analysis(
    df: pd.DataFrame,
    table_name: str = "main",
    target_col: str | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run justified advanced analytics (Module 8) and business analytics (Module 17)."""
    cfg = settings or load_settings()
    seed = int(cfg.get("random_seed", 42))
    roles = _filter_analytical_columns(df, cfg)

    unsupervised = run_clustering_and_anomalies(df, roles["measures"], seed)
    predictive = (
        run_predictive_model(df, target_col, cfg)
        if target_col
        else {"status": "skipped_not_requested", "reason": "No target variable specified; predictive modeling skipped unless justified by objective."}
    )
    business = run_business_analytics(df, cfg)

    return {
        "table_name": table_name,
        "clustering": unsupervised["clustering"],
        "anomaly_detection": unsupervised["anomaly_detection"],
        "predictive_modeling": predictive,
        "business_analytics": business,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run justified ML & business analytics (Modules 8 & 17).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./advanced_out", help="Output directory.")
    parser.add_argument("--target", default=None, help="Optional target column for predictive modeling.")
    args = parser.parse_args()

    ing = ingest_file(args.input)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot run advanced analysis on '{args.input}': {ing.get('error', ing.get('status'))}")

    out = ensure_dir(args.output_dir)
    results = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(args.input).stem
        res = run_advanced_analysis(df, label, target_col=args.target)
        results[label] = res
        safe_json_dump(res, out / f"advanced_{label}.json")
    print(json.dumps(to_json_safe(results), indent=2))


if __name__ == "__main__":
    main()

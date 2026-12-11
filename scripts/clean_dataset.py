"""Module 5: Advanced, Auditable Data Cleaning with Strict Safeguards."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, load_cleaning_rules, load_settings, safe_json_dump, to_json_safe
from inspect_dataset import infer_column_metadata, ingest_file
from validate_data import validate_cleaning_reconciliation


def clean_dataframe(
    df: pd.DataFrame,
    table_name: str = "main",
    rules: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
    approve_destructive: bool = False,
    impute_low_missing: bool = False,
) -> dict[str, Any]:
    """Apply conservative, auditable cleaning to a copy of df and emit audit + reconciliation logs."""
    cfg_rules = rules or load_cleaning_rules()
    cfg_settings = settings or load_settings()
    safeguards = cfg_rules.get("safeguards", {})

    before_df = df.copy(deep=True)
    cleaned = df.copy(deep=True)
    audit_log: list[dict[str, Any]] = []
    unresolved_issues: list[dict[str, Any]] = []
    pending_decisions: list[dict[str, Any]] = []
    step_num = 1

    def log_step(col: str, op: str, reason: str, r_before: int, r_after: int, modified: int, reversible: bool = True, details: Any = None) -> None:
        nonlocal step_num
        audit_log.append({
            "step": step_num,
            "column": col,
            "operation": op,
            "reason": reason,
            "rows_before": int(r_before),
            "rows_after": int(r_after),
            "cells_modified": int(modified),
            "reversible": reversible,
            "details": details,
        })
        step_num += 1

    if len(cleaned) == 0:
        return {
            "table_name": table_name,
            "cleaned_df": cleaned,
            "audit_log": audit_log,
            "unresolved_issues": [{"column": "*", "issue": "Empty dataset; no cleaning steps executed."}],
            "pending_decisions": pending_decisions,
            "before_after_comparison": {"rows_before": 0, "rows_after": 0},
            "reconciliation": {"validation_passed": True, "checks": []},
        }

    # 1. Text normalization & null token standardization
    null_tokens = set(cfg_rules.get("text_normalization", {}).get("standardize_null_tokens", []))
    strip_ws = cfg_rules.get("text_normalization", {}).get("strip_whitespace", True)
    collapse_ws = cfg_rules.get("text_normalization", {}).get("collapse_internal_spaces", True)

    for col in list(cleaned.columns):
        s = cleaned[col]
        if pd.api.types.is_string_dtype(s) or s.dtype == object:
            mask_non_null = s.notna()
            str_vals = s[mask_non_null].astype(str)
            orig_vals = str_vals.copy()

            if strip_ws:
                str_vals = str_vals.str.strip()
            if collapse_ws:
                str_vals = str_vals.str.replace(r"\s+", " ", regex=True)

            is_null_tok = str_vals.isin(null_tokens)
            changed_ws = int((str_vals != orig_vals).sum())
            nullified = int(is_null_tok.sum())

            if changed_ws > 0 or nullified > 0:
                new_col = s.copy()
                new_col.loc[mask_non_null] = str_vals
                if nullified > 0:
                    new_col.loc[str_vals[is_null_tok].index] = np.nan
                cleaned[col] = new_col
                if changed_ws > 0:
                    log_step(str(col), "text_whitespace_normalization", "Trimmed and normalized whitespace.", len(cleaned), len(cleaned), changed_ws)
                if nullified > 0:
                    log_step(str(col), "null_token_standardization", "Converted string null placeholders (e.g. NA/null/-) to true NaN.", len(cleaned), len(cleaned), nullified)

    # 2. Type coercion (currency/numeric strings, boolean strings, dates) using inferred metadata
    cols_meta = infer_column_metadata(cleaned, cfg_settings)
    min_parse_rate = float(cfg_rules.get("type_coercion", {}).get("min_parse_success_rate", 0.90))
    currency_chars = cfg_rules.get("type_coercion", {}).get("strip_currency_symbols", ["$", "€", "£", "¥", ","])
    escape_chars = "".join(re.escape(c) for c in currency_chars)

    for cmeta in cols_meta:
        col = cmeta["column_name"]
        stype = cmeta["semantic_type"]
        s = cleaned[col]
        non_null = s.dropna()
        if len(non_null) == 0:
            continue

        if stype == "numeric_string" and cfg_rules.get("type_coercion", {}).get("coerce_numeric_strings", True):
            stripped = non_null.astype(str).str.replace(f"[{escape_chars}\\s]", "", regex=True)
            parsed = pd.to_numeric(stripped, errors="coerce")
            success_rate = float(parsed.notna().mean())
            if success_rate >= min_parse_rate:
                full_stripped = s.astype(str).where(s.notna(), np.nan)
                full_stripped = full_stripped.str.replace(f"[{escape_chars}\\s]", "", regex=True) if s.notna().any() else full_stripped
                coerced = pd.to_numeric(full_stripped, errors="coerce")
                failed_cnt = int((s.notna() & coerced.isna()).sum())
                # Preserve raw values in side column if any tokens failed coercion
                if failed_cnt > 0:
                    cleaned[f"{col}__raw_unparsed"] = s.where(s.notna() & coerced.isna(), np.nan)
                    unresolved_issues.append({
                        "column": col,
                        "issue": f"{failed_cnt} values failed numeric coercion; preserved in '{col}__raw_unparsed'.",
                    })
                cleaned[col] = coerced
                log_step(col, "coerce_numeric_string", f"Parsed numeric/currency strings (success rate {success_rate:.1%}).", len(cleaned), len(cleaned), len(non_null))

        elif stype == "boolean_string":
            bool_cfg = cfg_rules.get("type_coercion", {}).get("coerce_boolean_tokens", {})
            t_set = set(bool_cfg.get("true", ["true", "yes", "y", "1", "t"]))
            f_set = set(bool_cfg.get("false", ["false", "no", "n", "0", "f"]))
            low = non_null.astype(str).str.strip().str.lower()
            if set(low.unique()).issubset(t_set | f_set):
                mapped = s.map(lambda v: True if pd.notna(v) and str(v).strip().lower() in t_set else (False if pd.notna(v) and str(v).strip().lower() in f_set else pd.NA))
                cleaned[col] = mapped.astype("boolean")
                log_step(col, "coerce_boolean_string", "Standardized boolean text tokens to nullable boolean dtype.", len(cleaned), len(cleaned), len(non_null))

        elif stype == "datetime_string" and cfg_rules.get("dates", {}).get("parse_mixed_formats", True):
            parsed_dt = pd.to_datetime(s, errors="coerce", format="mixed")
            valid_rate = float(parsed_dt[s.notna()].notna().mean()) if s.notna().any() else 0.0
            if valid_rate >= min_parse_rate:
                failed_dt = int((s.notna() & parsed_dt.isna()).sum())
                if failed_dt > 0:
                    cleaned[f"{col}__raw_unparsed_date"] = s.where(s.notna() & parsed_dt.isna(), np.nan)
                    unresolved_issues.append({
                        "column": col,
                        "issue": f"{failed_dt} invalid date strings could not be parsed; preserved in '{col}__raw_unparsed_date'.",
                    })
                cleaned[col] = parsed_dt
                log_step(col, "standardize_datetime", f"Parsed mixed date/time strings to datetime64 (success rate {valid_rate:.1%}).", len(cleaned), len(cleaned), int(parsed_dt.notna().sum()))

        elif stype == "categorical" and cmeta["unique_count"] <= 50 and (pd.api.types.is_string_dtype(s) or s.dtype == object):
            # Normalize casing variants when they collapse cleanly to a canonical form
            str_non_null = non_null.astype(str)
            lowered = str_non_null.str.lower()
            if lowered.nunique() < str_non_null.nunique():
                # Choose most frequent original casing per lowered group
                canonical_map: dict[str, str] = {}
                for low_val, grp in str_non_null.groupby(lowered):
                    canonical_map[str(low_val)] = str(grp.value_counts().index[0])
                mapped_series = s.apply(lambda v: canonical_map.get(str(v).lower(), v) if pd.notna(v) else v)
                changed_case = int((mapped_series[s.notna()].astype(str) != str_non_null).sum())
                if changed_case > 0:
                    cleaned[col] = mapped_series
                    log_step(col, "categorical_case_standardization", "Merged case-only variants to most frequent canonical label.", len(cleaned), len(cleaned), changed_case, details={"canonical_map": canonical_map})

    # 3. Exact duplicate handling (with safeguard threshold check)
    dup_count = int(cleaned.duplicated().sum())
    if dup_count > 0:
        dup_pct = 100.0 * dup_count / max(len(cleaned), 1)
        max_auto_drop_pct = float(safeguards.get("require_approval_for_row_drop_pct_above", 10.0))
        if cfg_rules.get("duplicates", {}).get("default_action") == "remove_exact_duplicates":
            if dup_pct > max_auto_drop_pct and not approve_destructive:
                cleaned["__is_exact_duplicate"] = cleaned.duplicated(keep="first")
                pending_decisions.append({
                    "decision_id": "DEC-DUP-001",
                    "issue": f"{dup_count} exact duplicate rows ({dup_pct:.2f}%) exceed auto-drop threshold ({max_auto_drop_pct}%).",
                    "action_taken": "Preserved all rows and added '__is_exact_duplicate' flag.",
                    "options": ["Pass --approve-destructive to drop exact duplicates", "Keep flagged rows if repeated events are valid"],
                })
                log_step("__row__", "flag_exact_duplicates", "Flagged duplicates without deletion due to >10% safeguard threshold.", len(cleaned), len(cleaned), dup_count)
            else:
                r_before = len(cleaned)
                cleaned = cleaned.drop_duplicates(keep=cfg_rules.get("duplicates", {}).get("keep", "first")).reset_index(drop=True)
                log_step("__row__", "remove_exact_duplicates", "Removed exact full-row duplicates (first occurrence kept).", r_before, len(cleaned), r_before - len(cleaned), reversible=False)

    # 4. Missing-value flagging & optional conservative per-column imputation
    safe_impute_pct = float(cfg_rules.get("missing_values", {}).get("numeric_safe_impute_threshold_pct", 5.0))
    for col in list(df.columns):
        if col not in cleaned.columns:
            continue
        miss_cnt = int(cleaned[col].isna().sum())
        if miss_cnt == 0:
            continue
        miss_pct = 100.0 * miss_cnt / max(len(cleaned), 1)
        cleaned[f"{col}__was_missing"] = cleaned[col].isna()
        log_step(str(col), "add_missing_indicator", f"Recorded missingness indicator for {miss_cnt} missing values ({miss_pct:.2f}%).", len(cleaned), len(cleaned), miss_cnt)

        if impute_low_missing and pd.api.types.is_numeric_dtype(cleaned[col]) and not pd.api.types.is_bool_dtype(cleaned[col]):
            if miss_pct <= safe_impute_pct:
                skew = abs(float(cleaned[col].skew())) if cleaned[col].notna().sum() > 2 else 0.0
                strategy = "median" if skew >= 1.0 else "mean"
                fill_val = float(cleaned[col].median() if strategy == "median" else cleaned[col].mean())
                cleaned[col] = cleaned[col].fillna(fill_val)
                log_step(str(col), f"impute_numeric_{strategy}", f"Imputed <= {safe_impute_pct}% missing numeric values using {strategy}={fill_val:.4f} (skew={skew:.2f}).", len(cleaned), len(cleaned), miss_cnt)
            else:
                unresolved_issues.append({
                    "column": str(col),
                    "issue": f"Missingness {miss_pct:.2f}% exceeds conservative auto-impute limit ({safe_impute_pct}%); left un-imputed.",
                })
        else:
            unresolved_issues.append({
                "column": str(col),
                "issue": f"{miss_cnt} missing values ({miss_pct:.2f}%) preserved with '{col}__was_missing' flag (conservative default).",
            })

    # 5. Outlier investigation & indicator flags (NEVER auto-delete)
    iqr_mult = float(cfg_rules.get("outliers", {}).get("iqr_multiplier", 1.5))
    for col in list(df.columns):
        if col not in cleaned.columns:
            continue
        if pd.api.types.is_numeric_dtype(cleaned[col]) and not pd.api.types.is_bool_dtype(cleaned[col]):
            s_num = cleaned[col].dropna()
            if len(s_num) >= 10 and s_num.nunique() > 5:
                q1, q3 = float(s_num.quantile(0.25)), float(s_num.quantile(0.75))
                iqr = q3 - q1
                if iqr > 0:
                    low_b, high_b = q1 - iqr_mult * iqr, q3 + iqr_mult * iqr
                    out_mask = (cleaned[col] < low_b) | (cleaned[col] > high_b)
                    out_cnt = int(out_mask.sum())
                    if out_cnt > 0:
                        cleaned[f"{col}__is_outlier"] = out_mask.fillna(False)
                        log_step(str(col), "flag_iqr_outliers", f"Flagged {out_cnt} IQR outliers outside [{low_b:.3f}, {high_b:.3f}] without removing rows.", len(cleaned), len(cleaned), out_cnt)

    comparison = {
        "rows_before": int(len(before_df)),
        "rows_after": int(len(cleaned)),
        "rows_removed": int(len(before_df) - len(cleaned)),
        "columns_before": int(len(before_df.columns)),
        "columns_after": int(len(cleaned.columns)),
        "indicator_columns_added": int(len(cleaned.columns) - len(before_df.columns)),
        "missing_cells_original_cols_before": int(before_df.isna().sum().sum()),
        "missing_cells_original_cols_after": int(cleaned[[c for c in before_df.columns if c in cleaned.columns]].isna().sum().sum()),
        "duplicate_rows_before": int(before_df.duplicated().sum()),
        "duplicate_rows_after": int(cleaned[[c for c in before_df.columns if c in cleaned.columns]].duplicated().sum()),
    }

    reconciliation = validate_cleaning_reconciliation(before_df, cleaned, audit_log)

    return {
        "table_name": table_name,
        "cleaned_df": cleaned,
        "audit_log": audit_log,
        "unresolved_issues": unresolved_issues,
        "pending_decisions": pending_decisions,
        "before_after_comparison": comparison,
        "reconciliation": reconciliation,
    }


def run_cleaning(
    input_path: str | Path,
    output_dir: str | Path,
    approve_destructive: bool = False,
    impute_low_missing: bool = False,
) -> dict[str, Any]:
    """Ingest, safely clean, and export cleaned tables + audit logs without touching originals."""
    ing = ingest_file(input_path)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot clean '{input_path}': {ing.get('error', ing.get('status'))}")

    out = ensure_dir(output_dir)
    summaries: dict[str, Any] = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(input_path).stem
        res = clean_dataframe(df, label, approve_destructive=approve_destructive, impute_low_missing=impute_low_missing)
        cleaned_df = res.pop("cleaned_df")
        cleaned_csv = out / f"cleaned_{label}.csv"
        cleaned_df.to_csv(cleaned_csv, index=False)
        res["cleaned_file"] = str(cleaned_csv)
        safe_json_dump(res, out / f"cleaning_report_{label}.json")
        summaries[label] = res
    return summaries


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean dataset safely with full audit log (Module 5).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./cleaned_out", help="Output directory (originals never overwritten).")
    parser.add_argument("--approve-destructive", action="store_true", help="Allow row deduplication above 10%% threshold.")
    parser.add_argument("--impute-low-missing", action="store_true", help="Conservatively impute numeric columns with <=5%% missingness.")
    args = parser.parse_args()
    res = run_cleaning(args.input, args.output_dir, args.approve_destructive, args.impute_low_missing)
    print(json.dumps(to_json_safe(res), indent=2))


if __name__ == "__main__":
    main()

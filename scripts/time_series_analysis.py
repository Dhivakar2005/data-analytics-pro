"""Module 16: Advanced Time-Series Analytics, Decomposition & Backtested Forecasting."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, load_settings, safe_json_dump, to_json_safe
from exploratory_analysis import _filter_analytical_columns
from inspect_dataset import ingest_file


def _holt_linear_forecast(y: np.ndarray, horizon: int, alpha: float = 0.4, beta: float = 0.2) -> np.ndarray:
    """Pure-NumPy Holt double exponential smoothing fallback when statsmodels is absent."""
    level = float(y[0])
    trend = float(y[1] - y[0]) if len(y) > 1 else 0.0
    for val in y[1:]:
        prev_level = level
        level = alpha * float(val) + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    return np.array([level + (h + 1) * trend for h in range(horizon)], dtype=float)


def _compute_acf(y: np.ndarray, max_lag: int) -> list[dict[str, Any]]:
    """Compute sample autocorrelation function up to max_lag."""
    n = len(y)
    y_c = y - np.mean(y)
    denom = float(np.sum(y_c ** 2))
    acf_list = []
    for lag in range(1, max_lag + 1):
        val = float(np.sum(y_c[:-lag] * y_c[lag:]) / denom) if denom > 0 else 0.0
        acf_list.append({"lag": lag, "acf": round(val, 4)})
    return acf_list


def analyze_time_series(
    df: pd.DataFrame,
    date_col: str | None = None,
    value_col: str | None = None,
    table_name: str = "main",
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform chronological checks, gap detection, decomposition, and backtested forecasting."""
    cfg = settings or load_settings()
    min_periods = int(cfg.get("analytics", {}).get("min_rows_for_timeseries", 12))
    roles = _filter_analytical_columns(df, cfg)

    dcol = date_col or (roles["time_cols"][0] if roles["time_cols"] else None)
    vcol = value_col or (roles["measures"][0] if roles["measures"] else None)

    if not dcol or not vcol:
        return {
            "table_name": table_name,
            "status": "skipped_not_applicable",
            "reason": "Dataset lacks a valid time/date column and numeric measure column.",
        }

    work = df[[dcol, vcol]].copy()
    work[dcol] = pd.to_datetime(work[dcol], errors="coerce", format="mixed")
    work[vcol] = pd.to_numeric(work[vcol], errors="coerce")
    work = work.dropna()

    if len(work) < min_periods:
        return {
            "table_name": table_name,
            "status": "skipped_insufficient_data",
            "date_column": dcol,
            "value_column": vcol,
            "reason": f"Only {len(work)} valid timestamped rows (minimum {min_periods} required).",
        }

    out_of_order = not work[dcol].is_monotonic_increasing
    dup_timestamps = int(work[dcol].duplicated().sum())
    work = work.sort_values(dcol)

    # Aggregate duplicate timestamps explicitly by sum (or mean if rate-like; disclose clearly)
    is_rate = any(k in vcol.lower() for k in ("rate", "pct", "percent", "avg", "mean", "temp", "price", "score"))
    agg_fn = "mean" if is_rate else "sum"
    ts = work.groupby(dcol)[vcol].agg(agg_fn).sort_index()

    if len(ts) < min_periods:
        return {
            "table_name": table_name,
            "status": "skipped_insufficient_data",
            "date_column": dcol,
            "value_column": vcol,
            "reason": f"Only {len(ts)} unique time periods after aggregating {dup_timestamps} duplicate timestamps (< {min_periods}).",
        }

    # Detect median step & gaps
    diffs = ts.index.to_series().diff().dropna().dt.total_seconds()
    med_step_sec = float(diffs.median()) if len(diffs) > 0 else 86400.0
    gap_count = int((diffs > med_step_sec * 1.5).sum()) if med_step_sec > 0 else 0
    if med_step_sec >= 25 * 86400:
        freq_label, seasonal_period = "monthly_like", 12
    elif med_step_sec >= 6 * 86400:
        freq_label, seasonal_period = "weekly_like", 4
    elif med_step_sec >= 80000:
        freq_label, seasonal_period = "daily_like", 7
    else:
        freq_label, seasonal_period = "sub_daily_like", 24

    y_vals = ts.to_numpy(dtype=float)
    n = len(y_vals)
    x_idx = np.arange(n, dtype=float)
    slope, intercept, r_val, p_trend, _ = stats.linregress(x_idx, y_vals)

    # Rolling statistics (window = min(7, max(3, n // 4)))
    win = min(7, max(3, n // 4))
    rolling_mean = ts.rolling(window=win, min_periods=1).mean()

    # Stationarity & decomposition (statsmodels when installed, else disclosed fallback)
    has_statsmodels = importlib.util.find_spec("statsmodels") is not None
    decomposition_info: dict[str, Any]
    stationarity_info: dict[str, Any]

    if has_statsmodels:
        from statsmodels.tsa.holtwinters import Holt
        from statsmodels.tsa.seasonal import seasonal_decompose
        from statsmodels.tsa.stattools import adfuller

        try:
            adf_stat, adf_p, *_ = adfuller(y_vals, autolag="AIC")
            stationarity_info = {"method": "ADF (statsmodels)", "statistic": round(float(adf_stat), 4), "p_value": round(float(adf_p), 4), "stationary_at_0_05": bool(adf_p < 0.05)}
        except Exception as exc:
            stationarity_info = {"method": "ADF failed", "error": str(exc)}

        if n >= 2 * seasonal_period:
            dec = seasonal_decompose(y_vals, model="additive", period=seasonal_period, extrapolate_trend="freq")
            seas_strength = float(np.std(dec.seasonal) / max(np.std(y_vals), 1e-9))
            decomposition_info = {"status": "completed", "method": "statsmodels seasonal_decompose", "period": seasonal_period, "seasonal_strength_ratio": round(seas_strength, 4)}
        else:
            decomposition_info = {"status": "skipped_insufficient_data", "reason": f"Need >= {2 * seasonal_period} periods for reliable period={seasonal_period} seasonal decomposition (have {n})."}
    else:
        # Disclosed fallback: split-half mean/std stability + moving-average seasonality check
        half = n // 2
        _, ks_p = stats.ks_2samp(y_vals[:half], y_vals[half:])
        stationarity_info = {
            "method": "split_half_ks_fallback (statsmodels not installed)",
            "first_half_mean": round(float(np.mean(y_vals[:half])), 4),
            "second_half_mean": round(float(np.mean(y_vals[half:])), 4),
            "ks_p_value": round(float(ks_p), 4),
            "likely_stationary": bool(ks_p >= 0.05),
        }
        if n >= 2 * seasonal_period:
            trend_ma = pd.Series(y_vals).rolling(window=seasonal_period, center=True, min_periods=1).mean().to_numpy()
            detrended = y_vals - trend_ma
            seas_pattern = [float(np.mean(detrended[i::seasonal_period])) for i in range(seasonal_period)]
            seas_strength = float(np.std(seas_pattern) / max(np.std(y_vals), 1e-9))
            decomposition_info = {
                "status": "completed_fallback",
                "method": "numpy_moving_average_fallback (statsmodels not installed)",
                "period": seasonal_period,
                "seasonal_strength_ratio": round(seas_strength, 4),
            }
        else:
            decomposition_info = {"status": "skipped_insufficient_data", "reason": f"Need >= {2 * seasonal_period} periods for seasonality (have {n})."}

    # Time-aware holdout backtesting + forecast
    horizon = min(6, max(2, n // 5))
    train_y, test_y = y_vals[:-horizon], y_vals[-horizon:]

    naive_pred = np.repeat(train_y[-1], horizon)
    if has_statsmodels and len(train_y) >= 6:
        try:
            from statsmodels.tsa.holtwinters import Holt
            fit = Holt(train_y, initialization_method="estimated").fit()
            holt_pred = fit.forecast(horizon)
            fc_method = "Holt Exponential Smoothing (statsmodels)"
        except Exception:
            holt_pred = _holt_linear_forecast(train_y, horizon)
            fc_method = "Holt Linear Fallback (NumPy)"
    else:
        holt_pred = _holt_linear_forecast(train_y, horizon)
        fc_method = "Holt Linear Fallback (NumPy; statsmodels not installed)"

    def _err_metrics(actual: np.ndarray, pred: np.ndarray) -> dict[str, float | None]:
        mae = float(np.mean(np.abs(actual - pred)))
        rmse = float(math.sqrt(np.mean((actual - pred) ** 2)))
        nz = np.abs(actual) > 1e-9
        mape = float(np.mean(np.abs((actual[nz] - pred[nz]) / actual[nz])) * 100.0) if nz.any() else None
        return {"mae": round(mae, 4), "rmse": round(rmse, 4), "mape_pct": round(mape, 2) if mape is not None else None}

    naive_m = _err_metrics(test_y, naive_pred)
    holt_m = _err_metrics(test_y, holt_pred)

    # Fit on full history for next-h-period point forecast + empirical 95% residual CI
    full_fc = _holt_linear_forecast(y_vals, horizon)
    resid_std = float(holt_m["rmse"]) if holt_m["rmse"] is not None else float(np.std(y_vals))
    fc_rows = [
        {
            "step_ahead": h + 1,
            "forecast": round(float(full_fc[h]), 4),
            "lower_95": round(float(full_fc[h] - 1.96 * resid_std * math.sqrt(h + 1)), 4),
            "upper_95": round(float(full_fc[h] + 1.96 * resid_std * math.sqrt(h + 1)), 4),
        }
        for h in range(horizon)
    ]

    # Temporal anomaly detection via rolling z-score
    roll_std = ts.rolling(window=win, min_periods=3).std().replace(0, np.nan)
    z_resid = ((ts - rolling_mean) / roll_std).abs()
    anom_dates = [idx.isoformat() for idx, val in z_resid.items() if pd.notna(val) and val > 2.5][:15]

    return {
        "table_name": table_name,
        "status": "completed",
        "date_column": dcol,
        "value_column": vcol,
        "aggregation_used": agg_fn,
        "periods_count": int(n),
        "date_range": {"start": ts.index.min().isoformat(), "end": ts.index.max().isoformat()},
        "chronology_checks": {
            "input_was_out_of_order": out_of_order,
            "duplicate_timestamps_aggregated": dup_timestamps,
            "inferred_frequency": freq_label,
            "irregular_gaps_detected": gap_count,
        },
        "linear_trend": {
            "slope_per_period": round(float(slope), 4),
            "r_squared": round(float(r_val ** 2), 4),
            "p_value": round(float(p_trend), 6),
        },
        "stationarity": stationarity_info,
        "decomposition": decomposition_info,
        "autocorrelation": _compute_acf(y_vals, min(10, max(1, n // 3))),
        "backtesting": {
            "holdout_periods": horizon,
            "naive_baseline_metrics": naive_m,
            "holt_model_name": fc_method,
            "holt_model_metrics": holt_m,
            "model_beats_naive_rmse": bool((holt_m["rmse"] or 0) < (naive_m["rmse"] or 0)),
        },
        "forecast_next_periods": fc_rows,
        "temporal_anomalies_dates": anom_dates,
        "limitations": "Forecast intervals widen with horizon and assume trend persistence; irregular gaps or short history reduce reliability.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run time-series diagnostics and forecasting (Module 16).")
    parser.add_argument("--input", required=True, help="Input dataset path.")
    parser.add_argument("--output-dir", default="./ts_out", help="Output directory.")
    parser.add_argument("--date-col", default=None, help="Date/time column name.")
    parser.add_argument("--value-col", default=None, help="Numeric measure column name.")
    args = parser.parse_args()

    ing = ingest_file(args.input)
    if ing.get("status") != "ingested" or not ing.get("tables"):
        raise RuntimeError(f"Cannot run time-series analysis on '{args.input}': {ing.get('error', ing.get('status'))}")

    out = ensure_dir(args.output_dir)
    results = {}
    for tname, df in ing["tables"].items():
        label = tname if len(ing["tables"]) > 1 else Path(args.input).stem
        res = analyze_time_series(df, args.date_col, args.value_col, label)
        results[label] = res
        safe_json_dump(res, out / f"time_series_{label}.json")
    print(json.dumps(to_json_safe(results), indent=2))


if __name__ == "__main__":
    main()

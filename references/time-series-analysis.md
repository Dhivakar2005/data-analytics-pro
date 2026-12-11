# Time-Series Analysis Standards (Module 16)

## 1. Pre-Modeling Checks
Before computing rolling averages, decompositions, or forecasts:
1. Verify monotonic chronological ordering (sort and flag out-of-order rows).
2. Check for duplicate timestamps (aggregate explicitly or disclose).
3. Detect dominant frequency (daily, weekly, monthly, hourly) and count missing/irregular time gaps.
4. Require sufficient history (`>= 12` periods minimum; `>= 2 * seasonal_period` before claiming reliable seasonality).

## 2. Supported Methods & Fallbacks
- **Temporal profiling**: date span, active periods, gap count, period-over-period growth.
- **Rolling statistics & trend**: configurable rolling mean/std and linear/OLS trend slope.
- **Decomposition & ACF**: via `statsmodels` when installed, or disclosed `numpy`/`scipy` moving-average seasonal decomposition + sample ACF fallback.
- **Forecasting & Backtesting**: Time-aware train/test holdout (last `h` periods, never random shuffle!) comparing seasonal/naive baseline vs. Holt-Winters / Exponential Smoothing / ARIMA (when `statsmodels` available) with MAE, RMSE, MAPE, and prediction intervals.

## 3. Limitations
Never claim reliable seasonality or long-horizon forecasts from short, sparse, or heavily gapped series. Always display forecast uncertainty intervals and baseline error.

"""Generate a realistic synthetic multi-issue retail/e-commerce demo dataset for Section 19 demonstration."""

from pathlib import Path
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "sample_data" / "retail_orders_demo.csv"
OUT.parent.mkdir(parents=True, exist_ok=True)

rng = np.random.default_rng(2026)
n = 180
dates = pd.date_range("2025-01-01", periods=n, freq="2D")
regions = rng.choice(["North", "South", "East", "West"], size=n, p=[0.35, 0.25, 0.25, 0.15])
channels = rng.choice(["Web", "MobileApp", "RetailStore"], size=n, p=[0.50, 0.30, 0.20])

base_rev = np.where(regions == "North", 240.0, np.where(regions == "East", 195.0, 165.0))
base_rev = base_rev + np.linspace(0, 45, n) + rng.normal(0, 32, n)
revenue = np.round(np.maximum(25.0, base_rev), 2)
cost = np.round(revenue * rng.uniform(0.48, 0.68, n), 2)
units = rng.integers(1, 8, size=n)
returned = ((revenue < 140) & (rng.random(n) < 0.45) | (rng.random(n) < 0.08)).astype(int)

df = pd.DataFrame({
    "order_id": [f"ORD-{1000 + i}" for i in range(n)],
    "customer_id": [f"CUST-{(i % 60) + 1:03d}" for i in range(n)],
    "customer_email": [f"customer{(i % 60) + 1}@demo.example" for i in range(n)],
    "order_date": [d.strftime("%Y-%m-%d") for d in dates],
    "region": regions,
    "channel": channels,
    "units": units,
    "revenue": [f"${v:.2f}" for v in revenue],
    "cost": cost,
    "is_returned": returned,
})

# Inject realistic data quality defects (missingness, case/whitespace variants, mixed date, outlier, exact duplicates)
df.loc[[4, 19, 44, 88, 120], "revenue"] = "N/A"
df.loc[[12, 77], "cost"] = np.nan
df.loc[[7, 23, 51], "region"] = " north "
df.loc[[15, 62], "order_date"] = ["2025/01/31", "2025/05/04"]
df.loc[101, "revenue"] = "$1890.00"
df = pd.concat([df, df.iloc[[0, 10, 25]]], ignore_index=True)

df.to_csv(OUT, index=False)
print(f"Wrote synthetic demo dataset: {OUT} ({len(df)} rows x {df.shape[1]} cols)")

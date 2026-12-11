"""Automated tests for Module 13: Data Transformation and Feature Engineering."""

import sys
import unittest
from pathlib import Path

import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from transform_data import engineer_features, reshape_aggregate


class TestTransformations(unittest.TestCase):
    def test_datetime_and_financial_feature_engineering(self) -> None:
        df = pd.DataFrame({
            "order_date": pd.to_datetime(["2026-01-05", "2026-04-10"]),
            "revenue": [200.0, 100.0],
            "cost": [120.0, 80.0],
            "channel": ["Web", "Store"],
        })
        res = engineer_features(df, "sales", extract_datetime_parts=True, add_ratios=True, one_hot_low_card=True)
        tdf = res["transformed_df"]
        self.assertTrue(res["validation"]["passed"])
        self.assertIn("order_date__quarter", tdf.columns)
        self.assertEqual(list(tdf["order_date__quarter"]), [1, 2])
        self.assertEqual(list(tdf["calc_profit"]), [80.0, 20.0])
        self.assertAlmostEqual(float(tdf["calc_margin_pct"].iloc[0]), 40.0)
        self.assertIn("channel__is_Web", tdf.columns)

    def test_reshape_aggregate(self) -> None:
        df = pd.DataFrame({"dept": ["A", "A", "B"], "spend": [10, 15, 20]})
        agg = reshape_aggregate(df, ["dept"], "spend", "sum")
        self.assertEqual(dict(zip(agg["dept"], agg["spend"])), {"A": 25, "B": 20})


if __name__ == "__main__":
    unittest.main()

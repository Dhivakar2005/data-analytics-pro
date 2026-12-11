"""Automated tests for Modules 6, 7, 8, 16, 17, and 18: EDA, Statistics, ML, Business & Time-Series."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from advanced_analysis import run_advanced_analysis, run_predictive_model
from exploratory_analysis import run_eda_dataframe
from statistical_analysis import compare_two_groups, run_statistical_suite, test_categorical_association
from time_series_analysis import analyze_time_series


class TestAnalyticsSuite(unittest.TestCase):
    def test_eda_and_insight_discovery(self) -> None:
        rng = np.random.default_rng(42)
        n = 80
        seg = np.array(["Enterprise"] * 40 + ["SMB"] * 40)
        x = rng.normal(100, 15, n) + np.where(seg == "Enterprise", 50, 0)
        y = 2.0 * x + rng.normal(0, 5, n)
        df = pd.DataFrame({"segment": seg, "spend": x, "ltv": y})
        eda = run_eda_dataframe(df, "crm")
        self.assertGreater(len(eda["notable_correlations"]), 0)
        self.assertGreater(eda["notable_correlations"][0]["pearson_r"], 0.85)
        self.assertGreater(len(eda["discovered_insights"]), 0)

    def test_statistical_assumption_routing_and_fdr(self) -> None:
        rng = np.random.default_rng(7)
        g1 = rng.normal(50, 5, 40)
        g2 = rng.normal(60, 5, 40)
        res = compare_two_groups(g1, g2, "A", "B", "score")
        self.assertIn("t-test", res["test_selected"])
        self.assertLess(res["p_value"], 0.001)

        # Heavily skewed non-normal data should route to Mann-Whitney U
        s1 = rng.exponential(scale=2.0, size=40)
        s2 = rng.exponential(scale=8.0, size=40)
        res_np = compare_two_groups(s1, s2, "Low", "High", "wait_time")
        self.assertIn("Mann-Whitney", res_np["test_selected"])

        # 2x2 low expected count routes to Fisher exact
        f_res = test_categorical_association(
            pd.Series(["A", "A", "A", "A", "A", "B", "B", "B", "B", "B"]),
            pd.Series(["Y", "Y", "Y", "Y", "N", "N", "N", "N", "N", "Y"]),
            "grp", "flag",
        )
        self.assertIn("Fisher", f_res["test_selected"])

        df = pd.DataFrame({"grp": ["A"] * 30 + ["B"] * 30, "val": np.concatenate([g1[:30], g2[:30]])})
        suite = run_statistical_suite(df, "ab")
        self.assertIn("p_value_fdr_bh", suite["hypothesis_tests"][0])

    def test_ml_justification_and_leakage_guards(self) -> None:
        # Small dataset (< 50) must be skipped
        small_df = pd.DataFrame({"a": range(10), "b": range(10), "target": [0, 1] * 5})
        small_res = run_predictive_model(small_df, "target")
        self.assertEqual(small_res["status"], "skipped_insufficient_data")

        rng = np.random.default_rng(42)
        n = 120
        x1 = rng.normal(0, 1, n)
        x2 = rng.normal(0, 1, n)
        target = ((x1 + 0.5 * x2) > 0).astype(int)
        df = pd.DataFrame({"row_id": range(1, n + 1), "x1": x1, "x2": x2, "churn": target})
        ml_res = run_predictive_model(df, "churn")
        self.assertEqual(ml_res["status"], "completed")
        self.assertNotIn("row_id", ml_res["features_used"])
        self.assertTrue(ml_res["beats_baseline"])

    def test_business_and_time_series_analytics(self) -> None:
        dates = pd.date_range("2025-01-01", periods=24, freq="MS")
        vals = np.linspace(100, 220, 24) + np.sin(np.arange(24)) * 10
        df = pd.DataFrame({
            "order_date": dates,
            "customer_id": [f"C{i % 6}" for i in range(24)],
            "region": ["North", "South", "East"] * 8,
            "revenue": vals,
        })
        adv = run_advanced_analysis(df, "biz")
        self.assertEqual(adv["business_analytics"]["pareto_analysis"]["status"], "completed")
        self.assertEqual(adv["business_analytics"]["rfm_summary"]["status"], "completed")

        ts = analyze_time_series(df, "order_date", "revenue", "biz")
        self.assertEqual(ts["status"], "completed")
        self.assertGreater(ts["linear_trend"]["slope_per_period"], 0)
        self.assertGreater(len(ts["forecast_next_periods"]), 0)


if __name__ == "__main__":
    unittest.main()

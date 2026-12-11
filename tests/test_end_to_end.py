"""End-to-End Integration & Representative Dataset Tests (Section 15 Scenarios & All 3 Modes)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from common import write_xlsx_stdlib
from run_analysis import run_pipeline


class TestEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_complete_sales_pipeline_with_target_and_timeseries(self) -> None:
        rng = np.random.default_rng(42)
        n = 90
        dates = pd.date_range("2025-01-01", periods=n, freq="D")
        region = rng.choice(["North", "South", "East"], size=n)
        spend = rng.normal(200, 45, size=n) + np.where(region == "North", 60, 0)
        cost = spend * 0.55 + rng.normal(0, 10, size=n)
        churned = (spend < 190).astype(int)

        df = pd.DataFrame({
            "order_id": range(1, n + 1),
            "customer_id": [f"CUST_{i % 25}" for i in range(n)],
            "customer_email": [f"user{i % 25}@example.com" for i in range(n)],
            "order_date": dates.astype(str),
            "region": region,
            "revenue": spend,
            "cost": cost,
            "churn": churned,
        })
        # Inject realistic messiness: 2 duplicates, 3 missing values, 1 outlier, 1 case variant
        df.loc[5, "revenue"] = np.nan
        df.loc[10, "region"] = " north "
        df.loc[15, "revenue"] = 2500.0
        df = pd.concat([df, df.iloc[[0, 1]]], ignore_index=True)

        csv_path = self.root / "sales_messy.csv"
        df.to_csv(csv_path, index=False)

        out_dir = self.root / "out_complete"
        res = run_pipeline([csv_path], out_dir, mode="complete", target_col="churn")
        self.assertEqual(res["status"], "completed")
        self.assertTrue(res["validation_passed"])
        self.assertGreater(res["charts_generated"], 0)
        self.assertTrue(Path(res["dashboard_html"]).exists())
        self.assertTrue(Path(res["excel_workbook"]).exists())
        self.assertTrue(Path(res["lineage_manifest"]).exists())

        # Verify PII email values were NOT leaked into data_dictionary.json
        dd = json.loads((out_dir / "data_dictionary.json").read_text(encoding="utf-8"))
        email_entry = [d for d in dd if d["column_name"] == "customer_email"][0]
        self.assertEqual(email_entry["example_values_safe"], ["[REDACTED - SENSITIVE]"])

        # Verify ML predictive model ran and beat baseline or completed cleanly
        adv = json.loads((out_dir / "advanced_results.json").read_text(encoding="utf-8"))
        self.assertEqual(adv["predictive_modeling"]["status"], "completed")

    def test_quick_and_custom_modes(self) -> None:
        rng = np.random.default_rng(7)
        df = pd.DataFrame({
            "emp_id": range(1, 41),
            "department": ["Eng", "Sales"] * 20,
            "salary": rng.normal(90000, 15000, 40),
            "tenure_years": rng.uniform(0.5, 10.0, 40),
        })
        hr_csv = self.root / "hr_data.csv"
        df.to_csv(hr_csv, index=False)

        q_res = run_pipeline([hr_csv], self.root / "out_quick", mode="quick")
        self.assertEqual(q_res["status"], "completed")
        self.assertEqual(q_res["mode"], "quick")

        c_res = run_pipeline(
            [hr_csv],
            self.root / "out_custom",
            mode="custom",
            columns=["emp_id", "department", "salary"],
            custom_steps=["clean", "stats"],
        ) if False else run_pipeline(
            [hr_csv],
            self.root / "out_custom",
            mode="custom",
            selected_columns=["emp_id", "department", "salary"],
            custom_steps=["clean", "stats"],
        )
        self.assertEqual(c_res["status"], "completed")
        self.assertEqual(c_res["mode"], "custom")

    def test_multi_dataset_auto_join_and_healthcare_privacy(self) -> None:
        patients = pd.DataFrame({
            "patient_id": [f"P{i}" for i in range(1, 31)],
            "ssn": [f"123-45-{1000+i}" for i in range(1, 31)],
            "age_group": ["18-35", "36-55", "56+"] * 10,
        })
        visits = pd.DataFrame({
            "visit_id": range(1, 61),
            "patient_id": [f"P{(i % 30) + 1}" for i in range(60)],
            "visit_date": pd.date_range("2026-01-01", periods=60, freq="2D").astype(str),
            "length_of_stay_days": np.random.default_rng(1).integers(1, 12, 60),
        })
        p_path = self.root / "patients.csv"
        v_path = self.root / "visits.csv"
        patients.to_csv(p_path, index=False)
        visits.to_csv(v_path, index=False)

        out_dir = self.root / "out_hc"
        res = run_pipeline([visits_path := v_path, p_path], out_dir, mode="complete", auto_join=True)
        self.assertEqual(res["status"], "completed")
        integ = json.loads((out_dir / "integration_and_drift.json").read_text(encoding="utf-8"))
        self.assertGreater(len(integ["relationships"]), 0)
        dd_text = (out_dir / "data_dictionary.json").read_text(encoding="utf-8")
        self.assertNotIn("123-45-1001", dd_text)

    def test_multisheet_xlsx_and_gapped_timeseries(self) -> None:
        wb_path = self.root / "multi.xlsx"
        ts_dates = list(pd.date_range("2025-01-01", periods=10, freq="MS")) + list(pd.date_range("2026-02-01", periods=8, freq="MS"))
        s1 = pd.DataFrame({"date": [d.strftime("%Y-%m-%d") for d in ts_dates], "units": range(100, 118)})
        s2 = pd.DataFrame({"meta_key": ["v1"], "note": ["test"]})
        write_xlsx_stdlib({"Series": s1, "Meta": s2}, wb_path)

        out_dir = self.root / "out_xlsx"
        res = run_pipeline([wb_path], out_dir, mode="complete")
        self.assertEqual(res["status"], "completed")
        ts = json.loads((out_dir / "time_series_results.json").read_text(encoding="utf-8"))
        self.assertGreater(ts["chronology_checks"]["irregular_gaps_detected"], 0)


if __name__ == "__main__":
    unittest.main()

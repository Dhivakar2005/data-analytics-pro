"""Automated tests for Modules 3, 4, 11, and 15: Profiling, Quality Scoring, Data Dictionary, and Validation."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from profile_dataset import profile_dataframe
from validate_data import assess_data_quality, validate_cleaning_reconciliation, validate_exported_artifacts


class TestProfilingAndQuality(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_profile_known_metrics_and_redaction(self) -> None:
        df = pd.DataFrame({
            "user_id": [1, 2, 3, 4, 5],
            "email": ["a@b.com", "c@d.com", "e@f.com", "g@h.com", "i@j.com"],
            "spend": [10.0, 20.0, 30.0, 40.0, np.nan],
            "const_col": ["X", "X", "X", "X", "X"],
        })
        res = profile_dataframe(df, "orders")
        prof = res["profile"]
        self.assertEqual(prof["dataset_summary"]["rows"], 5)
        self.assertEqual(prof["dataset_summary"]["columns"], 4)
        self.assertEqual(prof["dataset_summary"]["total_missing_cells"], 1)
        self.assertIn("const_col", prof["dataset_summary"]["constant_columns"])

        spend_num = prof["columns"]["spend"]["numeric_summary"]
        self.assertAlmostEqual(spend_num["mean"], 25.0)
        self.assertAlmostEqual(spend_num["median"], 25.0)
        self.assertEqual(spend_num["min"], 10.0)
        self.assertEqual(spend_num["max"], 40.0)

        email_dict = [d for d in res["data_dictionary"] if d["column_name"] == "email"][0]
        self.assertTrue(email_dict["is_sensitive"])
        self.assertEqual(email_dict["example_values_safe"], ["[REDACTED - SENSITIVE]"])

    def test_quality_scoring_and_empty_dataset(self) -> None:
        empty_dq = assess_data_quality(pd.DataFrame(), "empty")
        self.assertIsNone(empty_dq["diagnostic_score"])

        df = pd.DataFrame({
            "id": [1, 2, 2, 3],
            "price": ["$10.00", "$20.00", "$20.00", None],
            "category": ["Retail", " retail ", " retail ", "Online"],
            "order_date": ["2026-01-01", "2026/01/02", "2026/01/02", "bad-date"],
        })
        dq = assess_data_quality(df, "messy")
        self.assertIsNotNone(dq["diagnostic_score"])
        self.assertLess(dq["diagnostic_score"], 95.0)
        self.assertEqual(dq["underlying_metrics"]["duplicate_rows"], 1)
        self.assertGreater(len(dq["issues"]), 0)

    def test_reconciliation_and_artifact_validation(self) -> None:
        before = pd.DataFrame({"x": [1.0, 2.0, 2.0], "y": ["a", "b", "b"]})
        after = before.drop_duplicates().copy()
        audit = [{"step": 1, "operation": "drop_exact_duplicates", "rows_before": 3, "rows_after": 2}]
        rec = validate_cleaning_reconciliation(before, after, audit)
        self.assertTrue(rec["validation_passed"])

        sample_json = self.root / "ok.json"
        sample_json.write_text('{"a": 1}', encoding="utf-8")
        art = validate_exported_artifacts([sample_json, self.root / "missing.csv"])
        self.assertFalse(art["validation_passed"])
        self.assertTrue(art["checks"][0]["passed"])
        self.assertFalse(art["checks"][1]["passed"])


if __name__ == "__main__":
    unittest.main()

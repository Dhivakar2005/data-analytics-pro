"""Automated tests for Module 5: Safe, Auditable Data Cleaning."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from clean_dataset import clean_dataframe, run_cleaning


class TestCleaning(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_safe_cleaning_preserves_originals_and_flags_outliers(self) -> None:
        df = pd.DataFrame({
            "id": [1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
            "amount": ["$10.00", "$12.00", "$12.00", "$11.50", "$13.00", "$12.50", "$11.00", "$14.00", "$13.50", "$12.00", "N/A", "$500.00"],
            "region": ["North", " north ", " north ", "South", "South", "North", "North", "South", "North", "South", "North", "South"],
            "order_date": ["2026-01-01", "2026/01/02", "2026/01/02", "2026-01-03", "2026-01-04", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09", "2026-01-10", "2026-01-11"],
        })
        res = clean_dataframe(df, "orders")
        cdf = res["cleaned_df"]
        # Exact duplicate removed (1 row out of 12 = 8.3% < 10% threshold)
        self.assertEqual(len(cdf), 11)
        self.assertTrue(res["reconciliation"]["validation_passed"])
        # Numeric coercion & outlier flag preserved (500.00 NOT deleted)
        self.assertTrue(pd.api.types.is_numeric_dtype(cdf["amount"]))
        self.assertIn("amount__is_outlier", cdf.columns)
        self.assertTrue(bool(cdf["amount__is_outlier"].iloc[-1]))
        # Case standardization merged " north " -> "North"
        self.assertEqual(set(cdf["region"].unique()), {"North", "South"})

    def test_duplicate_safeguard_threshold_blocks_mass_deletion(self) -> None:
        # 50% duplicates should NOT be auto-dropped without approve_destructive=True
        df = pd.DataFrame({"a": [1, 1, 1, 2], "b": ["x", "x", "x", "y"]})
        res = clean_dataframe(df, "dups", approve_destructive=False)
        self.assertEqual(len(res["cleaned_df"]), 4)
        self.assertEqual(len(res["pending_decisions"]), 1)
        self.assertIn("__is_exact_duplicate", res["cleaned_df"].columns)

        res_approved = clean_dataframe(df, "dups", approve_destructive=True)
        self.assertEqual(len(res_approved["cleaned_df"]), 2)
        self.assertTrue(res_approved["reconciliation"]["validation_passed"])

    def test_original_file_never_overwritten(self) -> None:
        src = self.root / "orig.csv"
        raw_text = "x,y\n1, NA \n2, ok \n"
        src.write_text(raw_text, encoding="utf-8")
        run_cleaning(src, self.root / "out")
        self.assertEqual(src.read_text(encoding="utf-8"), raw_text)


if __name__ == "__main__":
    unittest.main()

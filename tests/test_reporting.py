"""Automated tests for Modules 10, 12, and 20: Reporting, Excel Export & Lineage."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from advanced_analysis import run_advanced_analysis
from clean_dataset import clean_dataframe
from common import read_xlsx_stdlib
from exploratory_analysis import run_eda_dataframe
from export_results import export_tabular_and_excel, write_lineage_manifest
from generate_charts import generate_charts_for_dataframe
from generate_report import generate_all_reports
from inspect_dataset import summarize_table_understanding
from profile_dataset import profile_dataframe
from statistical_analysis import run_statistical_suite
from time_series_analysis import analyze_time_series
from validate_data import assess_data_quality


class TestReportingAndExport(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_reports_excel_and_lineage(self) -> None:
        rng = np.random.default_rng(42)
        df = pd.DataFrame({
            "order_date": pd.date_range("2025-01-01", periods=24, freq="MS"),
            "segment": ["Enterprise", "SMB"] * 12,
            "revenue": np.linspace(1000, 2200, 24) + rng.normal(0, 50, 24),
            "cost": np.linspace(600, 1200, 24),
        })
        src = self.root / "demo.csv"
        df.to_csv(src, index=False)

        und = summarize_table_understanding("demo", df)
        prof = profile_dataframe(df, "demo")
        qual = assess_data_quality(df, "demo")
        clean = clean_dataframe(df, "demo")
        cdf = clean["cleaned_df"]
        eda = run_eda_dataframe(cdf, "demo")
        st = run_statistical_suite(cdf, "demo")
        adv = run_advanced_analysis(cdf, "demo")
        ts = analyze_time_series(cdf, "order_date", "revenue", "demo")
        charts = generate_charts_for_dataframe(cdf, self.root / "charts", "demo")

        coverage = [{"module": "1. Ingestion", "status": "Completed", "reason": "CSV loaded"}]
        rep = generate_all_reports(
            self.root / "reports", "Demo Dataset", "run_001", "complete",
            {"files": [{"file_name": "demo.csv"}], "runtime": {"python_version": "3.12"}},
            und, prof, qual, clean, {}, {}, eda, st, adv, ts, charts, coverage, {"passed": True},
        )
        self.assertTrue(rep["report_validation"]["validation_passed"])
        self.assertTrue((self.root / "reports" / "executive_report.md").exists())
        self.assertTrue((self.root / "reports" / "technical_report.html").exists())
        self.assertTrue((self.root / "reports" / "data_quality_report.md").exists())

        exp = export_tabular_and_excel(
            self.root / "exports", rep["kpis"], coverage, prof["data_dictionary"],
            prof["profile"], qual, clean, eda, st, rep["insights"], [{"check": "rows", "passed": True}],
        )
        xlsx_path = Path(exp["xlsx_file"])
        self.assertTrue(xlsx_path.exists())
        wb_sheets = read_xlsx_stdlib(xlsx_path)
        self.assertIn("Executive_Summary", wb_sheets)
        self.assertIn("Coverage_Checklist", wb_sheets)

        lin = write_lineage_manifest(
            self.root / "exports", "run_001", "2026-01-01T00:00:00Z", "complete",
            [src], {"random_seed": 42}, "python run_analysis.py", [xlsx_path], {"passed": True},
        )
        self.assertTrue(lin["artifact_integrity"]["validation_passed"])


if __name__ == "__main__":
    unittest.main()

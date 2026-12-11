"""Automated tests for Module 9: Intelligent Chart Generation and HTML Dashboard."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from generate_charts import generate_charts_for_dataframe
from generate_dashboard import build_dashboard


class TestVisualization(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_chart_generation_and_dashboard(self) -> None:
        rng = np.random.default_rng(42)
        df = pd.DataFrame({
            "order_date": pd.date_range("2026-01-01", periods=30, freq="D"),
            "region": ["North", "South", "East"] * 10,
            "revenue": rng.normal(200, 40, 30),
            "cost": rng.normal(120, 20, 30),
        })
        manifest = generate_charts_for_dataframe(df, self.root / "charts", "sales")
        self.assertGreaterEqual(manifest["charts_generated"], 4)
        self.assertTrue(manifest["all_validations_passed"])
        for ch in manifest["charts"]:
            p = Path(ch["png_path"])
            self.assertTrue(p.exists())
            self.assertGreater(p.stat().st_size, 500)

        dash_path = build_dashboard(
            self.root / "dashboard.html",
            "Sales Test Dashboard",
            "run_test",
            "complete",
            "retail",
            "5/5 modules",
            [{"label": "Rows", "value": "30", "subtext": "Cleaned"}],
            manifest,
            [{"category": "trend", "finding": "Test finding", "evidence": "n=30", "limitation": "Synthetic"}],
        )
        self.assertTrue(dash_path.exists())
        html_txt = dash_path.read_text(encoding="utf-8")
        self.assertIn("data:image/png;base64,", html_txt)
        self.assertIn("Sales Test Dashboard", html_txt)


if __name__ == "__main__":
    unittest.main()

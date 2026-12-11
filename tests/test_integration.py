"""Automated tests for Modules 14 & 19: Relationship Discovery, Joins & Drift Monitoring."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from integrate_datasets import check_union_compatibility, compare_drift_and_schema, discover_relationships, safe_join_tables


class TestIntegrationAndDrift(unittest.TestCase):
    def test_relationship_discovery_and_safe_join(self) -> None:
        customers = pd.DataFrame({"customer_id": [1, 2, 3], "tier": ["Gold", "Silver", "Bronze"]})
        orders = pd.DataFrame({"order_id": [10, 11, 12], "customer_id": [1, 1, 99], "amount": [50, 75, 20]})
        rels = discover_relationships({"customers": customers, "orders": orders})
        self.assertEqual(len(rels), 1)
        self.assertEqual(rels[0]["cardinality"], "1:N")
        self.assertTrue(rels[0]["safe_auto_join"])

        jres = safe_join_tables(orders, customers, "customer_id", "customer_id", how="left")
        self.assertEqual(jres["status"], "joined")
        self.assertEqual(jres["joined_rows"], 3)
        self.assertEqual(jres["unmatched_left_rows"], 1)

    def test_many_to_many_join_blocked_by_default(self) -> None:
        t1 = pd.DataFrame({"k": [1, 1, 2], "v1": ["a", "b", "c"]})
        t2 = pd.DataFrame({"k": [1, 1, 3], "v2": [10, 20, 30]})
        jres = safe_join_tables(t1, t2, "k", "k")
        self.assertEqual(jres["status"], "blocked_many_to_many")
        self.assertIsNone(jres["joined_df"])

    def test_union_and_drift_detection(self) -> None:
        rng = np.random.default_rng(42)
        base = pd.DataFrame({"val": rng.normal(0, 1, 100), "cat": ["A"] * 80 + ["B"] * 20})
        curr = pd.DataFrame({"val": rng.normal(2.5, 1, 100), "cat": ["A"] * 70 + ["C"] * 30, "extra": [1] * 100})
        union_chk = check_union_compatibility({"base": base, "curr": curr})
        self.assertFalse(union_chk["exact_schema_match"])
        drift = compare_drift_and_schema(base, curr)
        self.assertEqual(drift["schema_changes"]["added_columns"], ["extra"])
        self.assertTrue(drift["numeric_distribution_drift"][0]["potential_drift_flag"])
        self.assertEqual(drift["category_drift"][0]["new_categories"], ["C"])


if __name__ == "__main__":
    unittest.main()

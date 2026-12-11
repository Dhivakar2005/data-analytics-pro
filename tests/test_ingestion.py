"""Automated tests for Modules 1 & 2: Dataset Ingestion and Understanding."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from common import write_xlsx_stdlib
from inspect_dataset import ingest_file, inspect_inputs


class TestIngestion(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_csv_and_tsv_ingestion(self) -> None:
        csv_path = self.root / "sales.csv"
        csv_path.write_text("order_id,customer_email,revenue,order_date\n1,a@example.com,100.5,2026-01-01\n2,b@example.com,250.0,2026-01-02\n", encoding="utf-8")
        res = inspect_inputs([csv_path], self.root / "out_csv")
        self.assertEqual(res["report"]["total_tables_loaded"], 1)
        tbl = res["report"]["tables"]["sales"]
        self.assertEqual(tbl["rows"], 2)
        self.assertEqual(tbl["columns_count"], 4)
        email_meta = [c for c in tbl["columns"] if c["column_name"] == "customer_email"][0]
        self.assertTrue(email_meta["is_sensitive"])

        tsv_path = self.root / "items.tsv"
        tsv_path.write_text("sku\tqty\nA1\t10\nB2\t5\n", encoding="utf-8")
        tsv_res = ingest_file(tsv_path)
        self.assertEqual(tsv_res["status"], "ingested")
        self.assertEqual(len(tsv_res["tables"]["main"]), 2)

    def test_multisheet_xlsx_and_parquet(self) -> None:
        xlsx_path = self.root / "workbook.xlsx"
        s1 = pd.DataFrame({"emp_id": [1, 2], "salary": [70000, 85000]})
        s2 = pd.DataFrame({"dept": ["Eng", "Sales"], "budget": [500000, 300000]})
        write_xlsx_stdlib({"Employees": s1, "Departments": s2}, xlsx_path)

        res = ingest_file(xlsx_path)
        self.assertEqual(res["status"], "ingested")
        self.assertEqual(set(res["tables"].keys()), {"Employees", "Departments"})
        self.assertEqual(len(res["tables"]["Employees"]), 2)

        pq_path = self.root / "data.parquet"
        s1.to_parquet(pq_path, index=False)
        pq_res = ingest_file(pq_path)
        self.assertEqual(pq_res["status"], "ingested")
        self.assertEqual(len(pq_res["tables"]["main"]), 2)

    def test_nested_json_and_ndjson(self) -> None:
        nested_path = self.root / "nested.json"
        nested_path.write_text(json.dumps([
            {"id": 1, "user": {"name": "Alice", "tier": "gold"}, "spend": 120},
            {"id": 2, "user": {"name": "Bob", "tier": "silver"}, "spend": 60},
        ]), encoding="utf-8")
        res = ingest_file(nested_path)
        self.assertEqual(res["status"], "ingested")
        self.assertIn("user.tier", res["tables"]["main"].columns)

        ndjson_path = self.root / "events.ndjson"
        ndjson_path.write_text('{"id":1,"ok":true}\n{bad_json}\n{"id":2,"ok":false}\n', encoding="utf-8")
        nd_res = ingest_file(ndjson_path)
        self.assertEqual(nd_res["status"], "ingested")
        self.assertEqual(len(nd_res["tables"]["main"]), 2)
        self.assertEqual(nd_res["malformed_rows_detected"], 1)

    def test_xml_html_and_logs(self) -> None:
        xml_path = self.root / "records.xml"
        xml_path.write_text("<items><item id='1'><val>10</val></item><item id='2'><val>20</val></item></items>", encoding="utf-8")
        self.assertEqual(len(ingest_file(xml_path)["tables"]["main"]), 2)

        html_path = self.root / "table.html"
        html_path.write_text("<html><body><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>x</td></tr></table></body></html>", encoding="utf-8")
        self.assertEqual(len(ingest_file(html_path)["tables"]["table_1"]), 1)

        log_path = self.root / "app.log"
        log_path.write_text("2026-01-01T10:00:00Z INFO Started\n2026-01-01T10:00:05Z ERROR Failed\n", encoding="utf-8")
        log_res = ingest_file(log_path)
        self.assertEqual(list(log_res["tables"]["main"]["level"]), ["INFO", "ERROR"])

    def test_error_and_unsupported_handling(self) -> None:
        empty_csv = self.root / "empty.csv"
        empty_csv.write_text("", encoding="utf-8")
        self.assertEqual(ingest_file(empty_csv)["status"], "failed")

        bad_ext = self.root / "archive.bin"
        bad_ext.write_bytes(b"\x00\x01\x02\x03")
        self.assertEqual(ingest_file(bad_ext)["status"], "unsupported")

        missing = self.root / "missing.csv"
        self.assertEqual(ingest_file(missing)["status"], "failed")

        malformed_csv = self.root / "malformed.csv"
        malformed_csv.write_text("a,b\n1,2\n3,4,5,6\n7,8\n", encoding="utf-8")
        mal_res = ingest_file(malformed_csv)
        self.assertEqual(mal_res["status"], "ingested")
        self.assertEqual(mal_res["malformed_rows_detected"], 1)
        self.assertEqual(len(mal_res["tables"]["main"]), 2)


if __name__ == "__main__":
    unittest.main()

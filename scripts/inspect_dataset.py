"""Modules 1 & 2: Dataset Ingestion & Understanding Engine.

Supports CSV, TSV, XLSX, XLS, Parquet, JSON, nested JSON, NDJSON, XML, TXT/logs,
HTML tables, and text extraction from PDF/DOCX documents with strict separation
of observed metadata from provisional semantic inferences.
"""

from __future__ import annotations

import argparse
import csv
import html.parser
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    compute_file_sha256,
    detect_runtime_capabilities,
    ensure_dir,
    is_sensitive_column,
    load_settings,
    read_xlsx_stdlib,
    safe_json_dump,
    sanitize_filename,
    to_json_safe,
)

DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "retail": ["store", "sku", "pos", "merchandise", "inventory", "retail", "unit_price", "shelf"],
    "e_commerce": ["order_id", "cart", "checkout", "aov", "shipping", "session", "conversion", "promo"],
    "finance": ["revenue", "ebitda", "margin", "ledger", "invoice", "fiscal", "profit", "expense", "asset"],
    "banking": ["account_id", "balance", "transaction", "loan", "credit_score", "delinquency", "interest_rate", "branch"],
    "human_resources": ["employee", "department", "salary", "attrition", "tenure", "hire_date", "performance_rating", "manager"],
    "healthcare": ["patient", "diagnosis", "icd", "encounter", "admission", "discharge", "dosage", "bmi", "blood_pressure"],
    "education": ["student", "course", "grade", "gpa", "enrollment", "attendance", "exam", "semester"],
    "marketing": ["campaign", "impression", "click", "ctr", "cpc", "roas", "channel", "lead", "utm"],
    "logistics": ["shipment", "carrier", "freight", "warehouse", "delivery", "lead_time", "route", "origin", "destination"],
    "manufacturing": ["machine", "defect", "scrap", "downtime", "batch", "cycle_time", "plant", "yield_pct", "shift"],
    "agriculture": ["crop", "acre", "hectare", "soil", "rainfall", "harvest", "fertilizer", "irrigation"],
    "telecommunications": ["subscriber", "arpu", "bandwidth", "roaming", "call_drop", "plan_type", "tower"],
    "energy": ["kwh", "mwh", "watt", "load", "grid", "generation", "solar", "turbine", "consumption"],
    "customer_analytics": ["customer_id", "churn", "lifetime_value", "ltv", "nps", "cohort", "retention", "rfm"],
}

UNIT_HINTS: dict[str, str] = {
    "usd": "USD", "eur": "EUR", "gbp": "GBP", "price": "currency", "revenue": "currency",
    "cost": "currency", "salary": "currency", "amount": "currency", "profit": "currency",
    "pct": "percent", "percent": "percent", "rate": "rate/ratio", "ratio": "ratio",
    "days": "days", "hours": "hours", "minutes": "minutes", "seconds": "seconds",
    "age": "years", "tenure": "years/months", "kg": "kilograms", "lbs": "pounds",
    "kwh": "kWh", "mwh": "MWh", "km": "km", "miles": "miles",
}


class _HTMLTableParser(html.parser.HTMLParser):
    """Lightweight stdlib HTML table extractor."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._curr_table: list[list[str]] = []
        self._curr_row: list[str] = []
        self._curr_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "table":
            self._in_table = True
            self._curr_table = []
        elif self._in_table and t == "tr":
            self._in_row = True
            self._curr_row = []
        elif self._in_row and t in ("td", "th"):
            self._in_cell = True
            self._curr_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._curr_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell:
            self._curr_row.append(" ".join("".join(self._curr_cell).split()))
            self._in_cell = False
        elif t == "tr" and self._in_row:
            if self._curr_row:
                self._curr_table.append(self._curr_row)
            self._in_row = False
        elif t == "table" and self._in_table:
            if self._curr_table:
                self.tables.append(self._curr_table)
            self._in_table = False


def detect_file_signature(path: Path) -> dict[str, Any]:
    """Inspect magic bytes and text header to validate file type and detect encryption/corruption."""
    ext = path.suffix.lower()
    with path.open("rb") as fh:
        head = fh.read(4096)

    if len(head) == 0:
        return {"extension": ext, "signature": "empty", "is_empty": True, "is_binary": False}
    if head.startswith(b"%PDF-"):
        return {"extension": ext, "signature": "pdf", "is_empty": False, "is_binary": True}
    if head.startswith(b"PAR1"):
        return {"extension": ext, "signature": "parquet", "is_empty": False, "is_binary": True}
    if head.startswith(b"PK\x03\x04"):
        return {"extension": ext, "signature": "zip_ooxml", "is_empty": False, "is_binary": True}
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        # Legacy OLE2 compound file (.xls or encrypted Office doc)
        return {"extension": ext, "signature": "ole2_compound", "is_empty": False, "is_binary": True}
    if b"\x00" in head[:512] and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return {"extension": ext, "signature": "unknown_binary", "is_empty": False, "is_binary": True}

    return {"extension": ext, "signature": "text_like", "is_empty": False, "is_binary": False}


def detect_encoding(path: Path) -> str:
    """Detect text file encoding using charset_normalizer or clean fallbacks."""
    raw = path.read_bytes()[:65536]
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        from charset_normalizer import from_bytes
        best = from_bytes(raw).best()
        if best and best.encoding:
            return best.encoding
    except Exception:
        pass
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def detect_delimiter(path: Path, encoding: str) -> tuple[str, int]:
    """Detect CSV/TSV delimiter and count potential malformed lines."""
    sample_lines: list[str] = []
    with path.open("r", encoding=encoding, errors="replace") as fh:
        for _ in range(50):
            line = fh.readline()
            if not line:
                break
            if line.strip():
                sample_lines.append(line)
    if not sample_lines:
        return ",", 0

    sample_text = "".join(sample_lines[:20])
    try:
        dialect = csv.Sniffer().sniff(sample_text, delimiters=",\t;|")
        delim = dialect.delimiter
    except csv.Error:
        counts = {d: sum(ln.count(d) for ln in sample_lines[:10]) for d in [",", "\t", ";", "|"]}
        delim = max(counts, key=counts.get)
        if counts[delim] == 0:
            delim = ","

    # Scan header vs sample field counts for malformed lines
    reader = csv.reader(sample_lines, delimiter=delim)
    rows = list(reader)
    expected_cols = len(rows[0]) if rows else 0
    malformed = sum(1 for r in rows[1:] if expected_cols > 0 and len(r) != expected_cols)
    return delim, malformed


def _count_csv_rows_and_malformed(path: Path, encoding: str, delimiter: str) -> tuple[int, int]:
    """Count exact data rows and malformed field-count lines in a delimited text file."""
    total_rows = 0
    malformed = 0
    expected_cols: int | None = None
    with path.open("r", encoding=encoding, errors="replace", newline="") as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        for idx, row in enumerate(reader):
            if idx == 0:
                expected_cols = len(row)
                continue
            if not row:
                continue
            total_rows += 1
            if expected_cols and len(row) != expected_cols:
                malformed += 1
    return total_rows, malformed


def _read_delimited(path: Path, settings: dict[str, Any], forced_sep: str | None = None) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    enc = detect_encoding(path)
    delim, _ = detect_delimiter(path, enc)
    if forced_sep:
        delim = forced_sep

    size_mb = path.stat().st_size / (1024 * 1024)
    threshold_mb = float(settings.get("runtime", {}).get("large_file_threshold_mb", 50))
    chunk_size = int(settings.get("runtime", {}).get("chunk_size_rows", 50000))
    sample_limit = int(settings.get("runtime", {}).get("max_sample_rows_for_inference", 10000))

    total_rows_scanned, malformed_rows = _count_csv_rows_and_malformed(path, enc, delim)
    warnings: list[str] = []
    if malformed_rows > 0:
        warnings.append(f"Detected {malformed_rows} rows with inconsistent column counts; bad lines skipped during strict parsing.")

    is_sampled = False
    engine_used = "pandas"
    if size_mb > threshold_mb:
        caps = detect_runtime_capabilities()
        if caps["packages"].get("duckdb"):
            engine_used = "duckdb_sample"
            import duckdb
            df = duckdb.execute(
                f"SELECT * FROM read_csv_auto(?, sample_size=20000) LIMIT {sample_limit}",
                [str(path)],
            ).df()
            is_sampled = total_rows_scanned > len(df)
        else:
            engine_used = "pandas_chunked_sample"
            chunks = pd.read_csv(
                path, sep=delim, encoding=enc, chunksize=chunk_size,
                on_bad_lines="skip", low_memory=False,
            )
            collected = []
            rows_acc = 0
            for chunk in chunks:
                collected.append(chunk)
                rows_acc += len(chunk)
                if rows_acc >= sample_limit:
                    break
            df = pd.concat(collected, ignore_index=True).head(sample_limit) if collected else pd.DataFrame()
            is_sampled = total_rows_scanned > len(df)
            warnings.append(
                f"File size ({size_mb:.2f} MB) exceeds threshold ({threshold_mb} MB); loaded sample of {len(df)} rows out of {total_rows_scanned} total rows."
            )
    else:
        df = pd.read_csv(path, sep=delim, encoding=enc, on_bad_lines="skip", low_memory=False)

    meta = {
        "encoding": enc,
        "delimiter": delim,
        "engine_used": engine_used,
        "total_rows_observed": total_rows_scanned,
        "loaded_rows": len(df),
        "is_sampled": is_sampled,
        "malformed_rows_detected": malformed_rows,
        "warnings": warnings,
    }
    return {"main": df}, meta


def _read_excel(path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    ext = path.suffix.lower()
    caps = detect_runtime_capabilities()
    warnings: list[str] = []
    if ext == ".xls":
        if not caps["packages"].get("xlrd"):
            raise RuntimeError("Unavailable dependency: reading legacy .xls files requires 'xlrd'.")
        sheets = pd.read_excel(path, sheet_name=None, engine="xlrd")
        return sheets, {"engine_used": "xlrd", "sheets": list(sheets.keys()), "warnings": warnings}

    if caps["packages"].get("openpyxl"):
        sheets = pd.read_excel(path, sheet_name=None, engine="openpyxl")
        return sheets, {"engine_used": "openpyxl", "sheets": list(sheets.keys()), "warnings": warnings}

    warnings.append("openpyxl not installed; used stdlib OOXML XML fallback reader (disclosed fallback).")
    sheets = read_xlsx_stdlib(path)
    return sheets, {"engine_used": "stdlib_ooxml_fallback", "sheets": list(sheets.keys()), "warnings": warnings}


def _read_json_any(path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    enc = detect_encoding(path)
    text = path.read_text(encoding=enc, errors="replace").strip()
    warnings: list[str] = []
    if not text:
        return {"main": pd.DataFrame()}, {"encoding": enc, "engine_used": "json", "warnings": ["Empty JSON file."]}

    # Try standard JSON first; fall back to NDJSON / JSON Lines
    try:
        payload = json.loads(text)
        if isinstance(payload, list):
            df = pd.json_normalize(payload, sep=".")
            mode = "json_array_normalized"
        elif isinstance(payload, dict):
            # Look for a single dominant list-of-dicts key (e.g. {"records": [...]})
            list_keys = [k for k, v in payload.items() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v[:10])]
            if len(list_keys) == 1:
                df = pd.json_normalize(payload[list_keys[0]], sep=".")
                mode = f"json_object_key:{list_keys[0]}"
            else:
                df = pd.json_normalize([payload], sep=".")
                mode = "json_single_object_normalized"
                warnings.append("Single JSON object flattened into a 1-row table.")
        else:
            df = pd.DataFrame({"value": [payload]})
            mode = "json_scalar"
        return {"main": df}, {"encoding": enc, "engine_used": mode, "warnings": warnings}
    except json.JSONDecodeError:
        records = []
        malformed = 0
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                malformed += 1
        if not records:
            raise ValueError("Invalid JSON / NDJSON content; zero valid JSON records parsed.")
        if malformed:
            warnings.append(f"Skipped {malformed} malformed JSON Lines.")
        df = pd.json_normalize(records, sep=".")
        return {"main": df}, {"encoding": enc, "engine_used": "ndjson_normalized", "malformed_rows_detected": malformed, "warnings": warnings}


def _read_xml(path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    tree = ET.parse(path)
    root = tree.getroot()
    children = list(root)
    if not children:
        return {"main": pd.DataFrame([root.attrib]) if root.attrib else pd.DataFrame()}, {
            "engine_used": "stdlib_xml", "warnings": ["XML root has no child record elements."],
        }
    rows = []
    for child in children:
        rec = dict(child.attrib)
        for sub in child:
            rec[sub.tag] = (sub.text or "").strip()
        if not rec and child.text:
            rec[child.tag] = child.text.strip()
        rows.append(rec)
    return {"main": pd.DataFrame(rows)}, {"engine_used": "stdlib_xml", "warnings": []}


def _read_html(path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    enc = detect_encoding(path)
    parser = _HTMLTableParser()
    parser.feed(path.read_text(encoding=enc, errors="replace"))
    if not parser.tables:
        return {}, {"encoding": enc, "engine_used": "stdlib_html", "warnings": ["No HTML <table> elements found; treating as document only."], "is_document_only": True}
    sheets: dict[str, pd.DataFrame] = {}
    for idx, tbl in enumerate(parser.tables, start=1):
        if len(tbl) > 1:
            sheets[f"table_{idx}"] = pd.DataFrame(tbl[1:], columns=tbl[0])
        else:
            sheets[f"table_{idx}"] = pd.DataFrame(tbl)
    return sheets, {"encoding": enc, "engine_used": "stdlib_html_table_parser", "warnings": []}


def _read_log_or_txt(path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    enc = detect_encoding(path)
    lines = path.read_text(encoding=enc, errors="replace").splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    # Check if structured log lines (timestamp + level + message)
    log_pat = re.compile(
        r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?Z?)\s+"
        r"(?:\[?(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)\]?)\s*[:\-]?\s*(?P<message>.*)$",
        re.IGNORECASE,
    )
    parsed = []
    matched = 0
    for idx, ln in enumerate(non_empty, start=1):
        m = log_pat.match(ln.strip())
        if m:
            matched += 1
            parsed.append({"line_no": idx, "timestamp": m.group("timestamp"), "level": m.group("level").upper(), "message": m.group("message")})
        else:
            parsed.append({"line_no": idx, "timestamp": None, "level": "UNPARSED", "message": ln.strip()})

    warnings: list[str] = []
    if matched == 0:
        warnings.append("No standard timestamp/level log structure detected; ingested line-by-line as unstructured text.")
        df = pd.DataFrame({"line_no": range(1, len(non_empty) + 1), "text": non_empty})
    else:
        df = pd.DataFrame(parsed)
        if matched < len(non_empty):
            warnings.append(f"Parsed {matched}/{len(non_empty)} lines as structured log entries; remaining lines marked UNPARSED.")
    return {"main": df}, {"encoding": enc, "engine_used": "log_text_parser", "total_lines": len(lines), "warnings": warnings}


def _extract_document(path: Path) -> dict[str, Any]:
    """Extract text metadata from PDF, DOCX, or HTML documents (never claims OCR)."""
    ext = path.suffix.lower()
    warnings: list[str] = []
    pages: list[dict[str, Any]] = []

    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            for i, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                pages.append({"page": i, "char_count": len(txt), "preview": txt[:300]})
            empty_pages = sum(1 for p in pages if p["char_count"] == 0)
            if empty_pages > 0:
                warnings.append(
                    f"{empty_pages}/{len(pages)} PDF pages returned zero extractable text (possibly scanned images; OCR was NOT run)."
                )
            return {
                "document_type": "pdf",
                "page_count": len(pages),
                "total_chars": sum(p["char_count"] for p in pages),
                "ocr_ran": False,
                "warnings": warnings,
                "pages_summary": pages[:20],
            }
        except Exception as exc:
            return {"document_type": "pdf", "error": str(exc), "ocr_ran": False, "warnings": [f"PDF extraction failed: {exc}"]}

    if ext == ".docx":
        try:
            with zipfile.ZipFile(path, "r") as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paras = ["".join(t.text or "" for t in p.iter() if t.tag.endswith("}t")) for p in root.iter() if p.tag.endswith("}p")]
            paras = [p for p in paras if p.strip()]
            return {
                "document_type": "docx",
                "paragraph_count": len(paras),
                "total_chars": sum(len(p) for p in paras),
                "ocr_ran": False,
                "warnings": ["Extracted via stdlib OOXML XML reader; embedded images/charts not parsed."],
            }
        except Exception as exc:
            return {"document_type": "docx", "error": str(exc), "ocr_ran": False, "warnings": [f"DOCX extraction failed: {exc}"]}

    return {"document_type": ext.lstrip("."), "ocr_ran": False, "warnings": ["Document extractor fallback only."]}


def ingest_file(path: str | Path, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ingest a single file and return datasets, metadata, warnings, and errors."""
    cfg = settings or load_settings()
    p = Path(path)
    if not p.exists():
        return {"file": str(p), "status": "failed", "error": "File does not exist.", "tables": {}}

    sig = detect_file_signature(p)
    ext = p.suffix.lower()
    base_meta: dict[str, Any] = {
        "file_path": str(p.resolve()),
        "file_name": p.name,
        "size_bytes": p.stat().st_size,
        "sha256": compute_file_sha256(p),
        "signature": sig,
    }
    if sig["is_empty"]:
        return {**base_meta, "status": "failed", "error": "File is empty (0 bytes).", "tables": {}}

    try:
        if ext in (".csv",):
            tables, meta = _read_delimited(p, cfg)
        elif ext in (".tsv",):
            tables, meta = _read_delimited(p, cfg, forced_sep="\t")
        elif ext in (".xlsx", ".xls"):
            if sig["signature"] == "ole2_compound" and ext == ".xlsx":
                raise ValueError("File has .xlsx extension but OLE2 signature (likely encrypted or misnamed .xls).")
            tables, meta = _read_excel(p)
        elif ext == ".parquet":
            df = pd.read_parquet(p)
            tables, meta = {"main": df}, {"engine_used": "pyarrow_parquet", "warnings": []}
        elif ext in (".json", ".ndjson", ".jsonl"):
            tables, meta = _read_json_any(p)
        elif ext == ".xml":
            tables, meta = _read_xml(p)
        elif ext in (".html", ".htm"):
            tables, meta = _read_html(p)
            if meta.get("is_document_only"):
                doc_info = _extract_document(p)
                return {**base_meta, **meta, "status": "document_only", "document_info": doc_info, "tables": {}}
        elif ext in (".txt", ".log"):
            tables, meta = _read_log_or_txt(p)
        elif ext in (".pdf", ".docx"):
            doc_info = _extract_document(p)
            status = "failed" if "error" in doc_info else "document_only"
            return {**base_meta, "status": status, "document_info": doc_info, "warnings": doc_info.get("warnings", []), "tables": {}}
        else:
            return {
                **base_meta,
                "status": "unsupported",
                "error": f"Unsupported file extension '{ext}'. Supported tabular formats: CSV, TSV, XLSX, XLS, Parquet, JSON, NDJSON, XML, TXT/LOG, HTML.",
                "tables": {},
            }

        return {**base_meta, **meta, "status": "ingested", "tables": tables}
    except Exception as exc:
        return {**base_meta, "status": "failed", "error": f"{type(exc).__name__}: {exc}", "tables": {}}


def infer_column_metadata(df: pd.DataFrame, settings: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Classify each column's observed dtype and provisional semantic role."""
    cfg = settings or load_settings()
    n_rows = len(df)
    columns_info: list[dict[str, Any]] = []

    for col in df.columns:
        s = df[col]
        non_null = int(s.notna().sum())
        missing = int(s.isna().sum())
        unique = int(s.nunique(dropna=True))
        sens, sens_reason = is_sensitive_column(str(col), s, cfg)

        semantic_type = "unknown"
        role = "attribute"
        inferred_unit: str | None = None
        col_lower = str(col).lower()

        for hint, unit in UNIT_HINTS.items():
            if hint in col_lower:
                inferred_unit = unit
                break

        if non_null == 0:
            semantic_type = "empty"
            role = "empty"
        elif pd.api.types.is_bool_dtype(s):
            semantic_type = "boolean"
            role = "dimension"
        elif pd.api.types.is_datetime64_any_dtype(s):
            semantic_type = "datetime"
            role = "time_index"
        elif pd.api.types.is_numeric_dtype(s):
            is_int_like = pd.api.types.is_integer_dtype(s)
            is_id_name = any(tok in col_lower.split("_") or col_lower.endswith(tok) for tok in ("id", "key", "code", "zip", "year"))
            if is_int_like and unique == non_null and non_null > 5 and any(k in col_lower for k in ("id", "key", "no", "num", "code")):
                semantic_type = "identifier"
                role = "candidate_primary_key"
            elif set(s.dropna().unique()).issubset({0, 1}) and unique <= 2:
                semantic_type = "boolean_numeric"
                role = "dimension"
            elif is_id_name and "year" not in col_lower:
                semantic_type = "identifier"
                role = "candidate_foreign_key"
            else:
                semantic_type = "numeric"
                role = "measure"
        else:
            # Object / string column: check boolean strings, dates, numeric strings, IDs, or text
            sample = s.dropna().astype(str).str.strip().head(500)
            low_sample = sample.str.lower()
            bool_tokens = {"true", "false", "yes", "no", "y", "n", "0", "1"}
            if len(low_sample) > 0 and set(low_sample.unique()).issubset(bool_tokens) and unique <= 2:
                semantic_type = "boolean_string"
                role = "dimension"
            else:
                # Try date parsing on non-numeric strings
                date_ok = 0.0
                if len(sample) > 0 and not sample.str.fullmatch(r"-?\d+(?:\.\d+)?").all():
                    try:
                        parsed_dt = pd.to_datetime(sample, errors="coerce", format="mixed")
                        date_ok = float(parsed_dt.notna().mean())
                    except Exception:
                        date_ok = 0.0
                if date_ok >= 0.90:
                    semantic_type = "datetime_string"
                    role = "time_index"
                else:
                    # Check numeric-like currency strings
                    stripped = sample.str.replace(r"[$€£¥,]", "", regex=True)
                    num_ok = float(pd.to_numeric(stripped, errors="coerce").notna().mean()) if len(stripped) > 0 else 0.0
                    if num_ok >= 0.90:
                        semantic_type = "numeric_string"
                        role = "measure"
                    else:
                        avg_len = float(sample.str.len().mean()) if len(sample) > 0 else 0.0
                        if unique == non_null and non_null > 5 and avg_len < 40 and any(k in col_lower for k in ("id", "key", "sku", "code", "uuid")):
                            semantic_type = "identifier"
                            role = "candidate_primary_key"
                        elif unique <= max(50, int(0.25 * max(non_null, 1))) and avg_len < 60:
                            semantic_type = "categorical"
                            role = "dimension"
                        elif avg_len >= 40 or (non_null > 20 and unique / max(non_null, 1) > 0.7):
                            semantic_type = "text"
                            role = "free_text"
                        else:
                            semantic_type = "categorical"
                            role = "dimension"

        columns_info.append({
            "column_name": str(col),
            "observed_dtype": str(s.dtype),
            "non_null_count": non_null,
            "missing_count": missing,
            "missing_pct": round(100.0 * missing / max(n_rows, 1), 2),
            "unique_count": unique,
            "cardinality_ratio": round(unique / max(non_null, 1), 4),
            "semantic_type": semantic_type,
            "provisional_role": role,
            "provisional_unit": inferred_unit,
            "is_sensitive": sens,
            "sensitivity_reason": sens_reason,
        })

    return columns_info


def infer_domain(columns: list[str]) -> dict[str, Any]:
    """Infer probable domain from column names (always marked provisional)."""
    joined = " ".join(c.lower() for c in columns)
    scores: dict[str, list[str]] = {}
    for domain, keywords in DOMAIN_KEYWORDS.items():
        hits = [kw for kw in keywords if kw in joined]
        if hits:
            scores[domain] = hits
    if not scores:
        return {"inferred_domain": "general_purpose", "confidence": "low", "matched_signals": [], "provisional": True}
    best_domain = max(scores, key=lambda d: len(scores[d]))
    hits = scores[best_domain]
    conf = "high" if len(hits) >= 3 else ("medium" if len(hits) == 2 else "low")
    return {
        "inferred_domain": best_domain,
        "confidence": conf,
        "matched_signals": hits,
        "provisional": True,
    }


def summarize_table_understanding(name: str, df: pd.DataFrame, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Produce Module 2 dataset understanding summary for a DataFrame."""
    cols_meta = infer_column_metadata(df, settings)
    pk_candidates = [c["column_name"] for c in cols_meta if c["provisional_role"] == "candidate_primary_key"]
    fk_candidates = [c["column_name"] for c in cols_meta if c["provisional_role"] == "candidate_foreign_key"]
    measures = [c["column_name"] for c in cols_meta if c["provisional_role"] == "measure"]
    dimensions = [c["column_name"] for c in cols_meta if c["provisional_role"] == "dimension"]
    time_cols = [c["column_name"] for c in cols_meta if c["provisional_role"] == "time_index"]

    # Date range extraction for native or parseable datetime columns
    date_ranges: dict[str, Any] = {}
    for tc in time_cols:
        parsed = pd.to_datetime(df[tc], errors="coerce", format="mixed")
        valid = parsed.dropna()
        if len(valid) > 0:
            date_ranges[tc] = {
                "min": valid.min().isoformat(),
                "max": valid.max().isoformat(),
                "span_days": int((valid.max() - valid.min()).days),
            }

    # Heuristic target candidates (provisional)
    target_hints = ("target", "label", "churn", "attrition", "fraud", "default", "converted", "revenue", "sales", "outcome", "status")
    candidate_targets = [
        c["column_name"] for c in cols_meta
        if any(h in c["column_name"].lower() for h in target_hints) and c["provisional_role"] != "candidate_primary_key"
    ]

    return {
        "table_name": name,
        "rows": int(len(df)),
        "columns_count": int(len(df.columns)),
        "columns": cols_meta,
        "candidate_primary_keys": pk_candidates,
        "candidate_foreign_keys": fk_candidates,
        "candidate_measures": measures,
        "candidate_dimensions": dimensions,
        "time_columns": time_cols,
        "date_ranges": date_ranges,
        "provisional_target_candidates": candidate_targets,
        "domain_inference": infer_domain([str(c) for c in df.columns]),
    }


def inspect_inputs(input_paths: list[str | Path], output_dir: str | Path | None = None) -> dict[str, Any]:
    """Inspect one or multiple input files and optionally save inspection JSON + overview MD."""
    settings = load_settings()
    runtime = detect_runtime_capabilities()
    ingested_files: list[dict[str, Any]] = []
    table_summaries: dict[str, Any] = {}
    loaded_frames: dict[str, pd.DataFrame] = {}

    for raw_path in input_paths:
        res = ingest_file(raw_path, settings)
        tables = res.pop("tables", {})
        sheet_names = list(tables.keys())
        file_entry = {**res, "sheets_or_tables": sheet_names}
        ingested_files.append(file_entry)

        stem = sanitize_filename(Path(raw_path).stem)
        for tname, df in tables.items():
            key = stem if (len(tables) == 1 and len(input_paths) == 1) else f"{stem}__{sanitize_filename(tname)}"
            loaded_frames[key] = df
            table_summaries[key] = summarize_table_understanding(key, df, settings)

    result = {
        "runtime": runtime,
        "files": ingested_files,
        "tables": table_summaries,
        "total_tables_loaded": len(loaded_frames),
    }

    if output_dir:
        out = ensure_dir(output_dir)
        safe_json_dump(result, out / "inspection_report.json")
        md_lines = ["# Dataset Inspection & Understanding Overview", ""]
        for f in ingested_files:
            md_lines.append(f"- **File:** `{f['file_name']}` | **Status:** `{f['status']}` | **Size:** {f.get('size_bytes', 0)} bytes")
            if f.get("error"):
                md_lines.append(f"  - Error: {f['error']}")
            for w in f.get("warnings", []):
                md_lines.append(f"  - Warning: {w}")
        for tkey, summ in table_summaries.items():
            md_lines.extend([
                "",
                f"## Table: `{tkey}` ({summ['rows']} rows × {summ['columns_count']} columns)",
                f"- **Inferred Domain (provisional):** {summ['domain_inference']['inferred_domain']} ({summ['domain_inference']['confidence']})",
                f"- **Candidate Keys:** {summ['candidate_primary_keys'] or 'None detected'}",
                f"- **Measures:** {summ['candidate_measures'] or 'None'}",
                f"- **Dimensions:** {summ['candidate_dimensions'] or 'None'}",
                f"- **Time Columns:** {summ['time_columns'] or 'None'}",
            ])
        (out / "inspection_overview.md").write_text("\n".join(md_lines), encoding="utf-8")

    return {"report": result, "frames": loaded_frames}


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect and ingest datasets (Modules 1 & 2).")
    parser.add_argument("--input", nargs="+", required=True, help="One or more input file paths.")
    parser.add_argument("--output-dir", default="./inspection_out", help="Output directory for JSON/MD artifacts.")
    args = parser.parse_args()

    out = inspect_inputs(args.input, args.output_dir)
    print(json.dumps(to_json_safe(out["report"]), indent=2))


if __name__ == "__main__":
    main()

"""Shared runtime discovery, configuration, privacy, and I/O utilities for Data Analytics Pro."""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS_DIR.parent
CONFIG_DIR = SKILL_ROOT / "config"
TEMPLATES_DIR = SKILL_ROOT / "templates"
REFERENCES_DIR = SKILL_ROOT / "references"

STATUS_COMPLETED = "Completed"
STATUS_SKIPPED_NA = "Skipped — not applicable"
STATUS_SKIPPED_DATA = "Skipped — insufficient data"
STATUS_SKIPPED_REQ = "Skipped — not requested"
STATUS_UNAVAILABLE = "Unavailable — dependency/runtime limitation"
STATUS_FAILED = "Failed — execution error"
STATUS_PENDING = "Pending — requires user decision"

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}$")
SSN_RE = re.compile(r"^\d{3}-\d{2}-\d{4}$")


def ensure_dir(path: str | Path) -> Path:
    """Create directory if missing and return its Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def sanitize_filename(name: str) -> str:
    """Sanitize a string into a safe cross-platform filename stem."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("._")
    return cleaned or "dataset"


def load_json_config(filename: str) -> dict[str, Any]:
    """Load a JSON configuration file from the config directory."""
    path = CONFIG_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_settings() -> dict[str, Any]:
    """Load default_settings.json."""
    return load_json_config("default_settings.json")


def load_cleaning_rules() -> dict[str, Any]:
    """Load cleaning_rules.json."""
    return load_json_config("cleaning_rules.json")


def compute_file_sha256(path: str | Path) -> str:
    """Compute SHA-256 hex digest of a file without reading raw records into logs."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def utc_now_iso() -> str:
    """Return current UTC ISO-8601 timestamp."""
    return dt.datetime.now(dt.timezone.utc).isoformat()


def to_json_safe(obj: Any) -> Any:
    """Recursively convert pandas/numpy/Path objects into JSON-serializable Python types."""
    if obj is None:
        return None
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else round(val, 8)
    if isinstance(obj, (pd.Timestamp, dt.datetime, dt.date)):
        return obj.isoformat()
    if obj is pd.NA or obj is pd.NaT:
        return None
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_json_safe(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_json_safe(v) for v in obj.tolist()]
    if isinstance(obj, pd.Series):
        return [to_json_safe(v) for v in obj.tolist()]
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return str(obj) if not isinstance(obj, str) else obj


def safe_json_dump(data: Any, path: str | Path) -> Path:
    """Write JSON safely to disk after converting numpy/pandas values."""
    out = Path(path)
    ensure_dir(out.parent)
    with out.open("w", encoding="utf-8") as fh:
        json.dump(to_json_safe(data), fh, indent=2, ensure_ascii=False)
    return out


def detect_runtime_capabilities() -> dict[str, Any]:
    """Probe Python runtime, hardware limits, and installed analytical libraries."""
    packages = [
        "pandas", "numpy", "pyarrow", "scipy", "sklearn", "duckdb", "polars",
        "openpyxl", "xlrd", "statsmodels", "matplotlib", "seaborn", "plotly",
        "reportlab", "jinja2", "pypdf", "docx", "lxml", "bs4", "pandera",
        "pytest", "PIL", "charset_normalizer", "yaml", "orjson",
    ]
    versions: dict[str, str | None] = {}
    for pkg in packages:
        spec = importlib.util.find_spec(pkg)
        if spec is None:
            versions[pkg] = None
        else:
            try:
                mod = __import__(pkg)
                versions[pkg] = getattr(mod, "__version__", "installed")
            except Exception:
                versions[pkg] = "installed (import warning)"

    ram_gb: float | None = None
    try:
        import psutil
        ram_gb = round(psutil.virtual_memory().total / (1024 ** 3), 2)
    except Exception:
        ram_gb = None

    disk_free_gb = round(shutil.disk_usage(Path.cwd()).free / (1024 ** 3), 2)
    return {
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "ram_gb": ram_gb,
        "disk_free_gb": disk_free_gb,
        "packages": versions,
        "fallbacks_active": {
            "excel_xlsx": "openpyxl" if versions["openpyxl"] else "stdlib_ooxml_fallback",
            "large_data": "duckdb" if versions["duckdb"] else ("polars" if versions["polars"] else "pandas_chunked"),
            "static_charts": "matplotlib" if versions["matplotlib"] else "pillow_raster_fallback",
            "statistics_advanced": "statsmodels" if versions["statsmodels"] else "scipy_numpy_fallback",
            "pdf_export": "reportlab" if versions["reportlab"] else "unavailable",
        },
    }


def is_sensitive_column(
    col_name: str,
    series: pd.Series | None = None,
    settings: dict[str, Any] | None = None,
) -> tuple[bool, str | None]:
    """Detect whether a column likely contains PII or sensitive credentials."""
    cfg = settings or load_settings()
    patterns = cfg.get("privacy", {}).get("sensitive_column_patterns", [])
    norm = re.sub(r"[^a-z0-9]+", "_", str(col_name).lower()).strip("_")
    for pat in patterns:
        if pat == norm or f"_{pat}_" in f"_{norm}_" or norm.endswith(f"_{pat}") or norm.startswith(f"{pat}_"):
            return True, f"column_name_match:{pat}"

    if series is not None and pd.api.types.is_string_dtype(series) or (series is not None and series.dtype == object):
        sample = series.dropna().astype(str).head(50).str.strip()
        if len(sample) > 0:
            email_hits = sample.apply(lambda s: bool(EMAIL_RE.match(s))).mean()
            phone_hits = sample.apply(lambda s: bool(PHONE_RE.match(s))).mean()
            ssn_hits = sample.apply(lambda s: bool(SSN_RE.match(s))).mean()
            if email_hits >= 0.5:
                return True, "value_pattern:email"
            if ssn_hits >= 0.3:
                return True, "value_pattern:ssn"
            if phone_hits >= 0.5:
                return True, "value_pattern:phone"
    return False, None


def redact_examples(values: list[Any], sensitive: bool) -> list[Any]:
    """Return safely redacted sample values when sensitive."""
    if sensitive:
        return ["[REDACTED - SENSITIVE]"] if values else []
    out = []
    for v in values:
        s = str(v)
        if len(s) > 80:
            s = s[:77] + "..."
        out.append(s)
    return out


# ---------------------------------------------------------------------------
# Pure-stdlib OOXML (.xlsx) reader/writer fallback (used only if openpyxl absent)
# ---------------------------------------------------------------------------

def _col_letters_to_idx(letters: str) -> int:
    idx = 0
    for ch in letters:
        if "A" <= ch.upper() <= "Z":
            idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return max(idx - 1, 0)


def _idx_to_col_letters(idx: int) -> str:
    letters = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def read_xlsx_stdlib(path: str | Path) -> dict[str, pd.DataFrame]:
    """Read all sheets of an .xlsx file using Python stdlib zipfile + XML parser."""
    sheets: dict[str, pd.DataFrame] = {}
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    with zipfile.ZipFile(path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{{{ns_main}}}si"):
                texts = [t.text or "" for t in si.iter(f"{{{ns_main}}}t")]
                shared_strings.append("".join(texts))

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_map: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in zf.namelist():
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rels_root:
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "").lstrip("/")
                if not target.startswith("xl/"):
                    target = f"xl/{target}"
                rels_map[rid] = target

        sheet_entries: list[tuple[str, str]] = []
        for idx, sh in enumerate(wb_root.findall(f".//{{{ns_main}}}sheet"), start=1):
            name = sh.attrib.get("name", f"Sheet{idx}")
            rid = sh.attrib.get(f"{{{ns_rel}}}id", "")
            target = rels_map.get(rid, f"xl/worksheets/sheet{idx}.xml")
            sheet_entries.append((name, target))

        for name, target in sheet_entries:
            if target not in zf.namelist():
                continue
            ws_root = ET.fromstring(zf.read(target))
            rows_dict: dict[int, dict[int, Any]] = {}
            max_col = 0
            for row_el in ws_root.findall(f".//{{{ns_main}}}row"):
                r_idx = int(row_el.attrib.get("r", len(rows_dict) + 1)) - 1
                row_vals: dict[int, Any] = {}
                for cell in row_el.findall(f"{{{ns_main}}}c"):
                    ref = cell.attrib.get("r", "")
                    col_match = re.match(r"([A-Za-z]+)", ref)
                    c_idx = _col_letters_to_idx(col_match.group(1)) if col_match else len(row_vals)
                    max_col = max(max_col, c_idx + 1)
                    ctype = cell.attrib.get("t", "")
                    v_el = cell.find(f"{{{ns_main}}}v")
                    is_el = cell.find(f"{{{ns_main}}}is")
                    val: Any = None
                    if ctype == "s" and v_el is not None and v_el.text is not None:
                        s_i = int(v_el.text)
                        val = shared_strings[s_i] if 0 <= s_i < len(shared_strings) else ""
                    elif ctype == "inlineStr" and is_el is not None:
                        val = "".join(t.text or "" for t in is_el.iter(f"{{{ns_main}}}t"))
                    elif ctype == "b" and v_el is not None:
                        val = v_el.text == "1"
                    elif v_el is not None and v_el.text is not None:
                        txt = v_el.text
                        try:
                            val = int(txt) if re.fullmatch(r"-?\d+", txt) else float(txt)
                        except ValueError:
                            val = txt
                    row_vals[c_idx] = val
                rows_dict[r_idx] = row_vals

            if not rows_dict:
                sheets[name] = pd.DataFrame()
                continue
            sorted_r = sorted(rows_dict.keys())
            matrix = []
            for r in sorted_r:
                row_list = [rows_dict[r].get(c, None) for c in range(max_col)]
                matrix.append(row_list)
            headers = [str(h) if h is not None and str(h).strip() != "" else f"col_{i}" for i, h in enumerate(matrix[0])]
            df = pd.DataFrame(matrix[1:], columns=headers)
            sheets[name] = df
    return sheets


def write_xlsx_stdlib(sheets: dict[str, pd.DataFrame], path: str | Path) -> Path:
    """Write a multi-sheet .xlsx file using pure Python stdlib zipfile + XML."""
    out = Path(path)
    ensure_dir(out.parent)
    sheet_items = list(sheets.items()) or [("Summary", pd.DataFrame({"info": ["No rows"]}))]

    # Clean worksheet names to Excel 31-char limit and uniqueness
    clean_names: list[str] = []
    for idx, (raw_name, _) in enumerate(sheet_items, start=1):
        nm = re.sub(r"[:\\/?*\[\]]", "_", str(raw_name))[:31] or f"Sheet{idx}"
        while nm in clean_names:
            nm = f"{nm[:28]}_{idx}"
        clean_names.append(nm)

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        content_types = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        ]
        for i in range(1, len(clean_names) + 1):
            content_types.append(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
        content_types.append("</Types>")
        zf.writestr("[Content_Types].xml", "\n".join(content_types))

        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )

        wb_sheets_xml = []
        wb_rels_xml = []
        for i, nm in enumerate(clean_names, start=1):
            wb_sheets_xml.append(f'<sheet name="{escape(nm)}" sheetId="{i}" r:id="rId{i}"/>')
            wb_rels_xml.append(
                f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            )

        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{''.join(wb_sheets_xml)}</sheets></workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{''.join(wb_rels_xml)}</Relationships>",
        )

        for i, (_, df) in enumerate(sheet_items, start=1):
            rows_xml = []
            all_rows = [list(df.columns)] + df.values.tolist()
            for r_idx, row in enumerate(all_rows, start=1):
                cells_xml = []
                for c_idx, val in enumerate(row):
                    ref = f"{_idx_to_col_letters(c_idx)}{r_idx}"
                    safe_val = to_json_safe(val)
                    if safe_val is None:
                        continue
                    if isinstance(safe_val, bool):
                        cells_xml.append(f'<c r="{ref}" t="b"><v>{1 if safe_val else 0}</v></c>')
                    elif isinstance(safe_val, (int, float)):
                        cells_xml.append(f'<c r="{ref}"><v>{safe_val}</v></c>')
                    else:
                        txt = str(safe_val)
                        # Neutralize potential Excel formula injection on untrusted string output
                        if txt.startswith(("=", "+", "-", "@")):
                            txt = "'" + txt
                        cells_xml.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(txt)}</t></is></c>')
                rows_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

            ws_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{''.join(rows_xml)}</sheetData></worksheet>"
            )
            zf.writestr(f"xl/worksheets/sheet{i}.xml", ws_xml)
    return out

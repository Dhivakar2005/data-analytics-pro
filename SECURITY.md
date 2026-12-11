# Security Policy

## Untrusted Data & File-Processing Boundaries

**Data Analytics Pro** treats all user-supplied datasets, filenames, cell values, comments, document text, XML attributes, and metadata as **untrusted data**:

1. **No Code Execution from Data:** Never executes macros, VBA scripts, `eval`/`exec`, or embedded instructions found inside spreadsheets, documents, logs, or JSON payloads.
2. **Original File Preservation:** Input files are opened read-only; cleaned and transformed outputs are always written to separate output directories.
3. **Spreadsheet Formula-Injection Mitigation:** When exporting untrusted string values into `.xlsx` cells via the built-in OOXML writer, leading formula trigger characters (`=`, `+`, `-`, `@`) are escaped with a leading apostrophe.
4. **Privacy & PII Redaction:** Columns matching sensitive name or value patterns (e.g., email, phone, SSN, account/patient identifiers, credentials) are automatically redacted (`[REDACTED - SENSITIVE]`) in data dictionaries, profile summaries, logs, and reports.
5. **Local-First Execution:** No dataset records are transmitted to external services by any script in `scripts/`.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.0.x` | Yes |

## Reporting a Vulnerability

If you discover a security issue (such as unsafe deserialization, path traversal, or PII leakage in outputs), please **do not** open a public issue with sensitive details. Instead, report it privately to the repository maintainers with:
- Affected script or module path
- Minimal reproduction steps using synthetic data
- Expected vs. actual behavior

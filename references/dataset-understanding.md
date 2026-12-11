# Dataset Understanding & Semantic Classification (Modules 2 & 15)

## 1. Observed Facts vs. Inferred Semantics
Always separate:
- **Observed metadata**: exact row count, column count, storage dtype, non-null count, unique count, min/max values, sample values.
- **Inferred semantics**: probable domain, semantic role (`identifier`, `measure`, `dimension`, `datetime`, `boolean_flag`, `free_text`, `geographic`, `sensitive_pii`), likely units, and provisional description.

Mark inferred meanings as **provisional** when column names are ambiguous (e.g., `val_1`, `col_a`, `flag`).

## 2. Role Classification Rules
- **Identifier / Candidate Primary Key**: `unique_count == non_null_count` and (`dtype` is integer/string or name matches `id`, `key`, `uuid`, `code`, `sku`, `account_no`). Exclude continuous floats.
- **Candidate Foreign Key**: Non-unique ID-like column whose name or value pattern matches an identifier in another table.
- **Measure**: Numeric column (non-ID, non-year-only) suitable for aggregation (`sum`, `mean`, `median`).
- **Dimension**: Categorical, boolean, or low/medium-cardinality string/integer column used for grouping (`region`, `segment`, `department`, `status`).
- **Date/Time**: Native datetime dtype or string column passing `>=90%` datetime parse validation.
- **Free Text**: String column with high average token count or high cardinality and non-ID pattern.

## 3. Privacy-Safe Data Dictionary
- Detect potentially sensitive columns by name pattern (`email`, `phone`, `ssn`, `address`, `dob`, `patient_id`, `iban`, `password`, `token`, etc.) and value pattern (email regex, phone regex, SSN/card pattern).
- **Never emit raw sensitive values** in data dictionaries, logs, or sample reports. Replace examples with `[REDACTED - SENSITIVE]` and preserve only aggregate counts, null rates, and structural format notes.

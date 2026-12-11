# Reproducibility, Lineage & Coverage Checklist (Module 20 & Section 14)

## 1. Analytical Lineage Manifest (`lineage_manifest.json`)
Record for every run:
- `run_id`, `started_at_utc`, `completed_at_utc`, `timezone`
- `mode` (`quick`, `complete`, `custom`) and CLI arguments / config snapshot
- `input_files`: filename, size_bytes, SHA-256 hash (computed on file bytes, never logging raw PII records)
- `runtime`: Python version, OS, installed library versions, active fallbacks
- `random_seed`
- `cleaning_and_transform_log_refs`
- `validation_summary`
- `output_files`: path, format, size_bytes, SHA-256 hash
- `reproduce_command`: exact command line to reproduce the run

## 2. Analysis Coverage Checklist (`coverage_checklist.json` & `.md`)
Every Complete Analysis must classify every applicable module/operation into one of:
- `Completed`
- `Skipped — not applicable`
- `Skipped — insufficient data`
- `Skipped — not requested`
- `Unavailable — dependency/runtime limitation`
- `Failed — execution error`
- `Pending — requires user decision`

Include `reason` and `impact_on_conclusions` for every non-completed status.

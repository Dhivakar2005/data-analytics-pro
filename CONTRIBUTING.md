# Contributing to Data Analytics Pro

Thank you for your interest in contributing! This project follows strict standards for analytical correctness, data safety, and reproducibility.

## Development Setup

```bash
git clone <repository-url>
cd data-analytics-pro
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Running Tests & Validation

Run the full test suite before opening a pull request:

```bash
# Works with either unittest or pytest
python -m unittest discover -s tests -p "test_*.py" -v
pytest -v
```

Verify `SKILL.md` packaging and reference integrity:

```bash
python -c "import yaml, re; from pathlib import Path; txt=Path('SKILL.md').read_text(encoding='utf-8'); fm=yaml.safe_load(txt.split('---')[1]); assert fm['name']=='data-analytics-pro'; assert len(fm['description'])<=1024; refs=re.findall(r'(?:references|scripts|config)/[A-Za-z0-9_.-]+', txt); missing=[r for r in refs if not Path(r).exists()]; assert not missing, missing; print('SKILL.md OK')"
```

## Contribution Guidelines

1. **No Fabricated Metrics or Silent Fallbacks:** Every calculation must be programmatic. Any fallback behavior (e.g., when an optional dependency is missing) must be explicitly disclosed in output metadata.
2. **Preserve Safeguards:** Never weaken original-file preservation, PII redaction, ML train/test leakage guards, or >10% destructive-operation checks.
3. **Modularity & Reuse:** Keep shared utilities in `scripts/common.py` and follow existing CLI flags (`--input`, `--output-dir`).
4. **Tests Required:** Add or update tests in `tests/` using synthetic fixtures with known expected results for any new feature or bug fix.
5. **Documentation:** Update the relevant `references/*.md` guide and `CHANGELOG.md` when changing module behavior.

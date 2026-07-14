# Measurements

Every number in a `.md` in this repo is produced by a script in this directory.

- Each script prints one value and records it in `results.json`
- `check_docs.py` (CI gate) parses every `.md` for the citation pattern and fails if a figure disagrees with `results.json`
- CI smoke-runs every script against `tests/fixtures/corpus/` to catch breakage

## Usage

```bash
# Refresh all measurements
python -m plans.measurements.refresh

# Check all docs against results
python -m plans.measurements.check_docs
```

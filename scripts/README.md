# Local validation tools

These scripts are designed to run locally with Python; they do not create cloud resources or call paid APIs.

## Dataset validator

Install the one validation dependency:

```bash
python -m pip install -r requirements.txt
```

Validate a JSONL dataset:

```bash
python scripts/validate_dataset.py data/pilot.jsonl
```

Use `--strict` before promoting a dataset version; strict mode requires every record to have `quality.review_status = "approved"`.

A passing result checks structure and basic dataset hygiene only. It does **not** prove that answers are factually correct, that source licenses permit the intended use, or that a human review was competent. Those remain separate review gates.

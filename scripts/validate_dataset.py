#!/usr/bin/env python3
"""Validate Sadeem JSONL dataset records against the project schema.

Usage:
  python scripts/validate_dataset.py data/pilot.jsonl
  python scripts/validate_dataset.py data/pilot.jsonl --strict
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator
except ImportError:
    print("Missing dependency: install with 'python -m pip install -r requirements.txt'", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA = ROOT / "configs" / "output.schema.json"

REQUIRED_FIELDS = {
    "id", "task_type", "language", "source_type", "source_reference",
    "license", "prompt", "context", "target", "rubric", "quality",
    "privacy", "split", "version",
}
TASK_TYPES = {"reasoning", "arabic", "persona", "evidence", "tools_memory"}
SOURCE_TYPES = {"human_written", "verified_synthetic", "synthetic_pending_review", "public_dataset", "licensed"}
SPLITS = {"train", "validation", "test"}


def issue(errors: list[str], line: int, message: str) -> None:
    errors.append(f"line {line}: {message}")


def validate_record(record: Any, line: int, errors: list[str], seen_ids: set[str], strict: bool) -> None:
    if not isinstance(record, dict):
        issue(errors, line, "record must be a JSON object")
        return

    missing = REQUIRED_FIELDS - record.keys()
    if missing:
        issue(errors, line, f"missing fields: {', '.join(sorted(missing))}")
        return

    record_id = record.get("id")
    if not isinstance(record_id, str) or not record_id.strip():
        issue(errors, line, "'id' must be a non-empty string")
    elif record_id in seen_ids:
        issue(errors, line, f"duplicate id: {record_id}")
    else:
        seen_ids.add(record_id)

    if record.get("task_type") not in TASK_TYPES:
        issue(errors, line, f"task_type must be one of {sorted(TASK_TYPES)}")
    if record.get("source_type") not in SOURCE_TYPES:
        issue(errors, line, f"source_type must be one of {sorted(SOURCE_TYPES)}")
    if record.get("split") not in SPLITS:
        issue(errors, line, f"split must be one of {sorted(SPLITS)}")
    if not isinstance(record.get("prompt"), str) or not record["prompt"].strip():
        issue(errors, line, "prompt must be a non-empty string")
    if not isinstance(record.get("target"), str) or not record["target"].strip():
        issue(errors, line, "target must be a non-empty string")
    if not isinstance(record.get("context"), list):
        issue(errors, line, "context must be an array")
    if not isinstance(record.get("rubric"), dict):
        issue(errors, line, "rubric must be an object")
    if not isinstance(record.get("quality"), dict):
        issue(errors, line, "quality must be an object")
    elif strict and record["quality"].get("review_status") != "approved":
        issue(errors, line, "strict mode requires quality.review_status='approved'")

    privacy = record.get("privacy")
    if not isinstance(privacy, dict):
        issue(errors, line, "privacy must be an object")
    elif privacy.get("contains_personal_data") is True and privacy.get("redacted") is not True:
        issue(errors, line, "personal data must be redacted before dataset acceptance")

    if not isinstance(record.get("license"), str) or not record["license"].strip():
        issue(errors, line, "license must document a license or permission basis")
    if record.get("source_type") in {"public_dataset", "licensed"} and not record.get("source_reference"):
        issue(errors, line, "source_reference is required for public/licensed sources")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path, help="Path to a UTF-8 JSONL dataset")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="Structured response JSON Schema")
    parser.add_argument("--strict", action="store_true", help="Require every record to be human-reviewed and approved")
    args = parser.parse_args()

    if not args.jsonl.is_file():
        print(f"Dataset file not found: {args.jsonl}", file=sys.stderr)
        return 2
    if not args.schema.is_file():
        print(f"Schema file not found: {args.schema}", file=sys.stderr)
        return 2

    try:
        schema = json.loads(args.schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except Exception as exc:
        print(f"Invalid schema: {exc}", file=sys.stderr)
        return 2

    errors: list[str] = []
    seen_ids: set[str] = set()
    count = 0
    with args.jsonl.open("r", encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            count += 1
            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                issue(errors, line_number, f"invalid JSON: {exc.msg}")
                continue
            validate_record(record, line_number, errors, seen_ids, args.strict)

    if count == 0:
        errors.append("dataset is empty")

    print(f"Records checked: {count}")
    print(f"Errors: {len(errors)}")
    for message in errors:
        print(f"- {message}")
    if errors:
        return 1
    print("Dataset structural checks passed. Human review and source verification are still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

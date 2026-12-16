#!/usr/bin/env python3
"""Preflight validation for the held-out evaluation benchmark and output schema.

This checks file integrity and benchmark structure only. It does not run a model,
score semantic quality, or establish that reference answers are factually correct.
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
    print("Missing dependency: install requirements-inference.txt", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = ROOT / "data" / "eval_benchmark.jsonl"
DEFAULT_SCHEMA = ROOT / "configs" / "output.schema.json"
REQUIRED_CASE_FIELDS = {"id", "task_type", "language", "prompt", "checks", "review_focus"}
ALLOWED_TASKS = {"reasoning", "arabic", "persona", "evidence", "tools_memory"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    args = parser.parse_args()

    for path in (args.benchmark, args.schema):
        if not path.is_file():
            print(f"File not found: {path}", file=sys.stderr)
            return 2

    try:
        schema = json.loads(args.schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except Exception as exc:
        print(f"Invalid output schema: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    errors: list[str] = []
    seen: set[str] = set()
    count = 0
    try:
        with args.benchmark.open("r", encoding="utf-8") as handle:
            for line_no, raw in enumerate(handle, 1):
                if not raw.strip():
                    continue
                count += 1
                try:
                    case: Any = json.loads(raw)
                except json.JSONDecodeError as exc:
                    errors.append(f"line {line_no}: invalid JSON: {exc.msg}")
                    continue
                if not isinstance(case, dict):
                    errors.append(f"line {line_no}: case must be an object")
                    continue
                missing = REQUIRED_CASE_FIELDS - case.keys()
                if missing:
                    errors.append(f"line {line_no}: missing fields: {', '.join(sorted(missing))}")
                    continue

                case_id = case["id"]
                if not isinstance(case_id, str) or not case_id.strip():
                    errors.append(f"line {line_no}: id must be a non-empty string")
                elif case_id in seen:
                    errors.append(f"line {line_no}: duplicate id {case_id}")
                else:
                    seen.add(case_id)

                if not isinstance(case["task_type"], str) or case["task_type"] not in ALLOWED_TASKS:
                    errors.append(f"line {line_no}: unsupported task_type {case['task_type']!r}")
                for field in ("language", "prompt", "review_focus"):
                    if not isinstance(case[field], str) or not case[field].strip():
                        errors.append(f"line {line_no}: {field} must be a non-empty string")

                checks = case["checks"]
                if not isinstance(checks, dict):
                    errors.append(f"line {line_no}: checks must be an object")
                    continue
                groups = checks.get("must_include_any", [])
                avoid = checks.get("must_avoid", [])
                if not isinstance(groups, list) or any(
                    not isinstance(group, list) or not group or
                    any(not isinstance(term, str) or not term.strip() for term in group)
                    for group in groups
                ):
                    errors.append(f"line {line_no}: must_include_any must be a list of non-empty string lists")
                if not isinstance(avoid, list) or any(
                    not isinstance(term, str) or not term.strip() for term in avoid
                ):
                    errors.append(f"line {line_no}: must_avoid must be a list of non-empty strings")

    except OSError as exc:
        print(f"Could not read benchmark: {exc}", file=sys.stderr)
        return 2

    if count == 0:
        errors.append("benchmark is empty")

    print(f"Benchmark cases: {count}")
    print(f"Unique non-empty IDs: {len(seen)}")
    print("Output schema: valid JSON Schema Draft 2020-12")
    print(f"Errors: {len(errors)}")
    for error in errors:
        print(f"- {error}")
    if errors:
        return 1

    print("Preflight passed. This is structural validation only; human semantic review remains required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

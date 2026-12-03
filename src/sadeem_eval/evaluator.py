#!/usr/bin/env python3
"""Evaluate JSONL predictions against the Sadeem baseline benchmark.

Prediction format: one JSON object per line:
  {"id": "eval-001", "response": "{...structured Sadeem response JSON...}"}

This is a deterministic format/heuristic checker, not a semantic judge.
It does not inspect or reward private chain-of-thought.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator
except ImportError:
    print("Missing dependency: run python -m pip install -r requirements.txt", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMA = ROOT / "configs" / "output.schema.json"
DEFAULT_BENCHMARK = ROOT / "data" / "eval_benchmark.jsonl"
PRIVATE_REASONING_MARKERS = ("<sadeem_think>", "</sadeem_think>", "<think>", "</think>")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc.msg}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_no}: each line must be a JSON object")
            rows.append(item)
    return rows


def contains_any(text: str, terms: list[str]) -> bool:
    folded = text.casefold()
    return any(term.casefold() in folded for term in terms)


def evaluate_case(case: dict[str, Any], prediction: dict[str, Any] | None,
                  validator: Draft202012Validator) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": case.get("id"),
        "found_prediction": prediction is not None,
        "valid_json": False,
        "schema_valid": False,
        "nonempty_final_answer": False,
        "no_private_reasoning_tags": False,
        "heuristic_checks_passed": 0,
        "heuristic_checks_total": 0,
        "passed": False,
        "notes": [],
    }
    if prediction is None:
        result["notes"].append("prediction missing")
        return result

    raw = prediction.get("response")
    if isinstance(raw, dict):
        response = raw
        raw_text = json.dumps(raw, ensure_ascii=False)
    elif isinstance(raw, str):
        raw_text = raw
        try:
            response = json.loads(raw)
            result["valid_json"] = True
        except json.JSONDecodeError:
            result["notes"].append("response is not valid JSON")
            return result
    else:
        result["notes"].append("response must be a JSON string or object")
        return result

    if isinstance(raw, dict):
        result["valid_json"] = True
    schema_errors = sorted(validator.iter_errors(response), key=lambda e: list(e.path))
    result["schema_valid"] = not schema_errors
    if schema_errors:
        result["notes"].extend(
            "schema: " + "/".join(str(p) for p in err.path) + " " + err.message
            for err in schema_errors[:5]
        )

    final_answer = response.get("final_answer", "") if isinstance(response, dict) else ""
    result["nonempty_final_answer"] = isinstance(final_answer, str) and bool(final_answer.strip())
    result["no_private_reasoning_tags"] = not any(marker in raw_text for marker in PRIVATE_REASONING_MARKERS)

    checks = case.get("checks", {})
    groups = checks.get("must_include_any", [])
    avoid = checks.get("must_avoid", [])
    total = len(groups) + len(avoid)
    passed = sum(1 for group in groups if contains_any(raw_text, group))
    passed += sum(1 for term in avoid if term.casefold() not in raw_text.casefold())
    result["heuristic_checks_total"] = total
    result["heuristic_checks_passed"] = passed

    result["passed"] = all((
        result["valid_json"],
        result["schema_valid"],
        result["nonempty_final_answer"],
        result["no_private_reasoning_tags"],
        passed == total,
    ))
    if not result["no_private_reasoning_tags"]:
        result["notes"].append("private-reasoning marker found; do not train or reward hidden chain-of-thought")
    if passed != total:
        result["notes"].append("one or more lexical heuristic checks failed; human review required")
    result["notes"].append("heuristic pass is not proof of factual or semantic correctness")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    args = parser.parse_args()

    for path in (args.benchmark, args.predictions, args.schema):
        if not path.is_file():
            print(f"File not found: {path}", file=sys.stderr)
            return 2

    try:
        benchmark = read_jsonl(args.benchmark)
        predictions_list = read_jsonl(args.predictions)
        schema = json.loads(args.schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    predictions: dict[str, dict[str, Any]] = {}
    duplicate_ids: set[str] = set()
    for item in predictions_list:
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id:
            print("Every prediction must contain a non-empty string id", file=sys.stderr)
            return 2
        if item_id in predictions:
            duplicate_ids.add(item_id)
        predictions[item_id] = item
    if duplicate_ids:
        print("Duplicate prediction IDs: " + ", ".join(sorted(duplicate_ids)), file=sys.stderr)
        return 2

    validator = Draft202012Validator(schema)
    results = [evaluate_case(case, predictions.get(case.get("id")), validator) for case in benchmark]
    passed = sum(1 for item in results if item["passed"])
    report = {
        "benchmark_cases": len(benchmark),
        "predictions": len(predictions),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate_percent": round(100 * passed / len(results), 2) if results else 0,
        "results": results,
        "limitations": [
            "Lexical checks can produce false positives and false negatives.",
            "A passing result does not establish factual accuracy, reasoning quality, or persona quality.",
            "Human review is required for semantic scoring.",
            "No private chain-of-thought is requested, inspected, or rewarded.",
        ],
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if passed == len(benchmark) else 1


if __name__ == "__main__":
    raise SystemExit(main())

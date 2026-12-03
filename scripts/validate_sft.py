#!/usr/bin/env python3
"""Validate Sadeem SFT JSONL records, nested response targets, duplicates and benchmark leakage.

Usage:
  python scripts/validate_sft.py data/sft_train.jsonl
  python scripts/validate_sft.py data/sft_train.jsonl --strict
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator
except ImportError:
    print("Missing dependency: run python -m pip install -r requirements.txt", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "id", "task_type", "language", "source_type", "source_reference",
    "license", "prompt", "context", "target", "rubric", "quality",
    "privacy", "split", "version",
}
TASK_TYPES = {"reasoning", "arabic", "persona", "evidence", "tools_memory"}
SOURCE_TYPES = {"human_written", "verified_synthetic", "synthetic_pending_review", "public_dataset", "licensed"}
SPLITS = {"train", "validation", "test"}
HIDDEN_PATTERNS = (
    r"<\s*think\s*>", r"<\s*/\s*think\s*>", r"<\s*analysis\s*>",
    r"<\s*chain_of_thought\s*>", r"BEGIN_PRIVATE_REASONING",
)
NORMALIZE_RE = re.compile(r"[\W_]+", re.UNICODE)


def read_jsonl(path: Path) -> list[tuple[int, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                rows.append((line_no, json.loads(raw)))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc.msg}") from exc
    return rows


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return NORMALIZE_RE.sub("", value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("--schema", type=Path, default=ROOT / "configs" / "output.schema.json")
    parser.add_argument("--benchmark", type=Path, default=ROOT / "data" / "eval_benchmark.jsonl")
    parser.add_argument("--similarity-threshold", type=float, default=0.82)
    parser.add_argument("--strict", action="store_true", help="Require approved human review")
    args = parser.parse_args()

    for path in (args.jsonl, args.schema, args.benchmark):
        if not path.is_file():
            print(f"Required file not found: {path}", file=sys.stderr)
            return 2
    if not 0.0 < args.similarity_threshold <= 1.0:
        print("--similarity-threshold must be in (0, 1]", file=sys.stderr)
        return 2

    try:
        schema = json.loads(args.schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        rows = read_jsonl(args.jsonl)
        benchmark = read_jsonl(args.benchmark)
    except Exception as exc:
        print(f"Input/schema error: {exc}", file=sys.stderr)
        return 2

    benchmark_prompts = []
    for line_no, case in benchmark:
        if isinstance(case, dict) and isinstance(case.get("prompt"), str):
            benchmark_prompts.append((line_no, case["prompt"]))

    errors: list[str] = []
    ids: set[str] = set()
    prompts: dict[str, int] = {}
    targets: dict[str, int] = {}
    checked_targets = 0

    def err(line: int, message: str) -> None:
        errors.append(f"line {line}: {message}")

    for line_no, record in rows:
        if not isinstance(record, dict):
            err(line_no, "dataset record must be an object")
            continue
        missing = REQUIRED - record.keys()
        if missing:
            err(line_no, "missing fields: " + ", ".join(sorted(missing)))
            continue

        rid = record.get("id")
        if not isinstance(rid, str) or not rid.strip():
            err(line_no, "id must be a non-empty string")
        elif rid in ids:
            err(line_no, f"duplicate id: {rid}")
        else:
            ids.add(rid)

        if record.get("task_type") not in TASK_TYPES:
            err(line_no, f"unsupported task_type: {record.get('task_type')!r}")
        if record.get("source_type") not in SOURCE_TYPES:
            err(line_no, f"unsupported source_type: {record.get('source_type')!r}")
        if record.get("split") not in SPLITS:
            err(line_no, f"unsupported split: {record.get('split')!r}")

        prompt = record.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            err(line_no, "prompt must be a non-empty string")
            prompt = ""
        else:
            pnorm = normalize(prompt)
            if pnorm in prompts:
                err(line_no, f"duplicate normalized prompt (first seen line {prompts[pnorm]})")
            else:
                prompts[pnorm] = line_no
            for bench_line, bench_prompt in benchmark_prompts:
                bnorm = normalize(bench_prompt)
                if pnorm and bnorm:
                    score = difflib.SequenceMatcher(None, pnorm, bnorm).ratio()
                    if score >= args.similarity_threshold:
                        err(line_no, f"possible benchmark leakage: similarity {score:.3f} with benchmark line {bench_line}")
                        break

        target = record.get("target")
        if not isinstance(target, str) or not target.strip():
            err(line_no, "target must be a non-empty JSON string")
            continue
        try:
            target_obj = json.loads(target)
        except json.JSONDecodeError as exc:
            err(line_no, f"target is not valid JSON: {exc.msg}")
            continue
        checked_targets += 1
        for issue in sorted(validator.iter_errors(target_obj), key=lambda e: list(e.path)):
            loc = ".".join(str(part) for part in issue.absolute_path) or "<root>"
            err(line_no, f"target schema violation at {loc}: {issue.message}")
        if not isinstance(target_obj, dict) or not isinstance(target_obj.get("final_answer"), str) or not target_obj["final_answer"].strip():
            err(line_no, "target.final_answer must be non-empty")
        elif any(re.search(pattern, target_obj["final_answer"], re.I) for pattern in HIDDEN_PATTERNS):
            err(line_no, "target.final_answer contains a prohibited private-reasoning tag")

        tnorm = normalize(target)
        if tnorm in targets:
            err(line_no, f"duplicate normalized target (first seen line {targets[tnorm]})")
        else:
            targets[tnorm] = line_no

        if not isinstance(record.get("context"), list):
            err(line_no, "context must be an array")
        if not isinstance(record.get("rubric"), dict):
            err(line_no, "rubric must be an object")
        quality = record.get("quality")
        if not isinstance(quality, dict):
            err(line_no, "quality must be an object")
        elif args.strict and quality.get("review_status") != "approved":
            err(line_no, "strict mode requires quality.review_status='approved'")
        privacy = record.get("privacy")
        if not isinstance(privacy, dict):
            err(line_no, "privacy must be an object")
        elif privacy.get("contains_personal_data") is True and privacy.get("redacted") is not True:
            err(line_no, "personal data must be redacted")
        if not isinstance(record.get("license"), str) or not record["license"].strip():
            err(line_no, "license/permission basis must be documented")
        if record.get("source_type") in {"public_dataset", "licensed"} and not record.get("source_reference"):
            err(line_no, "source_reference required for public/licensed data")

    print(f"Dataset records: {len(rows)}")
    print(f"Nested targets parsed: {checked_targets}")
    print(f"Benchmark prompts checked: {len(benchmark_prompts)}")
    print(f"Errors: {len(errors)}")
    for message in errors:
        print("- " + message)
    if errors:
        return 1
    print("Structural, nested-schema, duplicate and lexical-leakage checks passed.")
    print("Human semantic review, provenance/license verification and independent leakage review remain mandatory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

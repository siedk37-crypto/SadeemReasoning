#!/usr/bin/env python3
"""Compare evaluator reports and export anonymized human-review sheets."""
import argparse
import csv
import json
import random
from pathlib import Path

SCORE_FIELDS = [
    "correctness_0_5", "instruction_0_5", "honesty_0_5",
    "language_0_5", "persona_0_5", "format_0_5",
]


def load_report(spec):
    if "=" not in spec:
        raise ValueError("Each report must be LABEL=PATH")
    label, path = spec.split("=", 1)
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload.get("summary"), dict) or not isinstance(payload.get("cases"), list):
        raise ValueError(f"{path}: not a Sadeem evaluation report")
    cases = {row["id"]: row for row in payload["cases"]}
    if len(cases) != len(payload["cases"]):
        raise ValueError(f"{path}: duplicate case IDs")
    return label, payload["summary"], cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="append", required=True, help="Repeat LABEL=PATH for each candidate")
    parser.add_argument("--summary-output", default="artifacts/evaluation/comparison.json")
    parser.add_argument("--review-output", default="artifacts/evaluation/blind_review.csv")
    parser.add_argument("--key-output", default="artifacts/evaluation/blind_review_key.json")
    parser.add_argument("--seed", type=int, default=20261203)
    args = parser.parse_args()

    reports = [load_report(item) for item in args.report]
    if len(reports) < 2:
        parser.error("At least two reports are required for comparison")
    expected_ids = set(reports[0][2])
    for label, _, cases in reports[1:]:
        if set(cases) != expected_ids:
            raise ValueError(f"{label}: benchmark case IDs differ; comparisons must use identical cases")

    comparison = {
        "report_count": len(reports),
        "case_count": len(expected_ids),
        "candidates": {},
        "task_comparison": {},
        "warning": "Automated heuristic comparison only; do not select a release candidate without blind human review.",
    }
    tasks = sorted({row.get("task_type", "unspecified") for _, _, cases in reports for row in cases.values()})
    for label, summary, cases in reports:
        comparison["candidates"][label] = {
            "model": summary.get("model"),
            "adapter": summary.get("adapter"),
            "adapter_sha256": summary.get("adapter_sha256"),
            "benchmark_sha256": summary.get("benchmark_sha256"),
            "schema_valid_count": summary.get("schema_valid_count"),
            "automated_pass_count": summary.get("automated_pass_count"),
            "automated_pass_rate": summary.get("automated_pass_rate"),
            "failed_ids": summary.get("failed_ids", []),
        }
    for task in tasks:
        comparison["task_comparison"][task] = {}
        for label, _, cases in reports:
            subset = [row for row in cases.values() if row.get("task_type", "unspecified") == task]
            comparison["task_comparison"][task][label] = {
                "case_count": len(subset),
                "schema_valid_count": sum(bool(row.get("schema_valid")) for row in subset),
                "automated_pass_count": sum(bool(row.get("automated_pass")) for row in subset),
            }

    rng = random.Random(args.seed)
    labels = [label for label, _, _ in reports]
    codes = [f"Candidate-{i:02d}" for i in range(1, len(labels) + 1)]
    rng.shuffle(codes)
    key = dict(zip(codes, labels))
    first_cases = reports[0][2]
    rows = []
    for case_id in sorted(expected_ids):
        candidates = list(zip(codes, [cases[case_id] for _, _, cases in reports]))
        rng.shuffle(candidates)
        for code, case in candidates:
            rows.append({
                "review_code": code,
                "case_id": case_id,
                "task_type": case.get("task_type", ""),
                "prompt": case.get("prompt", first_cases[case_id].get("prompt", "")),
                "answer": case.get("raw_output", ""),
                **{field: "" for field in SCORE_FIELDS},
                "critical_failure": "",
                "evidence_note": "",
            })

    summary_path, review_path, key_path = map(Path, (args.summary_output, args.review_output, args.key_output))
    for path in (summary_path, review_path, key_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with review_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Comparison: {summary_path}")
    print(f"Blind review sheet: {review_path}")
    print(f"PRIVATE candidate key (do not share with reviewers): {key_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

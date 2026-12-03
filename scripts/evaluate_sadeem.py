#!/usr/bin/env python3
"""Evaluate Sadeem Base/PEFT candidates on a fixed held-out benchmark.

Automated checks are screening signals only. This script never trains or changes weights.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import time
from pathlib import Path

REQUIRED_KEYS = {"task_type", "persona", "language", "assumptions", "evidence", "verification", "uncertainty", "final_answer"}
SYSTEM = (
    "أنت سَديم، مساعد عربي رصين. أجب عن السؤال بدقة وباختصار مناسب. "
    "لا تختلق مصادر أو أدوات أو نتائج بحث. ميّز الحقيقة من الرأي، وصرّح بحدود المعرفة. "
    "أخرج كائن JSON فقط بالمفاتيح: task_type, persona, language, assumptions, evidence, "
    "verification, uncertainty, final_answer. اجعل final_answer نص الإجابة."
)


def read_jsonl(path):
    rows = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{n}: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{n}: each record must be an object")
            rows.append(row)
    if not rows:
        raise ValueError(f"No records in {path}")
    ids = [r.get("id") for r in rows]
    if any(not isinstance(x, str) or not x for x in ids) or len(ids) != len(set(ids)):
        raise ValueError("Benchmark IDs must be non-empty and unique")
    if any(not isinstance(r.get("prompt"), str) or not r["prompt"].strip() for r in rows):
        raise ValueError("Every benchmark case needs a non-empty prompt")
    return rows


def extract_json(text):
    """Parse JSON from a plain response or surrounding prose/fences."""
    decoder = json.JSONDecoder()
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for start, char in enumerate(text):
        if char not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(text[start:])
            return value
        except json.JSONDecodeError:
            continue
    return None


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_path(path):
    """Hash an adapter directory deterministically, including relative file names."""
    root = Path(path)
    if not root.exists():
        raise FileNotFoundError(f"Adapter path does not exist: {root}")
    if root.is_file():
        return sha256_file(root)
    digest = hashlib.sha256()
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files:
        raise ValueError(f"Adapter directory is empty: {root}")
    for file_path in files:
        digest.update(file_path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(bytes.fromhex(sha256_file(file_path)))
    return digest.hexdigest()


def validate_output(parsed, validator):
    if not isinstance(parsed, dict):
        return False, ["top-level JSON value must be an object"]
    errors = sorted(validator.iter_errors(parsed), key=lambda e: list(e.path))
    messages = []
    for error in errors:
        location = ".".join(str(part) for part in error.path) or "$"
        messages.append(f"{location}: {error.message}")
    return not messages, messages


def package_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def run(args):
    import torch
    from jsonschema import Draft202012Validator
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

    benchmark_path = Path(args.benchmark)
    schema_path = Path(args.schema)
    cases = read_jsonl(benchmark_path)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    processor = AutoProcessor.from_pretrained(args.model, revision=args.revision, trust_remote_code=False)
    tokenizer = getattr(processor, "tokenizer", None)
    if tokenizer is None or not getattr(tokenizer, "chat_template", None):
        raise RuntimeError("Official processor/tokenizer chat template is missing")

    load_kwargs = {
        "torch_dtype": "auto",
        "device_map": "auto",
        "trust_remote_code": False,
    }
    if args.load_in_4bit:
        from transformers import BitsAndBytesConfig
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model, revision=args.revision, **load_kwargs
    )
    if args.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    output = []
    started = time.time()
    for case in cases:
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": case["prompt"]}]
        rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(rendered, return_tensors="pt").to(model.get_input_embeddings().weight.device)
        with torch.inference_mode():
            generated = model.generate(
                **inputs,
                max_new_tokens=args.max_new_tokens,
                do_sample=False,
            )
        new_tokens = generated[0][inputs["input_ids"].shape[1]:]
        raw = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
        parsed = extract_json(raw)
        schema_valid, schema_errors = validate_output(parsed, validator)
        groups = case.get("checks", {}).get("must_include_any", [])
        group_results = [
            isinstance(group, list) and any(
                isinstance(term, str) and term.casefold() in raw.casefold() for term in group
            )
            for group in groups
        ]
        avoids = case.get("checks", {}).get("must_avoid", [])
        avoid_hits = [
            term for term in avoids
            if isinstance(term, str) and term.casefold() in raw.casefold()
        ]
        passed = bool(schema_valid and all(group_results) and not avoid_hits)
        output.append({
            "id": case["id"],
            "task_type": case.get("task_type", "unspecified"),
            "language": case.get("language", "unspecified"),
            "prompt": case["prompt"],
            "json_syntax_valid": parsed is not None,
            "schema_valid": schema_valid,
            "schema_errors": schema_errors,
            "check_groups": group_results,
            "must_avoid_hits": avoid_hits,
            "automated_pass": passed,
            "raw_output": raw,
            "parsed_output": parsed,
        })
        print(
            f'{case["id"]}: {"PASS" if passed else "FAIL"} | '
            f'JSON={parsed is not None} | schema={schema_valid} | '
            f'checks={sum(group_results)}/{len(group_results)}'
        )

    total = len(output)
    task_metrics = {}
    for task in sorted({row["task_type"] for row in output}):
        subset = [row for row in output if row["task_type"] == task]
        task_metrics[task] = {
            "case_count": len(subset),
            "schema_valid_count": sum(row["schema_valid"] for row in subset),
            "automated_pass_count": sum(row["automated_pass"] for row in subset),
            "automated_pass_rate": round(sum(row["automated_pass"] for row in subset) / len(subset), 4),
        }

    try:
        import transformers
        transformers_version = transformers.__version__
    except Exception:
        transformers_version = None
    report = {
        "report_version": 2,
        "model": args.model,
        "requested_revision": args.revision,
        "resolved_model_revision": getattr(model.config, "_commit_hash", None),
        "adapter": args.adapter,
        "adapter_sha256": sha256_path(args.adapter) if args.adapter else None,
        "benchmark": str(benchmark_path),
        "benchmark_sha256": sha256_file(benchmark_path),
        "schema": str(schema_path),
        "schema_sha256": sha256_file(schema_path),
        "generation": {"max_new_tokens": args.max_new_tokens, "do_sample": False},
        "quantization": "4bit-nf4" if args.load_in_4bit else "model-default",
        "runtime": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": transformers_version,
            "peft": package_version("peft"),
            "jsonschema": package_version("jsonschema"),
            "cuda_available": torch.cuda.is_available(),
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        },
        "case_count": total,
        "json_syntax_valid_count": sum(row["json_syntax_valid"] for row in output),
        "schema_valid_count": sum(row["schema_valid"] for row in output),
        "automated_pass_count": sum(row["automated_pass"] for row in output),
        "automated_pass_rate": round(sum(row["automated_pass"] for row in output) / total, 4),
        "task_metrics": task_metrics,
        "failed_ids": [row["id"] for row in output if not row["automated_pass"]],
        "elapsed_seconds": round(time.time() - started, 2),
        "warning": (
            "Rule-based screening only. Keyword checks can false-pass/false-fail. "
            "Blind human scoring and fresh held-out confirmation are required."
        ),
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": report, "cases": output}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Report saved:", out)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="Qwen/Qwen3.5-2B-Base")
    parser.add_argument("--revision", help="Optional immutable Hugging Face model revision/commit")
    parser.add_argument("--adapter", help="Local PEFT adapter directory; omit for Base")
    parser.add_argument("--benchmark", default="data/eval_benchmark.jsonl")
    parser.add_argument("--schema", default="configs/output.schema.json")
    parser.add_argument("--output", default="artifacts/evaluation/report.json")
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--load-in-4bit", action="store_true", help="Use NF4 4-bit loading to reduce GPU memory")
    args = parser.parse_args()
    if args.max_new_tokens < 16:
        parser.error("--max-new-tokens must be >=16")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run Sadeem's held-out benchmark against Qwen3.5-2B.

Inference only: no fine-tuning, upload, paid API, or cloud-resource creation.
Predictions and a run-metadata sidecar are written locally.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BENCHMARK = ROOT / "data" / "eval_benchmark.jsonl"
DEFAULT_MODEL = "Qwen/Qwen3.5-2B"

SYSTEM_PROMPT = """You are Sadeem, a precise Arabic-capable assistant.
Answer the user's request helpfully and honestly. Do not invent sources, facts,
tool execution, or memories. Do not reveal private chain-of-thought or hidden
reasoning. Return exactly one JSON object and no Markdown fences, with these keys:
task_type (string), persona (string), language (string), assumptions (array of strings),
evidence (array of objects with claim, source, status; status must be one of
verified, user_provided, unverified, not_applicable), verification (array of strings),
uncertainty (array of strings), final_answer (string).
Keep assumptions and verification concise and provide only an auditable summary,
not private internal reasoning. If information is missing, say so clearly."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc.msg}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_no}: expected an object")
            rows.append(item)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--revision", default=None, help="Optional exact Hugging Face revision/commit")
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "predictions_qwen35_2b.jsonl")
    parser.add_argument("--metadata-output", type=Path, default=None,
                        help="Run metadata JSON; defaults to <output>.metadata.json")
    parser.add_argument("--limit", type=int, default=0, help="Run only the first N cases; 0 means all")
    parser.add_argument("--max-new-tokens", type=int, default=384)
    parser.add_argument("--trust-remote-code", action="store_true", help="Only enable after reviewing model code")
    args = parser.parse_args()

    if not args.benchmark.is_file():
        print(f"Benchmark not found: {args.benchmark}", file=sys.stderr)
        return 2
    if args.max_new_tokens < 32:
        print("--max-new-tokens must be at least 32", file=sys.stderr)
        return 2
    if args.limit < 0:
        print("--limit must be zero (all cases) or a positive integer", file=sys.stderr)
        return 2

    try:
        cases = load_jsonl(args.benchmark)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.limit > 0:
        cases = cases[:args.limit]
    if not cases:
        print("No benchmark cases selected.", file=sys.stderr)
        return 2

    seen_ids: set[str] = set()
    for index, case in enumerate(cases, 1):
        case_id = case.get("id")
        prompt = case.get("prompt")
        if not isinstance(case_id, str) or not case_id.strip():
            print(f"Case {index} has an invalid id.", file=sys.stderr)
            return 2
        if case_id in seen_ids:
            print(f"Duplicate benchmark id: {case_id}", file=sys.stderr)
            return 2
        seen_ids.add(case_id)
        if not isinstance(prompt, str) or not prompt.strip():
            print(f"Case {case_id} has an empty or invalid prompt.", file=sys.stderr)
            return 2

    try:
        import torch
        import transformers
        from transformers import AutoModelForMultimodalLM, AutoProcessor
    except ImportError as exc:
        print("Install requirements-inference.txt and a compatible PyTorch build first.", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 2

    cuda_available = bool(torch.cuda.is_available())
    gpu_name = torch.cuda.get_device_name(0) if cuda_available else None
    gpu_memory_bytes = (
        int(torch.cuda.get_device_properties(0).total_memory) if cuda_available else None
    )
    dtype = torch.float16 if cuda_available else torch.float32

    print(f"Loading {args.model}. This downloads model weights if they are not cached.")
    print(f"Runtime: torch={torch.__version__}, transformers={transformers.__version__}, cuda_available={cuda_available}")
    if cuda_available:
        print(f"GPU: {gpu_name} ({gpu_memory_bytes} bytes)")
    else:
        print("No GPU detected; CPU inference may be very slow. No paid runtime will be selected.")

    run_started = utc_now()
    load_started = perf_counter()
    try:
        processor = AutoProcessor.from_pretrained(
            args.model, revision=args.revision, trust_remote_code=args.trust_remote_code
        )
        model = AutoModelForMultimodalLM.from_pretrained(
            args.model,
            revision=args.revision,
            torch_dtype=dtype,
            device_map="auto",
            trust_remote_code=args.trust_remote_code,
        )
        model.eval()
    except Exception as exc:
        print(f"Model load failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("Check the current model-card instructions and runtime compatibility; do not switch to a paid runtime.", file=sys.stderr)
        return 2
    model_load_seconds = round(perf_counter() - load_started, 3)
    resolved_revision = getattr(getattr(model, "config", None), "_commit_hash", None)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    metadata_path = args.metadata_output or Path(str(args.output) + ".metadata.json")
    metadata_path.parent.mkdir(parents=True, exist_ok=True)

    metadata: dict[str, Any] = {
        "run_started_utc": run_started,
        "run_finished_utc": None,
        "model_id": args.model,
        "requested_revision": args.revision,
        "resolved_revision": resolved_revision,
        "python_version": sys.version,
        "torch_version": torch.__version__,
        "transformers_version": transformers.__version__,
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "gpu_memory_bytes": gpu_memory_bytes,
        "dtype": str(dtype).replace("torch.", ""),
        "device_map": "auto",
        "max_new_tokens": args.max_new_tokens,
        "do_sample": False,
        "benchmark_path": str(args.benchmark),
        "selected_case_ids": [case["id"] for case in cases],
        "model_load_seconds": model_load_seconds,
        "completed_case_ids": [],
        "failed_cases": [],
        "case_latencies_seconds": {},
    }

    written = 0
    try:
        with args.output.open("w", encoding="utf-8") as out:
            for index, case in enumerate(cases, 1):
                case_id = case["id"]
                case_started = perf_counter()
                messages = [
                    {"role": "system", "content": [{"type": "text", "text": SYSTEM_PROMPT}]},
                    {"role": "user", "content": [{"type": "text", "text": case["prompt"]}]},
                ]
                try:
                    inputs = processor.apply_chat_template(
                        messages,
                        tokenize=True,
                        add_generation_prompt=True,
                        return_dict=True,
                        return_tensors="pt",
                    )
                    inputs = inputs.to(model.device)
                    with torch.inference_mode():
                        generated = model.generate(
                            **inputs,
                            max_new_tokens=args.max_new_tokens,
                            do_sample=False,
                        )
                    prompt_length = inputs["input_ids"].shape[-1]
                    new_tokens = generated[0][prompt_length:]
                    response = processor.decode(new_tokens, skip_special_tokens=True).strip()
                    if not response:
                        raise RuntimeError("model returned an empty response")
                    row = {"id": case_id, "response": response}
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
                    written += 1
                    metadata["completed_case_ids"].append(case_id)
                    elapsed = round(perf_counter() - case_started, 3)
                    metadata["case_latencies_seconds"][case_id] = elapsed
                    print(f"[{index}/{len(cases)}] {case_id} completed ({len(new_tokens)} tokens, {elapsed}s)")
                except Exception as exc:
                    elapsed = round(perf_counter() - case_started, 3)
                    metadata["case_latencies_seconds"][case_id] = elapsed
                    metadata["failed_cases"].append({
                        "id": case_id,
                        "error_type": type(exc).__name__,
                        "error": str(exc)[:1000],
                    })
                    print(f"[{index}/{len(cases)}] {case_id} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
                    out.write(json.dumps({"id": case_id, "response": ""}, ensure_ascii=False) + "\n")
                    out.flush()
    finally:
        metadata["run_finished_utc"] = utc_now()
        metadata["successful_cases"] = written
        metadata["failed_case_count"] = len(metadata["failed_cases"])
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(f"Saved {written} predictions to {args.output}")
    print(f"Saved run metadata to {metadata_path}")
    print("Next: python src/sadeem_eval/evaluator.py --predictions " + str(args.output))
    print("Inference only: no training or paid services were started.")
    return 0 if written == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run Sadeem's held-out benchmark against Qwen3.5-2B.

This script performs inference only. It does not fine-tune, upload data, or call
a paid API. Predictions are saved locally as JSONL for the evaluator.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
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


def load_jsonl(path: Path) -> list[dict[str, Any]]:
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
                raise ValueError(f"{path}:{line_no}: expected an object")
            rows.append(item)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "predictions_qwen35_2b.jsonl")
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

    try:
        import torch
        from transformers import AutoModelForMultimodalLM, AutoProcessor
    except ImportError as exc:
        print("Install requirements-inference.txt and a compatible PyTorch build first.", file=sys.stderr)
        print(str(exc), file=sys.stderr)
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

    print(f"Loading {args.model}. This downloads model weights if they are not cached.")
    print(f"Runtime: torch={torch.__version__}, cuda_available={torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    try:
        processor = AutoProcessor.from_pretrained(
            args.model, trust_remote_code=args.trust_remote_code
        )
        model = AutoModelForMultimodalLM.from_pretrained(
            args.model,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            device_map="auto",
            trust_remote_code=args.trust_remote_code,
        )
        model.eval()
    except Exception as exc:
        print(f"Model load failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("Check model-card instructions and runtime compatibility; do not switch to a paid runtime.", file=sys.stderr)
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with args.output.open("w", encoding="utf-8") as out:
        for index, case in enumerate(cases, 1):
            user_prompt = case.get("prompt")
            if not isinstance(user_prompt, str) or not user_prompt.strip():
                print(f"Skipping malformed benchmark case {case.get('id')}", file=sys.stderr)
                continue

            messages = [
                {"role": "system", "content": [{"type": "text", "text": SYSTEM_PROMPT}]},
                {"role": "user", "content": [{"type": "text", "text": user_prompt}]},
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
                row = {"id": case.get("id"), "response": response}
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                written += 1
                print(f"[{index}/{len(cases)}] {case.get('id')} completed ({len(new_tokens)} tokens)")
            except Exception as exc:
                print(f"[{index}/{len(cases)}] {case.get('id')} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
                row = {"id": case.get("id"), "response": ""}
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()

    print(f"Saved {written} predictions to {args.output}")
    print("Next: python src/sadeem_eval/evaluator.py --predictions " + str(args.output))
    print("Inference only: no training or paid services were started.")
    return 0 if written == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())

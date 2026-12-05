#!/usr/bin/env python3
"""Merge a tested Sadeem PEFT adapter and export GGUF through llama.cpp.

This does not train, evaluate, upload, or modify the adapter. The evaluation report
must come from scripts/evaluate_sadeem.py and meet the configurable release gate.
GGUF conversion support for the selected architecture must be confirmed in the
installed llama.cpp version before starting the conversion.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE = "Qwen/Qwen3.5-2B-Base"
DEFAULT_ADAPTER = ROOT / "artifacts" / "sadeem_qlora_e2" / "best_adapter"


def load_report(path: Path, min_valid: int) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    summary = data.get("summary", data)
    count = summary.get("case_count")
    valid = summary.get("schema_valid_count")
    if not isinstance(count, int) or count <= 0 or not isinstance(valid, int):
        raise ValueError("Evaluation report must contain case_count and schema_valid_count.")
    if valid > count:
        raise ValueError("Evaluation report schema_valid_count cannot exceed case_count.")
    benchmark_hash = summary.get("benchmark_sha256")
    if not isinstance(benchmark_hash, str) or len(benchmark_hash) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in benchmark_hash
    ):
        raise ValueError("Evaluation report must contain a valid 64-character benchmark_sha256.")
    if valid < min_valid:
        raise RuntimeError(
            f"Export gate failed: schema-valid {valid}/{count}; required at least {min_valid}/{count}."
        )
    print(f"Release gate: {valid}/{count} schema-valid outputs (minimum {min_valid}).")
    print("Reminder: schema validity is not semantic quality or production-readiness.")
    return summary


def run_checked(command: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(map(str, command)))
    subprocess.run(command, cwd=cwd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-model", default=DEFAULT_BASE)
    parser.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    parser.add_argument("--evaluation-report", type=Path, required=True)
    parser.add_argument("--min-schema-valid", type=int, default=13)
    parser.add_argument("--merged-dir", type=Path, default=ROOT / "artifacts" / "sadeem_merged_hf")
    parser.add_argument("--gguf-dir", type=Path, default=ROOT / "artifacts" / "sadeem_gguf")
    parser.add_argument("--llama-cpp-dir", type=Path, required=True,
                        help="Existing llama.cpp checkout with convert_hf_to_gguf.py and quantize binary.")
    parser.add_argument("--quant", default="Q4_K_M")
    parser.add_argument("--allow-cpu", action="store_true",
                        help="Allow HF merge on CPU (slower); default requires CUDA.")
    args = parser.parse_args()

    if args.min_schema_valid < 1:
        raise ValueError("--min-schema-valid must be at least 1")
    if not args.adapter.is_dir() or not (args.adapter / "adapter_config.json").is_file():
        raise FileNotFoundError(f"PEFT adapter not found: {args.adapter}")
    if not args.evaluation_report.is_file():
        raise FileNotFoundError(f"Evaluation report not found: {args.evaluation_report}")
    converter = args.llama_cpp_dir / "convert_hf_to_gguf.py"
    quantizer_candidates = [
        args.llama_cpp_dir / "build" / "bin" / "llama-quantize",
        args.llama_cpp_dir / "build" / "bin" / "quantize",
    ]
    quantizer = next((p for p in quantizer_candidates if p.is_file()), None)
    if not converter.is_file() or quantizer is None:
        raise FileNotFoundError("llama.cpp converter or built quantizer missing in --llama-cpp-dir")

    load_report(args.evaluation_report, args.min_schema_valid)

    # Heavy ML dependencies are imported only when an actual export starts.
    # This keeps report-gate/unit tests runnable in lightweight CI environments.
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from peft import PeftModel

    if not args.allow_cpu and not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is required for the default merge path; no export was started.")

    args.merged_dir.mkdir(parents=True, exist_ok=True)
    args.gguf_dir.mkdir(parents=True, exist_ok=True)

    print("Loading base model and adapter for merge. This may require substantial RAM/VRAM.")
    processor = AutoProcessor.from_pretrained(args.base_model, trust_remote_code=False)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.base_model,
        torch_dtype="auto",
        device_map="auto" if torch.cuda.is_available() else None,
        trust_remote_code=False,
    )
    tuned = PeftModel.from_pretrained(base, str(args.adapter))
    merged = tuned.merge_and_unload()
    merged.save_pretrained(args.merged_dir, safe_serialization=True, max_shard_size="4GB")
    processor.save_pretrained(args.merged_dir)
    print("Merged HF model saved:", args.merged_dir)

    f16_path = args.gguf_dir / "sadeem-v2-2b-f16.gguf"
    q_path = args.gguf_dir / f"sadeem-v2-2b.{args.quant}.gguf"
    run_checked([
        sys.executable, str(converter), str(args.merged_dir),
        "--outfile", str(f16_path), "--outtype", "f16",
    ])
    run_checked([str(quantizer), str(f16_path), str(q_path), args.quant])
    if not q_path.is_file() or q_path.stat().st_size == 0:
        raise RuntimeError("Quantizer finished but the GGUF output is missing or empty.")
    print("GGUF exported:", q_path)
    print("Copy this file beside deploy/ollama/Modelfile, then run:")
    print("  ollama create sadeem-v2 -f deploy/ollama/Modelfile")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

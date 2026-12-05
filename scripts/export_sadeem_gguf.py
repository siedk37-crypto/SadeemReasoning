#!/usr/bin/env python3
"""Merge a tested Sadeem PEFT adapter and export GGUF through llama.cpp.

This does not train, evaluate, upload, or modify the adapter. The evaluation report
must come from scripts/evaluate_sadeem.py and meet the configurable release gate.
GGUF conversion support for the selected architecture must be confirmed in the
installed llama.cpp version before starting the conversion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE = "Qwen/Qwen3.5-2B-Base"
DEFAULT_ADAPTER = ROOT / "artifacts" / "sadeem_qlora_e2" / "best_adapter"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_path(path: Path) -> str:
    root = Path(path)
    if not root.exists():
        raise FileNotFoundError(f"Adapter path does not exist: {root}")
    if root.is_file():
        return sha256_file(root)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files:
        raise ValueError(f"Adapter directory is empty: {root}")
    digest = hashlib.sha256()
    for file_path in files:
        digest.update(file_path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(bytes.fromhex(sha256_file(file_path)))
    return digest.hexdigest()


def load_report(
    path: Path,
    min_valid: int,
    expected_benchmark_sha256: str | None = None,
    expected_model: str | None = None,
    expected_adapter_sha256: str | None = None,
) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("summary"), dict):
        raise ValueError("Evaluation report must be the complete evaluator JSON with summary and cases.")
    summary = data["summary"]
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Evaluation report must contain a non-empty cases array.")
    count = summary.get("case_count")
    valid = summary.get("schema_valid_count")
    actual_count = len(cases)
    actual_valid = sum(case.get("schema_valid") is True for case in cases if isinstance(case, dict))
    if not isinstance(count, int) or count <= 0 or not isinstance(valid, int):
        raise ValueError("Evaluation report must contain case_count and schema_valid_count.")
    if count != actual_count:
        raise ValueError(f"Report case_count ({count}) does not match cases array ({actual_count}).")
    if valid != actual_valid:
        raise ValueError(f"Report schema_valid_count ({valid}) does not match case details ({actual_valid}).")
    if valid > count:
        raise ValueError("Evaluation report schema_valid_count cannot exceed case_count.")
    benchmark_hash = summary.get("benchmark_sha256")
    if not isinstance(benchmark_hash, str) or len(benchmark_hash) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in benchmark_hash
    ):
        raise ValueError("Evaluation report must contain a valid 64-character benchmark_sha256.")
    if expected_benchmark_sha256 and benchmark_hash != expected_benchmark_sha256:
        raise ValueError("Evaluation report benchmark hash does not match the official held-out benchmark.")
    if expected_model and summary.get("model") != expected_model:
        raise ValueError("Evaluation report model does not match --base-model.")
    if expected_adapter_sha256:
        report_adapter_hash = summary.get("adapter_sha256")
        if not isinstance(report_adapter_hash, str) or report_adapter_hash != expected_adapter_sha256:
            raise ValueError("Evaluation report adapter hash does not match the adapter selected for export.")
    if valid < min_valid:
        raise RuntimeError(
            f"Export gate failed: schema-valid {valid}/{count}; required at least {min_valid}/{count}."
        )
    print(f"Release gate: {valid}/{count} schema-valid outputs (minimum {min_valid}).")
    print("Report integrity: case totals, benchmark, model, and adapter checks passed.")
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
    parser.add_argument("--benchmark", type=Path, default=ROOT / "data" / "eval_benchmark.jsonl")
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
    if not args.benchmark.is_file():
        raise FileNotFoundError(f"Official benchmark not found: {args.benchmark}")
    converter = args.llama_cpp_dir / "convert_hf_to_gguf.py"
    quantizer_candidates = [
        args.llama_cpp_dir / "build" / "bin" / "llama-quantize",
        args.llama_cpp_dir / "build" / "bin" / "quantize",
    ]
    quantizer = next((p for p in quantizer_candidates if p.is_file()), None)
    if not converter.is_file() or quantizer is None:
        raise FileNotFoundError("llama.cpp converter or built quantizer missing in --llama-cpp-dir")

    load_report(
        args.evaluation_report,
        args.min_schema_valid,
        expected_benchmark_sha256=sha256_file(args.benchmark),
        expected_model=args.base_model,
        expected_adapter_sha256=sha256_path(args.adapter),
    )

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
        "--outfile", str(f16_path), "--outtype", "f16", "--no-mtp",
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

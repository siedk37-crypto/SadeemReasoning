#!/usr/bin/env python3
"""Multi-epoch QLoRA training run for Sadeem's text-only Qwen3.5-2B-Base SFT.

Safety properties:
- Reads the six approved batch files; never edits dataset files.
- Rebuilds a deterministic stratified 85/15 split from the actual task counts.
- Runs the repository's strict validator and independent ID/prompt leakage guards.
- Keeps data/eval_benchmark.jsonl outside train and validation.
- Uses the official tokenizer chat template and assistant-only loss masking.
- Rejects overlength examples instead of silently truncating targets.
- Runs baseline validation, each epoch with finite-loss/gradient/parameter guards.
- Saves adapter, tokenizer, processor, split manifest, and report locally.
- Does not upload datasets or model artifacts.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import math
import random
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import torch
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoProcessor,
    BitsAndBytesConfig,
    Qwen3_5ForConditionalGeneration,
)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training


ROOT = Path(__file__).resolve().parents[1]
MODEL_ID_DEFAULT = "Qwen/Qwen3.5-2B-Base"
BATCH_GLOB_DEFAULT = "data/sft_batch_*.jsonl"
BENCHMARK_DEFAULT = "data/eval_benchmark.jsonl"
MERGED_DEFAULT = "data/sft_train.jsonl"
EXPECTED_TOTAL = 120
EXPECTED_BENCHMARK = 15
EXPECTED_TRAIN = 102
EXPECTED_VALIDATION = 18
EXPECTED_LORA_MODULES = 186
TASK_TYPES = {"reasoning", "arabic", "persona", "evidence", "tools_memory"}
TARGET_SUFFIXES = (
    "q_proj", "k_proj", "v_proj", "o_proj",
    "in_proj_qkv", "in_proj_z", "in_proj_b", "in_proj_a",
    "out_proj", "gate_proj", "up_proj", "down_proj",
)
SYSTEM_PROMPT = (
    "أنت سَديم، مساعد عربي ذكي متعدد اللهجات. افهم العربية الفصحى واللهجات العربية المختلفة، "
    "وردّ بلهجة المستخدم إذا كانت واضحة أو باللهجة التي يطلبها صراحة؛ استخدم المصرية في المحادثة الودية عند عدم تحديد لهجة، "
    "والفصحى الواضحة في الشرح الرسمي أو العلمي. لا تخلط اللهجات بلا داعٍ ولا تغيّر المعنى أو الدقة عند تغيير الأسلوب. "
    "التزم ببنية JSON المطلوبة في الإجابة، ولا تختلق مصادر أو معلومات."
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required file is missing: {path}")
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                row = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_no}: each JSONL row must be an object")
            rows.append(row)
    return rows


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(value.split())


def largest_remainder_validation_counts(
    counts: dict[str, int], validation_total: int
) -> dict[str, int]:
    """Allocate validation rows proportionally using largest remainders."""
    total = sum(counts.values())
    raw = {task: count * validation_total / total for task, count in counts.items()}
    allocated = {task: math.floor(value) for task, value in raw.items()}
    remaining = validation_total - sum(allocated.values())
    order = sorted(
        counts,
        key=lambda task: (raw[task] - allocated[task], counts[task], task),
        reverse=True,
    )
    for task in order[:remaining]:
        allocated[task] += 1
    return allocated


def validate_approved_record(record: dict[str, Any]) -> None:
    required = {
        "id", "task_type", "language", "source_type", "source_reference",
        "license", "prompt", "context", "target", "rubric", "quality",
        "privacy", "split", "version",
    }
    missing = required - set(record)
    if missing:
        raise ValueError(f"{record.get('id', '<unknown>')}: missing fields {sorted(missing)}")
    if record["task_type"] not in TASK_TYPES:
        raise ValueError(f"{record['id']}: unsupported task_type {record['task_type']!r}")
    if record["source_type"] != "verified_synthetic":
        raise ValueError(f"{record['id']}: source_type must be verified_synthetic")
    quality = record.get("quality")
    if not isinstance(quality, dict) or quality.get("review_status") != "approved":
        raise ValueError(f"{record['id']}: human approval is required")
    if not isinstance(quality.get("reviewer_count"), int) or quality["reviewer_count"] < 1:
        raise ValueError(f"{record['id']}: reviewer_count must be at least 1")
    if not isinstance(record["prompt"], str) or not record["prompt"].strip():
        raise ValueError(f"{record['id']}: prompt must be non-empty text")
    if not isinstance(record["target"], str) or not record["target"].strip():
        raise ValueError(f"{record['id']}: target must be a non-empty JSON string")
    target_obj = json.loads(record["target"])
    if not isinstance(target_obj, dict) or not isinstance(target_obj.get("final_answer"), str):
        raise ValueError(f"{record['id']}: target must contain a non-empty final_answer")
    if not target_obj["final_answer"].strip():
        raise ValueError(f"{record['id']}: target.final_answer is empty")
    if not isinstance(record["context"], list):
        raise ValueError(f"{record['id']}: context must be an array")
    if not isinstance(record.get("license"), str) or not record["license"].strip():
        raise ValueError(f"{record['id']}: license/permission basis is missing")


def load_and_split(
    batch_glob: str,
    benchmark_path: Path,
    merged_path: Path,
    seed: int,
    similarity_threshold: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    import glob

    batch_paths = sorted(Path(p) for p in glob.glob(str(ROOT / batch_glob)))
    if len(batch_paths) != 6:
        raise RuntimeError(
            f"Expected exactly 6 SFT batch files, found {len(batch_paths)}: "
            f"{[p.name for p in batch_paths]}"
        )
    if not benchmark_path.is_file():
        raise FileNotFoundError(
            f"Benchmark is required for leakage protection and cannot be skipped: {benchmark_path}"
        )

    batch_records: list[dict[str, Any]] = []
    batch_hashes: dict[str, str] = {}
    for path in batch_paths:
        rows = read_jsonl(path)
        if len(rows) != 20:
            raise RuntimeError(f"{path}: expected 20 records, found {len(rows)}")
        batch_hashes[str(path.relative_to(ROOT))] = sha256_file(path)
        batch_records.extend(rows)

    merged_records = read_jsonl(merged_path)
    benchmark_records = read_jsonl(benchmark_path)
    if len(batch_records) != EXPECTED_TOTAL or len(merged_records) != EXPECTED_TOTAL:
        raise RuntimeError(
            f"Expected {EXPECTED_TOTAL} records in batches and merged file; "
            f"got batches={len(batch_records)}, merged={len(merged_records)}"
        )
    if len(benchmark_records) != EXPECTED_BENCHMARK:
        raise RuntimeError(
            f"Expected {EXPECTED_BENCHMARK} held-out benchmark records, "
            f"found {len(benchmark_records)}"
        )

    batch_by_id: dict[str, dict[str, Any]] = {}
    for record in batch_records:
        validate_approved_record(record)
        rid = record["id"]
        if rid in batch_by_id:
            raise RuntimeError(f"Duplicate SFT record ID: {rid}")
        batch_by_id[rid] = record

    merged_by_id: dict[str, dict[str, Any]] = {}
    for record in merged_records:
        rid = record.get("id")
        if not isinstance(rid, str) or rid in merged_by_id:
            raise RuntimeError(f"Missing or duplicate merged dataset ID: {rid!r}")
        merged_by_id[rid] = record
    if set(batch_by_id) != set(merged_by_id):
        raise RuntimeError("Six batch files and data/sft_train.jsonl have different ID sets")
    for rid, record in batch_by_id.items():
        if record != merged_by_id[rid]:
            raise RuntimeError(f"Merged record differs from batch source: {rid}")

    benchmark_ids = {
        str(record.get("id")) for record in benchmark_records if record.get("id") is not None
    }
    if len(benchmark_ids) != len(benchmark_records):
        raise RuntimeError("Benchmark contains missing or duplicate IDs")
    overlap_ids = set(batch_by_id) & benchmark_ids
    if overlap_ids:
        raise RuntimeError(f"Benchmark ID leakage detected: {sorted(overlap_ids)}")

    benchmark_prompts = [
        normalize_text(record.get("prompt", ""))
        for record in benchmark_records
        if isinstance(record.get("prompt"), str) and record["prompt"].strip()
    ]
    if len(benchmark_prompts) != EXPECTED_BENCHMARK:
        raise RuntimeError("Every benchmark case must contain a non-empty prompt")

    # Same lexical threshold as the repository validator; check all 120 examples.
    for record in batch_records:
        candidate = normalize_text(record["prompt"])
        for index, benchmark_prompt in enumerate(benchmark_prompts, 1):
            score = difflib.SequenceMatcher(None, candidate, benchmark_prompt).ratio()
            if score >= similarity_threshold:
                raise RuntimeError(
                    f"Possible benchmark prompt leakage: {record['id']} "
                    f"matches benchmark case {index} at {score:.3f}"
                )

    # Run the repository's official strict validator as an independent structural gate.
    validator_path = ROOT / "scripts" / "validate_sft.py"
    if not validator_path.is_file():
        raise FileNotFoundError(f"Official validator is missing: {validator_path}")
    subprocess.run(
        [
            sys.executable,
            str(validator_path),
            str(merged_path),
            "--strict",
            "--similarity-threshold",
            str(similarity_threshold),
        ],
        cwd=ROOT,
        check=True,
    )

    by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in batch_records:
        by_task[record["task_type"]].append(record)
    if set(by_task) != TASK_TYPES:
        raise RuntimeError(
            f"Expected all five task types; actual distribution: "
            f"{dict(Counter(r['task_type'] for r in batch_records))}"
        )

    counts = {task: len(rows) for task, rows in by_task.items()}
    validation_counts = largest_remainder_validation_counts(counts, EXPECTED_VALIDATION)
    rng = random.Random(seed)
    train_records: list[dict[str, Any]] = []
    val_records: list[dict[str, Any]] = []

    for task in sorted(by_task):
        items = list(by_task[task])
        rng.shuffle(items)
        n_val = validation_counts[task]
        for row in items[:n_val]:
            copy = dict(row)
            copy["split"] = "validation"
            val_records.append(copy)
        for row in items[n_val:]:
            copy = dict(row)
            copy["split"] = "train"
            train_records.append(copy)

    rng.shuffle(train_records)
    rng.shuffle(val_records)
    if len(train_records) != EXPECTED_TRAIN or len(val_records) != EXPECTED_VALIDATION:
        raise RuntimeError(
            f"Unexpected split sizes: train={len(train_records)}, val={len(val_records)}"
        )
    train_ids = {row["id"] for row in train_records}
    val_ids = {row["id"] for row in val_records}
    if train_ids & val_ids or train_ids | val_ids != set(batch_by_id):
        raise RuntimeError("Train/validation split is overlapping or incomplete")

    manifest = {
        "split_algorithm": "per-task seeded shuffle + proportional largest remainder",
        "seed": seed,
        "total_records": len(batch_records),
        "train_count": len(train_records),
        "validation_count": len(val_records),
        "task_counts": dict(sorted(counts.items())),
        "validation_task_counts": dict(sorted(validation_counts.items())),
        "train_task_counts": dict(sorted(Counter(r["task_type"] for r in train_records).items())),
        "train_ids": [r["id"] for r in train_records],
        "validation_ids": [r["id"] for r in val_records],
        "benchmark_count": len(benchmark_records),
        "benchmark_ids": sorted(benchmark_ids),
        "benchmark_isolated": True,
        "batch_sha256": batch_hashes,
        "merged_sha256": sha256_file(merged_path),
        "benchmark_sha256": sha256_file(benchmark_path),
        "note": (
            "The held-out benchmark was inspected only for leakage checks; "
            "its prompts/targets are never tokenized or used for training/validation."
        ),
    }
    return train_records, val_records, benchmark_records, manifest


class TokenizedSFTDataset(Dataset):
    def __init__(self, records: list[dict[str, Any]], tokenizer: Any, max_length: int):
        self.samples: list[dict[str, Any]] = []
        self.record_ids: list[str] = []
        for record in records:
            context_text = json.dumps(record["context"], ensure_ascii=False, separators=(",", ":"))
            user_text = f"السياق:\n{context_text}\n\nالمطلوب:\n{record['prompt']}"
            prompt_messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_text},
            ]
            full_messages = prompt_messages + [
                {"role": "assistant", "content": record["target"]}
            ]
            prompt_ids = tokenizer.apply_chat_template(
                prompt_messages,
                tokenize=True,
                add_generation_prompt=True,
            )
            full_ids = tokenizer.apply_chat_template(
                full_messages,
                tokenize=True,
                add_generation_prompt=False,
            )
            # Transformers/tokenizer versions may return a BatchEncoding, tensor,
            # or a plain list. Normalize these without changing token order.
            def normalize_token_ids(value: Any, record_id: str, label: str) -> list[int]:
                if hasattr(value, "input_ids"):
                    value = value.input_ids
                elif isinstance(value, dict) and "input_ids" in value:
                    value = value["input_ids"]
                if isinstance(value, torch.Tensor):
                    value = value.detach().cpu().tolist()
                if isinstance(value, tuple):
                    value = list(value)
                if isinstance(value, list) and value and isinstance(value[0], list):
                    if len(value) != 1:
                        raise TypeError(
                            f"{record_id}: {label} unexpectedly returned multiple sequences"
                        )
                    value = value[0]
                if not isinstance(value, list) or not all(
                    isinstance(token, int) for token in value
                ):
                    raise TypeError(
                        f"{record_id}: {label} must normalize to a flat list of integer token IDs; "
                        f"got {type(value).__name__}"
                    )
                return value

            prompt_ids = normalize_token_ids(prompt_ids, record["id"], "prompt_ids")
            full_ids = normalize_token_ids(full_ids, record["id"], "full_ids")
            if full_ids[: len(prompt_ids)] != prompt_ids:
                raise RuntimeError(f"Chat-template prefix mismatch in {record['id']}")
            if len(full_ids) > max_length:
                raise RuntimeError(
                    f"{record['id']} has {len(full_ids)} tokens, exceeding max_length={max_length}. "
                    "No truncation was performed; increase max_length deliberately or review the record."
                )
            labels = list(full_ids)
            for index in range(len(prompt_ids)):
                labels[index] = -100
            if not any(token != -100 for token in labels):
                raise RuntimeError(f"No supervised assistant tokens remain in {record['id']}")
            self.samples.append(
                {
                    "input_ids": full_ids,
                    "attention_mask": [1] * len(full_ids),
                    "labels": labels,
                }
            )
            self.record_ids.append(record["id"])

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> dict[str, list[int]]:
        return self.samples[index]


class SFTCollator:
    def __init__(self, pad_token_id: int):
        self.pad_token_id = pad_token_id

    def __call__(self, features: list[dict[str, list[int]]]) -> dict[str, torch.Tensor]:
        width = max(len(item["input_ids"]) for item in features)
        input_ids, attention_masks, labels = [], [], []
        for item in features:
            pad = width - len(item["input_ids"])
            input_ids.append(item["input_ids"] + [self.pad_token_id] * pad)
            attention_masks.append(item["attention_mask"] + [0] * pad)
            labels.append(item["labels"] + [-100] * pad)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attention_masks, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }


def move_batch(batch: dict[str, torch.Tensor], device: torch.device) -> dict[str, torch.Tensor]:
    return {key: value.to(device) for key, value in batch.items()}


def evaluate_loss(
    model: torch.nn.Module,
    loader: DataLoader,
    device: torch.device,
    label: str,
) -> float:
    model.eval()
    losses: list[float] = []
    with torch.no_grad():
        for batch in loader:
            outputs = model(**move_batch(batch, device), use_cache=False)
            loss = outputs.loss
            if loss is None or not torch.isfinite(loss).item():
                raise RuntimeError(f"Non-finite {label} loss encountered")
            losses.append(float(loss.detach().float().item()))
    if not losses:
        raise RuntimeError(f"{label} loader is empty")
    return sum(losses) / len(losses)


def discover_language_targets(model: torch.nn.Module) -> list[str]:
    candidates = []
    for name, module in model.named_modules():
        if (
            name.startswith("model.language_model.")
            and name.endswith(TARGET_SUFFIXES)
            and hasattr(module, "weight")
        ):
            candidates.append(name)
    candidates = sorted(set(candidates))
    if len(candidates) != EXPECTED_LORA_MODULES:
        raise RuntimeError(
            f"Expected {EXPECTED_LORA_MODULES} language-only LoRA targets, "
            f"discovered {len(candidates)}. Refusing to guess target modules."
        )
    if any("visual" in name.lower() or "vision" in name.lower() for name in candidates):
        raise RuntimeError("Vision module detected in LoRA target list")
    return candidates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model_id", default=MODEL_ID_DEFAULT)
    parser.add_argument("--data_glob", default=BATCH_GLOB_DEFAULT)
    parser.add_argument("--benchmark_path", default=BENCHMARK_DEFAULT)
    parser.add_argument("--merged_path", default=MERGED_DEFAULT)
    parser.add_argument("--output_dir", default="artifacts/sadeem_qlora_e2")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max_length", type=int, default=1024)
    parser.add_argument("--epochs", type=int, choices=[1, 2], default=2)
    parser.add_argument("--learning_rate", type=float, default=1.5e-4)
    parser.add_argument("--batch_size", type=int, default=1)
    parser.add_argument("--grad_accum", type=int, default=4)
    parser.add_argument("--similarity_threshold", type=float, default=0.82)
    args = parser.parse_args()

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is required. No CPU fallback or paid runtime is attempted.")
    if args.batch_size != 1:
        raise RuntimeError("This validated T4 pilot currently requires --batch_size 1.")
    if args.grad_accum < 1 or args.max_length < 128:
        raise ValueError("grad_accum must be >=1 and max_length must be >=128")

    output_dir = ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 68)
    print("SADEEM QLoRA PILOT — STRICT PRE-FLIGHT")
    print("=" * 68)
    print("GPU:", torch.cuda.get_device_name(0))
    print("PyTorch:", torch.__version__)
    print("CUDA:", torch.version.cuda)

    benchmark_path = ROOT / args.benchmark_path
    merged_path = ROOT / args.merged_path
    train_records, val_records, benchmark_records, manifest = load_and_split(
        args.data_glob,
        benchmark_path,
        merged_path,
        args.seed,
        args.similarity_threshold,
    )
    (output_dir / "pilot_split_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("[PASS] Strict dataset and leakage gates")
    print("Task counts:", manifest["task_counts"])
    print("Validation counts:", manifest["validation_task_counts"])
    print(f"Train={len(train_records)} | Validation={len(val_records)} | Held-out benchmark={len(benchmark_records)}")

    print("\nLoading official processor/tokenizer...")
    processor = AutoProcessor.from_pretrained(args.model_id, trust_remote_code=False)
    tokenizer = getattr(processor, "tokenizer", None)
    if tokenizer is None:
        raise RuntimeError("AutoProcessor did not expose its tokenizer")
    if not getattr(tokenizer, "chat_template", None):
        raise RuntimeError("Official tokenizer chat template is missing; refusing manual template")
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token is None:
            raise RuntimeError("Tokenizer has neither pad_token nor eos_token")
        tokenizer.pad_token = tokenizer.eos_token
    print("[PASS] Processor:", type(processor).__name__)
    print("[PASS] Tokenizer:", type(tokenizer).__name__, "| official chat template available")

    train_dataset = TokenizedSFTDataset(train_records, tokenizer, args.max_length)
    val_dataset = TokenizedSFTDataset(val_records, tokenizer, args.max_length)
    collator = SFTCollator(tokenizer.pad_token_id)
    train_loader = DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=True,
        generator=torch.Generator().manual_seed(args.seed), collate_fn=collator,
    )
    val_loader = DataLoader(
        val_dataset, batch_size=1, shuffle=False, collate_fn=collator,
    )
    print("[PASS] Tokenized samples without target truncation")
    print("Max train sequence:", max(len(x["input_ids"]) for x in train_dataset.samples))
    print("Max validation sequence:", max(len(x["input_ids"]) for x in val_dataset.samples))

    print("\nLoading Qwen3.5-2B-Base in NF4...")
    quant_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model_id,
        quantization_config=quant_config,
        torch_dtype=torch.float16,
        device_map="auto",
        trust_remote_code=False,
        low_cpu_mem_usage=True,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(
        model,
        use_gradient_checkpointing=False,
    )
    target_modules = discover_language_targets(model)
    print("[PASS] Discovered exact language-only target modules:", len(target_modules))

    lora_config = LoraConfig(
        r=16,
        lora_alpha=32,
        target_modules=target_modules,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_config)
    lora_a_modules = sorted({
        name.split(".lora_A.", 1)[0]
        for name, parameter in model.named_parameters()
        if ".lora_A." in name and parameter.requires_grad
    })
    trainable_parameters = [
        parameter for parameter in model.parameters() if parameter.requires_grad
    ]
    if len(lora_a_modules) != EXPECTED_LORA_MODULES:
        raise RuntimeError(
            f"LoRA injection mismatch: expected {EXPECTED_LORA_MODULES}, "
            f"found {len(lora_a_modules)}"
        )
    if any("language_model" not in name for name in lora_a_modules):
        raise RuntimeError("A non-language module received LoRA adapters")
    if not trainable_parameters:
        raise RuntimeError("No trainable LoRA parameters found")
    print("[PASS] LoRA injection:", len(lora_a_modules), "modules")
    print("Trainable parameters:", sum(p.numel() for p in trainable_parameters))

    input_device = model.get_input_embeddings().weight.device
    optimizer = torch.optim.AdamW(
        trainable_parameters,
        lr=args.learning_rate,
        weight_decay=0.0,
    )
    optimizer.zero_grad(set_to_none=True)

    print("\nComputing baseline validation loss (before any optimizer update)...")
    torch.cuda.reset_peak_memory_stats()
    started = time.time()
    pre_val_loss = evaluate_loss(model, val_loader, input_device, "baseline validation")
    print("[PASS] Pre-training validation loss:", round(pre_val_loss, 6))

    # Run the requested epochs with the same strict optimizer and finite-value guards.
    # Save each epoch independently; validation loss selects best_adapter, not benchmark.
    epoch_reports: list[dict[str, Any]] = []
    best_val_loss = float("inf")
    best_epoch = None
    total_updates = 0
    optimizer_probe_passed = False
    all_train_losses: list[float] = []

    for epoch in range(1, args.epochs + 1):
        print(f"\\n===== EPOCH {epoch}/{args.epochs} =====")
        model.train()
        optimizer.zero_grad(set_to_none=True)
        micro_batches = len(train_loader)
        optimizer_steps = math.ceil(micro_batches / args.grad_accum)
        update_count = 0
        train_losses: list[float] = []

        for step, batch in enumerate(train_loader, start=1):
            batch = move_batch(batch, input_device)
            outputs = model(**batch, use_cache=False)
            loss = outputs.loss
            if loss is None or not torch.isfinite(loss).item():
                raise RuntimeError(f"Non-finite training loss at epoch {epoch}, micro-batch {step}")
            train_losses.append(float(loss.detach().float().item()))
            (loss / args.grad_accum).backward()

            group_end = (step % args.grad_accum == 0) or (step == micro_batches)
            if group_end:
                group_size = step % args.grad_accum or args.grad_accum
                if group_size < args.grad_accum:
                    correction = args.grad_accum / group_size
                    for parameter in trainable_parameters:
                        if parameter.grad is not None:
                            parameter.grad.mul_(correction)

                grad_norm = torch.nn.utils.clip_grad_norm_(trainable_parameters, 1.0)
                if not torch.isfinite(torch.as_tensor(grad_norm)).item():
                    raise RuntimeError(f"Non-finite LoRA gradient norm in epoch {epoch}")
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)

                for name, parameter in model.named_parameters():
                    if parameter.requires_grad and "lora_" in name.lower():
                        if not torch.isfinite(parameter).all().item():
                            raise RuntimeError(f"Non-finite LoRA parameter after optimizer step: {name}")

                update_count += 1
                total_updates += 1
                if not optimizer_probe_passed:
                    optimizer_probe_passed = True
                    print("[PASS] First real AdamW optimizer update")
                if update_count == 1 or update_count % 5 == 0 or update_count == optimizer_steps:
                    print(
                        f"Epoch {epoch} update {update_count}/{optimizer_steps} | "
                        f"micro-batch {step}/{micro_batches} | "
                        f"loss={train_losses[-1]:.5f} | grad_norm={float(grad_norm):.5f}"
                    )

        if update_count != optimizer_steps:
            raise RuntimeError(f"Epoch {epoch} ended without expected optimizer updates")

        epoch_val_loss = evaluate_loss(model, val_loader, input_device, f"epoch {epoch} validation")
        epoch_dir = output_dir / f"checkpoint_epoch_{epoch}"
        epoch_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(epoch_dir))
        tokenizer.save_pretrained(str(epoch_dir))
        processor.save_pretrained(str(epoch_dir))

        epoch_report = {
            "epoch": epoch,
            "optimizer_updates": update_count,
            "mean_train_loss_sample_mean": round(sum(train_losses) / len(train_losses), 6),
            "validation_loss_sample_mean": round(epoch_val_loss, 6),
            "checkpoint_directory": str(epoch_dir.relative_to(ROOT)),
        }
        epoch_reports.append(epoch_report)
        all_train_losses.extend(train_losses)
        print("[EPOCH RESULT]", json.dumps(epoch_report, ensure_ascii=False))

        if epoch_val_loss < best_val_loss:
            best_val_loss = epoch_val_loss
            best_epoch = epoch
            best_dir = output_dir / "best_adapter"
            best_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(str(best_dir))
            tokenizer.save_pretrained(str(best_dir))
            processor.save_pretrained(str(best_dir))

    elapsed_seconds = round(time.time() - started, 2)
    peak_allocated_gib = round(torch.cuda.max_memory_allocated() / (1024 ** 3), 3)
    peak_reserved_gib = round(torch.cuda.max_memory_reserved() / (1024 ** 3), 3)
    final_val_loss = epoch_reports[-1]["validation_loss_sample_mean"]

    report = {
        "status": "MULTI_EPOCH_TRAINING_COMPLETED",
        "model_id": args.model_id,
        "model_class": "Qwen3_5ForConditionalGeneration",
        "processor_class": type(processor).__name__,
        "tokenizer_class": type(tokenizer).__name__,
        "seed": args.seed,
        "batch_files_count": 6,
        "total_sft_samples": EXPECTED_TOTAL,
        "train_samples": len(train_records),
        "validation_samples": len(val_records),
        "held_out_benchmark_samples": len(benchmark_records),
        "benchmark_used_for_training_or_validation": False,
        "task_counts": manifest["task_counts"],
        "validation_task_counts": manifest["validation_task_counts"],
        "lora_target_module_count": len(lora_a_modules),
        "trainable_parameter_count": sum(p.numel() for p in trainable_parameters),
        "epochs_requested": args.epochs,
        "epochs_completed": len(epoch_reports),
        "epoch_metrics": epoch_reports,
        "best_epoch_by_validation_loss": best_epoch,
        "best_validation_loss_sample_mean": round(best_val_loss, 6),
        "final_epoch_validation_loss_sample_mean": round(final_val_loss, 6),
        "validation_loss_delta_from_baseline": round(final_val_loss - pre_val_loss, 6),
        "batch_size": args.batch_size,
        "gradient_accumulation_steps": args.grad_accum,
        "optimizer": "torch.optim.AdamW",
        "learning_rate": args.learning_rate,
        "max_length": args.max_length,
        "optimizer_probe_passed": optimizer_probe_passed,
        "total_optimizer_updates": total_updates,
        "baseline_validation_loss_sample_mean": round(pre_val_loss, 6),
        "mean_train_loss_sample_mean": round(sum(all_train_losses) / len(all_train_losses), 6),
        "peak_allocated_vram_gib": peak_allocated_gib,
        "peak_reserved_vram_gib": peak_reserved_gib,
        "elapsed_seconds": elapsed_seconds,
        "split_manifest": "pilot_split_manifest.json",
        "best_adapter_directory": "best_adapter/",
        "metric_note": (
            "Validation losses are unweighted means of per-example losses over 18 examples. "
            "The small validation set is diagnostic only and not evidence of generalization. "
            "The 15-case held-out benchmark is isolated and must be evaluated separately."
        ),
    }
    report_path = output_dir / "train_report_e2.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )

    print("\n" + "=" * 68)
    print("SADEEM QLoRA PILOT COMPLETED")
    print("=" * 68)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Saved locally:", output_dir)
    print("No dataset files were modified; no benchmark examples were trained on.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""GPU-only QLoRA compatibility preflight for Sadeem's Qwen3.5 text SFT.

This downloads model weights and therefore must only be run in an approved free
GPU notebook/runtime. It does not train, save adapters, or upload data.
"""
from __future__ import annotations

import importlib.metadata
import json
import platform
import sys
from pathlib import Path


MODEL_ID = "Qwen/Qwen3.5-2B-Base"


def version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "NOT_INSTALLED"


def main() -> int:
    report: dict = {
        "model_id": MODEL_ID,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {
            name: version(name)
            for name in ("torch", "transformers", "accelerate", "peft", "bitsandbytes")
        },
        "training_started": False,
        "weights_saved": False,
        "data_uploaded": False,
        "checks": [],
    }

    try:
        import torch
        from transformers import AutoConfig, AutoProcessor, AutoModelForMultimodalLM, BitsAndBytesConfig
        import peft
        import bitsandbytes as bnb
    except Exception as exc:
        report["error"] = f"Dependency import failed: {type(exc).__name__}: {exc}"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    report["torch_cuda"] = {
        "available": torch.cuda.is_available(),
        "version": torch.version.cuda,
        "device_count": torch.cuda.device_count(),
    }
    if not torch.cuda.is_available():
        report["error"] = "CUDA GPU is required for this QLoRA preflight. No training was started."
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    device = torch.cuda.get_device_properties(0)
    report["gpu"] = {
        "name": torch.cuda.get_device_name(0),
        "total_vram_gib": round(device.total_memory / (1024**3), 2),
        "compute_capability": list(torch.cuda.get_device_capability(0)),
        "bf16_supported": bool(torch.cuda.is_bf16_supported()),
    }
    report["checks"].append("CUDA GPU detected")

    try:
        config = AutoConfig.from_pretrained(MODEL_ID, trust_remote_code=False)
        report["model_config"] = {
            "model_type": getattr(config, "model_type", None),
            "architectures": getattr(config, "architectures", None),
            "commit_hash": getattr(config, "_commit_hash", None),
        }
        processor = AutoProcessor.from_pretrained(MODEL_ID, trust_remote_code=False)
        report["processor"] = {
            "class": type(processor).__name__,
            "chat_template_available": bool(getattr(processor, "chat_template", None)
                                             or getattr(getattr(processor, "tokenizer", None), "chat_template", None)),
        }
        if not report["processor"]["chat_template_available"]:
            raise RuntimeError("No chat template found; refusing to guess a serialization format.")
        report["checks"].append("Model config and processor loaded without remote code")
    except Exception as exc:
        report["error"] = f"Config/processor check failed: {type(exc).__name__}: {exc}"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    quant_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=compute_dtype,
    )

    try:
        model = AutoModelForMultimodalLM.from_pretrained(
            MODEL_ID,
            quantization_config=quant_config,
            device_map="auto",
            torch_dtype=compute_dtype,
            trust_remote_code=False,
            low_cpu_mem_usage=True,
        )
        model.config.use_cache = False
        report["checks"].append("4-bit bitsandbytes model load succeeded")
        report["model_class"] = type(model).__name__
        report["loaded_revision"] = getattr(model.config, "_commit_hash", None)

        # Identify language-backbone linear modules only. Do not guess target names.
        linear_types = (torch.nn.Linear, bnb.nn.Linear4bit, bnb.nn.Linear8bitLt)
        candidates = []
        for name, module in model.named_modules():
            if not name or not isinstance(module, linear_types):
                continue
            lowered = name.lower()
            if "language_model" in lowered or "text_model" in lowered:
                candidates.append(name)

        if not candidates:
            raise RuntimeError(
                "No language-backbone linear modules were discovered. "
                "Do not use target_modules='all-linear' blindly on the multimodal model."
            )

        report["lora_target_module_count"] = len(candidates)
        report["lora_target_module_examples"] = candidates[:40]
        report["checks"].append("Language-backbone LoRA targets discovered")
        report["recommendation"] = (
            "Use the exact discovered module-name list as PEFT target_modules, "
            "then run a one-batch forward/backward smoke test before any full pilot."
        )
        report["result"] = "PASS_PREFLIGHT_ONLY"
    except Exception as exc:
        report["error"] = f"4-bit model/target inspection failed: {type(exc).__name__}: {exc}"
        report["result"] = "BLOCKED"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    finally:
        if "model" in locals():
            del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    output = Path("artifacts/qlora_preflight.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Saved local report: {output}")
    print("No training, adapter save, data upload, or paid resource was started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

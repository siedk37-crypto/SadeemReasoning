# Free Qwen baseline run

This is an inference-only experiment. It does not train weights, create a cloud resource, or call a paid API.

## Before running

- Use an existing Kaggle Notebook GPU if one is available at no cost, or Google Colab's free tier.
- Do not enable billing, add a payment method, or choose a paid accelerator.
- Free GPU availability is not guaranteed. CPU execution is possible but may be slow.
- Confirm the runtime has enough free disk space and memory before downloading multi-gigabyte weights.
- Do not upload private conversations or personal data to the benchmark.

## Install

In a fresh notebook cell:

```bash
python -m pip install -r requirements-inference.txt
```

Use the PyTorch and Torchvision pair already provided by the notebook when possible. The notebook checks Torchvision and Pillow imports before model loading. If the stack is missing or incompatible, consult the official PyTorch installation selector rather than guessing a CUDA wheel or blindly replacing the preinstalled CUDA build.

## Run a smoke test first

```bash
python scripts/run_qwen_baseline.py --limit 2 --output /tmp/sadeem_qwen_smoke.jsonl
```

The notebook also runs the evaluator against the smoke output. The full run is blocked unless both smoke generation and JSON/schema validation succeed. A lexical heuristic miss is reported for review but does not, by itself, fail the format gate.

To run manually, follow the same order:

```bash
python scripts/run_qwen_baseline.py --limit 2 --output /tmp/sadeem_qwen_smoke.jsonl
python src/sadeem_eval/evaluator.py --predictions /tmp/sadeem_qwen_smoke.jsonl --output /tmp/sadeem_qwen_smoke_report.json
# Only after smoke generation and format validation succeed:
python scripts/run_qwen_baseline.py --output /tmp/sadeem_qwen35_2b.jsonl
python src/sadeem_eval/evaluator.py --predictions /tmp/sadeem_qwen35_2b.jsonl --output /tmp/sadeem_qwen35_2b_report.json
```

The runner automatically writes a metadata sidecar next to each prediction file (for example, `/tmp/sadeem_qwen35_2b.jsonl.metadata.json`) with runtime versions, the resolved model revision when exposed by the model config, hardware details, generation settings, model-load time, case latencies, and failures.

Keep predictions and reports local initially. Do not commit model outputs until reviewed for quality, privacy, and licensing.

## Record the experiment

Record:
- exact model ID and revision,
- runtime and GPU model (or CPU),
- Python, PyTorch, and Transformers versions,
- dtype and generation parameters,
- download/load time, per-case latency, failures,
- evaluator report and human review.

A failed model load is a compatibility issue to diagnose, not a reason to switch to a paid runtime. The script may need adjustment if the current Transformers release changes the model class or processor API.

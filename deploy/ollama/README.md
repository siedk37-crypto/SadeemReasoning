# Local Sadeem with Ollama

This deployment path is experimental. The current repository training run used
**Qwen/Qwen3.5-2B-Base** with a PEFT/QLoRA adapter; it did not produce a 4B
Unsloth adapter or a GGUF file. Do not rename or assume an artifact is compatible.

## 1. Evaluate the adapter first

From the repository root, run the official evaluator on the chosen adapter and
review the report. Example:

```bash
python scripts/evaluate_sadeem.py \
  --model Qwen/Qwen3.5-2B-Base \
  --adapter artifacts/sadeem_qlora_e2/best_adapter \
  --benchmark data/eval_benchmark.jsonl \
  --schema configs/output.schema.json \
  --output artifacts/evaluation/best_adapter/report.json
```

The exporter requires a report and defaults to a 13/15 schema-valid gate. This
is only a format screen; human review of correctness, instruction following,
language, persona, and uncertainty is still required.

## 2. Install and verify llama.cpp

Use a current llama.cpp checkout and build its quantizer according to its upstream
instructions. Confirm that its HF-to-GGUF converter supports the Qwen3.5 model
architecture. The exporter intentionally stops if the converter or quantizer is
missing; architecture support may vary by llama.cpp version.

## 3. Merge and export

Install compatible versions of PyTorch, Transformers, PEFT, and the dependencies
required by llama.cpp's converter. Then:

```bash
python scripts/export_sadeem_gguf.py \
  --adapter artifacts/sadeem_qlora_e2/best_adapter \
  --evaluation-report artifacts/evaluation/best_adapter/report.json \
  --llama-cpp-dir /path/to/llama.cpp
```

This merges the adapter into the base model, writes an HF merged copy under
`artifacts/sadeem_merged_hf`, converts to F16 GGUF, and quantizes to Q4_K_M.
It does not alter the source adapter or training data.

## 4. Create the Ollama model

Copy the generated `sadeem-v2-2b.Q4_K_M.gguf` into this directory, then:

```bash
cd deploy/ollama
ollama create sadeem-v2 -f Modelfile
ollama run sadeem-v2
```

The Python client uses the repository's full JSON Schema as Ollama's structured
output format and validates the returned object again locally:

```bash
python -m pip install jsonschema
python deploy/ollama/sadeem_local_client.py
```

The client expects Ollama at `http://localhost:11434`. For a remote host, update
`OLLAMA_URL` in the client. Keep the endpoint private or authenticated; do not
expose an unauthenticated local inference server to the public internet.

## Limitations

- GGUF conversion/runtime compatibility for Qwen3.5 must be tested with the exact
  model and llama.cpp version; successful HF merge does not guarantee conversion.
- Ollama structured output and the model's adherence are not a substitute for
  independent schema validation and semantic evaluation.
- The repository does not include model weights or adapter binaries; they must be
  obtained from the training run separately.

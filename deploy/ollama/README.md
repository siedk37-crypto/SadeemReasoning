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

## 2. Google Colab GPU workflow

This is a command-line workflow for a fresh Colab notebook with a GPU runtime
(e.g. T4). It assumes the repository is cloned and the exact adapter directory
is available at the path used below. Keep the adapter and report on Drive if
you need them after the runtime disconnects.

```bash
# Check GPU and clone the project
!nvidia-smi
!git clone https://github.com/siedk37-crypto/SadeemReasoning.git
%cd /content/SadeemReasoning

# Install ML/evaluation dependencies; check compatibility if Colab resolves
# a newer Transformers version than the training/evaluation environment.
!pip install -U peft accelerate bitsandbytes jsonschema sentencepiece safetensors transformers==5.5.0

# Put/extract the adapter at this exact path before proceeding:
# /content/SadeemReasoning/artifacts/sadeem_qlora_e2/best_adapter
!ls -la artifacts/sadeem_qlora_e2/best_adapter

# Run held-out evaluation first; this creates the report the exporter checks.
!python scripts/evaluate_sadeem.py \
  --model Qwen/Qwen3.5-2B-Base \
  --adapter artifacts/sadeem_qlora_e2/best_adapter \
  --benchmark data/eval_benchmark.jsonl \
  --schema configs/output.schema.json \
  --load-in-4bit \
  --output artifacts/evaluation/best_adapter/report.json

# Qwen3.5 conversion currently needs a recent llama.cpp converter and
# Transformers 5.5.0 for its tokenizer/model config. Pin this converter dependency.
!pip install transformers==5.5.0

# Build llama.cpp's CPU quantizer. Qwen3.5 conversion needs --no-mtp to omit
# its MTP head from the exported GGUF for Ollama loader compatibility.
!git clone https://github.com/ggml-org/llama.cpp.git /content/llama.cpp
!cmake -S /content/llama.cpp -B /content/llama.cpp/build -DGGML_CUDA=OFF
!cmake --build /content/llama.cpp/build --target llama-quantize -j2

# The merge itself uses the Colab GPU by default; the exporter validates report,
# benchmark, model ID, and adapter hash before loading the model.
!python scripts/export_sadeem_gguf.py \
  --adapter artifacts/sadeem_qlora_e2/best_adapter \
  --evaluation-report artifacts/evaluation/best_adapter/report.json \
  --llama-cpp-dir /content/llama.cpp
```

Expected quantized output:
`artifacts/sadeem_gguf/sadeem-v2-2b.Q4_K_M.gguf`

**Important:** Colab is a temporary conversion environment, not the Ollama host.
Download/copy the resulting GGUF to a computer that has Ollama installed. If
conversion fails due to unsupported architecture, stop and record the exact
llama.cpp/Transformers versions and error; do not treat a renamed file or a
successful HF merge as a valid GGUF.

## 3. Install and verify llama.cpp outside Colab

Use a current llama.cpp checkout and build its quantizer according to its upstream
instructions. Confirm that its HF-to-GGUF converter supports the Qwen3.5 model
architecture. The exporter intentionally stops if the converter or quantizer is
missing; architecture support may vary by llama.cpp version.

## 4. Merge and export

Install compatible versions of PyTorch, PEFT, and the dependencies required by
llama.cpp's converter. For Qwen3.5, use `transformers==5.5.0` and ensure the
converter supports `--no-mtp` (the exporter passes this flag). Then:

```bash
python scripts/export_sadeem_gguf.py \
  --adapter artifacts/sadeem_qlora_e2/best_adapter \
  --evaluation-report artifacts/evaluation/best_adapter/report.json \
  --llama-cpp-dir /path/to/llama.cpp
```

This merges the adapter into the base model, writes an HF merged copy under
`artifacts/sadeem_merged_hf`, converts to F16 GGUF, and quantizes to Q4_K_M.
It does not alter the source adapter or training data.

## 5. Create the Ollama model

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

- Qwen3.5 GGUF conversion uses the `--no-mtp` flag to omit the MTP head; confirm
  the selected llama.cpp converter supports this flag and the architecture.
- Qwen3.5 tokenizer/converter support may require `transformers==5.5.0`; pin and
  verify this against the model revision used for evaluation.
- GGUF conversion/runtime compatibility for Qwen3.5 must be tested with the exact
  model and llama.cpp version; successful HF merge does not guarantee conversion.
- Ollama structured output and the model's adherence are not a substitute for
  independent schema validation and semantic evaluation.
- The repository does not include model weights or adapter binaries; they must be
  obtained from the training run separately.

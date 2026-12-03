# QLoRA preflight — Sadeem / Qwen3.5

## Current decision

- Fine-tuning candidate: `Qwen/Qwen3.5-2B-Base`.
- Keep `Qwen/Qwen3.5-2B` as the already selected post-trained comparison checkpoint; do not silently substitute checkpoints in a before/after comparison.
- The official Base model card explicitly describes the Base checkpoint as intended for fine-tuning and LoRA-style PEFT. It exposes the Transformers multimodal model interface.
- Use the official processor/chat template. Do not hand-build Qwen message tokens.
- QLoRA is not yet approved to run: first complete the GPU compatibility preflight and a one-batch forward/backward smoke test.

## Why Base is the training candidate

The official model card describes `Qwen/Qwen3.5-2B-Base` as a pretrained checkpoint intended for fine-tuning and in-context learning, and specifically notes LoRA-style PEFT support with its chat template. The post-trained `Qwen/Qwen3.5-2B` remains useful as an instruction baseline. Record both checkpoint IDs and immutable revisions in experiment metadata.

## Free-runtime procedure

1. Open a free Kaggle or Colab notebook with a CUDA GPU, if one is available. Do not enable billing or attach paid compute.
2. Install PyTorch only if the runtime does not already provide a compatible build. Use the runtime's official CUDA-specific PyTorch instructions.
3. Install the remaining packages:

```bash
python -m pip install --upgrade "transformers>=5.25.0" accelerate peft bitsandbytes
```

4. Clone the repository and run:

```bash
python scripts/qlora_preflight.py
```

5. Save the printed report locally and share it for review. The script downloads model weights, checks CUDA, processor/chat template, 4-bit loading, and discovers language-backbone linear modules. It does not train or upload the dataset.

## Important architecture guard

Qwen3.5 is multimodal and uses a hybrid Gated DeltaNet / full-attention stack. Do not blindly apply `target_modules="all-linear"` to the entire model: that may include vision modules. The preflight enumerates language-backbone linear module names so the eventual PEFT adapter can be restricted to the text backbone. If it cannot identify them, it exits rather than guessing.

## Dataset gate — not ready for a full run

The current merged file has only 100 examples, all tagged `split=train`. This is a smoke-test corpus, not a reliable general-purpose SFT set. Before any measured pilot:

- create a deterministic, stratified train/validation split from the 100 approved records (for example 90/10, two validation records per task type);
- keep all 15 records in `data/eval_benchmark.jsonl` completely held out;
- review the source/provenance and licensing notes: the user's approval is recorded, but it is not independent verification of external sources;
- record dataset hash, model revision, package versions, GPU, hyperparameters, and cost.

A 10-record validation slice has very wide uncertainty. Treat any resulting run as a pipeline smoke test only, not evidence of general reasoning improvement.

## Stop conditions

Stop if CUDA is absent, the 4-bit model load fails, no language-backbone modules are found, the chat template is missing, or the one-batch loss/backward pass fails. Do not switch to paid hardware to work around a failure without a separate explicit budget approval.

## Official references

- Qwen Team, Qwen3.5-2B-Base model card: https://huggingface.co/Qwen/Qwen3.5-2B-Base
- Hugging Face Transformers, Qwen3.5 model documentation: https://huggingface.co/docs/transformers/en/model_doc/qwen3_5
- Hugging Face Transformers, bitsandbytes quantization: https://huggingface.co/docs/transformers/en/quantization/bitsandbytes
- Hugging Face PEFT, quantization guide: https://huggingface.co/docs/peft/en/developer_guides/quantization

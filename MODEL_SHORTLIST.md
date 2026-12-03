# Sadeem model shortlist — free baseline

**Decision status:** provisional evaluation order, not a final model selection.

## 1. Primary candidate: Qwen/Qwen3.5-2B

- Model card: https://huggingface.co/Qwen/Qwen3.5-2B
- License shown on the model card: Apache-2.0.
- Published language coverage: Qwen reports 201 languages and dialects for the Qwen3.5 family.
- Published language-model parameter count: 2B.
- Intended use cases on the card include prototyping, task-specific fine-tuning, and research/development.
- Why first: smallest of this shortlist with broad stated multilingual coverage; suitable for a low-cost first inference baseline.

**Caution:** the 201-language statement is a family/vendor claim, not proof of Egyptian Arabic quality. The model repository currently lists multi-gigabyte weights; free hardware and download time must be checked at runtime.

## 2. Reasoning challenger: ibm-granite/granite-4.2-3b

- Model card: https://huggingface.co/ibm-granite/granite-4.2-3b
- License shown on the model card: Apache-2.0.
- IBM lists Arabic among 12 tested languages.
- The model card describes reasoning, tool calling, and multiple thinking modes.
- Why compare: Arabic is explicitly listed as tested, and reasoning/tool-use are relevant to Sadeem.

**Caution:** "tested Arabic" does not establish Egyptian dialect quality. The vendor's reasoning claims require independent benchmark testing. Do not train or reward private chain-of-thought; evaluate concise, auditable outputs.

## 3. Conversation/agent challenger: mistralai/Ministral-3-3B-Instruct-2512

- Model card: https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512-GGUF
- License shown on the model card: Apache-2.0.
- The card lists Arabic among supported languages and describes instruction following, JSON output, and native function calling.
- Why compare: useful challenger for instruction adherence and structured conversational behavior.

**Caution:** the listed GGUF repository is a quantized distribution. For a controlled comparison, record the exact repository, quantization, revision, and runtime. Do not compare quantized and unquantized outputs as if the conditions were identical.

## Decision

1. Run Qwen3.5-2B first as the initial reference model.
2. Run Granite 4.2-3B as the reasoning/Arabic challenger when the runtime supports it.
3. Add Ministral 3 3B only if the first two leave a meaningful gap in conversational or tool-oriented behavior.
4. Keep the same held-out 15-case benchmark, prompt contract, generation budget, and scoring rules.
5. Record exact model revision, package versions, hardware, dtype/quantization, latency, and failures.

No model is declared the winner until measured results and human review are available.

## Free compute constraints

- Kaggle's official notebook documentation describes free access to a single Tesla P100 GPU, while noting that free GPU availability is limited and queueing can occur: https://www.kaggle.com/docs/notebooks
- Google Colab's official FAQ says free resources are not guaranteed; hardware and usage limits vary, and free sessions can run for at most 12 hours depending on availability and usage: https://research.google.com/colaboratory/faq.html

Therefore, the project must work without a GPU. GPU access is opportunistic, never assumed. No paid runtime, billing activation, or cloud resource creation is permitted under Zero Budget.

## Evaluation boundary

The automated evaluator checks response structure and lexical indicators only. It does not prove factual correctness, reasoning quality, or dialect fluency. Human review remains mandatory.

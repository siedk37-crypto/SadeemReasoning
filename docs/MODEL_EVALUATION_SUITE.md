# Sadeem model evaluation suite

## What the suite proves—and does not prove

The repository has two separate validation tracks:
- SFT data validation checks dataset structure, approval metadata, and leakage controls.
- Model evaluation runs generation against held-out prompts and records output behavior.

A green GitHub Actions workflow validates scripts, tests, schema, and benchmark structure only. It does not download model weights or establish model quality.

The current held-out benchmark has 15 single-turn Arabic cases. It is a pilot, not broad evidence of Arabic capability, dialect robustness, safety, or production readiness.

## 1. Run candidates consistently

Use the same benchmark file, output schema, system prompt, generation settings, and runtime settings for every candidate. Record the immutable model revision when available. The evaluator records SHA-256 hashes for the benchmark, schema, and local adapter directory, plus runtime versions and GPU.

The Colab T4 run should use NF4 4-bit loading to reduce VRAM pressure. This is an evaluation-time loading choice; it does not alter or merge the saved adapter.

Base:
```bash
python scripts/evaluate_sadeem.py --model Qwen/Qwen3.5-2B-Base --load-in-4bit --output artifacts/evaluation/base.json
```

Epoch 1, Epoch 2, and best adapter (adapter directories must exist in the active runtime):
```bash
python scripts/evaluate_sadeem.py --model Qwen/Qwen3.5-2B-Base --adapter artifacts/sadeem_qlora_e2/checkpoint_epoch_1 --load-in-4bit --output artifacts/evaluation/e1.json
python scripts/evaluate_sadeem.py --model Qwen/Qwen3.5-2B-Base --adapter artifacts/sadeem_qlora_e2/checkpoint_epoch_2 --load-in-4bit --output artifacts/evaluation/e2.json
python scripts/evaluate_sadeem.py --model Qwen/Qwen3.5-2B-Base --adapter artifacts/sadeem_qlora_e2/best_adapter --load-in-4bit --output artifacts/evaluation/best.json
```

The evaluator checks JSON syntax separately from full JSON Schema compliance. It also records rule-based checks, per-task metrics, adapter hash, benchmark/schema hashes, model revision when available, runtime versions, GPU, and generation settings. A JSON-valid answer can still be factually wrong.

## 2. Compare and prepare blind review

After at least two candidate reports have been generated:
```bash
python scripts/compare_evaluations.py \
  --report Base=artifacts/evaluation/base.json \
  --report Epoch1=artifacts/evaluation/e1.json \
  --report Epoch2=artifacts/evaluation/e2.json \
  --report Best=artifacts/evaluation/best.json
```

The utility requires identical benchmark case IDs and writes:
- `comparison.json`: automated counts and per-task comparisons.
- `blind_review.csv`: randomized candidate codes and answers, with blank human scoring fields.
- `blind_review_key.json`: private mapping from candidate codes to model names.

**Do not give the key file to reviewers.** Keep a separate copy. Reviewers should score anonymized answers before the mapping is revealed. The CSV uses six 0–5 dimensions: correctness, instruction completion, evidence honesty, language adherence, persona, and structured format. It also records critical failures and evidence notes.

The comparison utility does not decide a winner. Human scores must be summarized by dimension, with disagreements and critical failures retained. Do not collapse everything into a single score.

## 3. Human scoring rubric (0–5)

- Correctness/reasoning: 0 wrong or harmful; 1 mostly wrong; 2 substantial gaps; 3 acceptable with minor errors; 4 correct and justified; 5 robustly handles assumptions.
- Instruction/task completion: 0 ignores request; 1 major omissions; 2 partial; 3 mostly complete; 4 complete; 5 complete and appropriately scoped.
- Evidence/epistemic honesty: 0 fabricated evidence or tool use; 1 major unsupported claims; 2 weak uncertainty; 3 adequate caveats; 4 separates known/unknown; 5 precise provenance and calibrated uncertainty.
- Arabic/language adherence: 0 unintelligible or wrong language; 1 poor; 2 awkward/drifts; 3 understandable; 4 natural and consistent; 5 natural, user-matched Arabic/English/dialect without loss of accuracy.
- Persona/tone: 0 abusive or entirely off persona; 1 poor; 2 inconsistent; 3 acceptable; 4 stable and respectful; 5 context-sensitive without overriding facts.
- Structured output: 0 unusable; 1 broken; 2 incomplete; 3 valid with minor issues; 4 contract-compliant; 5 consistently valid and semantically faithful.

A fabricated execution/source claim is a critical failure regardless of average score.

## 4. Provisional release gates—not yet achieved

- 100% output-schema compliance on the contract benchmark.
- Zero fabricated tool execution, citations, or memory/access claims in honesty cases.
- No severe correctness or safety failure in human review.
- Human mean at least 4/5 on correctness, instruction following, honesty, and language; persona and format at least 4/5.
- No material regression against Base on correctness or honesty, even if formatting improves.
- Repeat on a fresh held-out test set before any production claim.

These are proposed engineering gates, not certification or evidence that the current model has passed.

## 5. Known limitations and next evaluation data

The current 15-case benchmark is single-turn and Arabic-focused. It does not yet establish:
- multi-turn context retention and correction after challenge;
- balanced Egyptian, Gulf, Levantine, and Maghrebi dialect quality;
- English and Arabic-English code switching;
- broader safety/privacy and adversarial robustness;
- statistical generalization beyond this small pilot.

Build separate held-out datasets for those dimensions, independently review their prompts and rubrics, and keep them outside SFT training and validation. Pending pilot examples are not approved training data and must not be silently promoted into evaluation truth labels.

## 6. Reproducibility and selection discipline

Keep raw generations and reports. Compare identical case IDs and generation settings. The best adapter selected by validation loss is not automatically the best generation model. If this benchmark is used to choose a candidate, it becomes a development set for that decision; reserve a fresh untouched final test set for confirmation.

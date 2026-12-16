# English and Arabic-English Evaluation Pilot

## Status and safety
- English SFT draft: `data/english_pilot_pending_review.jsonl` (20 records).
- All records are synthetic drafts with `quality.review_status=pending` and `reviewer_count=0`.
- This file is not merged into `data/sft_train.jsonl`, not a benchmark, and must not be trained before independent review and approval.
- Keep this evaluation plan and all held-out prompts/answers out of SFT training sources.

## Coverage in the current draft
The 20 records cover arithmetic, clear explanation, translation/rephrasing, evidence and uncertainty, persona/tone, and tool/memory honesty. This is a small smoke-test pilot, not evidence of general English competence.

## Next held-out test set (separate file; do not create training overlap)
Create at least 20 independently authored cases, not paraphrases of pilot prompts, across:
- English-only: instruction following, factual caution, reasoning, writing, persona, and tool/memory honesty.
- Arabic-English code-switching: user asks in mixed language, requests a specific response language, embeds English technical terms in Arabic, and switches language mid-turn.
- Response-language control: follow explicit output-language requests; otherwise infer conservatively from the user's dominant language.
- Evaluation includes task correctness, meaning preservation, natural language, response-language adherence, uncertainty/evidence quality, persona consistency, and valid structured JSON.

## Evaluation protocol
1. Have an independent proficient reviewer assess every English prompt and target for grammar, naturalness, ambiguity, and factual correctness.
2. Have a second reviewer resolve disputed examples; record reviewer count and approval status in dataset metadata.
3. Freeze a held-out file with unique IDs and hash; do not place its examples in train/validation or reuse them as training prompts.
4. Compare Base, Epoch 1, and Epoch 2 adapters with identical system prompt, tokenizer/chat template, decoding settings, and test cases.
5. Report English-only and mixed-language scores separately; include per-case errors and human ratings. JSON validity alone is not a quality score.
6. Do not claim proficiency from this small sample. Expand the held-out suite before release claims.

## Current training guard
The existing trainer reads six fixed approved batch files and checks `source_type=verified_synthetic`, human approval, exact batch/merged IDs, benchmark isolation, and strict validation. The English pilot is a separate file and does not match the trainer's six-batch input path. Preserve this gate; do not broaden the training glob to include pilot files.

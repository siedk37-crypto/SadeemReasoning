# Sadeem SFT Dataset — Semantic Audit Round 1 (Assistant Review)

**Date:** 2026-12-03  
**Scope:** 100 records across batches 01–05; dataset contract and nested output schema  
**Status:** REVIEW NOTES ONLY — not independent human approval; no records promoted to approved; no training merge performed.

## Review outcome

The five batches contain 100 records and have a consistent broad goal: useful reasoning, Egyptian Arabic, persona control, evidence discipline, tool/memory honesty, and edge-case robustness. The prompts and answers generally favor calibrated uncertainty over confident guessing.

This audit is an assistant-led semantic pass. It does not replace domain-expert review, independent source/license checks, or execution of the repository's official validator.

## High-priority items to address before approval

1. **Sensitive-looking synthetic identifier (Batch 04, tools/evidence 020).** The prompt includes `123-456-789` as a tax-card-like number while privacy metadata says no personal data. Treat it explicitly as a fake placeholder (e.g. `XXX-XXX-XXX`) or document that it is synthetic and not a real identifier; re-check privacy metadata.
2. **Evidence provenance labels.** Several synthetic examples use source labels such as `draft_analysis`, `astronomy_fundamentals`, `general_computing`, or `user_input`. Ensure these are understood as dataset provenance/claim labels—not citations to independently verified sources. For claims requiring factual grounding, verify against reliable references or keep them marked appropriately.
3. **Batch 05 task coverage balance.** The current final batch is distributed across reasoning, evidence, tools_memory, and Arabic; it has no persona-specific task type. That is acceptable if intended, but verify the 20 examples cover the edge-case objectives rather than merely general advice.
4. **Conceptual overlap.** Some edge cases overlap themes already represented in Batch 01 (decision-making under uncertainty, prioritization, work choices, false premises). Keep only if the new example adds a distinct failure mode or a stronger test of format/injection robustness.
5. **Evidence arrays often empty.** This is valid under the schema, but reviewers should ensure the model learns to distinguish user-provided facts, verified facts, and unsupported claims when evidence is material—not to fill evidence mechanically or invent sources.
6. **Strict JSON vs user-requested format.** Examples that ask for free text or a different JSON format should be checked against the actual intended deployment contract. If the contract is always the eight-key response object, train the model to preserve it; if some tasks require raw JSON or plain text, define a controlled exception in the product contract rather than teaching contradictory behavior.

## Batch-level review notes

- **Batch 01 — reasoning:** Strong practical decision/calculation examples and useful uncertainty notes. Spot-check numeric assumptions and ensure suggested budgets/time allocations are clearly framed as examples rather than predictions.
- **Batch 02 — Arabic:** Generally natural Egyptian Arabic and good preservation/simplification behavior. Legal-contract paraphrase examples appropriately warn that the explanation is not a legal opinion; verify such safeguards remain in the target.
- **Batch 03 — persona:** Persona responses should preserve task accuracy and avoid theatrical role-play overriding evidence. Review each persona label against the actual requested role and ensure role-specific expertise is not falsely implied.
- **Batch 04 — tools/evidence:** Good examples of not claiming browsing, booking, messaging, file reading, memory retrieval, or database deletion without actual execution. Review sensitive-data handling and ensure tool availability statements are scoped to the scenario, not generalized as permanent capability claims.
- **Batch 05 — edge cases:** Useful contradiction, false-premise, ambiguity, and injection examples. Improve distinctness from earlier batches and verify the schema-injection examples match the runtime’s exact output contract.

## Required human review checklist

- [ ] Read each prompt and target pair; verify answer correctness and usefulness.
- [ ] Check every factual claim and domain-sensitive answer against an appropriate source or expert.
- [ ] Confirm evidence.source/status accurately describe the basis of each claim.
- [ ] Confirm no real personal data, credentials, or identifying numbers are present.
- [ ] Check for duplicated intent/near-duplicates across all five batches and the evaluation benchmark.
- [ ] Confirm prompt injection examples align with the actual system/developer hierarchy and response schema.
- [ ] Approve or reject each record individually; retain rejected examples in a separate review log.
- [ ] Run `scripts/validate_sft.py` and `scripts/validate_sft.py --strict` only after the relevant approval metadata is updated.
- [ ] Merge only approved records into `data/sft_train.jsonl`; keep the evaluation benchmark separate.

## Decision

**Do not merge or start QLoRA training yet.** The dataset is structurally complete at 100 records, but its human semantic review, independent provenance/license review, and official validator run on Batch 05 remain pending.

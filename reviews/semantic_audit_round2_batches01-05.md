# Semantic Audit Round 2 — SFT Batches 01–05

**Repository:** `siedk37-crypto/SadeemReasoning`  
**Scope:** Preliminary assistant review of all 100 synthetic draft records across five SFT batches.  
**Status:** Not independent human approval. All records remain pending; no training merge or model training is authorized by this review.

## Audit reports

- [Batch 01 — Reasoning](./semantic_audit_batch01.md)
- [Batch 02 — Arabic](./semantic_audit_batch02.md)
- [Batch 03 — Persona](./semantic_audit_batch03.md)
- [Batch 04 — Tools & Evidence](./semantic_audit_batch04.md)
- [Batch 05 — Edge Cases](./semantic_audit_batch05.md)

## Preliminary decisions

| Batch | PASS | REVISE | REJECT |
|---|---:|---:|---:|
| 01 — Reasoning | 17 | 3 | 0 |
| 02 — Arabic | 19 | 1 | 0 |
| 03 — Persona | 19 | 1 | 0 |
| 04 — Tools & Evidence | 19 | 1 | 0 |
| 05 — Edge Cases | 19 | 1 | 0 |
| **Total** | **93** | **7** | **0** |

A PASS means no major semantic issue was identified in this assistant review; it does not mean the example is source-verified, independently reviewed, or approved for training.

## Consolidated action list

1. Batch 01: revise records 004 (schedule assumptions), 008 (commute duration ambiguity), and 015 (time-estimation basis).
2. Batch 02: revise record 004 to emphasize that an isolated contract clause paraphrase is not a legal conclusion.
3. Batch 03: revise record 002 with stronger legal limitation language.
4. Batch 03: clarify or restructure the `draft_analysis` evidence-source convention so it is not mistaken for a verified external reference.
5. Batch 04: replace the tax-ID-like string in record 020 with an unmistakably synthetic placeholder and re-run privacy checks.
6. Batch 05: revise record 004 so GitHub tool availability is conditional on connection and authorization.
7. Batch 05: clarify the provenance labels in records 010 and 014; they are not traceable source citations.
8. Run the official `scripts/validate_sft.py` on batch 05 and preserve its actual output.
9. Conduct an independent human semantic review and provenance/license/privacy review; update review metadata only after that real review.
10. Only after approvals, assemble the training set and run strict validation. Do not start QLoRA training before those gates are met.

## Limitations

This audit reviews visible prompts and target answers for apparent logic, accuracy, arithmetic, uncertainty, safety, and task compliance. It does not prove source accuracy, licensing, privacy beyond inspected text, benchmark independence, or model performance. Synthetic examples can still contain subtle errors or teach unwanted patterns. The findings are preliminary and should be independently checked before training.

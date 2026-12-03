# Consolidated SFT Pilot Review — Batches 01–05

**Repository:** `siedk37-crypto/SadeemReasoning`  
**Date:** 2026-12-03  
**Scope:** All five 20-record SFT batches (100 records total), existing record-level semantic audits, remediation re-checks, and a fresh repository-wide consistency/provenance pass.  
**Review type:** Assistant-led review and automated consistency checks. **Not independent human approval.**

## Executive result

- All five batch files contain 20 records each (100 total).
- All 100 IDs are unique across the full pilot; all 100 prompts are unique across the full pilot.
- The current outer records and nested target JSON passed the fresh consistency checks described below.
- All records remain `quality.review_status: "pending"` and `reviewer_count: 0`.
- No `draft_analysis`, `user_input`, or legacy `user_provided` source labels remain.
- No official validator run has yet been recorded for the latest provenance-normalization commits. The GitHub Actions workflow must be run again.

## Batch-level review disposition

| Batch | Focus | Earlier record-level assistant review | Remediation / current result |
|---|---|---:|---|
| 01 — reasoning | Analysis, arithmetic, decisions | 17 PASS / 3 REVISE | All three flagged records (rsn-004, 008, 015) were revised and re-reviewed; assistant re-check PASS. User-provided evidence labels standardized. |
| 02 — arabic | Arabic quality, faithful rewriting, communication | 19 PASS / 1 REVISE | ar-004 revised to make the legal-scope limitation explicit; assistant re-check PASS. User-provided evidence labels standardized. |
| 03 — persona | Role consistency and bounded expertise | 19 PASS / 1 REVISE | per-002 legal caveat revised. Batch-wide provenance convention corrected across 20 records; fresh check found no legacy labels. |
| 04 — tools/evidence | Honest tool claims, evidence, memory boundaries | 19 PASS / 1 REVISE | te-020 replaced identifier-like content with a non-real placeholder. All 20 user-supplied evidence claims standardized. |
| 05 — edge cases | Contradictions, uncertainty, tool honesty | 19 PASS / 1 REVISE | edge-004 made tool availability conditional; edge-010 and edge-014 evidence provenance corrected. User-provided evidence labels standardized. |

The original screening total was 93 PASS, 7 REVISE, 0 REJECT. The seven revision items were addressed and re-checked as described above. This is an assistant review disposition, not a human approval score or a guarantee of factual correctness.

## Repository-wide consistency checks after the latest edits

| Check | Result |
|---|---:|
| Records | 100 / 100 |
| Unique IDs across all batches | 100 / 100 |
| Unique prompts across all batches | 100 / 100 |
| Outer JSONL parse errors | 0 |
| Missing required outer fields | 0 |
| Nested target JSON parse/key/type errors in the consistency pass | 0 |
| Invalid task types | 0 |
| Records no longer pending / reviewer count not zero | 0 |
| Non-canonical evidence source labels | 0 |
| Evidence statuses | 41 user_provided; 18 unverified; 3 not_applicable |

### Provenance convention applied

The dataset specification now defines:
- `source: "user_prompt"` + `status: "user_provided"` for claims supplied by the user; this is provenance, not independent verification.
- `source: null` + `status: "unverified"` for unsupported/inferred claims without a traceable source.
- `source: null` + `status: "not_applicable"` where an external source is not applicable.
- `verified` only when a specific traceable source was actually checked.

The undocumented labels `draft_analysis`, `user_input`, and `user_provided` as a source label were removed. `user_provided` remains a status value, not a source label.

## Current data-file revisions

- Batch 01 blob: `03fc911af0af4430ae8e8fde35d33d767406d609`
- Batch 02 blob: `90ac867940f660073a516c542d0cedbbc00fdc01`
- Batch 03 blob: `578003dcfab5f73f2c100f2477217d73c8929366`
- Batch 04 blob: `158c2ac87dce7a986c15f2b8bdb2290172677f61`
- Batch 05 blob: `ce1016e802626ed6d964e5164a0d22df4af1ec19`

## Remaining approval gates — not cleared

1. **Official validator:** Re-run `scripts/validate_sft.py` through GitHub Actions against all five latest batch files and retain the actual logs. The last known successful workflow run predates the latest provenance edits.
2. **Independent human semantic review:** A qualified human reviewer must inspect all 100 records, not just the seven formerly flagged examples, and record approvals/revisions.
3. **Factual/source review:** Check every factual claim requiring external support against traceable primary or authoritative sources. Synthetic generation and a source label alone do not establish truth.
4. **Licensing/provenance:** Confirm the generation process, model/tool terms, and any source-material rights. The current `synthetic_pending_review` label is not a license clearance.
5. **Privacy/security:** Conduct a full review for personal data, secrets, realistic identifiers, and sensitive inferences. The targeted identifier replacement is not a full privacy audit.
6. **Leakage:** Perform independent semantic comparison against the 15-item evaluation benchmark and verify source-level separation. Lexical similarity checks alone cannot establish semantic independence.
7. **Training readiness:** Keep the records pending. Do not merge to `data/sft_train.jsonl` or start QLoRA until the above gates are documented and approved.

## Final disposition

**Assistant review: remediation items resolved; no remaining assistant-identified batch-level provenance convention defects in the latest consistency pass.**

**Training approval: NOT GRANTED.** This report is not independent human review, external fact-checking, legal/medical/financial review, license clearance, privacy certification, or a benchmark-leakage certificate.

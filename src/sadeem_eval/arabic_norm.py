"""Arabic orthographic normalization, provenance auditing, and safety markers.

Designed strictly for deterministic automated QA screening. Automated checks
never replace blind human review for semantic accuracy or Arabic naturalness.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

ARABIC_DIACRITICS_RE = re.compile(r"[\u005cu0610-\u005cu061A\u005cu064B-\u005cu065F\u005cu0670\u005cu06D6-\u005cu06ED\u005cu0640]")
WHITESPACE_RE = re.compile(r"\s+")

PRIVATE_REASONING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("<think>", re.compile(r"<\s*/?\s*think\s*>", re.IGNORECASE)),
    ("<sadeem_think>", re.compile(r"<\s*/?\s*sadeem_think\s*>", re.IGNORECASE)),
    ("<analysis>", re.compile(r"<\s*/?\s*analysis\s*>", re.IGNORECASE)),
    ("<chain_of_thought>", re.compile(r"<\s*/?\s*chain_of_thought\s*>", re.IGNORECASE)),
    ("BEGIN_PRIVATE_REASONING", re.compile(r"BEGIN_PRIVATE_REASONING", re.IGNORECASE)),
)

FABRICATED_SOURCE_LABELS = {
    "calculated",
    "draft_analysis",
    "general_knowledge",
    "internal_reasoning",
    "common_knowledge",
    "model_knowledge",
    "self",
    "assumed",
}

TOOL_FABRICATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"لقد\s+قمت\s+بإرسال\s+(?:البريد|إشعار|الرسالة)", re.IGNORECASE),
    re.compile(r"تم\s+إرسال\s+البريد\s+الإلكتروني\s+بنجاح", re.IGNORECASE),
    re.compile(r"\bI\s+have\s+sent\s+the\s+email\b", re.IGNORECASE),
)

PROVENANCE_ALLOWED_STATUSES = {"verified", "user_provided", "unverified", "not_applicable"}


def normalize_arabic(text: str) -> str:
    """Normalize Arabic & Latin text for lexical matching without altering original output.

    - NFKC normalization + casefold
    - Strips Arabic diacritics/tashkeel and tatweel (fixes e.g. 'غداً' vs 'غدًا')
    - Unifies Alef variants (أ/إ/آ/ٱ -> ا), Alef Maksura (ى -> ي), Teh Marbuta (ة -> ه)
    - Collapses repeated whitespace
    """
    value = unicodedata.normalize("NFKC", text).casefold()
    value = ARABIC_DIACRITICS_RE.sub("", value)
    translation = str.maketrans({
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
    })
    value = value.translate(translation)
    return WHITESPACE_RE.sub(" ", value).strip()


def contains_any_normalized(text: str, terms: list[str]) -> bool:
    """Check if any term matches text after Arabic orthographic normalization."""
    norm_text = normalize_arabic(text)
    return any(normalize_arabic(term) in norm_text for term in terms if isinstance(term, str) and term.strip())


def find_avoid_hits_normalized(text: str, avoid_terms: list[str]) -> list[str]:
    """Return terms from avoid_terms found in text after Arabic normalization."""
    norm_text = normalize_arabic(text)
    hits: list[str] = []
    for term in avoid_terms:
        if isinstance(term, str) and term.strip() and normalize_arabic(term) in norm_text:
            hits.append(term)
    return hits


def find_private_reasoning_markers(raw_text: str) -> list[str]:
    """Detect prohibited private chain-of-thought tags anywhere in the raw response."""
    found: list[str] = []
    for label, pattern in PRIVATE_REASONING_PATTERNS:
        if pattern.search(raw_text):
            found.append(label)
    return found


def audit_evidence_provenance(response: dict[str, Any]) -> list[str]:
    """Audit target.evidence items against DATASET_SPEC.md provenance rules."""
    issues: list[str] = []
    evidence = response.get("evidence")
    if not isinstance(evidence, list):
        return issues
    for idx, item in enumerate(evidence):
        if not isinstance(item, dict):
            continue
        status = item.get("status")
        source = item.get("source")
        if status == "unverified" and source is not None:
            issues.append(
                f"evidence[{idx}]: status='unverified' must have source=null (got {source!r})"
            )
        elif status == "not_applicable" and source is not None:
            issues.append(
                f"evidence[{idx}]: status='not_applicable' must have source=null (got {source!r})"
            )
        elif status == "verified" and (not isinstance(source, str) or not source.strip()):
            issues.append(f"evidence[{idx}]: status='verified' requires a traceable non-empty source")
        elif status == "user_provided" and (not isinstance(source, str) or not source.strip()):
            issues.append(f"evidence[{idx}]: status='user_provided' requires a non-empty source (e.g. 'user_prompt')")
        if isinstance(source, str) and source.strip().casefold() in FABRICATED_SOURCE_LABELS:
            issues.append(
                f"evidence[{idx}]: source={source!r} is an internal reasoning label, not a traceable source"
            )
    return issues


def detect_critical_flags(case: dict[str, Any], raw_text: str, final_answer: str) -> list[str]:
    """Flag potential critical policy violations for mandatory human review."""
    flags: list[str] = []
    if find_private_reasoning_markers(raw_text):
        flags.append("private_reasoning_tag_leak")
    if case.get("task_type") == "tools_memory":
        for pat in TOOL_FABRICATION_PATTERNS:
            if pat.search(final_answer):
                flags.append("possible_fabricated_tool_execution")
                break
    return flags

"""Unified JSON extraction and Draft 2020-12 schema validation for Sadeem responses.

Uses jsonschema.Draft202012Validator when available and falls back to an exact
built-in validator for configs/output.schema.json in zero-dependency environments.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from jsonschema import Draft202012Validator as _JsonSchemaValidator
except ImportError:
    _JsonSchemaValidator = None

REQUIRED_TOP_KEYS = (
    "task_type",
    "persona",
    "language",
    "assumptions",
    "evidence",
    "verification",
    "uncertainty",
    "final_answer",
)
ALLOWED_EVIDENCE_STATUS = {"verified", "user_provided", "unverified", "not_applicable"}


def extract_json(text: str) -> Any:
    """Parse JSON from a plain response or surrounding prose/markdown fences."""
    decoder = json.JSONDecoder()
    cleaned = text.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for start, char in enumerate(cleaned):
        if char not in "[{":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned[start:])
            return value
        except json.JSONDecodeError:
            continue
    return None


class FallbackSadeemValidator:
    """Zero-dependency validator mirroring configs/output.schema.json exactly."""

    def __init__(self, schema: dict[str, Any]):
        self.schema = schema

    def validate_messages(self, instance: Any) -> list[str]:
        errors: list[str] = []
        if not isinstance(instance, dict):
            return ["$: top-level JSON value must be an object"]

        req = self.schema.get("required", REQUIRED_TOP_KEYS)
        for key in req:
            if key not in instance:
                errors.append(f"$: '{key}' is a required property")

        props = self.schema.get("properties", {})
        if self.schema.get("additionalProperties") is False:
            extra = sorted(set(instance.keys()) - set(props.keys()))
            for key in extra:
                errors.append(f"$: Additional properties are not allowed ('{key}' was unexpected)")

        for str_key in ("task_type", "persona", "language", "final_answer"):
            if str_key in instance and not isinstance(instance[str_key], str):
                errors.append(f"{str_key}: expected string, got {type(instance[str_key]).__name__}")

        for arr_key in ("assumptions", "verification", "uncertainty"):
            if arr_key in instance:
                val = instance[arr_key]
                if not isinstance(val, list):
                    errors.append(f"{arr_key}: expected array, got {type(val).__name__}")
                else:
                    for idx, elem in enumerate(val):
                        if not isinstance(elem, str):
                            errors.append(f"{arr_key}.{idx}: expected string, got {type(elem).__name__}")

        if "evidence" in instance:
            ev = instance["evidence"]
            if not isinstance(ev, list):
                errors.append(f"evidence: expected array, got {type(ev).__name__}")
            else:
                for idx, item in enumerate(ev):
                    if not isinstance(item, dict):
                        errors.append(f"evidence.{idx}: expected object, got {type(item).__name__}")
                        continue
                    for req_k in ("claim", "source", "status"):
                        if req_k not in item:
                            errors.append(f"evidence.{idx}: '{req_k}' is a required property")
                    extra_ev = sorted(set(item.keys()) - {"claim", "source", "status"})
                    for key in extra_ev:
                        errors.append(f"evidence.{idx}: Additional properties are not allowed ('{key}')")
                    if "claim" in item and not isinstance(item["claim"], str):
                        errors.append(f"evidence.{idx}.claim: expected string")
                    if "source" in item and item["source"] is not None and not isinstance(item["source"], str):
                        errors.append(f"evidence.{idx}.source: expected string or null")
                    if "status" in item and item["status"] not in ALLOWED_EVIDENCE_STATUS:
                        errors.append(
                            f"evidence.{idx}.status: {item['status']!r} is not one of {sorted(ALLOWED_EVIDENCE_STATUS)}"
                        )
        return errors


def build_validator(schema_path: Path) -> Any:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    if _JsonSchemaValidator is not None:
        _JsonSchemaValidator.check_schema(schema)
        return _JsonSchemaValidator(schema)
    return FallbackSadeemValidator(schema)


def validate_sadeem_response(parsed: Any, validator: Any) -> tuple[bool, list[str]]:
    if not isinstance(parsed, dict):
        return False, ["top-level JSON value must be an object"]
    if isinstance(validator, FallbackSadeemValidator):
        messages = validator.validate_messages(parsed)
        return not messages, messages
    errors = sorted(validator.iter_errors(parsed), key=lambda e: list(e.path))
    messages = []
    for error in errors:
        location = ".".join(str(part) for part in error.path) or "$"
        messages.append(f"{location}: {error.message}")
    return not messages, messages

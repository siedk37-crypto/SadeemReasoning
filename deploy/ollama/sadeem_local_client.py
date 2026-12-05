#!/usr/bin/env python3
"""Small schema-validated client for a locally running Ollama Sadeem model."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "sadeem-v2"
ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "configs" / "output.schema.json"
SYSTEM_PROMPT = (
    "أنت سَديم، مساعد عربي رصين. أجب بدقة، وميّز الحقيقة من الرأي والاحتمال، "
    "ولا تختلق مصادر أو أدوات أو نتائج. أخرج JSON فقط مطابقًا للمخطط."
)


def load_schema(path: Path = SCHEMA_PATH) -> dict[str, Any]:
    schema = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError(f"Invalid Sadeem JSON schema: {path}")
    return schema


def parse_and_validate(raw_text: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse exactly one JSON object and validate the full approved schema."""
    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict):
        raise ValueError("Sadeem response must be a JSON object.")
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise RuntimeError("Install dependency first: pip install jsonschema") from exc

    schema = schema or load_schema()
    errors = sorted(Draft202012Validator(schema).iter_errors(parsed), key=lambda e: list(e.path))
    if errors:
        details = "; ".join(
            f"{'.'.join(map(str, e.path)) or '$'}: {e.message}" for e in errors[:8]
        )
        raise ValueError(f"Output failed Sadeem schema validation: {details}")
    return parsed


def ask_sadeem(prompt: str, context: list[Any] | None = None,
               model: str = MODEL_NAME, timeout: int = 120) -> dict[str, Any]:
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be non-empty text")

    schema = load_schema()
    user_payload = (
        "السياق (JSON):\n"
        + json.dumps(context or [], ensure_ascii=False)
        + "\n\nالمطلوب:\n"
        + prompt.strip()
    )
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_payload},
        ],
        "stream": False,
        "format": schema,
        "options": {
            "temperature": 0.2,
            "top_p": 0.9,
            "repeat_penalty": 1.15,
            "num_ctx": 4096,
            "num_predict": 512,
        },
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Cannot reach Ollama at localhost:11434. Start Ollama and pull/create the model."
        ) from exc

    content = data.get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Ollama returned an empty or malformed message content.")
    return parse_and_validate(content, schema)


if __name__ == "__main__":
    result = ask_sadeem(
        "اشرح باختصار الفرق بين الحقيقة والرأي بالعامية المصرية الرصينة."
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))

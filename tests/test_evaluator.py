import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_sadeem import extract_json, read_jsonl, validate_output, sha256_path
from jsonschema import Draft202012Validator


class ExtractJsonTests(unittest.TestCase):
    def test_plain_json_object(self):
        self.assertEqual(extract_json('{"ok": true, "text": "a { brace"}'), {"ok": True, "text": "a { brace"})

    def test_json_inside_markdown_fence(self):
        raw = 'Answer follows:\n```json\n{"answer": 42}\n```'
        self.assertEqual(extract_json(raw), {"answer": 42})

    def test_json_after_prose(self):
        self.assertEqual(extract_json('Here is the result: {"x": [1, 2]}'), {"x": [1, 2]})

    def test_invalid_text_returns_none(self):
        self.assertIsNone(extract_json("no JSON was returned"))

    def test_json_array(self):
        self.assertEqual(extract_json('prefix [1, {"a": 2}] suffix'), [1, {"a": 2}])


class ReadJsonlTests(unittest.TestCase):
    def test_valid_jsonl_and_blank_lines(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text('{"id":"a","prompt":"one"}\n\n{"id":"b","prompt":"two"}\n', encoding="utf-8")
            self.assertEqual(len(read_jsonl(path)), 2)

    def test_duplicate_ids_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text('{"id":"same","prompt":"one"}\n{"id":"same","prompt":"two"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unique"):
                read_jsonl(path)

    def test_non_object_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text('[1,2]\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "object"):
                read_jsonl(path)


class SchemaTests(unittest.TestCase):
    def test_schema_accepts_complete_contract(self):
        schema = json.loads((ROOT / "configs/output.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        payload = {
            "task_type": "reasoning", "persona": "sadeem", "language": "ar",
            "assumptions": [], "evidence": [],
            "verification": [], "uncertainty": [], "final_answer": "الإجابة"
        }
        self.assertEqual(validate_output(payload, validator), (True, []))

    def test_schema_rejects_wrong_nested_evidence_shape(self):
        schema = json.loads((ROOT / "configs/output.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        payload = {
            "task_type": "reasoning", "persona": "sadeem", "language": "ar",
            "assumptions": [], "evidence": [{"claim": "x", "source": "y"}],
            "verification": [], "uncertainty": [], "final_answer": "الإجابة"
        }
        valid, errors = validate_output(payload, validator)
        self.assertFalse(valid)
        self.assertTrue(errors)

    def test_adapter_hash_changes_with_content(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "adapter.bin"
            path.write_bytes(b"one")
            first = sha256_path(folder)
            path.write_bytes(b"two")
            self.assertNotEqual(first, sha256_path(folder))


if __name__ == "__main__":
    unittest.main()

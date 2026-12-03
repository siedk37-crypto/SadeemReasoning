import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_sadeem import extract_json, read_jsonl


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
            path.write_text('{"id":"same"}\n{"id":"same"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                read_jsonl(path)


if __name__ == "__main__":
    unittest.main()

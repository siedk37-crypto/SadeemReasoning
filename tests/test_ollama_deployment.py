import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy.ollama.sadeem_local_client import parse_and_validate, load_schema
from scripts.export_sadeem_gguf import load_report


def valid_payload():
    return {
        "task_type": "reasoning",
        "persona": "sadeem",
        "language": "ar-EG",
        "assumptions": [],
        "evidence": [],
        "verification": [],
        "uncertainty": [],
        "final_answer": "إجابة اختبار.",
    }


class OllamaClientTests(unittest.TestCase):
    def test_valid_schema_payload_passes(self):
        parsed = parse_and_validate(json.dumps(valid_payload(), ensure_ascii=False))
        self.assertEqual(parsed["final_answer"], "إجابة اختبار.")

    def test_extra_key_fails_schema(self):
        payload = valid_payload()
        payload["unexpected"] = True
        with self.assertRaises(ValueError):
            parse_and_validate(json.dumps(payload, ensure_ascii=False))

    def test_missing_key_fails_schema(self):
        payload = valid_payload()
        del payload["uncertainty"]
        with self.assertRaises(ValueError):
            parse_and_validate(json.dumps(payload, ensure_ascii=False))

    def test_invalid_json_fails(self):
        with self.assertRaises(json.JSONDecodeError):
            parse_and_validate("{not-json")


class ExportGateTests(unittest.TestCase):
    def test_gate_passes_when_count_meets_minimum(self):
        report = {"summary": {"case_count": 15, "schema_valid_count": 13,
                             "benchmark_sha256": "a" * 64}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertEqual(load_report(path, 13)["schema_valid_count"], 13)

    def test_gate_rejects_below_minimum(self):
        report = {"summary": {"case_count": 15, "schema_valid_count": 12,
                             "benchmark_sha256": "a" * 64}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                load_report(path, 13)

    def test_gate_rejects_count_overflow(self):
        report = {"summary": {"case_count": 15, "schema_valid_count": 16,
                             "benchmark_sha256": "a" * 64}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_report(path, 13)

    def test_gate_rejects_malformed_hash(self):
        report = {"summary": {"case_count": 15, "schema_valid_count": 15,
                             "benchmark_sha256": "not-a-sha256"}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_report(path, 13)

    def test_gate_rejects_missing_hash(self):
        report = {"summary": {"case_count": 15, "schema_valid_count": 15}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_report(path, 13)


if __name__ == "__main__":
    unittest.main()

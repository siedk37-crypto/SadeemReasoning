import json
import tempfile
import unittest
from pathlib import Path

from deploy.ollama.sadeem_local_client import parse_and_validate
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


def report_fixture(valid=13):
    return {
        "summary": {
            "case_count": 15,
            "schema_valid_count": valid,
            "benchmark_sha256": "a" * 64,
            "model": "Qwen/Qwen3.5-2B-Base",
            "adapter_sha256": "b" * 64,
        },
        "cases": [{"id": f"eval-{i:03}", "schema_valid": i < valid} for i in range(15)],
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
    def write_report(self, temp, report):
        path = Path(temp) / "report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        return path

    def load_checked(self, path):
        return load_report(
            path, 13,
            expected_benchmark_sha256="a" * 64,
            expected_model="Qwen/Qwen3.5-2B-Base",
            expected_adapter_sha256="b" * 64,
        )

    def test_gate_passes_and_report_matches_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report_fixture())
            self.assertEqual(self.load_checked(path)["schema_valid_count"], 13)

    def test_gate_rejects_below_minimum(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report_fixture(valid=12))
            with self.assertRaises(RuntimeError):
                self.load_checked(path)

    def test_gate_rejects_count_overflow(self):
        report = report_fixture()
        report["summary"]["schema_valid_count"] = 16
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report)
            with self.assertRaises(ValueError):
                self.load_checked(path)

    def test_gate_rejects_summary_not_matching_case_details(self):
        report = report_fixture()
        report["summary"]["schema_valid_count"] = 14
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report)
            with self.assertRaises(ValueError):
                self.load_checked(path)

    def test_gate_rejects_benchmark_mismatch(self):
        report = report_fixture()
        report["summary"]["benchmark_sha256"] = "c" * 64
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report)
            with self.assertRaises(ValueError):
                self.load_checked(path)

    def test_gate_rejects_model_mismatch(self):
        report = report_fixture()
        report["summary"]["model"] = "some-other-model"
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report)
            with self.assertRaises(ValueError):
                self.load_checked(path)

    def test_gate_rejects_adapter_mismatch(self):
        report = report_fixture()
        report["summary"]["adapter_sha256"] = "c" * 64
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report)
            with self.assertRaises(ValueError):
                self.load_checked(path)

    def test_gate_rejects_missing_case_details(self):
        report = report_fixture()
        del report["cases"]
        with tempfile.TemporaryDirectory() as temp:
            path = self.write_report(temp, report)
            with self.assertRaises(ValueError):
                self.load_checked(path)


if __name__ == "__main__":
    unittest.main()

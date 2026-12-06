"""Efficiency evidence must preserve outcomes and identify its real units."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("benchmark_efficiency", ROOT / "tools/benchmark_efficiency.py")
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


class EfficiencyEvidenceTests(unittest.TestCase):
    def test_equivalence_checker_rejects_a_changed_original_answer_or_score(self):
        session = {"planned_item_ids": ["word"], "plan_sha256": "frozen",
                   "responses": [{"answer": "first answer"}], "conditions": {"assistance": "none"},
                   "ratings": [{"correct": True, "rationale": "original evidence"}]}
        report = {"score": {"correct": 1}, "quantity_estimate": {"value": 1000, "sampling_interval_95": [700, 1300]}}
        changed_session = copy.deepcopy(session)
        changed_session["responses"][0]["answer"] = "rewritten answer"
        result = benchmark.compare_results(session, changed_session, report, report)
        self.assertFalse(result["all_passed"])
        self.assertIn("$.responses[0].answer", result["session_difference_paths"])
        changed_report = copy.deepcopy(report)
        changed_report["quantity_estimate"]["sampling_interval_95"] = [900, 1100]
        result = benchmark.compare_results(session, session, report, changed_report)
        self.assertFalse(result["all_passed"])
        self.assertFalse(result["checks"]["score_and_sampling_interval_equal"])

    def test_published_engineering_receipt_matches_source_and_registered_variants(self):
        registration_raw = benchmark.REGISTRATION.read_bytes()
        registration = json.loads(registration_raw)
        report = json.loads((ROOT / "docs/validation/EFFICIENCY_1.4.1.json").read_bytes())
        self.assertEqual(benchmark.sha256(registration_raw), report["preregistration_sha256"])
        self.assertEqual(benchmark.sha256((ROOT / benchmark.MODULE_PATH).read_bytes()), report["source_fingerprints"]["candidate_module_sha256"])
        expected = {(items, seed) for items in registration["fixture"]["ngsl_items"] for seed in registration["fixture"]["seeds"]}
        self.assertEqual(expected, {(row["fixture"]["items"], row["fixture"]["seed"]) for row in report["cases"]})
        self.assertTrue(all(row["equivalence"]["all_passed"] for row in report["cases"]))
        self.assertEqual("not_available", report["native_usage"]["status"])
        self.assertIsNone(report["native_usage"]["candidate_percent"])
        self.assertFalse(report["native_usage"]["whole_session_99_percent_verified"])
        for case in report["cases"]:
            self.assertIn("UTF-8 bytes", case["measurement"]["unit"])
            self.assertEqual("not_available", case["measurement"]["actual_gemini_model_calls"])

    def test_real_local_cli_case_preserves_outputs_and_bounds_review_exposure(self):
        registration = json.loads(benchmark.REGISTRATION.read_bytes())
        old, new, bank, _ = benchmark.modules_and_bank(registration)
        case = benchmark.benchmark_case(old, new, bank, 30, 42)
        self.assertTrue(case["equivalence"]["all_passed"])
        measured = case["measurement"]
        self.assertLess(measured["candidate_by_command"]["teacher-review"]["stdout_utf8_bytes"],
                        measured["baseline_by_command"]["teacher-review"]["stdout_utf8_bytes"])
        self.assertEqual(6, measured["candidate_by_command"]["next"]["executed_cli_invocations"])
        self.assertEqual(6, measured["baseline_by_command"]["next"]["executed_cli_invocations"])
        self.assertEqual(30, case["fixture"]["items"])
        self.assertEqual(25, case["fixture"]["semantic_ratings"])
        self.assertGreater(measured["final_report_file_utf8_bytes"], 1000)


if __name__ == "__main__":
    unittest.main()

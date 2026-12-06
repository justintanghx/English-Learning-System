"""Smoke-receipt reuse never substitutes for current runtime integrity checks."""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


RUNTIME = load_module("runtime_efficiency_under_test", ROOT / "tools/gemini_runtime.py")
PACKAGER = load_module("runtime_efficiency_packager", ROOT / "tools/package_gemini.py")


class RuntimeEfficiencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.shared.cleanup)
        cls.root = Path(cls.shared.name)
        packages = PACKAGER.build_packages(SOURCE, cls.root / "packages")
        cls.full_package = Path(packages[1]["path"])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.source = self.temp / "full-package"
        with zipfile.ZipFile(self.full_package) as archive:
            archive.extractall(self.source)
        self.workspace = self.temp / "runtime"
        # Lifecycle unit tests use a visibly synthetic successful suite receipt.
        # A separate integration test below executes all 17 real smoke checks.
        self.checks = [{"name": name, "exit_code": 0,
                        "stdout_sha256": RUNTIME.sha256(("fixture:" + name).encode())}
                       for name in RUNTIME.CORE_CHECKS + RUNTIME.TEACHING_CHECKS]

    def prepare(self, **kwargs):
        return RUNTIME.prepare(self.source, self.workspace, **kwargs)[0]

    def marker(self):
        return json.loads((self.workspace / RUNTIME.ROOT_MARKER).read_text(encoding="utf-8"))

    def rewrite_receipt(self, report, mutation, repin=False):
        path = Path(report["selftests"]["receipt_path"])
        receipt = json.loads(path.read_text(encoding="utf-8"))
        mutation(receipt)
        raw = json.dumps(receipt, ensure_ascii=False).encode("utf-8")
        path.write_bytes(raw)
        if repin:
            marker = self.marker()
            marker["selftest_receipts"][report["selftests"]["binding_sha256"]]["sha256"] = RUNTIME.sha256(raw)
            (self.workspace / RUNTIME.ROOT_MARKER).write_text(json.dumps(marker), encoding="utf-8")

    def test_real_suite_runs_once_and_reused_receipt_retains_original_evidence(self):
        with mock.patch.object(RUNTIME, "smoke_tests", wraps=RUNTIME.smoke_tests) as smoke:
            first = self.prepare(timezone_source="bundled")
            before = {str(path): path.read_bytes() for path in self.workspace.rglob("*") if path.is_file()}
            second = self.prepare(timezone_source="bundled")
        self.assertEqual(smoke.call_count, 1)
        self.assertFalse(first["selftests"]["cached"])
        self.assertEqual(first["selftests"]["execution"], "performed")
        self.assertTrue(second["selftests"]["cached"])
        self.assertEqual(second["selftests"]["execution"], "reused")
        self.assertTrue(second["integrity_checked_now"])
        self.assertEqual(first["selftests"]["checked_at"], second["selftests"]["checked_at"])
        self.assertEqual(first["selftests"]["checks"], second["selftests"]["checks"])
        self.assertEqual(len(second["selftests"]["checks"]), 17)
        self.assertEqual(before, {str(path): path.read_bytes() for path in self.workspace.rglob("*") if path.is_file()})

    def test_changed_source_is_rejected_even_after_a_cached_pass(self):
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            self.prepare()
            changed = self.source / "scripts/learning_engine.py"
            changed.write_bytes(changed.read_bytes() + b"\n# changed after preparation\n")
            with self.assertRaises(RUNTIME.RecoveryError) as caught:
                self.prepare()
        self.assertEqual(caught.exception.code, "source_changed")
        self.assertEqual(smoke.call_count, 1)

    def test_runtime_damage_recovers_to_a_new_generation_and_runs_smoke(self):
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            first = self.prepare()
            changed = Path(first["runtime_path"]) / "scripts/learning_engine.py"
            changed.write_bytes(b"untrusted replacement")
            second = self.prepare()
        self.assertEqual(smoke.call_count, 2)
        self.assertEqual(second["action"], "recovered")
        self.assertNotEqual(first["generation"], second["generation"])
        self.assertFalse(second["selftests"]["cached"])
        self.assertEqual(changed.read_bytes(), b"untrusted replacement")

    def test_missing_damaged_failed_incomplete_or_misbound_receipts_rerun(self):
        mutations = {
            "tampered_bytes": (lambda r: r.update(extra="changed"), False),
            "failed_status": (lambda r: r.update(status="failed"), True),
            "incomplete_checks": (lambda r: r["checks"].pop(), True),
            "wrong_binding": (lambda r: r["binding"].update(source="different-source"), True),
            "future_timestamp": (lambda r: r.update(checked_at="2999-01-01T00:00:00+00:00"), True),
        }
        with mock.patch.object(RUNTIME, "smoke_tests", side_effect=lambda *a: copy.deepcopy(self.checks)) as smoke:
            report = self.prepare()
            Path(report["selftests"]["receipt_path"]).unlink()
            report = self.prepare()
            self.assertFalse(report["selftests"]["cached"])
            for label, (mutation, repin) in mutations.items():
                with self.subTest(case=label):
                    self.rewrite_receipt(report, mutation, repin)
                    count = smoke.call_count
                    report = self.prepare()
                    self.assertEqual(smoke.call_count, count + 1)
                    self.assertFalse(report["selftests"]["cached"])

    def test_current_interpreter_timezone_and_adapter_changes_invalidate_reuse(self):
        original_probe = RUNTIME.probe_runtime
        def changed_probe(skill, name, env):
            probe = original_probe(skill, name, env)
            probe["interpreter_identity"]["executable"]["sha256"] = "1" * 64
            return probe
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            first = self.prepare()
            with mock.patch.object(RUNTIME, "probe_runtime", side_effect=changed_probe):
                changed_python = self.prepare()
            changed_zone = self.prepare(tz_name="Asia/Shanghai")
            adapter = self.temp / "different-adapter.py"
            adapter.write_text("# a different verifier implementation\n", encoding="utf-8")
            with mock.patch.object(RUNTIME, "__file__", str(adapter)):
                changed_adapter = self.prepare()
        self.assertEqual(smoke.call_count, 4)
        bindings = {r["selftests"]["binding_sha256"] for r in (first, changed_python, changed_zone, changed_adapter)}
        self.assertEqual(len(bindings), 4)
        self.assertTrue(all(not r["selftests"]["cached"] for r in (changed_python, changed_zone, changed_adapter)))

    def test_actual_timezone_bytes_and_dependency_fingerprints_are_bound(self):
        original_probe = RUNTIME.probe_runtime
        def changed_probe(skill, name, env):
            probe = original_probe(skill, name, env)
            probe["data"]["UTC"]["sha256"] = "2" * 64
            first = next(iter(probe["interpreter_identity"]["dependencies"]))
            probe["interpreter_identity"]["dependencies"][first]["sha256"] = "3" * 64
            return probe
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            self.prepare()
            with mock.patch.object(RUNTIME, "probe_runtime", side_effect=changed_probe):
                report = self.prepare()
        self.assertEqual(smoke.call_count, 2)
        self.assertFalse(report["selftests"]["cached"])

    def test_failed_forced_check_revokes_old_pass_and_does_not_cache_failure(self):
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks):
            first = self.prepare()
        with mock.patch.object(RUNTIME, "smoke_tests", side_effect=RUNTIME.RecoveryError("selftest_failed", "fixture failure")):
            with self.assertRaises(RUNTIME.RecoveryError):
                self.prepare(force_selftests=True)
        self.assertNotIn(first["selftests"]["binding_sha256"], self.marker()["selftest_receipts"])
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            second = self.prepare()
        self.assertEqual(smoke.call_count, 1)
        self.assertFalse(second["selftests"]["cached"])

    def test_absent_interpreter_fingerprint_never_becomes_a_cached_pass(self):
        original_probe = RUNTIME.probe_runtime
        def incomplete_probe(skill, name, env):
            probe = original_probe(skill, name, env)
            del probe["interpreter_identity"]
            return probe
        with mock.patch.object(RUNTIME, "probe_runtime", side_effect=incomplete_probe), \
                mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            self.prepare()
            second = self.prepare()
        self.assertEqual(smoke.call_count, 2)
        self.assertFalse(second["selftests"]["cached"])
        self.assertIsNone(second["selftests"]["binding_sha256"])

    def test_receipt_symlink_is_not_followed_or_overwritten(self):
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            first = self.prepare()
            receipt = Path(first["selftests"]["receipt_path"])
            outside = self.temp / "unrelated-record.json"
            original = receipt.read_bytes()
            outside.write_bytes(original)
            receipt.unlink()
            try:
                receipt.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Host does not permit a file symlink")
            second = self.prepare()
        self.assertEqual(smoke.call_count, 2)
        self.assertFalse(second["selftests"]["cached"])
        self.assertTrue(receipt.is_symlink())
        self.assertEqual(outside.read_bytes(), original)

    def test_environment_values_are_hashed_and_not_written_to_receipts(self):
        secret = "synthetic-env-value-must-not-be-written"
        with mock.patch.dict(os.environ, {"PYTHON_FIXTURE_SECRET": secret}), \
                mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks):
            first = self.prepare()
        receipt = Path(first["selftests"]["receipt_path"]).read_text(encoding="utf-8")
        self.assertNotIn(secret, receipt)
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks) as smoke:
            second = self.prepare()
        self.assertEqual(smoke.call_count, 1)
        self.assertFalse(second["selftests"]["cached"])

    def test_cli_default_is_compact_details_retains_evidence_and_tool_result(self):
        with mock.patch.object(RUNTIME, "smoke_tests", return_value=self.checks):
            report = self.prepare()
        outputs = []
        for detail in (False, True):
            stream = io.StringIO()
            args = ["prepare", "--workspace", str(self.workspace)] + (["--details"] if detail else [])
            with mock.patch.object(RUNTIME, "prepare", return_value=(copy.deepcopy(report), {})), \
                    contextlib.redirect_stdout(stream):
                self.assertEqual(RUNTIME.main(args), 0)
            outputs.append(stream.getvalue())
        compact, detailed = map(json.loads, outputs)
        self.assertNotIn("checks", compact["selftests"])
        self.assertEqual(compact["selftests"]["check_count"], 17)
        self.assertEqual(detailed["selftests"]["checks"], self.checks)
        self.assertEqual(compact["timezone"]["checks"]["UTC"]["status"], "ok")
        self.assertEqual(compact["learner_archive"]["status"], "not_checked")
        self.assertLess(len(outputs[0]), len(outputs[1]) // 2)
        report["tool"] = {"name": "vocabulary_assessment", "exit_code": 0,
                          "stdout": "complete original output", "stderr": "original diagnostics"}
        self.assertEqual(RUNTIME.compact_report(report)["tool"], report["tool"])


if __name__ == "__main__":
    unittest.main()

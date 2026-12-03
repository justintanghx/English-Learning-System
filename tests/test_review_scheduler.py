"""Review-record continuity and IANA runtime checks using fictional records."""

import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get(
    "ENGLISH_SKILL_ROOT", REPO_ROOT / "skills" / "learn-english-systematically"
)).resolve()
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runtime = load_module("runtime_checks", SCRIPTS / "runtime_checks.py")
scheduler = load_module("review_scheduler", SCRIPTS / "review_scheduler.py")


def event(**overrides):
    value = {
        "outcome": "introduced",
        "occurred_at": "2026-01-01T12:00:00+08:00",
        "evidence_ref": "fictional-response-1",
        "mode": "production",
        "independent": False,
        "unseen": False,
    }
    value.update(overrides)
    return value


class ReviewContinuityTests(unittest.TestCase):
    def test_future_and_malformed_schema_fail_before_any_change(self):
        for version in ("2.0", "", None, 1, True):
            with self.subTest(version=version):
                record = {
                    "schema_version": version,
                    "events": [{"original_answer": "kept"}],
                    "future_fields": {"learner_note": ["keep", 1]},
                }
                before = copy.deepcopy(record)
                with self.assertRaisesRegex(ValueError, "Unsupported review track schema_version"):
                    scheduler.update_track(record, **event())
                self.assertEqual(record, before)

    def test_existing_history_and_unknown_extensions_survive_update(self):
        original = {
            "learner_timezone": "Asia/Shanghai",
            "private_extension": {"value": [1, "learner annotation"]},
        }
        before = copy.deepcopy(original)
        first = scheduler.update_track(original, **event())
        first["events"][0]["original_extra"] = {"text": "original context"}
        first_before = copy.deepcopy(first)
        updated = scheduler.update_track(first, **event(
            outcome="independent", occurred_at="2026-01-02T12:00:00+08:00",
            evidence_ref="fictional-response-2", independent=True,
        ))
        self.assertEqual(original, before)
        self.assertEqual(first, first_before)
        self.assertEqual(updated["events"][:-1], first_before["events"])
        self.assertEqual(updated["private_extension"], before["private_extension"])
        self.assertEqual(updated["schema_version"], "1.0")

    def test_replay_retains_record_and_conflicting_replay_is_rejected(self):
        first_event = event()
        state = scheduler.update_track({}, **first_event)
        state["future_extension"] = ["keep"]
        before = copy.deepcopy(state)
        self.assertEqual(scheduler.update_track(state, **first_event), before)
        with self.assertRaisesRegex(ValueError, "Conflicting replay"):
            scheduler.update_track(state, **dict(first_event, outcome="fail"))
        self.assertEqual(state, before)

    def test_elapsed_interval_does_not_use_clock_date_across_dst(self):
        state = scheduler.update_track(
            {"learner_timezone": "America/New_York"},
            **event(occurred_at="2026-03-07T12:00:00-05:00"),
        )
        updated = scheduler.update_track(state, **event(
            outcome="independent", occurred_at="2026-03-08T12:00:00-04:00",
            evidence_ref="fictional-response-dst", independent=True,
        ))
        self.assertEqual(updated["review_level"], 0)
        self.assertAlmostEqual(updated["events"][-1]["actual_gap_days"], 23 / 24)
        self.assertEqual(updated["next_due_at"], "2026-03-09T12:00:00-04:00")

    def test_missing_timezone_data_does_not_mutate_or_mislabel_track(self):
        original = {"schema_version": "1.0", "learner_timezone": "Asia/Shanghai", "memo": [1]}
        before = copy.deepcopy(original)
        with patch.object(runtime, "zoneinfo", None):
            with self.assertRaisesRegex(ValueError, "no zoneinfo module"):
                scheduler.update_track(original, **event())
        self.assertEqual(original, before)

    def test_scheduler_smoke_is_runnable_and_uses_fictional_data(self):
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "review_scheduler.py"), "--selftest"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["test_data"], "fictional")
        self.assertEqual(report["files_written"], 0)
        self.assertTrue(all(report["checks"].values()))

    def test_cli_rejection_preserves_input_file_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "future-track.json"
            data = json.dumps({"track": {"schema_version": "2.0"}, "event": event()}).encode()
            path.write_bytes(data)
            completed = subprocess.run(
                [sys.executable, str(SCRIPTS / "review_scheduler.py"), str(path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 2)
            self.assertEqual(completed.stdout, "")
            self.assertIn("Unsupported review track schema_version", completed.stderr)
            self.assertEqual(path.read_bytes(), data)


class TimezoneRuntimeTests(unittest.TestCase):
    def test_real_iana_zones_resolve(self):
        for name in ("UTC", "Asia/Shanghai", "America/New_York", "Etc/GMT+8"):
            with self.subTest(name=name):
                result = runtime.check_timezone(name)
                self.assertEqual(result["status"], "ok", result)
                self.assertTrue(result["zoneinfo_available"])
                self.assertTrue(result["iana_data_available"])

    def test_unknown_zone_is_invalid_when_database_is_available(self):
        result = runtime.check_timezone("Not_A_Real_Zone/Invalid")
        self.assertEqual(result["status"], "invalid")
        self.assertEqual(result["reason"], "unknown_timezone")
        self.assertTrue(result["iana_data_available"])

    def test_malformed_keys_are_invalid_even_without_data(self):
        with patch.object(runtime, "zoneinfo", None):
            for name in (None, 1, True, "", " ", "/Asia/Shanghai", "../UTC", "Asia//Shanghai", "Asia\\Shanghai"):
                with self.subTest(name=name):
                    self.assertEqual(runtime.check_timezone(name)["status"], "invalid")

    def test_absent_zoneinfo_is_environment_problem_for_well_formed_key(self):
        with patch.object(runtime, "zoneinfo", None):
            result = runtime.check_timezone("Asia/Shanghai")
        self.assertEqual(result["status"], "missing_data")
        self.assertFalse(result["zoneinfo_available"])
        self.assertIn("could not be verified", result["message"])

    def test_actual_empty_tzpath_and_blocked_tzdata_do_not_use_cached_zone(self):
        # Separate process: simulate the Windows-style absence of IANA files
        # without changing the host, installing packages or assuming Windows.
        code = textwrap.dedent("""
            import importlib.abc
            import json
            import sys
            import zoneinfo
            sys.path.insert(0, sys.argv[1])
            import runtime_checks
            zoneinfo.ZoneInfo('Asia/Shanghai')
            for name in list(sys.modules):
                if name == 'tzdata' or name.startswith('tzdata.'):
                    del sys.modules[name]
            class NoTzdata(importlib.abc.MetaPathFinder):
                def find_spec(self, fullname, path=None, target=None):
                    if fullname == 'tzdata' or fullname.startswith('tzdata.'):
                        raise ModuleNotFoundError('tzdata unavailable in simulated runtime')
                    return None
            sys.meta_path.insert(0, NoTzdata())
            zoneinfo.reset_tzpath(())
            print(json.dumps([
                runtime_checks.check_timezone('Asia/Shanghai'),
                runtime_checks.check_timezone('Unknown/Name'),
                runtime_checks.check_timezone('../UTC'),
            ]))
        """)
        completed = subprocess.run(
            [sys.executable, "-c", code, str(SCRIPTS)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        known, uncertain, malformed = json.loads(completed.stdout)
        self.assertEqual(known["status"], "missing_data")
        self.assertFalse(known["tzdata_installed"])
        self.assertFalse(known["iana_data_available"])
        self.assertEqual(uncertain["status"], "missing_data")
        self.assertEqual(malformed["status"], "invalid")

    def test_windows_tzdata_recommendation_is_only_advice(self):
        with patch.object(runtime.platform, "system", return_value="Windows"), patch.object(
            runtime, "_tzdata_installed", return_value=False
        ):
            result = runtime.check_timezone("UTC")
        self.assertEqual(result["status"], "ok")
        self.assertIn("tzdata", result["recommendation"])
        self.assertIn("No installation was performed", result["recommendation"])

    def test_timezone_cli_reports_json_and_status_exit_codes(self):
        for name, status, exit_code in (
            ("Asia/Shanghai", "ok", 0),
            ("Not_A_Real_Zone/Invalid", "invalid", 2),
        ):
            with self.subTest(name=name):
                completed = subprocess.run(
                    [sys.executable, str(SCRIPTS / "runtime_checks.py"), "--timezone", name],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(completed.returncode, exit_code, completed.stderr)
                self.assertEqual(json.loads(completed.stdout)["status"], status)


if __name__ == "__main__":
    unittest.main()

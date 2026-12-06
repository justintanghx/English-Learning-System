"""Exercise recovery using real packaged tools and a new Python environment."""
import base64
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import venv
import warnings
import zipfile
import zlib


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


RUNTIME = module("gemini_runtime_under_test", ROOT / "tools/gemini_runtime.py")
PACKAGER = module("gemini_package_for_recovery", ROOT / "tools/package_gemini.py")


def snapshot(folder):
    return {path.relative_to(folder).as_posix(): RUNTIME.sha256(path.read_bytes())
            for path in folder.rglob("*") if path.is_file() and not path.is_symlink()}


def timezone_envelope(raw):
    return {"schema": 1, "encoding": "zlib+base64", "uncompressed_bytes": len(raw),
            "uncompressed_sha256": RUNTIME.sha256(raw),
            "data_base64": base64.b64encode(zlib.compress(raw, 9)).decode("ascii")}


class GeminiRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.shared.cleanup)
        cls.root = Path(cls.shared.name)
        cls.packages = PACKAGER.build_packages(SOURCE, cls.root / "packages")
        cls.zip_path = Path(cls.packages[1]["path"])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.source = self.temp / "selected-full-skill"
        with zipfile.ZipFile(self.zip_path) as archive:
            archive.extractall(self.source)
        self.workspace = self.temp / "runtime"

    def prepare(self, source=None, **kwargs):
        return RUNTIME.prepare(source or self.source, self.workspace, "Asia/Shanghai", **kwargs)

    def edit_manifest(self, change):
        path = self.source / RUNTIME.MANIFEST
        value = json.loads(path.read_text(encoding="utf-8"))
        change(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def replace_timezones(self, data):
        (self.source / RUNTIME.TIMEZONES).write_bytes(data)
        self.edit_manifest(lambda value: value["files"].update({RUNTIME.TIMEZONES: RUNTIME.sha256(data)}))

    def call_cli(self, *args, python=None, env=None, python_flags=()):
        return subprocess.run([str(python or sys.executable), *python_flags, "-B", str(ROOT / "tools/gemini_runtime.py"), *args],
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=90)

    def test_full_package_reconstructs_exact_source_and_runs_real_selftests(self):
        before = snapshot(self.source)
        original_environment = dict(os.environ)
        report, env = self.prepare(timezone_source="bundled")
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["action"], "created")
        self.assertEqual(report["timezone"]["source"], "bundled")
        self.assertEqual(len(report["selftests"]["checks"]), 17)
        self.assertTrue(all(item["exit_code"] == 0 for item in report["selftests"]["checks"]))
        checks = {item["name"]: item for item in report["selftests"]["checks"]}
        self.assertTrue(set(RUNTIME.TEACHING_CHECKS) <= set(checks))
        self.assertEqual(checks["goal_assessment_score"]["evidence"]["scored_tasks"], 2)
        self.assertEqual(checks["teaching_design_resume"]["evidence"]["next_action"], "deliver_input")
        self.assertTrue(checks["teaching_design_resume"]["evidence"]["embedded_media"])
        self.assertGreater(checks["teaching_media_extract"]["evidence"]["extracted_bytes"], 10000)
        self.assertFalse(checks["teaching_media_extract"]["evidence"]["learner_playback_confirmed"])
        self.assertEqual(checks["vocabulary_measurement"]["evidence"]["scored"], 1)
        self.assertIsNone(checks["vocabulary_measurement"]["evidence"]["quantity_estimate"])
        self.assertTrue(checks["course_enrollment_delta"]["evidence"]["input_preserved"])
        self.assertEqual(checks["course_enrollment_delta"]["evidence"]["new_ability_observations"], 0)
        self.assertEqual(checks["education_platform_next"]["evidence"]["after_report_delivery"], "deliver_orientation")
        self.assertEqual(report["canonical_file_count"], 56)
        self.assertEqual(report["package_file_count"], 62)
        restored = Path(report["runtime_path"])
        actual = {name: (restored / name).read_bytes() for name in RUNTIME.CANONICAL_FILES}
        self.assertEqual(RUNTIME.canonical_digest(actual), RUNTIME.CANONICAL_SHA256)
        self.assertEqual(report["learner_archive"]["status"], "not_checked")
        self.assertEqual(report["cloud_sync"]["status"], "not_checked")
        self.assertFalse(report["network_used"])
        self.assertFalse(report["global_environment_changed"])
        self.assertEqual(dict(os.environ), original_environment)
        self.assertEqual(snapshot(self.source), before)
        self.assertTrue(env["PYTHONTZPATH"].startswith(str(self.workspace)))

    def test_real_empty_venv_without_host_iana_is_repaired_offline(self):
        environment = self.temp / "empty-python"
        venv.EnvBuilder(with_pip=False, system_site_packages=False).create(environment)
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        env = os.environ.copy()
        env.pop("PYTHONHOME", None)
        env.pop("PYTHONPATH", None)
        env.update(PYTHONTZPATH="", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
        control = subprocess.run([str(python), "-c", "import importlib.util,json,zoneinfo;print(json.dumps({'paths':list(zoneinfo.TZPATH),'tzdata':importlib.util.find_spec('tzdata') is not None}))"],
                                 capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
        self.assertEqual(control.returncode, 0, control.stderr)
        self.assertEqual(json.loads(control.stdout), {"paths": [], "tzdata": False})
        for number, flags in enumerate(((), ("-I", "-S"))):
            with self.subTest(python_flags=flags):
                workspace = self.temp / ("cold-runtime-" + str(number))
                outcome = self.call_cli("prepare", "--source", str(self.zip_path), "--workspace", str(workspace),
                                        "--timezone", "Asia/Shanghai", python=python, env=env, python_flags=flags)
                self.assertEqual(outcome.returncode, 0, outcome.stdout + outcome.stderr)
                report = json.loads(outcome.stdout)
                self.assertEqual(report["timezone"]["source"], "bundled")
                self.assertEqual(report["status"], "ready")
                self.assertTrue(all(check["status"] == "ok" for check in report["timezone"]["checks"].values()))
                self.assertFalse(report["network_used"])
        self.assertEqual(env["PYTHONTZPATH"], "")

    def test_repeated_prepare_reuses_complete_generation_without_rewriting_it(self):
        first, _ = self.prepare()
        before = snapshot(self.workspace)
        second, _ = self.prepare()
        self.assertEqual(second["generation"], first["generation"])
        self.assertEqual(second["action"], "reused")
        self.assertTrue(second["selftests"]["cached"])
        self.assertEqual(second["selftests"]["execution"], "reused")
        self.assertEqual(second["selftests"]["checked_at"], first["selftests"]["checked_at"])
        self.assertEqual(snapshot(self.workspace), before)

    def test_damaged_generation_is_preserved_and_reconstructed_elsewhere(self):
        first, _ = self.prepare()
        old = Path(first["runtime_path"]).parent
        (old / "skill/scripts/learning_engine.py").write_text("unverified local change", encoding="utf-8")
        (old / "keep-my-note.txt").write_text("keep this old generation", encoding="utf-8")
        before = snapshot(old)
        second, _ = self.prepare()
        self.assertNotEqual(second["generation"], first["generation"])
        self.assertEqual(second["action"], "recovered")
        self.assertEqual(second["previous_generation_preserved"], first["generation"])
        self.assertEqual(snapshot(old), before)
        self.assertEqual((Path(second["runtime_path"]) / "scripts/learning_engine.py").read_bytes(),
                         (SOURCE / "scripts/learning_engine.py").read_bytes())
        missing = Path(second["runtime_path"]) / "scripts/learning_archive.py"
        missing.unlink()
        third, _ = self.prepare()
        self.assertEqual(third["action"], "recovered")
        self.assertFalse(missing.exists())
        self.assertTrue((Path(third["runtime_path"]) / "scripts/learning_archive.py").exists())

    def test_new_tools_and_source_caches_share_the_exact_canonical_inventory(self):
        self.assertEqual(set(RUNTIME.CANONICAL_FILES), set(PACKAGER.SOURCE_FILES))
        self.assertTrue({"goal_assessment", "teaching_design", "teaching_media", "vocabulary_assessment",
                         "education_platform", "course_enrollment"} <= set(RUNTIME.TOOLS))
        before = RUNTIME.read_package(self.source)
        cache = self.source / "scripts/__pycache__"
        cache.mkdir()
        for name in RUNTIME.CANONICAL_FILES:
            if name.startswith("scripts/"):
                (cache / (Path(name).stem + ".cpython-312.pyc")).write_bytes(b"fictional source cache")
        self.assertEqual(RUNTIME.read_package(self.source)["canonical"], before["canonical"])
        (cache / "unrelated-private-record.json").write_bytes(b"fictional unexpected data")
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            RUNTIME.read_package(self.source)
        self.assertEqual(caught.exception.code, "package_layout")

    def test_manifest_file_counts_are_checked_when_present(self):
        self.edit_manifest(lambda data: data.update(canonical_file_count=32))
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, "integrity_manifest")
        self.assertFalse(self.workspace.exists())

    def test_unverified_python_cache_in_runtime_forces_new_generation(self):
        first, _ = self.prepare()
        cache = Path(first["runtime_path"]) / "scripts/__pycache__/learning_engine.cpython-312.pyc"
        cache.parent.mkdir()
        cache.write_bytes(b"unverified bytecode must not execute")
        second, _ = self.prepare()
        self.assertEqual(second["action"], "recovered")
        self.assertTrue(cache.exists())
        self.assertNotEqual(first["generation"], second["generation"])

    def test_changed_source_is_rejected_before_workspace_or_tool_output_exists(self):
        changed = self.source / "scripts/learning_engine.py"
        changed.write_bytes(changed.read_bytes() + b"\n# changed source\n")
        output = self.temp / "must-not-be-created.json"
        outcome = self.call_cli("run", "--source", str(self.source), "--workspace", str(self.workspace),
                                "--tool", "learning_engine", "--", "init", "--out", str(output))
        self.assertEqual(outcome.returncode, 2)
        self.assertEqual(json.loads(outcome.stdout)["code"], "source_changed")
        self.assertFalse(self.workspace.exists())
        self.assertFalse(output.exists())

    def test_rewritten_manifest_cannot_vouch_for_changed_teaching_bytes(self):
        name = "references/pedagogy.md"
        changed = self.source / name
        changed.write_bytes(changed.read_bytes() + b"\nChanged teaching rules.\n")
        digest = RUNTIME.sha256(changed.read_bytes())
        def rewrite(data):
            data["files"][name] = digest
            data["canonical_files"][name] = digest
        self.edit_manifest(rewrite)
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, "source_changed")
        self.assertFalse(self.workspace.exists())

    def test_wrong_deployment_version_or_missing_file_is_rejected(self):
        self.edit_manifest(lambda data: data.update(deployment_release="1900.01.01.1"))
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, "version_mismatch")
        self.assertFalse(self.workspace.exists())
        (self.source / "scripts/learning_archive.py").unlink()
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, "package_layout")

    def test_unknown_source_file_and_nonempty_workspace_are_preserved(self):
        extra = self.source / "unrelated-private-file.json"
        extra.write_text('{"fixture":"not a skill resource"}', encoding="utf-8")
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, "package_layout")
        extra.unlink()
        self.workspace.mkdir()
        keep = self.workspace / "existing-user-file.txt"
        keep.write_text("keep unchanged", encoding="utf-8")
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, "workspace_unowned")
        self.assertEqual(keep.read_text(encoding="utf-8"), "keep unchanged")
        self.assertFalse((self.workspace / RUNTIME.ROOT_MARKER).exists())

    def test_bad_timezone_data_and_path_traversal_are_rejected_without_writes(self):
        original = RUNTIME.read_package(self.source)["bundle"]
        for representation in ("plain", "compressed"):
            for mode in ("checksum", "path", "license", "missing_zone"):
                with self.subTest(representation=representation, mode=mode):
                    bundle = copy.deepcopy(original)
                    if mode == "checksum":
                        bundle["zones"]["UTC"]["sha256"] = "0" * 64
                    elif mode == "path":
                        bundle["zones"]["../../escape"] = bundle["zones"].pop("Asia/Shanghai")
                    elif mode == "license":
                        bundle["licenses"][0]["text"] = ""
                    else:
                        del bundle["zones"]["Asia/Shanghai"]
                    data = json.dumps(bundle).encode("utf-8")
                    if representation == "compressed":
                        data = json.dumps(timezone_envelope(data)).encode("utf-8")
                    self.replace_timezones(data)
                    with self.assertRaises(RUNTIME.RecoveryError) as caught:
                        self.prepare()
                    self.assertEqual(caught.exception.code, "timezone_bundle")
                    self.assertFalse(self.workspace.exists())
                    self.assertFalse((self.temp / "escape").exists())

    def test_plain_and_compressed_timezone_json_restore_identical_data(self):
        raw = (ROOT / "tools/gemini_assets/timezone-data.json").read_bytes()
        expected = json.loads(raw)
        for representation, data in (("plain", raw),
                                     ("compressed", json.dumps(timezone_envelope(raw)).encode("utf-8"))):
            with self.subTest(representation=representation):
                self.replace_timezones(data)
                before = snapshot(self.source)
                package = RUNTIME.read_package(self.source)
                self.assertEqual(package["bundle"], expected)
                self.assertEqual(len(package["zones"]), 598)
                report, _ = self.prepare(timezone_source="bundled")
                self.assertEqual(report["status"], "ready")
                zone_root = Path(report["runtime_path"]).parent / "zoneinfo"
                self.assertEqual({name: RUNTIME.sha256((zone_root / name).read_bytes())
                                  for name in expected["zones"]},
                                 {name: item["sha256"] for name, item in expected["zones"].items()})
                self.assertEqual(snapshot(self.source), before)

    def test_compressed_timezone_corruption_and_expansion_are_rejected_before_writes(self):
        raw = (ROOT / "tools/gemini_assets/timezone-data.json").read_bytes()
        original = timezone_envelope(raw)
        compressed = base64.b64decode(original["data_base64"])
        cases = {
            "invalid_base64": {"data_base64": "not valid base64!"},
            "invalid_stream": {"data_base64": base64.b64encode(b"not a zlib stream").decode("ascii")},
            "checksum": {"uncompressed_sha256": "0" * 64},
            "encoding": {"encoding": "unsupported"},
            "metadata_mismatch": {"version": "1900.0"},
            "boolean_size": {"uncompressed_bytes": True},
            "zero_size": {"uncompressed_bytes": 0},
            "size_too_large": {"uncompressed_bytes": RUNTIME.MAX_BYTES + 1},
            "size_too_small": {"uncompressed_bytes": len(raw) - 1},
            "size_inexact": {"uncompressed_bytes": len(raw) + 1},
            "unfinished_stream": {"data_base64": base64.b64encode(compressed[:-1]).decode("ascii")},
            "trailing_bytes": {"data_base64": base64.b64encode(compressed + b"trailing").decode("ascii")},
            "second_stream": {"data_base64": base64.b64encode(compressed + compressed).decode("ascii")},
        }
        oversized = timezone_envelope(b"x" * (RUNTIME.MAX_BYTES + 1))
        oversized["uncompressed_bytes"] = RUNTIME.MAX_BYTES
        cases["expansion_exceeds_limit"] = oversized
        for name, changes in cases.items():
            with self.subTest(case=name):
                envelope = dict(original, **changes)
                self.replace_timezones(json.dumps(envelope).encode("utf-8"))
                with self.assertRaises(RUNTIME.RecoveryError) as caught:
                    self.prepare()
                self.assertEqual(caught.exception.code, "timezone_container")
                self.assertFalse(self.workspace.exists())

    def test_unsafe_and_duplicate_zip_members_are_rejected(self):
        for mode in ("traversal", "duplicate"):
            with self.subTest(mode=mode):
                path = self.temp / (mode + ".zip")
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    with zipfile.ZipFile(path, "w") as archive:
                        if mode == "traversal":
                            archive.writestr("../outside", "do not extract")
                        else:
                            for name, data in RUNTIME.read_package(self.source)["files"].items():
                                archive.writestr(name, data)
                            archive.writestr("SKILL.md", "duplicate")
                with self.assertRaises(RUNTIME.RecoveryError) as caught:
                    self.prepare(source=path)
                self.assertEqual(caught.exception.code, "unsafe_source")
                self.assertFalse(self.workspace.exists())

    def test_workspace_ancestor_link_is_rejected(self):
        outside = self.temp / "outside"
        outside.mkdir()
        link = self.temp / "linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("The host does not permit creating a directory symlink.")
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            RUNTIME.prepare(self.source, link / "runtime", "UTC")
        self.assertEqual(caught.exception.code, "unsafe_workspace")
        self.assertFalse((outside / "runtime").exists())

    def test_run_invokes_original_tool_after_preflight_and_preserves_existing_outputs(self):
        output = self.temp / "fictional-state.json"
        outcome = self.call_cli("run", "--source", str(self.source), "--workspace", str(self.workspace),
                                "--timezone", "Asia/Shanghai", "--tool", "learning_engine", "--",
                                "init", "--out", str(output), "--name", "FictionalRecoveryTest")
        self.assertEqual(outcome.returncode, 0, outcome.stdout + outcome.stderr)
        report = json.loads(outcome.stdout)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["tool"]["exit_code"], 0)
        self.assertEqual(report["learner_archive"]["status"], "not_checked")
        state_before = output.read_bytes()
        prepared, env = self.prepare()
        for arguments in (["init", "--out", str(output)],
                          ["render", str(output), "--ou=" + str(output), "--replace"]):
            with self.subTest(arguments=arguments), self.assertRaises(RUNTIME.RecoveryError) as caught:
                RUNTIME.dispatch(prepared, env, "learning_engine", arguments)
            self.assertEqual(caught.exception.code, "existing_output")
            self.assertEqual(output.read_bytes(), state_before)

    def test_run_blocks_outputs_in_runtime_or_source_and_reports_original_failure(self):
        report, env = self.prepare()
        for output in (self.workspace / "new-state.json", self.source / "new-state.json"):
            with self.subTest(output=output), self.assertRaises(RUNTIME.RecoveryError) as caught:
                RUNTIME.dispatch(report, env, "learning_engine", ["init", "--o", str(output)])
            self.assertEqual(caught.exception.code, "protected_output")
            self.assertFalse(output.exists())
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            RUNTIME.dispatch(report, env, "export_handoff", ["--", str(self.workspace / "nested-export")])
        self.assertEqual(caught.exception.code, "protected_output")
        failed, code = RUNTIME.dispatch(report, env, "learning_engine", ["validate", str(self.temp / "missing-state.json")])
        self.assertNotEqual(code, 0)
        self.assertEqual(failed["status"], "tool_failed")
        self.assertEqual(failed["cloud_sync"]["status"], "not_checked")

    def test_new_media_directory_outputs_use_the_same_protection_and_real_dispatch(self):
        report, env = self.prepare()
        for protected in (self.workspace / "media", self.source / "media"):
            for arguments in (["extract", "--id", "office", "--out-dir", str(protected)],
                              ["extract", "--id", "office", "--out-d=" + str(protected)]):
                with self.subTest(arguments=arguments), self.assertRaises(RUNTIME.RecoveryError) as caught:
                    RUNTIME.dispatch(report, env, "teaching_media", arguments)
                self.assertEqual(caught.exception.code, "protected_output")
                self.assertFalse(protected.exists())
        destination = self.temp / "new-teaching-media"
        completed, code = RUNTIME.dispatch(report, env, "teaching_media",
            ["extract", "--id", "office", "--out-dir", str(destination)])
        self.assertEqual(code, 0, completed["tool"]["stderr"])
        self.assertEqual(completed["status"], "completed")
        self.assertGreater((destination / "lesson.mp4").stat().st_size, 10000)
        self.assertFalse(json.loads(completed["tool"]["stdout"])["learner_playback_confirmed"])
        before = snapshot(destination)
        with self.assertRaises(RUNTIME.RecoveryError) as caught:
            RUNTIME.dispatch(report, env, "teaching_media", ["extract", "--id", "office", "--out-dir", str(destination)])
        self.assertEqual(caught.exception.code, "existing_output")
        self.assertEqual(snapshot(destination), before)

    def test_expanded_home_outputs_cannot_bypass_runtime_protection(self):
        with tempfile.TemporaryDirectory(prefix="english-output-protection-", dir=Path.home()) as temporary:
            home_root = Path(temporary)
            report, env = RUNTIME.prepare(self.source, home_root / "runtime", "Asia/Shanghai")
            home_relative = "~/" + home_root.name
            for tool, arguments in (
                ("export_handoff", [home_relative + "/runtime/escaped-handoff"]),
                ("teaching_media", ["extract", "--id", "office", "--out-dir=" + home_relative + "/runtime/escaped-media"]),
                ("learning_engine", ["init", "--out", home_relative + "/runtime/escaped-state.json"]),
            ):
                with self.subTest(tool=tool), self.assertRaises(RUNTIME.RecoveryError) as caught:
                    RUNTIME.dispatch(report, env, tool, arguments)
                self.assertEqual(caught.exception.code, "protected_output")
            destination = home_root / "allowed-home-export"
            completed, code = RUNTIME.dispatch(report, env, "export_handoff", [home_relative + "/allowed-home-export"])
            self.assertEqual(code, 0, completed["tool"]["stderr"])
            self.assertTrue((destination / "START_HERE.md").is_file())


class GeminiOutputGuardTests(unittest.TestCase):
    """Output protection can be checked before final release pins are frozen."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / "runtime"
        self.workspace.mkdir()
        self.report = {"runtime_path": str(SOURCE), "workspace": str(self.workspace), "source_path": str(SOURCE)}

    def test_cache_and_argparse_abbreviations_cannot_target_protected_roots(self):
        with mock.patch.object(RUNTIME.subprocess, "run") as run:
            for destination in (self.workspace, self.workspace / "cache", SOURCE / "forbidden-media-cache"):
                for flag in ("--cache", "--ca", "--c"):
                    for arguments in (["lesson", flag, str(destination)], ["lesson", flag + "=" + str(destination)]):
                        with self.subTest(arguments=arguments), self.assertRaises(RUNTIME.RecoveryError) as caught:
                            RUNTIME.dispatch(copy.deepcopy(self.report), dict(os.environ), "course_media", arguments)
                        self.assertEqual(caught.exception.code, "protected_output")
            run.assert_not_called()

    def test_cache_rejects_existing_ordinary_folders_files_and_symlinks(self):
        private = self.root / "fictional-records"; private.mkdir()
        preserved = private / "checkpoint.json"; preserved.write_text('{"fixture":"preserve"}')
        cache_file = self.root / "cache-file"; cache_file.write_bytes(b"preserve")
        link = self.root / "cache-link"; link.symlink_to(private, target_is_directory=True)
        with mock.patch.object(RUNTIME.subprocess, "run") as run:
            for destination in (private, cache_file, link, link / "child"):
                with self.subTest(destination=destination), self.assertRaises(RUNTIME.RecoveryError):
                    RUNTIME.dispatch(copy.deepcopy(self.report), dict(os.environ), "course_media", ["lesson", "--cache", str(destination)])
            run.assert_not_called()
        self.assertEqual(preserved.read_text(), '{"fixture":"preserve"}')
        self.assertEqual(cache_file.read_bytes(), b"preserve")
        self.assertEqual(set(p.name for p in private.iterdir()), {"checkpoint.json"})

    def test_cache_home_expansion_and_missing_destination_are_forwarded_consistently(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as td:
            home = Path(td); cache = home / "new-cache"
            relative = "~/" + home.relative_to(Path.home()).as_posix() + "/new-cache"
            completed = subprocess.CompletedProcess([], 0, "{}", "")
            with mock.patch.object(RUNTIME.subprocess, "run", return_value=completed) as run:
                RUNTIME.dispatch(copy.deepcopy(self.report), dict(os.environ), "course_media", ["lesson", "--ca=" + relative])
            self.assertIn("--ca=" + str(cache), run.call_args.args[0])
            protected = home / "owned-runtime"; protected.mkdir()
            report = dict(self.report, workspace=str(protected))
            with mock.patch.object(RUNTIME.subprocess, "run") as run, self.assertRaises(RUNTIME.RecoveryError) as caught:
                RUNTIME.dispatch(report, dict(os.environ), "course_media", ["lesson", "--cache", "~/" + protected.relative_to(Path.home()).as_posix()])
            self.assertEqual(caught.exception.code, "protected_output")
            run.assert_not_called()

    def test_recognized_cache_reuse_does_not_allow_overwriting_json_outputs(self):
        cache = self.root / "cache"; (cache / "objects").mkdir(parents=True)
        (cache / "course-media.json").write_text(json.dumps({"schema": "english-course-media-bundle/1", "examples": []}))
        self.assertTrue(RUNTIME.reusable_media_cache(cache))
        completed = subprocess.CompletedProcess([], 0, "{}", "")
        with mock.patch.object(RUNTIME.subprocess, "run", return_value=completed) as run:
            RUNTIME.dispatch(copy.deepcopy(self.report), dict(os.environ), "course_media", ["lesson", "--cache", str(cache)])
        run.assert_called_once()
        output = self.root / "old-result.json"; output.write_bytes(b"preserve")
        with mock.patch.object(RUNTIME.subprocess, "run") as run, self.assertRaises(RUNTIME.RecoveryError) as caught:
            RUNTIME.dispatch(copy.deepcopy(self.report), dict(os.environ), "course_media", ["lesson", "--cache", str(cache), "--out", str(output)])
        self.assertEqual(caught.exception.code, "existing_output")
        run.assert_not_called(); self.assertEqual(output.read_bytes(), b"preserve")

    def test_unrecognized_object_or_manifest_cannot_masquerade_as_a_cache(self):
        cache = self.root / "cache"; (cache / "objects").mkdir(parents=True)
        (cache / "objects" / "unrelated-private-directory").mkdir()
        self.assertFalse(RUNTIME.reusable_media_cache(cache))
        (cache / "objects" / "unrelated-private-directory").rmdir()
        (cache / "course-media.json").write_text('{"schema":"learner-record/1"}')
        self.assertFalse(RUNTIME.reusable_media_cache(cache))

    def test_real_media_dispatch_reuses_empty_dedicated_cache_and_reports_pending(self):
        example = json.loads((SOURCE / "assets/teaching-lifecycle.example.json").read_text())["examples"][0]
        lesson = self.root / "fictional-lesson.json"
        lesson.write_text(json.dumps(example["spec"]["lessons"][0], ensure_ascii=False))
        cache = self.root / "cache"; cache.mkdir()
        output = self.root / "pending-media.json"
        report, code = RUNTIME.dispatch(copy.deepcopy(self.report), dict(os.environ), "course_media",
            ["lesson", "--source", str(lesson), "--ca", str(cache), "--out", str(output), "--engine", "none"])
        self.assertEqual(code, 0, report["tool"]["stderr"])
        result = json.loads(output.read_text())
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["media"], [])
        self.assertEqual(list(cache.iterdir()), [])

    def test_current_source_runs_seventeen_real_runtime_checks_without_release_pin(self):
        checks = RUNTIME.smoke_tests(SOURCE, self.root, "UTC", {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(len(checks), 17)
        self.assertTrue(all(check["exit_code"] == 0 for check in checks))
        self.assertTrue({"full_course_work_orders", "generic_media_work_order"} <= {check["name"] for check in checks})


if __name__ == "__main__":
    unittest.main()

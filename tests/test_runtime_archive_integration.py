"""The Gemini wrapper permits only verified, immutable vocabulary retries."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SOURCE / "scripts"))
import learning_archive
import learning_engine
import vocabulary_assessment

spec = importlib.util.spec_from_file_location("runtime_archive_integration", ROOT / "tools/gemini_runtime.py")
RUNTIME = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RUNTIME)


def write_json(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return path


def files_at(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


class RuntimeArchiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = learning_engine.new_state("Fictional wrapper learner", "UTC")
        self.state["learner_id"] = "fictional-runtime-archive-learner"
        self.state_path = write_json(self.root / "state.json", self.state)
        bank = vocabulary_assessment.load_bank()
        session = vocabulary_assessment.start_session(
            bank, self.state["learner_id"], seed=21, sample_per_band=5,
            session_id="fictional-runtime-session", started_at="2020-01-01T00:00:00Z")
        session = vocabulary_assessment.record_response(
            session, bank, session["planned_item_ids"][0], unknown=True, responded_at="2020-01-01T00:01:00Z")
        self.session_path = write_json(self.root / "session.json", session)
        self.manifest = {
            "schema_version": self.state["schema_version"], "protocol_version": self.state["protocol_version"],
            "learner_id": self.state["learner_id"], "revision": self.state["revision"], "last_event_id": None,
            "folders": {"hub": "fictional-hub", "events": "fictional-events", "checkpoints": "fictional-checkpoints"},
            "current_checkpoint": {"file_id": "fictional-original-checkpoint",
                                   "file_sha256": hashlib.sha256(self.state_path.read_bytes()).hexdigest()}}
        self.manifest_path = write_json(self.root / "manifest.json", self.manifest)
        self.output = self.root / "prepared"
        self.report = {"runtime_path": str(SOURCE), "workspace": str(self.root / "runtime"),
                       "source_path": str(self.root / "source")}
        self.env = RUNTIME.child_environment()
        self.originals = {p: p.read_bytes() for p in (self.state_path, self.session_path, self.manifest_path)}

    def prepare_args(self, output=None, report=False):
        return ["prepare", "--manifest", str(self.manifest_path), "--state", str(self.state_path),
                "--session", str(self.session_path), "--out-dir", str(output or self.output)] + (["--report"] if report else [])

    def run_tool(self, args):
        report, code = RUNTIME.dispatch(copy.deepcopy(self.report), self.env, "vocabulary_archive", args)
        self.assertEqual(code, 0, report["tool"])
        self.assertEqual(report["status"], "completed")
        return json.loads(report["tool"]["stdout"])

    def queue_inputs(self, prepared):
        config = {"config_version": "1", "enabled": True, "publisher_mode": "apps_script",
                  "write_transport": "driveapp_single_writer", "trigger_interval_minutes": 15,
                  "learner_id": self.state["learner_id"], "protocol_version": self.state["protocol_version"],
                  "schema_version": self.state["schema_version"], "hub_folder_id": "fictional-hub",
                  "manifest_file_id": "fictional-manifest", "events_folder_id": "fictional-events",
                  "checkpoints_folder_id": "fictional-checkpoints", "inbox_folder_id": "fictional-inbox",
                  "receipts_folder_id": "fictional-receipts", "journal_folder_id": "fictional-journal"}
        self.config_path = write_json(self.root / "config.json", config)
        self.observations = {"schema": "vocabulary-upload-observations/1", "files": {
            "event": {"file_id": "fictional-uploaded-event", "parent_id": "fictional-events",
                      "readback_sha256": prepared["files"]["event.json"]["sha256"]},
            "checkpoint": {"file_id": "fictional-uploaded-checkpoint", "parent_id": "fictional-checkpoints",
                           "readback_sha256": prepared["files"]["checkpoint.json"]["sha256"]}}}
        self.uploads_path = write_json(self.root / "observations.json", self.observations)

    def queue_args(self, output, candidate=None):
        return ["queue-plan", "--prepared", str(self.output), "--manifest", str(self.manifest_path),
                "--config", str(self.config_path), "--uploads", str(self.uploads_path), "--out-dir", str(output)] + (
                ["--candidate", str(candidate)] if candidate else [])

    def assert_blocked(self, args, *, code="existing_output", tool="vocabulary_archive"):
        with mock.patch.object(RUNTIME.subprocess, "run", side_effect=AssertionError("must reject before dispatch")):
            with self.assertRaises(RUNTIME.RecoveryError) as error:
                RUNTIME.dispatch(copy.deepcopy(self.report), self.env, tool, args)
        self.assertEqual(error.exception.code, code)

    def test_prepare_retry_through_wrapper_keeps_exact_files_and_inputs(self):
        args = self.prepare_args(report=True)
        first = self.run_tool(args)
        original = files_at(self.output)
        again = self.run_tool(args)
        self.assertFalse(first["reused"])
        self.assertTrue(again["reused"])
        self.assertEqual(first["event_id"], again["event_id"])
        self.assertEqual(original, files_at(self.output))
        self.assertEqual({p: p.read_bytes() for p in self.originals}, self.originals)

    def test_queue_candidate_and_request_retries_through_wrapper(self):
        self.queue_inputs(self.run_tool(self.prepare_args()))
        candidate_dir = self.root / "candidate"
        candidate_args = self.queue_args(candidate_dir)
        candidate = self.run_tool(candidate_args)
        original = files_at(candidate_dir)
        self.assertEqual(candidate["status"], "awaiting_candidate_upload")
        self.assertTrue(self.run_tool(candidate_args)["reused"])
        self.assertEqual(original, files_at(candidate_dir))
        self.observations["files"]["candidate_manifest"] = {
            "file_id": "fictional-uploaded-candidate", "parent_id": "fictional-inbox",
            "readback_sha256": candidate["files"]["candidate_manifest.json"]["sha256"]}
        self.uploads_path = write_json(self.root / "observations-with-candidate.json", self.observations)
        request_dir = self.root / "request"
        args = self.queue_args(request_dir, candidate_dir / "candidate_manifest.json")
        request = self.run_tool(args)
        original = files_at(request_dir)
        self.assertEqual(request["status"], "pending_request_upload")
        self.assertTrue(self.run_tool(args)["reused"])
        self.assertEqual(original, files_at(request_dir))
        self.assertEqual(request["request_id"], candidate["request_id"])
        self.assertFalse(request["cloud_write_performed"])
        self.assertFalse(request["provider_readback_performed"])

    def test_waiting_queue_result_with_no_artifacts_can_be_reused(self):
        self.queue_inputs(self.run_tool(self.prepare_args()))
        self.observations["files"] = {}
        write_json(self.uploads_path, self.observations)
        args = self.queue_args(self.root / "waiting")
        first = self.run_tool(args)
        self.assertEqual(first["files"], {})
        self.assertEqual(first["status"], "awaiting_uploaded_files")
        self.assertTrue(self.run_tool(args)["reused"])

    def test_crlf_sources_keep_actual_hashes_through_wrapper_and_queue(self):
        for path in (self.state_path, self.session_path):
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.manifest["current_checkpoint"]["file_sha256"] = hashlib.sha256(self.state_path.read_bytes()).hexdigest()
        write_json(self.manifest_path, self.manifest)
        self.manifest_path.write_bytes(self.manifest_path.read_bytes().replace(b"\n", b"\r\n"))
        originals = {p: p.read_bytes() for p in self.originals}
        prepared = self.run_tool(self.prepare_args())
        self.queue_inputs(prepared)
        candidate_dir = self.root / "candidate"
        first = self.run_tool(self.queue_args(candidate_dir))
        candidate = candidate_dir / "candidate_manifest.json"
        self.observations["files"]["candidate_manifest"] = {
            "file_id": "fictional-uploaded-candidate", "parent_id": "fictional-inbox",
            "readback_sha256": hashlib.sha256(candidate.read_bytes()).hexdigest()}
        write_json(self.uploads_path, self.observations)
        request_dir = self.root / "request"
        result = self.run_tool(self.queue_args(request_dir, candidate))
        request = json.loads((request_dir / "sync_request.json").read_bytes())
        self.assertEqual(first["request_id"], result["request_id"])
        self.assertEqual(request["candidate_manifest"]["file_sha256"], hashlib.sha256(candidate.read_bytes()).hexdigest())
        self.assertEqual(request["expected_manifest_sha256"], hashlib.sha256(originals[self.manifest_path]).hexdigest())
        self.assertEqual({p: p.read_bytes() for p in originals}, originals)

    def test_already_archived_session_can_reuse_receipt_only_result(self):
        prepared = self.run_tool(self.prepare_args())
        self.state_path = self.output / "checkpoint.json"
        next_manifest = learning_archive.publish_manifest(
            self.manifest, self.state_path, file_id="fictional-next-checkpoint",
            observed_manifest_sha256=prepared["sources"]["manifest_sha256"])
        self.manifest_path = write_json(self.root / "next-manifest.json", next_manifest)
        args = self.prepare_args(self.root / "unchanged")
        first = self.run_tool(args)
        self.assertEqual(first["status"], "already_in_checkpoint")
        self.assertFalse(first["changed"])
        self.assertEqual(first["files"], {})
        self.assertTrue(self.run_tool(args)["reused"])

    def test_changed_prepare_and_queue_inputs_are_rejected_without_replacing_outputs(self):
        self.queue_inputs(self.run_tool(self.prepare_args()))
        queue_dir = self.root / "candidate"
        queue_args = self.queue_args(queue_dir)
        self.run_tool(queue_args)
        for path, args, output in ((self.session_path, self.prepare_args(), self.output),
                                   (self.uploads_path, queue_args, queue_dir)):
            with self.subTest(input=path.name):
                before = files_at(output)
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                report, code = RUNTIME.dispatch(copy.deepcopy(self.report), self.env, "vocabulary_archive", args)
                self.assertNotEqual(code, 0)
                self.assertEqual(report["status"], "tool_failed")
                self.assertIn("different inputs", report["tool"]["stderr"])
                self.assertEqual(before, files_at(output))
                self.assertEqual(path.read_bytes(), original + b" ")
                path.write_bytes(original)

    def test_unknown_incomplete_or_damaged_output_is_not_dispatched(self):
        self.run_tool(self.prepare_args())
        def rewrite_receipt(folder, change):
            receipt = json.loads((folder / "receipt.json").read_text())
            change(receipt)
            write_json(folder / "receipt.json", receipt)
        mutations = {
            "invalid_json": lambda p: (p / "receipt.json").write_bytes(b"not-json"),
            "wrong_schema": lambda p: rewrite_receipt(p, lambda r: r.update(schema="unrelated/1")),
            "missing_output": lambda p: (p / "checkpoint.json").unlink(),
            "extra_file": lambda p: (p / "notes.txt").write_text("unrelated file"),
            "extra_directory": lambda p: (p / "nested").mkdir(),
            "changed_bytes": lambda p: (p / "event.json").write_bytes((p / "event.json").read_bytes() + b" "),
            "invalid_hash": lambda p: rewrite_receipt(p, lambda r: r["files"]["event.json"].update(sha256="invalid")),
            "wrong_size": lambda p: rewrite_receipt(p, lambda r: r["files"]["event.json"].update(bytes=1)),
            "missing_input_binding": lambda p: rewrite_receipt(p, lambda r: r["sources"].pop("session_sha256")),
            "cloud_claim": lambda p: rewrite_receipt(p, lambda r: r.update(cloud_write_performed=True)),
        }
        for name, mutate in mutations.items():
            with self.subTest(case=name):
                destination = self.root / name
                shutil.copytree(self.output, destination)
                mutate(destination)
                before = files_at(destination)
                self.assert_blocked(self.prepare_args(destination))
                self.assertEqual(before, files_at(destination))
        empty = self.root / "empty"
        empty.mkdir()
        self.assert_blocked(self.prepare_args(empty))
        ordinary_file = self.root / "ordinary-file"
        ordinary_file.write_text("existing user data")
        self.assert_blocked(self.prepare_args(ordinary_file))

    def test_output_and_receipt_symlinks_remain_blocked(self):
        self.run_tool(self.prepare_args())
        linked_dir = self.root / "linked-output"
        try:
            linked_dir.symlink_to(self.output, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Host does not permit symlinks")
        self.assert_blocked(self.prepare_args(linked_dir), code="protected_output")
        parent_link = self.root / "linked-parent"
        parent_link.symlink_to(self.root, target_is_directory=True)
        self.assert_blocked(self.prepare_args(parent_link / self.output.name), code="protected_output")
        for name in ("receipt.json", "event.json"):
            with self.subTest(member=name):
                output = self.root / ("member-link-" + name)
                shutil.copytree(self.output, output)
                original = (self.output / name).read_bytes()
                (output / name).unlink()
                (output / name).symlink_to(self.output / name)
                self.assert_blocked(self.prepare_args(output))
                self.assertEqual((self.output / name).read_bytes(), original)

    def test_recognized_outputs_do_not_relax_other_tools_or_protected_roots(self):
        self.run_tool(self.prepare_args())
        self.assert_blocked(["render", str(self.state_path), "--out", str(self.output)], tool="learning_engine")
        self.assert_blocked(["queue-plan", "--out-dir", str(self.output)])
        for key in ("workspace", "source_path"):
            with self.subTest(protected=key):
                original = self.report[key]
                self.report[key] = str(self.root)
                self.assert_blocked(self.prepare_args(), code="protected_output")
                self.report[key] = original


if __name__ == "__main__":
    unittest.main()

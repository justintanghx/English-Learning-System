"""Continuation, integrity and failed-write checks using fictional learners only."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
import learning_archive as archive
import learning_engine as engine


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return archive.raw_hash(path.read_bytes())


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.events = self.root / "events"
        self.events.mkdir()
        self.state = engine.new_state("Fictional learner", "Asia/Shanghai")
        self.state["learner_id"] = "fictional-learner"
        self.state["vendor_extension"] = {"keep": ["all", {"values": 4}]}
        self.checkpoint = self.root / "state.json"
        self.state_hash = write_json(self.checkpoint, self.state)
        self.manifest = {"learner_id": self.state["learner_id"], "schema_version": "1.0",
                         "protocol_version": "1.0.1", "revision": 0,
                         "current_checkpoint": {"file_id": "fictional-checkpoint", "file_sha256": self.state_hash},
                         "last_event_id": None, "extension": {"retained": True}}
        self.manifest_path = self.root / "manifest.json"
        write_json(self.manifest_path, self.manifest)
        self.intent = {"id": "fictional-intent", "learner_id": self.state["learner_id"],
                       "protocol_version": "1.0.1", "kind": "goal_intent_and_routing_completed",
                       "base_revision": 0, "base_checkpoint_sha256": self.state_hash,
                       "occurred_at": "2026-01-01T10:00:00Z", "reserved_goal_id": "fictional-goal",
                       "goal_intent": {"summary": "Read travel notices", "proposed_weights": {"reading": 1},
                                       "session_minutes": 20, "weekly_minutes_range": [60, 100]},
                       "routing_screen": {"reading": {"score": 3, "total": 6}},
                       "next_block": "baseline_language_support_24", "future_extension": {"preserve": True}}
        self.block = {"id": "fictional-language", "learner_id": self.state["learner_id"],
                      "protocol_version": "1.0.1", "kind": "baseline_block_completed", "base_revision": 0,
                      "occurred_at": "2026-01-01T10:30:00Z", "reserved_goal_id": "fictional-goal",
                      "form_id": "fictional-form", "domain": "language_support",
                      "score": {"correct": 12, "total": 24}, "next_block": "baseline_reading_20",
                      "responses": [{"item_id": f"q-{i}", "response": "fictional answer",
                                     "score": int(i < 12), "max_score": 1, "valid": True} for i in range(24)]}
        write_json(self.events / "intent.json", self.intent)
        write_json(self.events / "block.json", self.block)
        form = {"form_id": "fictional-form", "protocol_version": "1.0.1", "reserved_goal_id": "fictional-goal",
                "domain": "language_support", "status": "frozen_for_administration", "items": []}
        form_hash = write_json(self.root / "form.json", form)
        self.index_path = self.root / "evidence-index.json"
        write_json(self.index_path, {"fictional-form": {"path": "form.json", "sha256": form_hash,
                                                       "file_id": "fictional-form-file"}})

    def inspect(self):
        return archive.inspect_archive(self.manifest_path, self.checkpoint, self.events, self.state["learner_id"])

    def restore(self):
        return archive.restore_archive(self.inspect(), forms=archive.checked_index(self.index_path, "form_id"),
                                       allow_legacy_missing_hash=True)

    def test_legacy_diagnostic_resume_preserves_answers_versions_and_extensions(self):
        original = {p: p.read_bytes() for p in self.root.rglob("*.json")}
        state, report = self.restore()
        self.assertEqual(state["status"], "diagnosing")
        self.assertEqual(state["diagnostic"]["next_block"], "baseline_reading_20")
        self.assertEqual(state["diagnostic"]["blocks"][0]["responses"], self.block["responses"])
        self.assertEqual(state["event_history"][1]["event"], self.block)
        self.assertEqual(state["event_history"][0]["event"], self.intent)
        self.assertNotIn("base_checkpoint_sha256", state["event_history"][1]["event"])
        self.assertEqual(state["vendor_extension"], self.state["vendor_extension"])
        self.assertEqual(state["profile"]["weekly_minutes"], None)
        self.assertEqual(state["goal_versions"], [])
        self.assertIsNone(state["active_goal_id"])
        self.assertEqual(state["assessments"], [])
        self.assertEqual((state["schema_version"], state["protocol_version"]), ("1.0", "1.0.1"))
        self.assertEqual(state["sync"]["status"], "pending_sync")
        self.assertTrue(report["warnings"])
        self.assertFalse(report["cloud_write_performed"])
        self.assertFalse(engine.validate(state))
        self.assertEqual(original, {p: p.read_bytes() for p in original})
        page = engine.render_page(state, [engine.metrics(state)])
        self.assertIn("初测进行中", page)
        self.assertIn("12 / 24", page)
        self.assertNotIn("总体目标待设定", page)
        self.assertNotIn("fictional answer", page)

    def test_completed_listening_resumes_combined_block_without_rescoring(self):
        self.intent["next_block"] = "baseline_listening_20"
        self.block.update(id="fictional-listening", domain="listening",
                          score={"correct": 13, "total": 20, "ratio": 0.65},
                          next_block="baseline_speaking_writing_5",
                          responses=[{"item_id": f"listening-{i + 1}", "response": f"fictional response {i + 1}",
                                      "score": int(i < 13), "max_score": 1, "valid": True}
                                     for i in range(20)])
        write_json(self.events / "intent.json", self.intent)
        write_json(self.events / "block.json", self.block)
        form, _ = archive.read_object(self.root / "form.json")
        form["domain"] = "listening"
        form_hash = write_json(self.root / "form.json", form)
        write_json(self.index_path, {"fictional-form": {"path": "form.json", "sha256": form_hash,
                                                       "file_id": "fictional-form-file"}})
        original = {p: p.read_bytes() for p in self.root.rglob("*.json")}

        state, report = self.restore()

        self.assertEqual(state["status"], "diagnosing")
        self.assertEqual(state["diagnostic"]["next_block"], "baseline_speaking_writing_5")
        saved_block = state["diagnostic"]["blocks"][0]
        self.assertEqual(saved_block["responses"], self.block["responses"])
        self.assertEqual(saved_block["score"], self.block["score"])
        self.assertEqual(state["event_history"][1]["event"], self.block)
        self.assertIn("口语与写作初测（3项口语、2项写作）", state["next_actions"][0])
        self.assertIn("下一项未答项目直接接续", state["next_actions"][0])
        self.assertNotIn("已保存的下一项诊断任务", state["next_actions"][0])
        self.assertEqual(state["goal_versions"], [])
        self.assertIsNone(state["active_goal_id"])
        self.assertEqual(state["assessments"], [])
        self.assertEqual((state["schema_version"], state["protocol_version"]), ("1.0", "1.0.1"))
        self.assertEqual(state["sync"]["status"], "pending_sync")
        self.assertFalse(report["cloud_write_performed"])
        self.assertFalse(engine.validate(state))
        self.assertEqual(original, {p: p.read_bytes() for p in original})

    def test_missing_legacy_hash_is_explicit_and_never_fabricated(self):
        with self.assertRaisesRegex(ValueError, "explicit option"):
            archive.restore_archive(self.inspect(), forms=archive.checked_index(self.index_path, "form_id"))

    def test_duplicate_id_same_content_only_applied_once(self):
        write_json(self.events / "intent-copy.json", self.intent)
        state, _ = self.restore()
        self.assertEqual(state["event_ids"].count(self.intent["id"]), 1)
        self.assertEqual(len(state["event_history"]), 2)

    def test_repeated_goal_event_cannot_rewind_completed_test(self):
        repeated = copy.deepcopy(self.intent)
        repeated.update(id="later-intent", occurred_at="2026-01-01T11:00:00Z")
        write_json(self.events / "repeated-intent.json", repeated)
        with self.assertRaisesRegex(ValueError, "cannot rewind"):
            self.restore()

    def test_duplicate_id_with_different_content_stops_before_recovery(self):
        conflict = copy.deepcopy(self.intent)
        conflict["goal_intent"]["summary"] = "Different goal"
        write_json(self.events / "conflict.json", conflict)
        with self.assertRaisesRegex(ValueError, "Conflicting copies"):
            self.inspect()

    def test_new_and_legacy_event_identifiers_must_agree(self):
        self.intent["event_id"] = "different"
        write_json(self.events / "intent.json", self.intent)
        with self.assertRaisesRegex(ValueError, "disagree"):
            self.inspect()

    def test_checkpoint_hash_corruption_refuses_restore(self):
        self.checkpoint.write_bytes(self.checkpoint.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "byte hash"):
            self.inspect()

    def test_wrong_learner_refuses_before_reading_progress(self):
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            archive.inspect_archive(self.manifest_path, self.checkpoint, self.events, "another-learner")
        self.block["learner_id"] = "another-learner"
        write_json(self.events / "block.json", self.block)
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.inspect()

    def test_old_or_future_baseline_is_not_silently_rebased(self):
        self.block["base_revision"] = 10
        write_json(self.events / "block.json", self.block)
        self.assertTrue(self.inspect()["blockers"])
        with self.assertRaisesRegex(ValueError, "base revision"):
            self.restore()

    def test_unknown_event_remains_pending_without_data_loss(self):
        self.block["kind"] = "future_kind"
        write_json(self.events / "block.json", self.block)
        bundle = self.inspect()
        self.assertEqual(bundle["pending_events"][1]["event"], self.block)
        with self.assertRaisesRegex(ValueError, "unsupported event kind"):
            self.restore()

    def test_evidence_form_hash_and_identity_are_verified(self):
        self.root.joinpath("form.json").write_text('{"form_id":"fictional-form"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.restore()

    def test_form_from_different_goal_cannot_backfill_missing_hash(self):
        form, _ = archive.read_object(self.root / "form.json")
        form["reserved_goal_id"] = "different-goal"
        sha = write_json(self.root / "form.json", form)
        write_json(self.index_path, {"fictional-form": {"path": "form.json", "sha256": sha}})
        with self.assertRaisesRegex(ValueError, "goal intent or domain"):
            self.restore()

    def test_successful_publication_replay_is_idempotent(self):
        bundle = self.inspect()
        state, _ = self.restore()
        candidate = self.root / "candidate.json"
        write_json(candidate, state)
        updated = archive.publish_manifest(self.manifest, candidate, file_id="new-checkpoint",
                                            observed_manifest_sha256=bundle["manifest_sha256"])
        self.assertEqual(updated["previous_checkpoint"]["file_id"], "fictional-checkpoint")
        self.assertEqual(updated["extension"], self.manifest["extension"])
        write_json(self.manifest_path, updated)
        second = archive.inspect_archive(self.manifest_path, candidate, self.events, self.state["learner_id"])
        replay, report = archive.restore_archive(second)
        self.assertEqual(replay, state)
        self.assertFalse(report["changed"])
        self.assertEqual(second["pending_events"], [])
        self.block["score"]["correct"] = 24
        write_json(self.events / "block.json", self.block)
        with self.assertRaisesRegex(ValueError, "Applied event content changed"):
            archive.inspect_archive(self.manifest_path, candidate, self.events, self.state["learner_id"])

    def test_publication_rejects_stale_manifest_and_keeps_old_pointer(self):
        state, _ = self.restore()
        candidate = self.root / "candidate.json"
        write_json(candidate, state)
        original = copy.deepcopy(self.manifest)
        with self.assertRaisesRegex(ValueError, "baseline"):
            archive.publish_manifest(self.manifest, candidate, file_id="new", observed_manifest_sha256="f" * 64)
        self.assertEqual(self.manifest, original)

    def test_cli_refuses_overwriting_existing_output(self):
        output = self.root / "output.json"
        output.write_text("preserve me", encoding="utf-8")
        args = [sys.executable, "-B", str(SKILL / "scripts/learning_archive.py"), "restore",
                "--manifest", str(self.manifest_path), "--checkpoint", str(self.checkpoint),
                "--events", str(self.events), "--expected-learner", self.state["learner_id"],
                "--evidence-index", str(self.index_path), "--allow-legacy-missing-hash", "--out", str(output)]
        result = subprocess.run(args, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output.read_text(), "preserve me")
        self.assertEqual(archive.raw_hash(self.checkpoint.read_bytes()), self.state_hash)

    def test_missing_event_directory_and_duplicate_json_key_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "existing directory"):
            archive.inspect_archive(self.manifest_path, self.checkpoint, self.root / "missing", self.state["learner_id"])
        (self.events / "intent.json").write_text('{"id":"a","id":"b"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            self.inspect()

    def test_explicit_delta_preserves_existing_records_and_checks_concurrency(self):
        for p in self.events.glob("*.json"):
            p.unlink()
        delta = {"event_id": "delta", "learner_id": self.state["learner_id"],
                 "protocol_version": "1.0.1", "kind": "checkpoint_delta", "base_revision": 0,
                 "base_checkpoint_sha256": self.state_hash, "occurred_at": "2026-01-01T10:00:00Z",
                 "append": {}, "set_fields": {"next_actions": {"before": self.state["next_actions"], "after": ["Resume saved work"]}}}
        write_json(self.events / "delta.json", delta)
        state, _ = archive.restore_archive(self.inspect())
        self.assertEqual(state["next_actions"], ["Resume saved work"])
        self.assertEqual(state["vendor_extension"], self.state["vendor_extension"])
        delta["set_fields"]["next_actions"]["before"] = ["stale"]
        write_json(self.events / "delta.json", delta)
        with self.assertRaisesRegex(ValueError, "Concurrent or stale"):
            archive.restore_archive(self.inspect())

    def test_profile_update_cannot_erase_nested_extensions(self):
        state = copy.deepcopy(self.state)
        state["profile"]["vendor_extension"] = {"learning_preference": {"keep": "yes"}}
        updated = copy.deepcopy(state["profile"])
        updated["session_minutes"] = 30
        updated["vendor_extension"]["learning_preference"] = {}
        record = {"event": {"append": {}, "set_fields": {"profile": {"before": state["profile"], "after": updated}}}}
        original = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, "Existing field would be lost"):
            archive._delta_event(state, record)
        self.assertEqual(state, original)


if __name__ == "__main__":
    unittest.main()

"""Voice handoff invariants using fictional transcripts and archives only."""
import copy
import hashlib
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
sys.path.insert(0, str(ROOT / "tests"))
sys.dont_write_bytecode = True
import voice_bridge as voice
import learning_archive as archive
import learning_engine as engine
import curriculum_runtime as curriculum
from test_curriculum_runtime import fictional_state


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def probe(mode="live_tool"):
    checks = {k: {"status": "unknown"} for k in voice.PROBE_CHECKS}
    selected = voice.DIRECT_CHECKS if mode == "live_tool" else ("context_handoff", "transcript_return") if mode == "deferred_reconcile" else ()
    for key in selected:
        checks[key] = {"status": "verified", "evidence_ref": "fictional-probe/" + key}
    return {"host": "Fictional host", "context_ref": "fictional-chat", "checked_at": "2026-01-02T09:00:00Z", "checks": checks}


def result_for(capsule):
    return {"contract_version": "1.0", "session_id": capsule["session_id"], "chunk_id": "chunk-one",
            "capsule_sha256": capsule["capsule_sha256"], "learner_id": capsule["learner_id"],
            "plan_id": capsule["plan_id"], "lesson_id": capsule["lesson_id"],
            "started_at": "2026-01-02T09:01:00Z", "ended_at": "2026-01-02T09:03:00Z",
            "actual_minutes": 2, "status": "interrupted", "resume_activity_id": capsule["activity_id"],
            "turns": [
                {"id": "turn-one", "role": "teacher", "occurred_at": "2026-01-02T09:01:05Z",
                 "text": "Which action is required?",
                 "source": {"kind": "transcript", "evidence_ref": "fictional-transcript/turn-one", "audio_observed": False, "transcript_verbatim": False}},
                {"id": "turn-two", "role": "learner", "occurred_at": "2026-01-02T09:02:00Z",
                 "text": "Please confirm that the meeting starts at ten.",
                 "source": {"kind": "transcript", "evidence_ref": "fictional-transcript/turn-two", "audio_observed": False, "transcript_verbatim": False}}
            ]}


class VoiceBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = fictional_state()
        self.checkpoint = self.root / "checkpoint.json"
        self.hash = write_json(self.checkpoint, self.state)
        self.capsule = voice.prepare(self.state, self.hash, probe(), session_id="fictional-voice", lesson_id="lesson-one", activity_id="act-output", created_at="2026-01-02T09:00:30Z")
        self.result = result_for(self.capsule)

    def reconcile(self, state=None, capsule=None, result=None, checkpoint_hash=None):
        return voice.reconcile(state or self.state, checkpoint_hash or self.hash, capsule or self.capsule, result or self.result)

    def restore(self, event):
        events = self.root / "events"
        events.mkdir(exist_ok=True)
        write_json(events / "voice.json", event)
        manifest = {"learner_id": self.state["learner_id"], "schema_version": "1.0", "protocol_version": "1.0.1",
                    "revision": self.state["revision"], "last_event_id": None,
                    "current_checkpoint": {"file_id": "fictional-checkpoint", "file_sha256": self.hash}}
        write_json(self.root / "manifest.json", manifest)
        bundle = archive.inspect_archive(self.root / "manifest.json", self.checkpoint, events, self.state["learner_id"])
        return archive.restore_archive(bundle)

    def test_capability_route_uses_receipts_not_host_brand(self):
        for expected in ("live_tool", "deferred_reconcile", "blocked"):
            p = probe(expected)
            p["host"] = "Any product name"
            self.assertEqual(expected, voice.capability_mode(p))
        p = probe()
        p["checks"]["code_execution"].pop("evidence_ref")
        with self.assertRaisesRegex(ValueError, "evidence"):
            voice.capability_mode(p)

    def test_unknown_route_can_be_prepared_but_cannot_claim_reconciliation(self):
        capsule = voice.prepare(self.state, self.hash, probe("blocked"), session_id="blocked-voice", lesson_id="lesson-one", activity_id="act-output", created_at="2026-01-02T09:00:30Z")
        self.assertEqual(capsule["mode"], "blocked")
        with self.assertRaisesRegex(ValueError, "No verified"):
            self.reconcile(capsule=capsule, result=result_for(capsule))

    def test_direct_and_deferred_share_same_archive_contract(self):
        for mode in ("live_tool", "deferred_reconcile"):
            capsule = voice.prepare(self.state, self.hash, probe(mode), session_id="voice-" + mode, lesson_id="lesson-one", activity_id="act-output", created_at="2026-01-02T09:00:30Z")
            event, summary = self.reconcile(capsule=capsule, result=result_for(capsule))
            self.assertEqual(event["kind"], "checkpoint_delta")
            self.assertEqual(set(event["append"]), {"voice_sessions", "sessions", "lesson_events"})
            self.assertEqual(summary["status"], "pending_sync")
            self.assertFalse(summary["cloud_write_performed"])
            self.assertFalse(summary["lesson_completed"])

    def test_archive_end_to_end_preserves_evidence_and_no_automatic_mastery(self):
        old_bytes = self.checkpoint.read_bytes()
        original = copy.deepcopy(self.state)
        event, _ = self.reconcile()
        restored, report = self.restore(event)
        self.assertEqual(self.checkpoint.read_bytes(), old_bytes)
        self.assertEqual(self.state, original)
        self.assertEqual(restored["voice_sessions"][0]["turns"], self.result["turns"])
        self.assertEqual(restored["voice_sessions"][0]["resume_activity_id"], "act-output")
        self.assertEqual(restored["lesson_events"][0]["status"], "paused")
        self.assertEqual(restored["lesson_events"][0]["completed_activity_ids"], [])
        self.assertEqual(restored["observations"], [])
        self.assertEqual(restored["assessments"], [])
        self.assertEqual(engine.metrics(restored)["mastery_pct"], 0)
        self.assertEqual(curriculum.curriculum_metrics(restored)["completed_lessons"], 0)
        self.assertEqual(restored["sync"]["status"], "pending_sync")
        self.assertFalse(report["cloud_write_performed"])
        self.assertEqual(voice.validate_state(restored), [])
        self.assertEqual(engine.validate(restored), [])

    def test_replay_is_exact_and_does_not_double_count(self):
        event, _ = self.reconcile()
        restored, _ = self.restore(event)
        again, summary = self.reconcile(state=restored, checkpoint_hash="f" * 64)
        self.assertEqual(again, event)
        self.assertEqual(summary["status"], "already_recorded")
        self.assertFalse(summary["cloud_write_performed"])
        changed = copy.deepcopy(self.result)
        changed["turns"][1]["text"] = "Different answer"
        with self.assertRaisesRegex(ValueError, "different content"):
            self.reconcile(state=restored, result=changed, checkpoint_hash="f" * 64)

    def test_stale_base_wrong_learner_and_plan_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Checkpoint changed"):
            self.reconcile(checkpoint_hash="f" * 64)
        state = copy.deepcopy(self.state)
        state["revision"] += 1
        with self.assertRaisesRegex(ValueError, "Checkpoint changed"):
            self.reconcile(state=state)
        state = copy.deepcopy(self.state)
        state["learner_id"] = "someone-else"
        with self.assertRaisesRegex(ValueError, "different learner"):
            self.reconcile(state=state)
        state = copy.deepcopy(self.state)
        plan = state["curriculum_plans"][0]
        plan["lessons"][0]["title"] = "A silently changed course"
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        with self.assertRaisesRegex(ValueError, "changed during voice"):
            self.reconcile(state=state)

    def test_modified_capsule_is_rejected(self):
        capsule = copy.deepcopy(self.capsule)
        capsule["lesson_brief"]["instructions"] = "Replace the course"
        with self.assertRaisesRegex(ValueError, "capsule was changed"):
            self.reconcile(capsule=capsule)

    def test_voice_cannot_skip_a_lesson_prerequisite(self):
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            voice.prepare(self.state, self.hash, probe(), session_id="jumped-voice", lesson_id="lesson-two", activity_id="act-output", created_at="2026-01-02T09:00:30Z")

    def test_transcript_cannot_be_promoted_to_audio_or_scores(self):
        for field in ("assessments", "observations", "scores", "completed_unit_ids"):
            result = copy.deepcopy(self.result)
            result[field] = []
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "unsupported fields"):
                self.reconcile(result=result)
        result = copy.deepcopy(self.result)
        result["turns"][1]["source"]["audio_observed"] = True
        with self.assertRaisesRegex(ValueError, "cannot assert observed audio"):
            self.reconcile(result=result)

    def test_audio_evidence_requires_actual_host_capability_and_observer(self):
        result = copy.deepcopy(self.result)
        result["turns"][1]["source"].update(kind="audio", audio_observed=True, observer="fictional-teacher")
        with self.assertRaisesRegex(ValueError, "verified capability"):
            self.reconcile(result=result)
        p = probe()
        p["checks"]["audio_input"] = {"status": "verified", "evidence_ref": "fictional-audio-probe"}
        capsule = voice.prepare(self.state, self.hash, p, session_id="audio-voice", lesson_id="lesson-one", activity_id="act-output", created_at="2026-01-02T09:00:30Z")
        result = result_for(capsule)
        result["turns"][1]["source"].update(kind="audio", audio_observed=True, observer="fictional-teacher")
        event, summary = self.reconcile(capsule=capsule, result=result)
        self.assertFalse(summary["formal_scores_created"])
        self.assertNotIn("assessments", event["append"])
        self.assertNotIn("observations", event["append"])

    def test_invalid_turn_times_minutes_duplicates_and_cursor_rejected(self):
        mutations = [lambda r: r.update(actual_minutes=3), lambda r: r.update(actual_minutes=True),
                     lambda r: r["turns"][1].update(occurred_at="2026-01-02T08:00:00Z"),
                     lambda r: r["turns"][1].update(id="turn-one"),
                     lambda r: r.update(resume_activity_id="outside-lesson"),
                     lambda r: r.update(status="lesson_completed")]
        for mutate in mutations:
            result = copy.deepcopy(self.result)
            mutate(result)
            with self.assertRaises(ValueError):
                self.reconcile(result=result)

    def test_new_chunk_cannot_repeat_turns_or_overlap_time(self):
        event, _ = self.reconcile()
        restored, _ = self.restore(event)
        new_hash = write_json(self.root / "next.json", restored)
        capsule = voice.prepare(restored, new_hash, probe(), session_id="fictional-voice", lesson_id="lesson-one", activity_id="act-output", created_at="2026-01-02T09:00:30Z")
        result = result_for(capsule)
        result["chunk_id"] = "chunk-two"
        with self.assertRaisesRegex(ValueError, "repeats a saved turn"):
            self.reconcile(state=restored, capsule=capsule, result=result, checkpoint_hash=new_hash)
        for turn in result["turns"]:
            turn["id"] += "-new"
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.reconcile(state=restored, capsule=capsule, result=result, checkpoint_hash=new_hash)

    def test_concurrent_same_base_overlapping_chunks_are_rejected_after_merge(self):
        first, _ = self.reconcile()
        second_result = copy.deepcopy(self.result)
        second_result["chunk_id"] = "concurrent-chunk"
        for turn in second_result["turns"]:
            turn["id"] += "-concurrent"
            turn["source"]["evidence_ref"] += "-concurrent"
        # Both separately reconcile against the same old checkpoint. Neither sees
        # the other's pending event, so the archive's merged-state gate is required.
        second, _ = self.reconcile(result=second_result)
        self.restore(first)
        second_path = self.root / "events" / "concurrent.json"
        write_json(second_path, second)
        originals = {p: p.read_bytes() for p in (self.checkpoint, second_path, self.root / "events" / "voice.json")}
        bundle = archive.inspect_archive(self.root / "manifest.json", self.checkpoint, self.root / "events", self.state["learner_id"])
        self.assertEqual(bundle["blockers"], [])
        self.assertEqual(len(bundle["pending_events"]), 2)
        with self.assertRaisesRegex(ValueError, "overlap in the merged session"):
            archive.restore_archive(bundle)
        self.assertEqual(originals, {p: p.read_bytes() for p in originals})

    def test_concurrent_same_base_adjacent_chunks_keep_correct_minutes(self):
        first, _ = self.reconcile()
        second_result = copy.deepcopy(self.result)
        second_result.update(chunk_id="later-chunk", started_at="2026-01-02T09:03:00Z", ended_at="2026-01-02T09:05:00Z")
        for i, turn in enumerate(second_result["turns"]):
            turn["id"] += "-later"
            turn["source"]["evidence_ref"] += "-later"
            turn["occurred_at"] = ("2026-01-02T09:03:05Z", "2026-01-02T09:04:00Z")[i]
        second, _ = self.reconcile(result=second_result)
        self.restore(first)
        write_json(self.root / "events" / "later.json", second)
        bundle = archive.inspect_archive(self.root / "manifest.json", self.checkpoint, self.root / "events", self.state["learner_id"])
        restored, _ = archive.restore_archive(bundle)
        self.assertEqual(engine.validate(restored), [])
        self.assertEqual(len(restored["voice_sessions"]), 2)
        self.assertEqual(curriculum.curriculum_metrics(restored)["actual_minutes"], 4)
        self.assertEqual(curriculum.curriculum_metrics(restored)["completed_lessons"], 0)

    def test_merged_session_keeps_lesson_binding_and_ordered_checkpoint_history(self):
        first, _ = self.reconcile()
        second_result = copy.deepcopy(self.result)
        second_result.update(chunk_id="different-chunk", started_at="2026-01-02T09:03:00Z", ended_at="2026-01-02T09:05:00Z")
        for i, turn in enumerate(second_result["turns"]):
            turn["id"] += "-different"
            turn["occurred_at"] = ("2026-01-02T09:03:05Z", "2026-01-02T09:04:00Z")[i]
        second, _ = self.reconcile(result=second_result)
        original = copy.deepcopy(self.state)
        original["revision"] = 1
        original["voice_sessions"] = first["append"]["voice_sessions"] + second["append"]["voice_sessions"]
        self.assertEqual(voice.validate_state(original), [])
        changed = copy.deepcopy(original)
        changed["voice_sessions"][1]["lesson_id"] = "lesson-two"
        self.assertTrue(any("bindings differ" in e for e in voice.validate_state(changed)))
        changed = copy.deepcopy(original)
        changed["voice_sessions"][1]["base_checkpoint_sha256"] = "f" * 64
        self.assertTrue(any("same base revision hash" in e for e in voice.validate_state(changed)))
        changed = copy.deepcopy(original)
        changed["voice_sessions"][0]["base_revision"] = 1
        self.assertTrue(any("revisions regress" in e for e in voice.validate_state(changed)))
        advanced = copy.deepcopy(original)
        advanced["voice_sessions"][1]["base_revision"] = 1
        advanced["voice_sessions"][1]["base_checkpoint_sha256"] = "f" * 64
        self.assertEqual(voice.validate_state(advanced), [])

    def test_diagnostic_voice_retains_pending_baseline_without_invented_course(self):
        state = engine.new_state("Fictional diagnostic learner", "UTC")
        state["status"] = "diagnosing"
        state["diagnostic"] = {"reserved_goal_id": "fictional-reserved", "next_block": "baseline_speaking_3"}
        h = write_json(self.root / "diagnostic.json", state)
        capsule = voice.prepare(state, h, probe("deferred_reconcile"), session_id="diagnostic-voice", activity_id="BS-S01", created_at="2026-01-02T09:00:30Z")
        event, _ = voice.reconcile(state, h, capsule, result_for(capsule))
        self.assertEqual(set(event["append"]), {"voice_sessions"})
        self.assertEqual(event["set_fields"], {})
        self.assertEqual(state["diagnostic"]["next_block"], "baseline_speaking_3")
        state["voice_sessions"] = event["append"]["voice_sessions"]
        self.assertEqual(voice.validate_state(state), [])

    def test_validator_rejects_lost_audio_provenance_and_invalid_source(self):
        event, _ = self.reconcile()
        state = copy.deepcopy(self.state)
        state["voice_sessions"] = event["append"]["voice_sessions"]
        state["voice_sessions"][0]["turns"][0]["source"].update(kind="audio", audio_observed=True)
        self.assertTrue(voice.validate_state(state))
        self.assertEqual(voice.validate_state(engine.new_state()), [])

    def test_cli_creates_new_event_and_refuses_to_overwrite_input(self):
        write_json(self.root / "capsule.json", self.capsule)
        write_json(self.root / "result.json", self.result)
        command = [sys.executable, "-B", str(SKILL / "scripts/voice_bridge.py"), "reconcile", str(self.checkpoint),
                   "--capsule", str(self.root / "capsule.json"), "--result", str(self.root / "result.json"), "--out"]
        old_bytes = self.checkpoint.read_bytes()
        failed = subprocess.run(command + [str(self.checkpoint)], text=True, capture_output=True)
        self.assertEqual(failed.returncode, 2)
        self.assertEqual(self.checkpoint.read_bytes(), old_bytes)
        succeeded = subprocess.run(command + [str(self.root / "event.json")], text=True, capture_output=True)
        self.assertEqual(succeeded.returncode, 0, succeeded.stderr + succeeded.stdout)
        report = json.loads(succeeded.stdout)
        self.assertEqual(report["status"], "pending_sync")
        self.assertNotIn("Please confirm", succeeded.stdout)
        duplicate = subprocess.run(command + [str(self.root / "event.json")], text=True, capture_output=True)
        self.assertEqual(duplicate.returncode, 2)


if __name__ == "__main__":
    unittest.main()

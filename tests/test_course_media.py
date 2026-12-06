"""Actual generic production, dependency-free restoration and honest blockers."""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
import course_media as media
import teaching_design


def lesson(identity="GARDEN", *, narration=None):
    if identity == "GARDEN":
        title = "Explain a community garden watering sequence"
        source = "Water the seedlings before you move the trays. Keep the gate open until the delivery arrives."
        form, meaning = "before / until", "Before orders actions. Until marks the end of a continuing state."
        model = "First, water the seedlings. Then move the trays. Leave the gate open while waiting for the delivery."
        guided, answer = "Close the shed after counting the tools. What happens first?", "Count the tools first."
    else:
        title = "Explain access conditions for an archive exhibition"
        source = "You may photograph the display if you turn off the flash. Visitors must leave bags in the locker."
        form, meaning = "may / must / if", "May gives permission. Must states a rule. If introduces a condition."
        model = "Photography is permitted with the flash off. Bags must stay in the locker."
        guided, answer = "You may read the letter if you wear gloves. What is the condition?", "You must wear gloves."
    value = {"schema": teaching_design.LESSON_SCHEMA, "purpose": "teaching", "id": "LESSON-" + identity,
        "goal_id": "NEW-GOAL-" + identity, "course_id": "NEW-COURSE-" + identity, "node_id": "NODE-" + identity,
        "title": title, "objective": "Explain the stated sequence or condition accurately in English.",
        "why_this_lesson": "The learner needs to connect each instruction to its own condition before applying it.",
        "outcome_ids": ["OUT-" + identity], "input": {"content": source, "source_note": "Original fictional English instruction."},
        "language_points": [{"form": form, "meaning": meaning, "example": source, "usage_note": "Keep the condition with the action it limits."}],
        "explanation": meaning + " Identify the action first, then locate the phrase that limits when or how it happens. 中文帮助保留在书面讲解中。",
        "worked_model": {"answer": model, "reasoning_steps": ["Identify each action.", "Attach its time or condition.", "Restate it without adding new facts."]},
        "activities": [
            {"id": "GUIDED-" + identity, "kind": "guided", "prompt": guided, "support": "Find the action linked to the condition.",
             "acceptable_answer": answer, "rationale": "The condition determines which action comes first or is permitted.",
             "repair_prompt": "Read the condition and restate its action.", "success_checks": ["Keep the stated action and condition."], "requires_audio": True},
            {"id": "TRANSFER-" + identity, "kind": "independent", "prompt": "Restate both instructions from the original input.",
             "acceptable_answer": model, "rationale": "The answer preserves both original instructions.", "repair_prompt": "Check which condition limits each action.",
             "success_checks": ["Preserve both instructions without inventing restrictions."]}],
        "review_prompt": "Explain a new instruction with a different condition tomorrow.", "media": [],
        "media_rights": "original", "media_attribution": "Original independent fictional course-media test material."}
    if narration is not None:
        value["media_narration"] = narration
    return value


def checkpoint():
    return {"id": "CHECKPOINT-NEW-ARCHIVE", "course_id": "NEW-COURSE-ARCHIVE", "goal_id": "NEW-GOAL-ARCHIVE", "node_id": "EXAM-ARCHIVE",
            "tasks": [{"id": "LISTEN-ARCHIVE", "domain": "listening", "input": {"media_ids": ["ARCHIVE-STIMULUS-01"]},
                       "answer_key": "PRIVATE-ANSWER-KEY-MARKER", "explanation": "PRIVATE-EXPLANATION-MARKER",
                       "stimulus_specs": [{"id": "ARCHIVE-STIMULUS-01", "purpose": "assessment", "language": "en",
                         "narration": "The archive closes at five. Please leave your bag in the locker before entering.",
                         "rights": "original", "transcript_hidden_during_attempt": True}]}], "media": []}


class CourseMediaRequestTests(unittest.TestCase):
    def test_arbitrary_goals_use_actual_authored_sections_and_keep_chinese_written(self):
        first, second = media.lesson_request(lesson()), media.lesson_request(lesson("ARCHIVE"))
        self.assertNotEqual(first["request_sha256"], second["request_sha256"])
        narration = " ".join(s["narration"] for s in first["specification"]["scenes"])
        for text in ("Water the seedlings", "Before orders actions", "First, water the seedlings"):
            self.assertIn(text, narration)
        self.assertNotIn("中文", narration)
        self.assertIn("中文", first["written_support"]["explanation"])
        self.assertEqual(first["binding"]["goal_id"], "NEW-GOAL-GARDEN")

    def test_no_adaptation_rights_is_a_blocker(self):
        value = lesson(); value.pop("media_rights")
        with self.assertRaisesRegex(ValueError, "rights"):
            media.lesson_request(value)

    def test_authored_narration_is_preserved_and_chinese_is_not_sent_to_flite(self):
        request = media.lesson_request(lesson(narration="Keep the gate open until the delivery arrives."))
        self.assertEqual(request["narration_source"], "authored_media_narration")
        self.assertEqual(request["specification"]["scenes"][0]["narration"], "Keep the gate open until the delivery arrives.")
        with self.assertRaisesRegex(ValueError, "English"):
            media.lesson_request(lesson(narration="这是需要中文语音的课文。"))

    def test_request_mutation_cannot_reuse_a_sealed_cache_key(self):
        request = media.lesson_request(lesson()); request["specification"]["scenes"][0]["narration"] += " Changed."
        with self.assertRaisesRegex(ValueError, "content changed"):
            media.validate_request(request)

    def test_missing_engine_returns_exact_host_work_order_without_success_files(self):
        value = lesson(); before = copy.deepcopy(value)
        with tempfile.TemporaryDirectory() as td:
            result = media.prepare_lesson(value, Path(td) / "cache", engine="none")
            self.assertEqual(result["status"], "pending")
            self.assertEqual(result["media"], [])
            self.assertFalse((Path(td) / "cache").exists())
            order = result["work_order"]
            self.assertEqual(order["request"]["source_packet_sha256"], media.digest(value))
            repeated = media.handle_work_order(order, Path(td) / "cache", engine="none")
            self.assertEqual(repeated["status"], "pending")
        self.assertEqual(value, before)

    def test_assessment_request_excludes_keys_explanations_and_teaching_subtitles(self):
        packet = checkpoint(); spec = packet["tasks"][0]["stimulus_specs"][0]
        request = media.stimulus_request(packet, spec)
        encoded = json.dumps(request)
        self.assertNotIn("PRIVATE-ANSWER", encoded)
        self.assertNotIn("PRIVATE-EXPLANATION", encoded)
        self.assertEqual(request["required_streams"], ["audio"])
        self.assertEqual(request["transcript_visibility"], "teacher_only")
        self.assertNotEqual(request["request_sha256"], media.lesson_request(lesson())["request_sha256"])

    def test_listening_without_stimulus_and_wrong_purpose_are_blocked(self):
        packet = checkpoint(); packet["tasks"][0]["stimulus_specs"] = []
        with self.assertRaisesRegex(ValueError, "stimulus"):
            media.prepare_checkpoint(packet, "/nonexistent/media-cache", engine="none")
        packet = checkpoint(); spec = packet["tasks"][0]["stimulus_specs"][0]; spec["purpose"] = "teaching"
        with self.assertRaisesRegex(ValueError, "assessment"):
            media.stimulus_request(packet, spec)

    def test_same_authored_media_reuses_content_across_distinct_packet_bindings(self):
        first = lesson(); second = copy.deepcopy(first)
        second.update(id="OTHER-LESSON", goal_id="OTHER-GOAL", course_id="OTHER-COURSE")
        one, two = media.lesson_request(first), media.lesson_request(second)
        self.assertEqual(one["request_sha256"], two["request_sha256"])
        self.assertNotEqual(one["source_packet_sha256"], two["source_packet_sha256"])
        self.assertNotEqual(one["binding"], two["binding"])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "actual production requires FFmpeg/Flite; portable validation is separately dependency free")
class CourseMediaActualBytesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cap = media.teaching_media.capabilities()
        if not all(cap.get(k) for k in ("flite", "drawtext", "libx264")):
            raise unittest.SkipTest("required optional synthesis filters unavailable")
        cls.temporary = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temporary.name)
        cls.cache = cls.root / "cache"
        cls.lessons = [lesson(narration="Water the seedlings before moving the trays. Keep the gate open until the delivery arrives."),
                       lesson("ARCHIVE", narration="You may photograph the display if the flash is off. Leave your bags in the locker.")]
        cls.payload = {"examples": [{"id": "arbitrary-garden", "lessons": [cls.lessons[0]], "checkpoint_forms": []},
                                    {"id": "arbitrary-archive", "lessons": [cls.lessons[1]], "checkpoint_forms": [checkpoint()]}]}
        cls.manifest = media.prepare_bundle(cls.payload, cls.cache)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_two_nonbundled_goal_batches_have_different_real_audio_video_and_captions(self):
        self.assertEqual(self.manifest["status"], "ready")
        self.assertEqual(self.manifest["counts"], {"lessons": 2, "checkpoints": 1})
        hashes = set()
        for row in self.manifest["examples"]:
            result = row["lessons"][0]
            self.assertEqual(teaching_design.validate_lesson(result["packet"]), [])
            self.assertTrue(result["verification"]["live_codec_decode"])
            for entry in result["media"]:
                verified = media.verify_media_entry(entry, self.cache)
                self.assertTrue(verified["audible_pcm"])
                self.assertGreater(verified["pcm_peak"], 8)
                self.assertFalse(verified["learner_playback_confirmed"])
            hashes.add(result["media"][0]["sha256"])
        self.assertEqual(len(hashes), 2)
        self.assertEqual(self.payload["examples"][0]["lessons"][0]["media"], [])

    def test_portable_roundtrip_without_any_synthesis_or_decode_executable(self):
        with tempfile.TemporaryDirectory() as td:
            archive, restored = Path(td) / "all-media.zip", Path(td) / "restored"
            exported = media.export_bundle(self.manifest, self.cache, archive)
            with mock.patch.object(media.shutil, "which", return_value=None), mock.patch.object(media.teaching_media, "capabilities", side_effect=AssertionError("unexpected synthesis")):
                imported = media.import_bundle(archive, restored)
                reused = media.prepare_lesson(self.lessons[0], restored, engine="none")
            self.assertEqual(exported["objects"], 3)
            self.assertFalse(imported["external_engine_used"])
            self.assertEqual(reused["action"], "reused")
            self.assertEqual(reused["media"], self.manifest["examples"][0]["lessons"][0]["media"])
            self.assertFalse(reused["verification"]["live_codec_decode"])
            for path in self.cache.glob("objects/*/*"):
                self.assertEqual(path.read_bytes(), (restored / path.relative_to(self.cache)).read_bytes())

    def test_assessment_has_exact_original_id_and_only_audio_no_learner_captions(self):
        result = self.manifest["examples"][1]["checkpoints"][0]
        self.assertEqual(result["packet"]["media"][0]["id"], "ARCHIVE-STIMULUS-01")
        stimulus = result["results"][0]
        obj = self.cache / "objects" / stimulus["request_sha256"]
        self.assertEqual({p.name for p in obj.iterdir()}, {"stimulus.wav", "media-receipt.json"})
        self.assertNotIn("PRIVATE-ANSWER", (obj / "media-receipt.json").read_text())
        self.assertTrue(stimulus["media"][0]["transcript_hidden_during_attempt"])
        self.assertFalse(result["learner_view_contains_transcript"])

    def test_corrupt_real_bytes_and_forged_metadata_are_rejected(self):
        result = self.manifest["examples"][0]["lessons"][0]
        altered = copy.deepcopy(result["media"][0]); altered["duration_seconds"] += 20
        with self.assertRaisesRegex(ValueError, "duration"):
            media.verify_media_entry(altered, self.cache)
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "copy"; shutil.copytree(self.cache, target)
            path = target / result["media"][0]["source"]["path"]
            raw = bytearray(path.read_bytes()); raw[-16] ^= 1; path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                media.prepare_lesson(self.lessons[0], target, engine="none")

    def test_unsafe_or_rebound_archive_is_rejected_before_publication(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "unsafe.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("course-media.json", json.dumps(self.manifest)); z.writestr("../escape", b"bad")
            with self.assertRaisesRegex(ValueError, "unsafe"):
                media.import_bundle(archive, Path(td) / "restored")
            self.assertFalse((Path(td) / "restored").exists())
            altered = copy.deepcopy(self.manifest)
            altered["examples"][0]["lessons"][0]["media"][0]["id"] = "OTHER-LESSON"
            with self.assertRaisesRegex(ValueError, "another"):
                media.export_bundle(altered, self.cache, Path(td) / "rebound.zip")

    def test_host_adapter_requires_actual_bytes_exact_request_and_review(self):
        request = media.lesson_request(self.lessons[0]); original = self.cache / "objects" / request["request_sha256"]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); produced = root / "host"; produced.mkdir()
            (produced / "request.json").write_text(json.dumps(request))
            with self.assertRaisesRegex(ValueError, "actual media"):
                media.accept_host_media(request, produced, root / "target", producer="fixture host", evidence_ref="fixture:observed-output", narration_matches_request=True)
            for name in ("lesson.mp4", "narration.wav", "captions-en.vtt"):
                shutil.copyfile(original / name, produced / name)
            with self.assertRaisesRegex(ValueError, "review"):
                media.accept_host_media(request, produced, root / "target", producer="fixture host", evidence_ref="", narration_matches_request=False)
            captions = (produced / "captions-en.vtt").read_text()
            (produced / "captions-en.vtt").write_text(captions.replace("Water the seedlings", "Open the museum"))
            with self.assertRaisesRegex(ValueError, "captions"):
                media.accept_host_media(request, produced, root / "target", producer="fixture host", evidence_ref="fixture:copy", narration_matches_request=True)
            (produced / "captions-en.vtt").write_text(captions)
            accepted = media.accept_host_media(request, produced, root / "target", producer="fixture host", evidence_ref="fixture:verified-copy-of-produced-bytes", narration_matches_request=True)
            self.assertEqual(accepted["action"], "accepted_host_bytes")
            self.assertFalse(accepted["learner_playback_confirmed"])

    def test_silent_host_audio_cannot_pass_as_completed_stimulus(self):
        packet = checkpoint(); request = media.stimulus_request(packet, packet["tasks"][0]["stimulus_specs"][0])
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); produced = root / "host"; produced.mkdir()
            (produced / "request.json").write_text(json.dumps(request))
            with wave.open(str(produced / "stimulus.wav"), "wb") as wav:
                wav.setparams((1, 2, 24000, 0, "NONE", "not compressed")); wav.writeframes(b"\0\0" * 24000)
            with self.assertRaisesRegex(ValueError, "silent"):
                media.accept_host_media(request, produced, root / "target", producer="fixture host", evidence_ref="fixture:copy", narration_matches_request=True)

    def test_work_order_has_exact_lesson_binding_but_does_not_fabricate_quality_review(self):
        order = {"kind": "produce_media", "context": {"lesson": self.lessons[0]}}
        result = media.handle_work_order(order, self.cache, engine="none")
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["payload"]["lesson_id"], self.lessons[0]["id"])
        self.assertEqual(result["order_sha256"], media.digest(order))
        self.assertTrue(result["review_required"])
        self.assertNotIn("review", result)


if __name__ == "__main__":
    unittest.main()

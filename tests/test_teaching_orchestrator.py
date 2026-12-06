"""Focused integrity checks for host-operated teaching, with fictional data.

The separate lifecycle acceptance suite exercises independent whole goals.
These checks cover intake, full production manifests, private exam views,
portable media content binding and explicit adaptation authority.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
sys.dont_write_bytecode = True
import course_enrollment
import course_media
import adaptive_learning
import education_platform
import goal_assessment
import learning_engine
import teaching_design
import teaching_media
import teaching_orchestrator as teacher


def base_hash(state):
    return hashlib.sha256(teacher.checkpoint_bytes(state)).hexdigest()


def time_after(state, seconds=1):
    return (datetime.fromisoformat(state["updated_at"].replace("Z", "+00:00")) + timedelta(seconds=seconds)).isoformat()


def seed(name="office"):
    examples = json.loads((SKILL / "assets/teaching-lifecycle.example.json").read_text(encoding="utf-8"))["examples"]
    example = copy.deepcopy(next(e for e in examples if e["id"] == name))
    state, spec = example["state"], example["spec"]
    state["goal_assessment_plans"] = [copy.deepcopy(spec["assessment_plan"])]
    state["goal_assessment_attempts"] = copy.deepcopy(spec["assessment_attempts"])
    return state, example


def envelope(order, payload, at):
    return {"schema": teacher.RESULT_SCHEMA, "work_order_id": order["id"], "work_order_sha256": teacher.digest(order),
            **{k: order[k] for k in ("learner_id", "goal_id", "course_id", "node_id")},
            "occurred_at": at, "payload": payload,
            "review": {"reviewer": "fictional-integrity-reviewer", "evidence_ref": "fictional-content-review:" + order["id"],
                       "payload_sha256": teacher.digest(payload), "checks": {k: True for k in teacher.QUALITY_CHECKS}}}


def staged_course(name="office"):
    state, example = seed(name)
    order = teacher.build(state)["work_orders"][0]
    course = copy.deepcopy(example["spec"]["course"])
    course["status"] = "draft"
    course.pop("acceptance", None)
    payload = {"course": course, "native_goal": example["spec"]["goal"], "curriculum_id": example["spec"]["curriculum_id"]}
    result = envelope(order, payload, time_after(state))
    return teacher.apply_delta(state, teacher.consume_result(state, order, result, base_hash(state))), example


class IntakeAndProductionTests(unittest.TestCase):
    def test_two_fresh_learners_record_their_own_goals_and_available_time(self):
        for index, statement in enumerate(("Read museum descriptions to discuss an exhibition.", "Write clear invitations for a neighborhood choir.")):
            state = learning_engine.new_state("Fictional intake " + str(index), "UTC")
            state.update(learner_id="fictional-intake-" + str(index), updated_at="2026-12-06T01:00:00+00:00")
            raw = {"type": "goal_request", "learner_id": state["learner_id"], "goal_id": "goal-intake-" + str(index),
                   "text": statement, "evidence_ref": "fictional-intake-message:" + str(index), "occurred_at": time_after(state)}
            state = teacher.apply_delta(state, teacher.consume_input(state, raw, base_hash(state)))
            self.assertEqual("author_assessment_plan", teacher.next_step(state)["action"])
            self.assertEqual(statement, state["diagnostic"]["goal_intent"]["summary"])
            preference = {"type": "time_constraint", "learner_id": state["learner_id"], "goal_id": raw["goal_id"],
                          "session_minutes": 15, "weekly_minutes": 60, "evidence_ref": "fictional-time-message:" + str(index), "occurred_at": time_after(state)}
            state = teacher.apply_delta(state, teacher.consume_input(state, preference, base_hash(state)))
            self.assertEqual(15, state["profile"]["session_minutes"])
            self.assertFalse(state.get("goal_assessment_attempts"))
            self.assertFalse(state.get("planning_forecasts"))
            self.assertEqual([], learning_engine.validate(state))

    def test_full_manifest_requires_every_lesson_and_every_later_checkpoint(self):
        for name in ("travel", "office", "academic"):
            state, example = staged_course(name)
            manifest = teacher.build(state)
            nodes = example["spec"]["course"]["nodes"]
            self.assertFalse(manifest["ready"])
            self.assertEqual({n["id"] for n in nodes}, {r["node_id"] for r in manifest["coverage"]})
            self.assertEqual(len(nodes), len(manifest["work_orders"]))
            self.assertEqual(3, sum(o["kind"] == "author_lesson" for o in manifest["work_orders"]))
            self.assertTrue(any("FINAL" in o["node_id"] for o in manifest["work_orders"]))
            self.assertFalse(state.get("teaching_courses"))
            self.assertFalse(state.get("goal_versions"))

    def test_todo_content_and_mutated_review_cannot_become_a_finished_packet(self):
        state, example = staged_course()
        order = next(o for o in teacher.build(state)["work_orders"] if o["kind"] == "author_lesson")
        lesson = copy.deepcopy(next(p for p in example["spec"]["lessons"] if p["node_id"] == order["node_id"]))
        lesson["explanation"] = "TODO"
        result = envelope(order, {"lesson": lesson}, time_after(state))
        with self.assertRaisesRegex(ValueError, "placeholder|actual|explanation"):
            teacher.consume_result(state, order, result, base_hash(state))
        lesson = copy.deepcopy(next(p for p in example["spec"]["lessons"] if p["node_id"] == order["node_id"]))
        result = envelope(order, {"lesson": lesson}, time_after(state))
        result["payload"]["lesson"]["explanation"] += " This changed after review."
        with self.assertRaisesRegex(ValueError, "exact returned payload"):
            teacher.consume_result(state, order, result, base_hash(state))

    def test_replayed_result_remains_noop_after_a_newer_input(self):
        state, example = seed()
        order = teacher.build(state)["work_orders"][0]
        course = copy.deepcopy(example["spec"]["course"])
        course.update(status="draft")
        course.pop("acceptance", None)
        result = envelope(order, {"course": course, "native_goal": example["spec"]["goal"], "curriculum_id": "fictional-replay-course"}, time_after(state))
        state = teacher.apply_delta(state, teacher.consume_result(state, order, result, base_hash(state)))
        raw = {"type": "time_constraint", "learner_id": state["learner_id"], "goal_id": course["goal_id"], "session_minutes": 15,
               "evidence_ref": "fictional-replay-time", "occurred_at": time_after(state, 20)}
        state = teacher.apply_delta(state, teacher.consume_input(state, raw, base_hash(state)))
        self.assertEqual("orchestration_noop", teacher.consume_result(state, order, result, base_hash(state))["kind"])


class AssessmentPrivacyTests(unittest.TestCase):
    def test_recovered_legacy_form_preserves_exact_original_bytes_and_hides_answers(self):
        state, example = seed("office")
        plan = example["spec"]["assessment_plan"]
        for outcome in plan["outcomes"]:
            task = outcome["tasks"][0]
            form = next(f for f in example["assessment_forms"] if f["id"] == task["form_id"])
            order = teacher._order("recover_assessment_form", state, context={"assessment_plan": plan, "task_id": task["id"]})
            result = envelope(order, {"forms": [copy.deepcopy(form)]}, time_after(state))
            state = teacher.apply_delta(state, teacher.consume_result(state, order, result, base_hash(state)))
            recovered = teacher._assessment_form(state, plan, task["id"])
            self.assertEqual(form, recovered)
            view = teacher._diagnostic_view(plan, recovered, task["id"])
            self.assertTrue(view["prompt"])
            self.assertNotIn("acceptable_answer", json.dumps(view))
            self.assertNotIn("rubric", json.dumps(view))

    def test_a_new_form_cannot_be_substituted_for_a_frozen_original(self):
        state, example = seed("office")
        plan, form = example["spec"]["assessment_plan"], copy.deepcopy(example["assessment_forms"][0])
        task_id = plan["outcomes"][0]["tasks"][0]["id"]
        form["input"] += " An extra sentence changes the original question."
        order = teacher._order("recover_assessment_form", state, context={"assessment_plan": plan, "task_id": task_id})
        result = envelope(order, {"forms": [form]}, time_after(state))
        with self.assertRaisesRegex(ValueError, "actual supplied form bytes"):
            teacher.consume_result(state, order, result, base_hash(state))

    def test_complete_shipped_forms_are_valid_and_no_answer_key_reaches_learner(self):
        for name in ("travel", "office", "academic"):
            _, example = seed(name)
            course = example["spec"]["course"]
            for packet in example["checkpoint_forms"]:
                # Production attaches real listening media before readiness.
                candidate = copy.deepcopy(packet)
                for task in candidate["tasks"]:
                    for spec in task.get("stimulus_specs", []):
                        candidate["media"].append({"id": spec["id"], "kind": "audio", "source": {"kind": "local", "path": spec["id"] + ".wav", "rights": "original", "attribution": "Fictional schema review only"},
                                                   "sha256": "a" * 64, "duration_seconds": 10, "transcript": spec["narration"], "required_for": []})
                node = next(n for n in course["nodes"] if n["id"] == packet["node_id"])
                self.assertEqual([], teacher.validate_checkpoint(candidate, course, node))
                for task in packet["tasks"]:
                    view = teacher.learner_checkpoint_view(candidate, task["id"])
                    self.assertEqual(task["prompt"], view["prompt"])
                    encoded = json.dumps(view)
                    for private in ('"answer_key"', '"model_answer"', '"explanation"', '"transcript"'):
                        self.assertNotIn(private, encoded)
                    if task["domain"] == "listening":
                        self.assertNotIn("content", view["input"])
                        self.assertTrue(view["media"])

    def test_diagnostic_view_supplies_real_prompt_without_private_scoring(self):
        _, example = seed("office")
        packet = example["checkpoint_forms"][0]
        task = packet["tasks"][0]
        plan = {"outcomes": [{"domain": task["domain"], "target_conditions": task["target_conditions"], "tasks": [{"id": task["id"]}]}]}
        view = teacher._diagnostic_view(plan, packet, task["id"])
        self.assertEqual(task["prompt"], view["prompt"])
        self.assertTrue(view["input"]["content"])
        self.assertNotIn("scoring", view)


class AdaptationAuthorizationTests(unittest.TestCase):
    def with_policy_revision(self):
        state, example = seed("office")
        state = teacher.apply_delta(state, course_enrollment.enroll_course(state, example["spec"], base_hash(state)))
        at = time_after(state)
        policy = {"id": "fictional-bounded-policy", "occurred_at": at, "accepted_at": at,
                  "acceptance_ref": "fictional-actual-policy-acceptance", "allowed_actions": ["targeted_practice", "recheck"], "max_added_minutes": 10}
        state = teacher.apply_delta(state, adaptive_learning.policy(state, policy, base_hash(state)))
        old_course = teacher._course(state)
        revised = copy.deepcopy(old_course)
        revised.update(id=old_course["id"] + "-revision", status="draft")
        for key in ("acceptance", "curriculum_id", "curriculum_node_map"):
            revised.pop(key, None)
        revised["assessment_basis"] = teaching_design.make_assessment_basis(state, revised["goal_id"], state["updated_at"])
        order = teacher._order("author_course_revision", state, old_course, context={"course": old_course, "reason": "Bounded review of the actual gap"})
        payload = {"course": revised, "native_goal": example["spec"]["goal"], "curriculum_id": "fictional-policy-revision",
                   "authorization": {"kind": "policy", "ref": policy["acceptance_ref"]}, "policy_id": policy["id"], "action": "targeted_practice"}
        result = envelope(order, payload, time_after(state))
        state = teacher.apply_delta(state, teacher.consume_result(state, order, result, base_hash(state)))
        return state, revised, policy

    def test_an_existing_specific_policy_is_reused_without_inventing_new_consent(self):
        state, course, policy = self.with_policy_revision()
        authority = teacher._acceptance(state, course)
        self.assertEqual("policy", authority["authorization_kind"])
        self.assertEqual(policy["accepted_at"], authority["original_policy_accepted_at"])
        self.assertEqual(policy["acceptance_ref"], authority["evidence_ref"])
        self.assertNotEqual(authority["accepted_at"], authority["original_policy_accepted_at"])
        self.assertFalse(any(e.get("action") == "learner_input" for e in state.get("education_events", [])))

    def test_an_obsolete_policy_cannot_authorize_a_new_revision(self):
        state, course, policy = self.with_policy_revision()
        later = {**policy, "id": "fictional-new-policy", "acceptance_ref": "fictional-reduced-authority", "allowed_actions": ["reschedule"],
                 "occurred_at": time_after(state), "accepted_at": time_after(state), "max_added_minutes": 0}
        state = teacher.apply_delta(state, adaptive_learning.policy(state, later, base_hash(state)))
        self.assertIsNone(teacher._acceptance(state, course))

    def test_a_scope_conflict_requires_the_prepared_concrete_course_decision(self):
        state, course, _ = self.with_policy_revision()
        # A compiler conflict does not activate a course or claim new consent.
        order = teacher._order("enroll_complete_course", state, course, context={"course": course})
        receipt = teacher._record(order, envelope(order, {"operation": "compile"}, time_after(state)), time_after(state))
        receipt["computed"] = {"policy_scope_conflict": {"reason": "Cumulative added teaching time exceeds the accepted policy", "course_activated": False}}
        state.setdefault("education_events", []).append(receipt)
        self.assertIsNone(teacher._acceptance(state, course))
        self.assertNotEqual(course["id"], state.get("active_teaching_course_id"))


class PortableMediaIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise unittest.SkipTest("The fixture must first generate actual audio/video bytes.")
        if not all(teaching_media.capabilities().get(k) for k in ("flite", "drawtext", "libx264")):
            raise unittest.SkipTest("Actual fixture synthesis capabilities unavailable.")
        cls.directory = tempfile.TemporaryDirectory(prefix="teaching-integrity-media-")
        cls.root = Path(cls.directory.name)
        _, example = seed("office")
        cls.lesson = copy.deepcopy(example["spec"]["lessons"][0])
        cls.lesson["media"] = []
        cls.lesson["media_narration"] = "We move the deadline to Friday. Please confirm the new deadline."
        cls.result = course_media.prepare_lesson(cls.lesson, cls.root)
        if cls.result["status"] != "ready":
            raise AssertionError("Real fixture media production unexpectedly blocked")

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "directory"):
            cls.directory.cleanup()

    def test_portable_actual_bytes_pass_without_a_live_codec_capability(self):
        teacher._MEDIA_CHECKS.clear()
        with patch.object(teacher.shutil, "which", return_value=None):
            self.assertEqual([], teacher._media_check(self.result["media"], teacher.DEFAULT_MEDIA_POLICY, self.root, lesson=self.lesson))
        verified = course_media.verify_media_entry(self.result["media"][0], self.root)
        self.assertTrue(verified["audible_pcm"])
        self.assertFalse(verified["live_codec_decode"])
        self.assertFalse(verified["learner_playback_confirmed"])

    def test_valid_other_lesson_video_is_rejected_for_changed_explanation(self):
        altered = copy.deepcopy(self.lesson)
        altered["explanation"] += " A revised relation changes this lesson's actual instruction."
        errors = teacher._media_check(self.result["media"], teacher.DEFAULT_MEDIA_POLICY, self.root, lesson=altered)
        self.assertTrue(any("another lesson" in e for e in errors), errors)

    def test_receipt_without_the_actual_media_cannot_claim_readiness(self):
        fake = copy.deepcopy(self.result["media"])
        fake[0]["source"]["path"] = "missing.mp4"
        errors = teacher._media_check(fake, teacher.DEFAULT_MEDIA_POLICY, self.root, lesson=self.lesson)
        self.assertTrue(any("missing" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()

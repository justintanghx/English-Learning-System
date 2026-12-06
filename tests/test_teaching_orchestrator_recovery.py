"""Fictional end-to-end regressions for resumed assessment and lesson versions."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from test_teaching_orchestrator import base_hash, envelope, seed, time_after
from test_teaching_lifecycle_acceptance import (
    FictionalHost, apply_event, authored_checkpoint, authored_course,
    authored_lesson, explicit_node_review, make_fixture_media, seed_scenario, stamp,
)
import course_enrollment
import education_platform as platform
import goal_assessment
import learning_engine
import teaching_design
import teaching_media
import teaching_orchestrator as teacher


def add_mcq_fields(packet):
    """Author choices before freezing; retain private scoring outside the view."""
    for task in packet["tasks"]:
        for index, item in enumerate(task.get("items", [])):
            item["type"] = "multiple_choice"
            item["options"] = {"A": "The first fictional option", "B": "The second fictional option"}
            if index == 0:
                item["options"] = [{"label": "A", "text": "The first fictional option", "is_correct": True,
                                    "explanation": "Private reason for accepting this choice"},
                                   {"label": "B", "text": "The second fictional option", "is_correct": False}]
            item["answer_key"] = "A"
            item["explanation"] = "Private answer explanation"
    return packet


def recoverable_enrollment():
    fixture = seed_scenario("garden")
    state, plan = fixture["state"], fixture["plan"]
    # This new fictional fixture binds recovery metadata before its own plan is
    # sealed; no frozen production archive or supplied answer is rewritten.
    plan.pop("definition_sha256", None)
    for outcome in plan["outcomes"]:
        task = outcome["tasks"][0]
        form = next(f for f in fixture["forms"] if f["id"] == task["form_id"])
        form["outcome_id"] = outcome["id"]
        task["form_sha256"] = teacher.digest(form)
    fixture["plan"] = plan = goal_assessment.seal_plan(plan)
    state["goal_assessment_plans"] = [plan]
    for attempt in state["goal_assessment_attempts"]:
        attempt["plan_sha256"] = plan["definition_sha256"]
    fixture["report"] = goal_assessment.report_for_state(state)
    state["education_events"][0]["report_sha256"] = platform.digest(fixture["report"])
    contract = authored_course(fixture)
    course = contract["course"]
    acceptance = {"accepted_at": stamp(20), "evidence_ref": "fictional-recovery-course-acceptance"}
    course.update(status="accepted", acceptance=acceptance)
    spec = {"id": "fictional-recoverable-enrollment", "goal": contract["native_goal"], "assessment_plan": plan,
            "course": course, "lessons": [authored_lesson(fixture, course, n["id"]) for n in course["nodes"] if n["kind"] == "teaching"],
            "curriculum_id": contract["curriculum_id"], "acceptance_ref": acceptance["evidence_ref"],
            "accepted_at": acceptance["accepted_at"], "frozen_at": stamp(21), "occurred_at": stamp(22)}
    return fixture, apply_event(state, course_enrollment.enroll_course(state, spec, base_hash(state)))


class RecoveryHost(FictionalHost):
    def __call__(self, order, state):
        kind, context, at = order["kind"], order["context"], self.next_time(state)
        if kind == "review_lesson":
            payload = {"lesson_sha256": teacher.digest(context["lesson"])}
        elif kind == "produce_media":
            lesson = context["lesson"]
            payload = {"lesson_id": lesson["id"], "media": [make_fixture_media(
                self.media_root, lesson["id"] + "-recovery-media", lesson["worked_model"]["answer"],
                video=True, required_for=[lesson["activities"][0]["id"]])]}
        elif kind == "author_checkpoint":
            payload = {"checkpoint": add_mcq_fields(authored_checkpoint(
                self.seed, context["course"], order["node_id"], self.media_root))}
        elif kind == "recover_assessment_form":
            task = next(t for o in context["assessment_plan"]["outcomes"] for t in o["tasks"] if t["id"] == context["task_id"])
            payload = {"forms": [copy.deepcopy(next(f for f in self.seed["forms"] if f["id"] == task["form_id"]))]}
        elif kind == "review_node":
            course = teacher._course(state, order["course_id"])
            node = next(n for n in course["nodes"] if n["id"] == order["node_id"])
            if node["kind"] != "teaching":
                return super().__call__(order, state)
            source = teacher._session(state, {"id": node["lesson_id"]})
            packet = platform.resolve_session_lesson(state, source["payload"])
            review = explicit_node_review(state, packet, source)
            review["occurred_at"] = at
            payload = {"node_review": review}
        else:
            return super().__call__(order, state)
        self.calls.append(copy.deepcopy(order))
        return envelope(order, payload, at)


class DiagnosticChoiceRecoveryTests(unittest.TestCase):
    def test_frozen_diagnostic_choices_survive_recovery_and_original_response_archival(self):
        state, example = seed("office")
        state["goal_assessment_attempts"] = []
        state["education_events"] = []
        plan = copy.deepcopy(state["goal_assessment_plans"][0])
        task = plan["outcomes"][0]["tasks"][0]
        form = copy.deepcopy(next(f for f in example["assessment_forms"] if f["id"] == task["form_id"]))
        for item in form["items"]:
            item.update(type="multiple_choice", options={"A": "Tuesday at two", "B": "Monday at eleven"},
                        answer_key="A", explanation="Private scoring explanation")
        task["form_sha256"] = teacher.digest(form)
        plan.pop("definition_sha256", None)
        plan = goal_assessment.seal_plan(plan)
        state["goal_assessment_plans"] = [plan]
        original_plan = copy.deepcopy(plan)
        order = teacher.next_step(state)["work_order"]
        self.assertEqual("recover_assessment_form", order["kind"])
        state = apply_event(state, teacher.consume_result(state, order, envelope(order, {"forms": [form]}, time_after(state)), base_hash(state)))
        step = teacher.next_step(state)
        self.assertEqual("respond_to_diagnostic", step["action"])
        for frozen, visible in zip(form["items"], step["learner_view"]["items"]):
            self.assertEqual(frozen["type"], visible.get("type"))
            self.assertEqual(frozen["options"], visible.get("options"))
            self.assertNotIn("answer_key", visible)
            self.assertNotIn("explanation", visible)
            self.assertNotIn("acceptable_answer", visible)
        raw = {"type": "assessment_response", "learner_id": state["learner_id"], "goal_id": plan["goal_id"],
               "plan_id": plan["id"], "assessment_id": step["assessment_id"], "task_id": task["id"],
               "text": "A; B", "conditions": copy.deepcopy(plan["outcomes"][0]["target_conditions"]),
               "evidence_ref": "fictional-original-mcq-response", "occurred_at": time_after(state)}
        state = apply_event(state, teacher.consume_input(state, raw, base_hash(state)))
        review = teacher.next_step(state)
        self.assertEqual("review_assessment_input", review["action"])
        self.assertEqual(raw, review["work_order"]["context"]["input"])
        self.assertEqual(original_plan, state["goal_assessment_plans"][0])
        self.assertEqual(form, teacher._assessment_form(state, plan, task["id"]))


class ActiveCourseRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe") or not all(
                teaching_media.capabilities().get(k) for k in ("flite", "drawtext", "libx264")):
            raise unittest.SkipTest("Actual fictional media requires FFmpeg/FFprobe rendering capabilities")
        cls.temporary = tempfile.TemporaryDirectory(prefix="fictional-recovery-media-")
        cls.media_root = Path(cls.temporary.name)
        cls.seed, state = recoverable_enrollment()
        host = RecoveryHost(cls.seed, cls.media_root)
        # Imported accepted lessons have no media. Complete their real production
        # before the first classroom delivery; no stored lesson is overwritten.
        for _ in range(24):
            manifest = teacher.build(state, media_root=cls.media_root)
            if not manifest["work_orders"]:
                break
            order = manifest["work_orders"][0]
            state = apply_event(state, teacher.consume_result(state, order, host(order, state), base_hash(state), media_root=cls.media_root))
        else:
            raise AssertionError("Fictional full-course material preparation did not converge")
        if not teacher.readiness(state, media_root=cls.media_root)["ready"]:
            raise AssertionError("Fictional course is not actually ready")
        forecast = teacher._forecast_step(state, teacher._course(state))
        if forecast:
            state = apply_event(state, teacher.consume_system_step(state, forecast, base_hash(state), time_after(state)))
        cls.ready = state

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temporary"):
            cls.temporary.cleanup()

    def start(self):
        state = copy.deepcopy(self.ready)
        host = RecoveryHost(self.seed, self.media_root)
        return host, self.run_host(state, host)

    def run_host(self, state, host):
        result = teacher.drive(state, host, base_sha256=base_hash(state), occurred_at=host.next_time(state), media_root=self.media_root)
        self.assertEqual([], learning_engine.validate(result["state"]))
        return result

    def learner(self, state, kind, **fields):
        raw = {"type": kind, "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
               "evidence_ref": "fictional-recovery-input:" + str(state["revision"]), "occurred_at": time_after(state), **fields}
        return apply_event(state, teacher.consume_input(state, raw, base_hash(state)))

    def available_baseline(self, state):
        cursor = platform.pending_diagnostic(state)
        task_id = cursor["deferred_tasks"][0]["task_id"]
        event = {"id": "fictional-baseline-now-available", "type": "assessment_task_status", "learner_id": state["learner_id"],
                 "occurred_at": time_after(state), "evidence_ref": "fictional-device-now-available",
                 "plan_id": cursor["plan_id"], "assessment_id": cursor["assessment_id"], "task_id": task_id,
                 "status": "available", "reason": "The fictional learner can now undertake the original deferred task."}
        return apply_event(state, platform.make_delta(state, base_hash(state), appends={"education_events": [event]},
                           event_id=event["id"], occurred_at=event["occurred_at"])), cursor, task_id

    def test_deferred_baseline_returns_after_active_course_is_fully_prepared(self):
        state, cursor, task_id = self.available_baseline(copy.deepcopy(self.ready))
        frozen_plans = copy.deepcopy(state["goal_assessment_plans"])
        old_answers = copy.deepcopy(state["goal_assessment_attempts"])
        host = RecoveryHost(self.seed, self.media_root)
        step = teacher.next_step(state, media_root=self.media_root, at=state["updated_at"])
        self.assertEqual("recover_assessment_form", step["action"])
        order = step["work_order"]
        state = apply_event(state, teacher.consume_result(state, order, host(order, state), base_hash(state), media_root=self.media_root))
        step = teacher.next_step(state, media_root=self.media_root, at=state["updated_at"])
        self.assertEqual("respond_to_diagnostic", step["action"])
        self.assertEqual(task_id, step["task_id"])
        self.assertEqual(cursor["assessment_id"], step["assessment_id"])
        self.assertNotIn(task_id, cursor["original_response_task_ids"])
        self.assertEqual(frozen_plans, state["goal_assessment_plans"])
        self.assertEqual(old_answers, state["goal_assessment_attempts"])

    def test_resumed_diagnostic_respects_observed_visit_cap_and_strict_pause_record(self):
        host, result = self.start()
        state = self.learner(result["state"], "time_constraint", session_minutes=15, weekly_minutes=60)
        state, cursor, task_id = self.available_baseline(state)
        first_delivery = min(datetime.fromisoformat(e["occurred_at"]) for e in state["education_events"]
                             if e.get("action") == "work_result" and e["order"]["kind"] == "deliver_teaching")
        host.clock_at = (first_delivery + timedelta(minutes=16)).isoformat()
        step = teacher.next_step(state, media_root=self.media_root, at=host.clock_at)
        # Preparing preserved evidence remains possible after the learner cap.
        self.assertEqual("recover_assessment_form", step["action"])
        order = step["work_order"]
        state = apply_event(state, teacher.consume_result(state, order, host(order, state), base_hash(state), media_root=self.media_root))
        step = teacher.next_step(state, media_root=self.media_root, at=state["updated_at"])
        self.assertEqual("record_visit_pause", step["action"])
        self.assertEqual(task_id, step["breakpoint"]["task_id"])
        state = apply_event(state, teacher.consume_system_step(state, step, base_hash(state), time_after(state)))
        pause = next(e for e in state["education_events"] if e.get("action") == "visit_pause")
        self.assertEqual([], teacher.validate_event(pause, state))
        self.assertFalse(pause["actual_learning_minutes_created"])
        mutations = [
            ("visit_budget", None), ("visit_budget", []), ("breakpoint", None),
            ("limit_minutes", -1), ("limit_minutes", True), ("limit_minutes", float("inf")),
            ("elapsed_wallclock_minutes", True), ("elapsed_wallclock_minutes", -1),
            ("elapsed_wallclock_minutes", 200), ("elapsed_wallclock_minutes", float("nan")),
            ("exhausted", False), ("actual_learning_minutes_inferred", True),
            ("actual_learning_minutes_created", True), ("observed_at", "2026-12-06T08:00:00"),
            ("occurred_at", pause["visit_budget"]["visit_started_at"]),
            ("id", "different-pause"), ("evidence_ref", "fictional-unbound-clock"),
        ]
        for field, value in mutations:
            broken = copy.deepcopy(pause)
            destination = broken if field in {"visit_budget", "breakpoint", "actual_learning_minutes_created", "occurred_at", "id", "evidence_ref"} else broken["visit_budget"]
            destination[field] = value
            with self.subTest(field=field, value=value):
                self.assertTrue(teacher.validate_event(broken, state))
        state = json.loads(teacher.checkpoint_bytes(state))
        self.assertEqual("resume_when_available", teacher.next_step(state, media_root=self.media_root, at=state["updated_at"])["action"])
        state = self.learner(state, "continue_learning", text="Fictional learner starts a new available visit.")
        step = teacher.next_step(state, media_root=self.media_root, at=state["updated_at"])
        self.assertEqual("respond_to_diagnostic", step["action"])
        self.assertEqual((cursor["plan_id"], cursor["assessment_id"], task_id), (step["plan_id"], step["assessment_id"], step["task_id"]))

    def test_historical_media_packet_and_cross_learner_binding_cannot_be_substituted(self):
        _, result = self.start()
        state = result["state"]
        snapshot = state["teaching_sessions"][-1]
        packet = platform.resolve_session_lesson(state, snapshot["payload"])
        source = next(e for e in state["education_events"] if e.get("action") == "work_result" and
                      e["order"]["kind"] == "produce_media" and e["order"]["node_id"] == packet["node_id"])
        broken = copy.deepcopy(state)
        production = next(e for e in broken["education_events"] if e["id"] == source["id"])
        production["result"]["payload"]["media"][0]["source"]["path"] = "substituted.mp4"
        self.assertTrue(learning_engine.validate(broken))
        with self.assertRaisesRegex(ValueError, "exact returned payload"):
            platform.resolve_session_lesson(broken, snapshot["payload"])
        # Even a re-hashed envelope cannot introduce an invented source packet.
        broken = copy.deepcopy(state)
        production = next(e for e in broken["education_events"] if e["id"] == source["id"])
        order = production["order"]
        order["context"]["lesson"]["explanation"] += " An unpreserved replacement explanation."
        order["input_sha256"] = teacher.digest(order["context"])
        order["id"] = "teach-work-" + teacher.digest({k: v for k, v in order.items() if k != "id"})[:32]
        production["result"].update(work_order_id=order["id"], work_order_sha256=teacher.digest(order))
        production["id"] = "work-result-" + order["id"]
        with self.assertRaisesRegex(ValueError, "exact preserved lesson version"):
            platform.resolve_session_lesson(broken, snapshot["payload"])
        alien = {**snapshot["payload"], "learner_id": "fictional-other-learner"}
        with self.assertRaisesRegex(ValueError, "this learner"):
            platform.resolve_session_lesson(state, alien)
        other = state["teaching_lessons"][1]
        with self.assertRaisesRegex(ValueError, "exact preserved packet"):
            platform.resolve_session_lesson(state, {**snapshot["payload"], "lesson_id": other["id"]})
        context = teacher._order("author_course_revision", state, teacher._course(state))["context"]["native_context"]
        preserved = next(p for p in context["preserved_lessons"] if p["id"] == packet["id"])
        self.assertEqual(snapshot["payload"]["lesson_sha256"], teacher.digest(preserved))

    def test_generated_media_first_delivery_and_replacement_keep_exact_active_packet(self):
        host, result = self.start()
        state, stop = result["state"], result["stop"]
        self.assertEqual("confirm_actual_media_audibility", stop["action"])
        original_lessons = copy.deepcopy(state["teaching_lessons"])
        state = self.learner(state, "media_confirmation", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                             media_id=stop["media_ids"][0], audibility_confirmed=True)
        result = self.run_host(state, host)
        state, stop = result["state"], result["stop"]
        old_snapshot = copy.deepcopy(state["teaching_sessions"][-1])
        active = platform.resolve_session_lesson(state, old_snapshot["payload"])
        course = teacher._course(state)
        node = next(n for n in course["nodes"] if n["id"] == active["node_id"])
        replacement = make_fixture_media(self.media_root, active["id"] + "-replacement", active["worked_model"]["answer"],
                                         video=True, required_for=[active["activities"][0]["id"]])
        order = teacher._order("produce_media", state, course, node,
                              context={"course": course, "node": node, "lesson": active, "media_policy": teacher.DEFAULT_MEDIA_POLICY})
        state = apply_event(state, teacher.consume_result(state, order,
            envelope(order, {"lesson_id": active["id"], "media": [replacement]}, time_after(state)), base_hash(state), media_root=self.media_root))
        self.assertNotEqual(teacher.digest(active), teacher.digest(teacher._lesson_for(state, course, node)))
        state = json.loads(teacher.checkpoint_bytes(state))
        state = self.learner(state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                             activity_id=stop["position"]["current_activity_id"], text=active["activities"][0]["acceptable_answer"])
        state = self.learner(state, "pause", lesson_id=stop["lesson_id"], session_id=stop["session_id"], text="Fictional learner pauses here.")
        state = self.learner(state, "resume", lesson_id=stop["lesson_id"], session_id=stop["session_id"], text="Fictional learner returns to the same lesson.")
        result = self.run_host(state, host)
        state, stop = result["state"], result["stop"]
        self.assertEqual("respond_to_activity", stop["action"])
        self.assertEqual(teacher.digest(active), state["teaching_sessions"][-1]["payload"]["lesson_sha256"])
        self.assertEqual(old_snapshot["payload"]["events"], state["teaching_sessions"][-1]["payload"]["events"][:len(old_snapshot["payload"]["events"])])
        self.assertEqual(original_lessons, state["teaching_lessons"])
        # Finish the first lesson through the native completion bridge.
        state = self.learner(state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                             activity_id=stop["position"]["current_activity_id"], text=active["activities"][1]["acceptable_answer"])
        result = self.run_host(state, host)
        self.assertNotEqual(active["id"], result["stop"].get("lesson_id"))
        self.assertEqual([], learning_engine.validate(result["state"]))

    def test_checkpoint_choices_reach_the_actual_boundary_after_two_completed_lessons(self):
        host, result = self.start()
        for _ in range(12):
            state, stop = result["state"], result["stop"]
            if stop["action"] == "respond_to_checkpoint":
                break
            if stop["action"] == "confirm_actual_media_audibility":
                state = self.learner(state, "media_confirmation", lesson_id=stop["lesson_id"], session_id=stop["session_id"], media_id=stop["media_ids"][0], audibility_confirmed=True)
            elif stop["action"] == "respond_to_activity":
                row = teacher._session(state, {"id": stop["lesson_id"]})
                lesson = platform.resolve_session_lesson(state, row["payload"])
                activity = next(a for a in lesson["activities"] if a["id"] == stop["position"]["current_activity_id"])
                state = self.learner(state, "learner_response", lesson_id=lesson["id"], session_id=stop["session_id"], activity_id=activity["id"], text=activity["acceptable_answer"])
            else:
                self.fail("Unexpected fictional boundary: " + stop["action"])
            result = self.run_host(state, host)
        else:
            self.fail("Did not reach the actual checkpoint")
        plan = next(p for p in state["goal_assessment_plans"] if p["id"] == stop["plan_id"])
        frozen = teacher._assessment_form(state, plan, stop["task_id"])
        task = next(t for t in frozen["tasks"] if t["id"] == stop["task_id"])
        original = copy.deepcopy(frozen)
        for source, visible in zip(task["items"], stop["learner_view"]["items"]):
            self.assertEqual(source["type"], visible.get("type"))
            expected = source["options"] if isinstance(source["options"], dict) else [
                {k: option[k] for k in ("label", "text")} for option in source["options"]]
            self.assertEqual(expected, visible.get("options"))
        for private in ('"answer_key"', '"explanation"', '"is_correct"', '"scoring"', '"model_answer"'):
            self.assertNotIn(private, json.dumps(stop["learner_view"]))
        state = self.learner(state, "assessment_response", plan_id=stop["plan_id"], assessment_id=stop["assessment_id"],
                             task_id=stop["task_id"], text="A; B; A; B; A", conditions=copy.deepcopy(next(
                                 o["target_conditions"] for o in plan["outcomes"] if any(t["id"] == stop["task_id"] for t in o["tasks"]))))
        self.assertEqual("review_assessment_input", teacher.next_step(state, media_root=self.media_root)["action"])
        self.assertEqual(original, teacher._assessment_form(state, plan, stop["task_id"]))


if __name__ == "__main__":
    unittest.main()

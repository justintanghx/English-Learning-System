"""Cross-module teaching/assessment continuity using only fictional learners."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
import education_platform as platform
import goal_assessment
import learning_archive
import learning_engine
import teaching_design


def scenario_state(name="travel", *, accepted=True):
    data = json.loads((SKILL / "assets/teaching-scenarios.example.json").read_text(encoding="utf-8"))
    scenario = next(x for x in data["scenarios"] if x["id"] == name)
    state = learning_engine.new_state("Fictional platform learner", "UTC")
    state["learner_id"] = scenario["assessment_plan"]["learner_id"]
    state["status"] = "diagnosing"
    state["diagnostic"] = {"reserved_goal_id": scenario["assessment_plan"]["goal_id"],
                           "goal_intent": {"summary": scenario["course"]["goal_statement"]}}
    state["goal_assessment_plans"] = [scenario["assessment_plan"]]
    state["goal_assessment_attempts"] = [scenario["assessment_attempt"]]
    course = scenario["course"]
    if accepted:
        course.update(status="accepted", acceptance={"accepted_at": "2026-12-06T08:00:00Z", "evidence_ref": "fictional-learner-request"})
        state["active_teaching_course_id"] = course["id"]
    state["teaching_courses"] = [course]
    state["teaching_lessons"] = [scenario["lesson"]]
    return state, scenario


def deliver_report(state):
    report = goal_assessment.report_for_state(state)
    state["education_events"] = [{"id": "fictional-report-delivery", "type": "report_delivered",
        "learner_id": state["learner_id"], "occurred_at": "2026-12-06T09:00:00Z", "evidence_ref": "fictional-transcript-report",
        "report_sha256": platform.digest(report), "explained": {k: True for k in ("scores", "coverage", "gaps", "next_teaching")}}]


class EducationPlatformTests(unittest.TestCase):
    def test_partial_diagnostic_reports_real_score_then_teaches_without_waiting_for_all_modalities(self):
        state, scenario = scenario_state()
        self.assertEqual(learning_engine.validate(state), [])
        report = learning_engine.metrics(state)["goal_assessment"]
        self.assertIsNotNone(report["score_pct"])
        self.assertLess(report["coverage_pct"], 100)
        self.assertEqual(platform.next_step(state)["action"], "explain_assessment_report")
        deliver_report(state)
        cursor = platform.pending_diagnostic(state)
        self.assertEqual(platform.next_step(state)["action"], "administer_next_planned_diagnostic")
        for index, task_id in enumerate(cursor["available_task_ids"]):
            state["education_events"].append({"id": f"fictional-audio-block-{index}", "type": "assessment_task_status",
                "learner_id": state["learner_id"], "occurred_at": "2026-12-06T09:01:00Z", "evidence_ref": "fictional-device-check",
                "plan_id": cursor["plan_id"], "assessment_id": cursor["assessment_id"], "task_id": task_id,
                "status": "blocked", "reason": "No usable audio playback in this fictional session"})
        self.assertEqual(learning_engine.validate(state), [])
        self.assertEqual(platform.next_step(state)["action"], "deliver_orientation")
        self.assertEqual(platform.pending_diagnostic(state)["pending_task_ids"], cursor["pending_task_ids"])
        self.assertEqual(state["assessments"], [])

    def test_three_goals_have_different_traceable_courses_and_teaching_material(self):
        courses, inputs = [], []
        for name in ("travel", "office", "academic"):
            state, scenario = scenario_state(name)
            self.assertEqual(learning_engine.validate(state), [], name)
            courses.append(tuple(n["title"] for n in scenario["course"]["nodes"]))
            inputs.append(scenario["lesson"]["input"]["content"])
        self.assertEqual(len(set(courses)), 3)
        self.assertEqual(len(set(inputs)), 3)

    def test_another_learners_course_cannot_be_activated(self):
        state, _ = scenario_state()
        state["teaching_courses"][0]["learner_id"] = "someone-else"
        self.assertTrue(any("another learner" in e for e in learning_engine.validate(state)))

    def test_accepted_pointer_cannot_skip_actual_course_acceptance(self):
        state, _ = scenario_state(accepted=False)
        state["active_teaching_course_id"] = state["teaching_courses"][0]["id"]
        self.assertTrue(any("must be accepted" in e for e in platform.validate_state(state)))

    def test_archive_cannot_accept_a_ready_claim_that_contradicts_actual_failure(self):
        state, data = scenario_state("office")
        need = next(n for n in state["teaching_courses"][0]["learning_needs"] if n["status"] == "gap")
        need["status"] = "ready"
        self.assertTrue(any("not ready" in error for error in learning_engine.validate(state)))
        append = {"teaching_courses": state.pop("teaching_courses"), "teaching_lessons": state.pop("teaching_lessons")}
        active = state.pop("active_teaching_course_id")
        with self.assertRaisesRegex(ValueError, "not ready"):
            platform.make_delta(state, "a" * 64, appends=append, active_course=active)

    def test_new_course_cannot_omit_already_available_evidence_but_old_course_survives(self):
        state, _ = scenario_state("office")
        later = copy.deepcopy(state["goal_assessment_attempts"][0])
        later.update(id="fictional-later-attempt", assessment_id="fictional-later-round", occurred_at="2026-12-06T12:00:00Z")
        state["goal_assessment_attempts"].append(later)
        self.assertEqual(learning_engine.validate(state), [])
        self.assertTrue(platform.metrics(state)["course_evidence_updates"])
        append = {"teaching_courses": state.pop("teaching_courses"), "teaching_lessons": state.pop("teaching_lessons")}
        active = state.pop("active_teaching_course_id")
        with self.assertRaisesRegex(ValueError, "all then-available"):
            platform.make_delta(state, "a" * 64, appends=append, active_course=active)

    def test_diagnostic_kind_preserves_available_tasks_and_never_reasks_first_answer(self):
        state, _ = scenario_state()
        state["goal_assessment_attempts"][0]["kind"] = "diagnostic"
        # This fixture changes the test run before designing its course.
        course = state["teaching_courses"][0]
        course["assessment_basis"] = teaching_design.make_assessment_basis(state, course["goal_id"], "2026-12-06T13:00:00Z")
        deliver_report(state)
        step = platform.next_step(state)
        self.assertEqual(step["action"], "administer_next_planned_diagnostic")
        self.assertNotIn(step["task_id"], step["original_response_task_ids"])

    def test_all_answered_but_ungraded_routes_to_teacher_review_not_more_questions(self):
        state, _ = scenario_state("office")
        for response in state["goal_assessment_attempts"][0]["responses"]:
            response.update(score=None, review_status="pending")
        for key in ("teaching_courses", "teaching_lessons", "active_teaching_course_id"):
            state.pop(key, None)
        self.assertEqual(learning_engine.validate(state), [])
        step = platform.next_step(state)
        self.assertEqual(step["action"], "review_recorded_diagnostic")
        self.assertEqual(step["available_task_ids"], [])
        self.assertEqual(set(step["review_task_ids"]), set(step["original_response_task_ids"]))

    def test_half_lesson_snapshot_resume_preserves_teaching_position(self):
        state, data = scenario_state("office")
        deliver_report(state)
        session = teaching_design.start_session(data["lesson"], state["learner_id"])
        session = teaching_design.apply_event(data["lesson"], session, {"id": "fictional-orientation", "at": "2026-12-06T09:10:00Z", "type": "delivered", "section": "orientation"})
        first = platform.snapshot(session, session_id="fictional-class", revision=0, occurred_at="2026-12-06T09:10:00Z")
        state["teaching_sessions"] = [first]
        self.assertEqual(learning_engine.validate(state), [])
        self.assertEqual(platform.next_step(state)["action"], "deliver_input")
        resumed = teaching_design.apply_event(data["lesson"], session, {"id": "fictional-input", "at": "2026-12-06T09:11:00Z", "type": "delivered", "section": "input"})
        state["teaching_sessions"].append(platform.snapshot(resumed, session_id="fictional-class", revision=1, occurred_at="2026-12-06T09:11:00Z"))
        self.assertEqual(learning_engine.validate(state), [])
        self.assertEqual(platform.next_step(state)["action"], "deliver_language")
        self.assertEqual(len(platform.latest_sessions(state["teaching_sessions"])), 1)

    def test_session_revision_cannot_rewrite_an_old_teaching_event(self):
        state, data = scenario_state()
        session = teaching_design.start_session(data["lesson"], state["learner_id"])
        session = teaching_design.apply_event(data["lesson"], session, {"id": "fictional-first", "at": "2026-12-06T09:10:00Z", "type": "delivered", "section": "orientation"})
        first = platform.snapshot(session, session_id="fictional-class", revision=0, occurred_at="2026-12-06T09:10:00Z")
        altered = copy.deepcopy(session)
        altered["events"][0]["section"] = "model"
        state["teaching_sessions"] = [first, platform.snapshot(altered, session_id="fictional-class", revision=1, occurred_at="2026-12-06T09:11:00Z")]
        self.assertTrue(any("rewrites earlier" in e for e in platform.validate_state(state)))

    def test_snapshot_cannot_claim_it_saved_events_that_had_not_happened_yet(self):
        state, data = scenario_state("office")
        session = teaching_design.start_session(data["lesson"], state["learner_id"])
        session = teaching_design.apply_event(data["lesson"], session, {"id": "later-teaching", "at": "2026-12-06T09:10:00Z", "type": "delivered", "section": "orientation"})
        state["teaching_sessions"] = [platform.snapshot(session, session_id="fictional-class", revision=0, occurred_at="2026-12-06T09:09:00Z")]
        self.assertTrue(any("chronology" in e for e in platform.validate_state(state)))

    def test_real_vocabulary_engine_roundtrips_through_existing_archive_and_dashboard(self):
        import vocabulary_assessment as vocabulary
        import learning_dashboard
        state, _ = scenario_state("office")
        bank = vocabulary.load_bank()
        session = vocabulary.start_session(bank, state["learner_id"], seed=876, sample_per_band=5, started_at="2026-12-06T09:00:00Z")
        for item in vocabulary.next_items(session, bank, count=15)["items"]:
            session = vocabulary.record_response(session, bank, item["id"], unknown=True, responded_at="2026-12-06T09:01:00Z")
        record = platform.snapshot(session, session_id=session["session_id"], revision=0, occurred_at="2026-12-06T09:02:00Z")
        source = copy.deepcopy(state)
        event = platform.make_delta(state, "a" * 64, appends={"vocabulary_sessions": [record]})
        restored = copy.deepcopy(state)
        learning_archive._delta_event(restored, {"event": event, "event_id": event["event_id"]})
        self.assertEqual(state, source)
        self.assertEqual(learning_engine.validate(restored), [])
        report = platform.metrics(restored)["vocabulary"][0]["report"]
        self.assertEqual(report["quantity_estimate"]["value"], 0)
        self.assertTrue(report["completion"]["complete"])
        self.assertIn("2,809", learning_dashboard.education_view(restored))
        self.assertEqual(restored["vocabulary_sessions"][0]["payload"]["responses"], session["responses"])

    def test_same_archive_delta_retains_scores_and_course_without_changing_source(self):
        state, data = scenario_state("office")
        before = copy.deepcopy(state)
        report = goal_assessment.report_for_state(state)
        append = {"education_events": [{"id": "fictional-delivery-event", "type": "report_delivered", "learner_id": state["learner_id"],
            "occurred_at": "2026-12-06T09:00:00Z", "evidence_ref": "fictional-report-transcript", "report_sha256": platform.digest(report),
            "explained": {k: True for k in ("scores", "coverage", "gaps", "next_teaching")}}]}
        event = platform.make_delta(state, hashlib.sha256(b"fictional raw bytes").hexdigest(), appends=append)
        self.assertEqual(state, before)
        restored = copy.deepcopy(state)
        learning_archive._delta_event(restored, {"event": event, "event_id": event["event_id"]})
        self.assertEqual(learning_engine.validate(restored), [])
        self.assertEqual(restored["goal_assessment_attempts"], before["goal_assessment_attempts"])
        self.assertEqual(platform.next_step(restored)["action"], "deliver_orientation")

    def test_report_view_explains_partial_score_instead_of_suppressing_it(self):
        state, _ = scenario_state()
        import learning_dashboard
        html = learning_dashboard.render_page(state, [learning_engine.metrics(state)])
        self.assertIn("目标测评成绩与补足路径", html)
        self.assertIn("30 / 100", html)
        self.assertIn("50%", html)
        self.assertIn("先教什么", html)
        self.assertNotIn("NaN", html)

    def test_no_target_or_evidence_means_needs_analysis_not_invented_score(self):
        state = learning_engine.new_state("Fictional new learner", "UTC")
        self.assertIsNone(learning_engine.metrics(state)["goal_assessment"]["score_pct"])
        self.assertEqual(platform.next_step(state)["action"], "clarify_goal_and_constraints")


if __name__ == "__main__":
    unittest.main()

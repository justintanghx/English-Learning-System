"""Executable catalogue contracts; fixtures contain no learner data."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import curriculum_runtime as curriculum
import learning_engine as engine


def fictional_state():
    state = engine.new_state("Fictional course learner", "UTC")
    state["learner_id"] = "fictional-curriculum-learner"
    state["status"] = "learning"
    goal = {
        "id": "fictional-goal", "title": "Understand workplace instructions",
        "frozen_at": "2026-01-01T09:00:00Z",
        "score_weights": {"listening": 0, "speaking": 0, "reading": 1, "writing": 0},
        "required_assessment_domains": ["language", "reading"],
        "atoms": [{"id": "atom-instruction", "title": "Identify and confirm an instruction",
                   "skill": "reading", "weight": 1, "critical": True, "prerequisites": [],
                   "criteria": {"kind": "objective", "min_items": 5, "min_percent": 80,
                                "required_checks": ["key_facts_correct", "within_allowed_conditions"]}}],
        "stages": [{"id": "stage-one", "title": "Understand instructions", "atom_ids": ["atom-instruction"]}],
        "units": [{"id": "unit-one", "planned_minutes": 20}],
        "remediation_limit": 2,
    }
    goal["definition_sha256"] = engine.goal_digest(goal)
    lesson = {
        "id": "lesson-one", "unit_id": "unit-one", "order": 1,
        "title": "Read an instruction and confirm the next action",
        "outcome": "Identify who does what and when in a short new workplace instruction.",
        "language_targets": ["Imperatives for required actions", "Times and deadline expressions"],
        "atom_ids": ["atom-instruction"], "prerequisite_lesson_ids": [],
        "budget": {"min_minutes": 8, "likely_minutes": 10, "max_minutes": 15},
        "content": [{"id": "content-video", "kind": "worked_example", "delivery_status": "planned",
                     "description": "A short original construction-site instruction with a marked time and action."}],
        "activities": [
            {"id": "act-video", "title": "Observe and explain", "kind": "input", "required": True,
             "minutes": 4, "content_ids": ["content-video"],
             "instructions": "Watch the short segment, pause, then explain the required action.",
             "evidence_required": True},
            {"id": "act-output", "title": "Transfer to a new instruction", "kind": "output", "required": True,
             "minutes": 6, "content_ids": ["content-video"],
             "instructions": "Read a different instruction and confirm its actor, action and deadline.",
             "evidence_required": True},
        ],
        "completion": {"required_activity_ids": ["act-video", "act-output"],
                       "evidence_requirements": ["Original explanations and transfer response retained"],
                       "rule": "Complete both activities with teacher-reviewed response evidence."},
        "assessment": {"kind": "practice", "task": "Confirm a new instruction",
                       "conditions": "Classroom practice; prompts are recorded and do not count as mastery evidence."},
        "media_slots": [{"id": "media-one", "kind": "video", "content_id": "content-video",
                         "activity_id": "act-video", "objective": "Connect words with an observable action",
                         "status": "planned"}],
    }
    lesson_two = copy.deepcopy(lesson)
    lesson_two.update(id="lesson-two", order=2, title="Confirm a changed schedule",
                      prerequisite_lesson_ids=["lesson-one"])
    plan = {
        "schema_version": "1.0", "id": "fictional-plan-v1", "learner_id": state["learner_id"],
        "goal_id": goal["id"], "goal_definition_sha256": goal["definition_sha256"],
        "title": "Fictional two-lesson course",
        "accepted_at": "2026-01-01T09:01:00Z", "acceptance_ref": "fictional-review-and-acceptance",
        "frozen_at": "2026-01-01T09:02:00Z",
        "stages": copy.deepcopy(goal["stages"]),
        "units": [{"id": "unit-one", "stage_id": "stage-one", "title": "Instruction essentials",
                   "outcome": "Identify and confirm an instruction and a changed schedule."}],
        "lessons": [lesson, lesson_two],
    }
    plan["definition_sha256"] = curriculum.plan_digest(plan)
    state.update(goal_versions=[goal], active_goal_id=goal["id"],
                 curriculum_plans=[plan], active_curriculum_id=plan["id"], lesson_events=[])
    return state


def event(eid="event-one", *, status="completed", lesson_id="lesson-one",
          at="2026-01-02T09:00:00Z", activities=None, minutes=10):
    acts = activities if activities is not None else ["act-video", "act-output"]
    return {"id": eid, "session_id": "session-" + eid, "plan_id": "fictional-plan-v1",
            "lesson_id": lesson_id, "occurred_at": at, "status": status, "actual_minutes": minutes,
            "completed_activity_ids": acts, "evidence_refs": ["fictional-evidence-" + eid],
            "activity_evidence": {a: ["fictional-evidence-" + eid + "-" + a] for a in acts},
            "completion_review": {"reviewer": "fictional-teacher", "criteria_met": True,
                                  "rationale": "Required response evidence checked against the frozen completion rule",
                                  "evidence_ref": "fictional-review-" + eid},
            "resume_activity_id": None if status == "completed" else "act-output"}


def completed_required_only_state():
    """Two valid completed lessons, each with a four-minute optional task left."""
    state = fictional_state()
    plan = state["curriculum_plans"][0]
    for lesson in plan["lessons"]:
        lesson["activities"][0]["required"] = False
        lesson["completion"]["required_activity_ids"] = ["act-output"]
        lesson["completion"]["rule"] = "Complete the required output; the optional example remains planned work."
        lesson["completion"]["evidence_requirements"] = ["Reviewed required output retained."]
    plan["definition_sha256"] = curriculum.plan_digest(plan)
    state["lesson_events"] = [
        event("required-one", activities=["act-output"], minutes=6),
        event("required-two", lesson_id="lesson-two", at="2026-01-02T09:30:00Z",
              activities=["act-output"], minutes=6),
    ]
    return state


def revise(state, *, changed=False):
    previous = state["curriculum_plans"][-1]
    plan = copy.deepcopy(previous)
    plan.update(id="fictional-plan-v2", supersedes_plan_id=previous["id"],
                frozen_at="2026-01-03T09:02:00Z", accepted_at="2026-01-03T09:01:00Z",
                acceptance_ref="fictional-review-of-new-catalogue")
    plan["change"] = {"prior_plan_sha256": previous["definition_sha256"],
                      "reason": "A learner-approved change of schedule",
                      "approved_at": "2026-01-03T09:01:00Z",
                      "approval_ref": "fictional-explicit-approval",
                      "lesson_mapping": {l["id"]: l["id"] for l in previous["lessons"]}}
    if changed:
        plan["lessons"][0]["outcome"] = "Interpret a more demanding changed instruction."
    plan["definition_sha256"] = curriculum.plan_digest(plan)
    state["curriculum_plans"].append(plan)
    state["active_curriculum_id"] = plan["id"]
    return plan


def approve_teaching_budget(state, plan, unit_minutes=25):
    plan["teaching_budget"] = {
        "schema_version": "1.0", "baseline_goal_sha256": state["goal_versions"][0]["definition_sha256"],
        "unit_minutes": {"unit-one": unit_minutes}, "reason": "Allow more supported practice within the same goal",
        "authorization_ref": plan["change"]["approval_ref"], "authorized_at": plan["change"]["approved_at"],
    }
    plan["definition_sha256"] = curriculum.plan_digest(plan)


def readiness(eid="readiness-one", *, status="ready", lesson_id="lesson-one",
              plan_id="fictional-plan-v1", at="2026-01-02T09:05:00Z"):
    return {"id": eid, "learner_id": "fictional-curriculum-learner", "goal_id": "fictional-goal",
            "plan_id": plan_id, "lesson_id": lesson_id, "occurred_at": at, "status": status,
            "evidence_refs": ["fictional-readiness-evidence-" + eid],
            "reason": "Teacher reviewed the learner's prerequisite performance."}


class CurriculumTests(unittest.TestCase):
    def test_legacy_archive_stays_unmodified_and_not_planned(self):
        state = engine.new_state()
        saved = copy.deepcopy(state)
        self.assertEqual([], curriculum.validate_state(state))
        self.assertIsNone(curriculum.curriculum_metrics(state)["course_pct"])
        self.assertEqual(state, saved)

    def test_frozen_catalogue_is_complete_and_has_stable_next_lesson(self):
        state = fictional_state()
        self.assertEqual([], curriculum.validate_state(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["next_lesson"]["id"], "lesson-one")
        self.assertEqual(metrics["planned_minutes"], {"min_minutes": 16, "likely_minutes": 20, "max_minutes": 30})
        self.assertEqual(metrics["completed_unit_ids"], [])
        self.assertEqual(metrics["total_lessons"], 2)

    def test_silent_catalogue_rewrite_rejected(self):
        state = fictional_state()
        state["curriculum_plans"][0]["lessons"][0]["title"] = "Unexpected different lesson"
        self.assertTrue(any("digest" in e for e in curriculum.validate_state(state)))

    def test_unknown_reference_and_cycle_are_rejected(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][0]["prerequisite_lesson_ids"] = ["lesson-two"]
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("cycles" in e for e in curriculum.validate_state(state)))
        plan["lessons"][0]["prerequisite_lesson_ids"] = ["absent"]
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("prerequisite" in e for e in curriculum.validate_state(state)))

    def test_goal_unit_denominator_and_activity_budget_cannot_drift(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][0]["budget"]["likely_minutes"] = 11
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        errors = curriculum.validate_state(state)
        self.assertTrue(any("activity minutes" in e for e in errors))
        self.assertTrue(any("planned_minutes" in e for e in errors))

    def test_partial_resume_and_completion_are_separate(self):
        state = fictional_state()
        state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=4)]
        self.assertEqual([], curriculum.validate_state(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["completed_lessons"], 0)
        self.assertEqual(metrics["actual_minutes"], 4)
        self.assertEqual(metrics["next_lesson"]["resume_activity_id"], "act-output")
        self.assertEqual(metrics["remaining_minutes"]["likely_minutes"], 16)
        state["lesson_events"].append(event("finish", at="2026-01-02T10:00:00Z",
                                            activities=["act-output"], minutes=6))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["completed_lessons"], 1)
        self.assertEqual(metrics["course_pct"], 50)
        self.assertEqual(metrics["next_lesson"]["id"], "lesson-two")
        self.assertEqual(metrics["actual_minutes"], 10)

    def test_watching_or_elapsed_time_cannot_complete_a_lesson(self):
        state = fictional_state()
        state["lesson_events"] = [event(activities=["act-video"])]
        self.assertTrue(any("required activities" in e for e in curriculum.validate_state(state)))
        state["lesson_events"] = [event()]
        state["lesson_events"][0]["activity_evidence"] = {}
        self.assertTrue(any("activity evidence" in e for e in curriculum.validate_state(state)))

    def test_same_event_is_idempotent_but_conflicting_same_id_rejected(self):
        state = fictional_state()
        first = event()
        state["lesson_events"] = [first, copy.deepcopy(first)]
        self.assertEqual(curriculum.curriculum_metrics(state)["actual_minutes"], 10)
        state["lesson_events"][1]["actual_minutes"] = 12
        self.assertTrue(any("conflicts" in e for e in curriculum.validate_state(state)))

    def test_prerequisites_cannot_be_completed_by_later_evidence(self):
        state = fictional_state()
        state["lesson_events"] = [event("second", lesson_id="lesson-two"),
                                 event("first", at="2026-01-02T10:00:00Z")]
        self.assertTrue(any("precedes prerequisite" in e for e in curriculum.validate_state(state)))

    def test_completed_lessons_complete_unit_but_not_mastery(self):
        state = fictional_state()
        state["lesson_events"] = [event(), event("second", lesson_id="lesson-two", at="2026-01-02T10:00:00Z")]
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["completed_unit_ids"], ["unit-one"])
        self.assertEqual(metrics["course_pct"], 100)
        self.assertIsNone(metrics["next_lesson"])
        self.assertEqual(engine.metrics(state)["mastery_pct"], 0)

    def test_explicit_revision_preserves_history_and_maps_only_unchanged_lesson(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        previous = copy.deepcopy(state["curriculum_plans"][0])
        revise(state)
        self.assertEqual([], curriculum.validate_state(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["completed_lessons"], 1)
        self.assertEqual(metrics["actual_minutes"], 10)
        self.assertEqual(metrics["current_plan_actual_minutes"], 0)
        self.assertEqual(state["curriculum_plans"][0], previous)
        self.assertEqual(curriculum.curriculum_metrics(state, previous["id"])["actual_minutes"], 10)
        state = fictional_state()
        state["lesson_events"] = [event()]
        revise(state, changed=True)
        self.assertEqual(curriculum.curriculum_metrics(state)["completed_lessons"], 0)

    def test_future_edit_preserves_paused_cursor_material_and_evidence(self):
        state = fictional_state()
        item = event(status="paused", activities=["act-video"], minutes=4)
        item["material_bindings"] = [{
            "content_id": "content-video", "source_ref": "fictional-original-video",
            "content_sha256": "a" * 64, "verified_at": "2026-01-02T08:59:00Z",
            "verification_ref": "fictional-review", "reviewer": "fictional-teacher",
            "same_spec_confirmed": True}]
        state["lesson_events"] = [item]
        original = copy.deepcopy(state)
        plan = revise(state)
        plan["lessons"][1]["activities"][1]["instructions"] += " Also confirm the revised inspection date."
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertEqual([], curriculum.validate_state(state))
        lesson = curriculum.curriculum_metrics(state)["next_lesson"]
        self.assertEqual(lesson["status"], "paused")
        self.assertEqual(lesson["resume_activity_id"], "act-output")
        self.assertEqual(lesson["completed_activity_ids"], ["act-video"])
        self.assertEqual(lesson["activity_evidence"], item["activity_evidence"])
        self.assertEqual(lesson["material_bindings"][0]["source_event_id"], item["id"])
        self.assertEqual(lesson["remaining_minutes"]["likely_minutes"], 6)
        self.assertEqual(lesson["actual_minutes"], 4)
        self.assertEqual(lesson["current_plan_actual_minutes"], 0)
        self.assertEqual(state["curriculum_plans"][0], original["curriculum_plans"][0])
        self.assertEqual(state["lesson_events"], original["lesson_events"])

    def test_schedule_and_title_changes_preserve_completed_work(self):
        state = fictional_state()
        state["lesson_events"] = [event(), event("second", lesson_id="lesson-two", at="2026-01-02T10:00:00Z")]
        plan = revise(state)
        plan["lessons"][0]["title"] = "A clearer display title"
        plan["lessons"][0]["activities"][0]["title"] = "A clearer activity label"
        plan["lessons"][1]["prerequisite_lesson_ids"] = []
        plan["lessons"][1]["not_before"] = "2026-01-03T10:00:00Z"
        plan["lessons"][0]["activities"][0]["minutes"] = 9
        plan["lessons"][0]["budget"] = {"min_minutes": 12, "likely_minutes": 15, "max_minutes": 20}
        approve_teaching_budget(state, plan)
        self.assertEqual([], curriculum.validate_state(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["completed_lessons"], 2)
        self.assertEqual(metrics["actual_minutes"], 20)
        self.assertEqual(metrics["current_plan_actual_minutes"], 0)
        self.assertEqual(metrics["remaining_minutes"]["likely_minutes"], 0)

    def test_changed_activity_preserves_only_identical_activity_evidence(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        plan = revise(state)
        plan["lessons"][0]["activities"][1]["instructions"] += " Explain an additional changed constraint."
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        metrics = curriculum.curriculum_metrics(state)
        lesson = metrics["lessons"][0]
        self.assertEqual(lesson["status"], "partial")
        self.assertEqual(lesson["completed_activity_ids"], ["act-video"])
        self.assertEqual(set(lesson["activity_evidence"]), {"act-video"})
        self.assertIsNone(lesson["completed_at"])
        self.assertEqual(metrics["completed_lessons"], 0)
        empty_review = event("empty-new-review", at="2026-01-04T09:00:00Z", activities=[], minutes=0)
        empty_review["plan_id"] = plan["id"]
        state["lesson_events"].append(empty_review)
        self.assertTrue(any("required activities" in e for e in curriculum.validate_state(state)))
        empty_review.update(completed_activity_ids=["act-output"],
                            activity_evidence={"act-output": ["fictional-new-condition-response"]})
        self.assertEqual([], curriculum.validate_state(state))

    def test_changed_evidence_standard_and_retention_window_do_not_inherit_completion(self):
        state = fictional_state()
        state["lesson_events"] = [event(), event("second", lesson_id="lesson-two", at="2026-01-02T10:00:00Z")]
        plan = revise(state)
        plan["lessons"][0]["completion"]["evidence_requirements"].append("An independent unfamiliar transfer response")
        plan["lessons"][1]["release_condition"] = {"after_lesson_id": "lesson-one", "min_elapsed_hours": 168}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        metrics = curriculum.curriculum_metrics(state, at="2026-01-04T09:00:00Z")
        self.assertEqual(metrics["completed_lessons"], 0)
        self.assertEqual(metrics["lessons"][0]["completed_activity_ids"], [])
        self.assertEqual(metrics["lessons"][1]["completed_activity_ids"], [])
        self.assertEqual(metrics["lessons"][1]["availability"], "waiting_for_prerequisite")

    def test_actual_minutes_survive_revisions_removed_lessons_and_duplicate_replay(self):
        state = fictional_state()
        item = event(status="paused", activities=["act-video"], minutes=4)
        state["lesson_events"] = [item, copy.deepcopy(item)]
        plan = revise(state)
        finish = event("new-plan-finish", at="2026-01-04T09:00:00Z", activities=["act-output"], minutes=7)
        finish["plan_id"] = plan["id"]
        state["lesson_events"].append(finish)
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["actual_minutes"], 11)
        self.assertEqual(metrics["goal_actual_minutes"], 11)
        self.assertEqual(metrics["current_plan_actual_minutes"], 7)
        self.assertEqual(metrics["lessons"][0]["actual_minutes"], 11)
        self.assertEqual(metrics["lessons"][0]["current_plan_actual_minutes"], 7)
        self.assertEqual(metrics["completed_lessons"], 1)
        state = fictional_state()
        state["lesson_events"] = [event()]
        plan = revise(state)
        plan["lessons"][0]["id"] = "new-lesson"
        plan["lessons"][1]["prerequisite_lesson_ids"] = ["new-lesson"]
        plan["change"]["lesson_mapping"]["lesson-one"] = None
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["actual_minutes"], 10)
        self.assertEqual(metrics["current_plan_actual_minutes"], 0)
        self.assertEqual(sum(l["actual_minutes"] for l in metrics["lessons"]), 0)

    def test_remaining_estimate_uses_unfinished_evidenced_activities_not_elapsed_time(self):
        state = fictional_state()
        state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=100)]
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["actual_minutes"], 100)
        self.assertEqual(metrics["remaining_minutes"], {"min_minutes": 12.8, "likely_minutes": 16, "max_minutes": 24})
        self.assertEqual(metrics["lessons"][0]["remaining_required_activity_ids"], ["act-output"])
        state["lesson_events"][0]["activity_evidence"] = {}
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["remaining_minutes"]["likely_minutes"], 20)
        self.assertEqual(metrics["lessons"][0]["remaining_required_activity_ids"], ["act-video", "act-output"])

    def test_completed_required_work_keeps_optional_budget_and_prerequisite_credit(self):
        state = completed_required_only_state()
        original = copy.deepcopy(state)
        self.assertEqual([], engine.validate(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(2, metrics["completed_lessons"])
        self.assertEqual(0, metrics["remaining_lessons"])
        self.assertEqual(100, metrics["course_pct"])
        self.assertEqual(60, metrics["course_minutes_pct"])
        self.assertEqual(8, metrics["remaining_minutes"]["likely_minutes"])
        self.assertEqual(12, metrics["actual_minutes"])
        self.assertEqual("lesson-one", metrics["next_lesson"]["id"])
        self.assertEqual(["act-video"], metrics["next_lesson"]["remaining_activity_ids"])
        self.assertEqual([], metrics["next_lesson"]["remaining_required_activity_ids"])
        # Unfinished optional work in lesson one cannot revoke the completed
        # prerequisite that allowed lesson two to be completed.
        self.assertEqual("ready", metrics["lessons"][1]["availability"])
        self.assertEqual(["unit-one"], metrics["completed_unit_ids"])
        self.assertEqual(original, state)

    def test_optional_activity_id_without_required_evidence_remains_unfinished(self):
        state = completed_required_only_state()
        state["lesson_events"][0]["completed_activity_ids"].append("act-video")
        self.assertEqual([], engine.validate(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(8, metrics["remaining_minutes"]["likely_minutes"])
        self.assertEqual(["act-video"], metrics["lessons"][0]["remaining_activity_ids"])
        state["lesson_events"][0]["activity_evidence"]["act-video"] = ["fictional-reviewed-optional-evidence"]
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(4, metrics["remaining_minutes"]["likely_minutes"])
        self.assertEqual("lesson-two", metrics["next_lesson"]["id"])
        self.assertEqual(100, metrics["course_pct"])
        self.assertEqual(80, metrics["course_minutes_pct"])

    def test_optional_completion_adds_only_real_minutes_without_reopening_lessons(self):
        state = completed_required_only_state()
        original_events = copy.deepcopy(state["lesson_events"])
        state["lesson_events"].append(event("later-optional", at="2026-01-03T09:00:00Z",
                                            activities=["act-video"], minutes=4))
        self.assertEqual([], engine.validate(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(2, metrics["completed_lessons"])
        self.assertEqual(100, metrics["course_pct"])
        self.assertEqual(80, metrics["course_minutes_pct"])
        self.assertEqual(4, metrics["remaining_minutes"]["likely_minutes"])
        self.assertEqual(16, metrics["actual_minutes"])
        self.assertEqual("lesson-two", metrics["next_lesson"]["id"])
        self.assertEqual(original_events[0]["occurred_at"], metrics["lessons"][0]["completed_at"])
        self.assertEqual(original_events, state["lesson_events"][:2])

    def test_activity_budget_can_finish_before_logical_completion_review(self):
        state = fictional_state()
        state["lesson_events"] = [event(), event("pending-review", lesson_id="lesson-two",
            at="2026-01-02T09:30:00Z")]
        state["lesson_events"][-1]["status"] = "partial"
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(50, metrics["course_pct"])
        self.assertEqual(100, metrics["course_minutes_pct"])
        self.assertEqual(0, metrics["remaining_minutes"]["likely_minutes"])
        self.assertEqual(1, metrics["remaining_lessons"])
        self.assertEqual("lesson-two", metrics["next_lesson"]["id"])

    def test_global_actual_minutes_are_distinct_from_current_goal_and_plan(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        another_goal = copy.deepcopy(state["goal_versions"][0])
        another_goal["id"] = "fictional-other-goal"
        another_goal["definition_sha256"] = engine.goal_digest(another_goal)
        state["goal_versions"].append(another_goal)
        another_plan = copy.deepcopy(state["curriculum_plans"][0])
        another_plan.update(id="fictional-other-plan", goal_id=another_goal["id"],
                            goal_definition_sha256=another_goal["definition_sha256"])
        another_plan["definition_sha256"] = curriculum.plan_digest(another_plan)
        state["curriculum_plans"].append(another_plan)
        another_event = event("other-goal-work", minutes=12)
        another_event["plan_id"] = another_plan["id"]
        state["lesson_events"].append(another_event)
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["actual_minutes"], 22)
        self.assertEqual(metrics["goal_actual_minutes"], 10)
        self.assertEqual(metrics["current_plan_actual_minutes"], 10)

    def test_remaining_budget_stays_finite_despite_float_equality_tolerance(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][0]["activities"][0]["minutes"] += 0.0000005
        plan["lessons"][0]["budget"]["max_minutes"] = sys.float_info.max
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertEqual([], curriculum.validate_state(state))
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["remaining_minutes"]["max_minutes"], sys.float_info.max)
        json.dumps(metrics, allow_nan=False)

    def test_budget_can_change_with_approved_revision_without_goal_rewrite(self):
        state = fictional_state()
        original_goal = copy.deepcopy(state["goal_versions"][0])
        plan = revise(state)
        plan["lessons"][1]["activities"][1]["minutes"] += 5
        plan["lessons"][1]["budget"]["likely_minutes"] += 5
        plan["lessons"][1]["budget"]["max_minutes"] += 5
        approve_teaching_budget(state, plan)
        self.assertEqual([], curriculum.validate_state(state))
        self.assertEqual(state["goal_versions"][0], original_goal)
        self.assertEqual(curriculum.curriculum_metrics(state)["planned_minutes"]["likely_minutes"], 25)

    def test_budget_requires_exact_coverage_authorization_time_and_goal_seal(self):
        mutations = [
            ("wrong_goal", lambda b: b.update(baseline_goal_sha256="0" * 64)),
            ("wrong_authority", lambda b: b.update(authorization_ref="another-approval")),
            ("wrong_time", lambda b: b.update(authorized_at="2026-01-03T09:00:00Z")),
            ("missing_unit", lambda b: b.update(unit_minutes={})),
            ("wrong_total", lambda b: b.update(unit_minutes={"unit-one": 21})),
            ("zero", lambda b: b.update(unit_minutes={"unit-one": 0})),
            ("infinite", lambda b: b.update(unit_minutes={"unit-one": float("inf")})),
        ]
        for label, mutate in mutations:
            with self.subTest(label=label):
                state = fictional_state()
                plan = revise(state)
                approve_teaching_budget(state, plan, 20)
                mutate(plan["teaching_budget"])
                try:
                    plan["definition_sha256"] = curriculum.plan_digest(plan)
                except ValueError:
                    pass
                self.assertTrue(curriculum.validate_state(state))
        state = fictional_state()
        plan = revise(state)
        approve_teaching_budget(state, plan, 20)
        plan["change"]["approved_at"] = plan["teaching_budget"]["authorized_at"] = "2025-12-31T09:00:00Z"
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("revision window" in e for e in curriculum.validate_state(state)))
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["teaching_budget"] = {"schema_version": "1.0", "unit_minutes": {"unit-one": 20}}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("approved curriculum revision" in e for e in curriculum.validate_state(state)))

    def test_needs_support_blocks_dependents_even_after_lesson_completion(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        state["readiness_events"] = [readiness(status="needs_support")]
        blocked = curriculum.curriculum_metrics(state, at="2026-01-02T09:06:00Z")
        self.assertEqual(blocked["completed_lessons"], 1)
        self.assertIsNone(blocked["next_lesson"])
        self.assertEqual(blocked["lessons"][0]["readiness_status"], "needs_support")
        before = curriculum.curriculum_metrics(state, at="2026-01-02T09:01:00Z")
        self.assertEqual(before["next_lesson"]["id"], "lesson-two")
        state["readiness_events"].append(readiness("support-resolved", at="2026-01-02T09:10:00Z"))
        resumed = curriculum.curriculum_metrics(state, at="2026-01-02T09:11:00Z")
        self.assertEqual(resumed["next_lesson"]["id"], "lesson-two")
        self.assertEqual(resumed["lessons"][0]["readiness_event_id"], "support-resolved")
        self.assertEqual(engine.metrics(state)["mastery_pct"], 0)

    def test_explicit_ready_gate_and_default_completed_gate_stay_distinct(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][1]["prerequisite_requirements"] = {"lesson-one": "ready"}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        state["lesson_events"] = [event(status="partial", activities=["act-video"], minutes=4)]
        state["readiness_events"] = [readiness()]
        second = event("ready-dependent", lesson_id="lesson-two", at="2026-01-02T09:10:00Z")
        state["lesson_events"].append(second)
        self.assertEqual([], curriculum.validate_state(state))
        self.assertEqual(curriculum.curriculum_metrics(state)["lessons"][0]["status"], "partial")
        plan["lessons"][1]["prerequisite_requirements"] = {"lesson-one": "completed"}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("precedes prerequisite" in e for e in curriculum.validate_state(state)))
        state["lesson_events"] = [event()]
        state["readiness_events"] = []
        plan["lessons"][1]["prerequisite_requirements"] = {"lesson-one": "ready"}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertIsNone(curriculum.curriculum_metrics(state)["next_lesson"])

    def test_ready_does_not_bypass_retention_interval_or_completion_timestamp(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][1]["prerequisite_requirements"] = {"lesson-one": "ready"}
        plan["lessons"][1]["release_condition"] = {"after_lesson_id": "lesson-one", "min_elapsed_hours": 168}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        state["readiness_events"] = [readiness()]
        metrics = curriculum.curriculum_metrics(state, at="2026-01-10T09:00:00Z")
        self.assertEqual(metrics["lessons"][1]["availability"], "waiting_for_prerequisite")
        state["lesson_events"] = [event()]
        metrics = curriculum.curriculum_metrics(state, at="2026-01-03T09:00:00Z")
        self.assertEqual(metrics["lessons"][1]["availability"], "waiting_for_date")
        self.assertEqual(metrics["lessons"][1]["available_at"], "2026-01-09T09:00:00+00:00")

    def test_readiness_carries_only_through_equivalent_task_revision(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        state["readiness_events"] = [readiness(status="needs_support")]
        plan = revise(state)
        plan["lessons"][0]["title"] = "Schedule label changed"
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(metrics["lessons"][0]["readiness_status"], "needs_support")
        self.assertIsNone(metrics["next_lesson"])
        plan["lessons"][0]["assessment"]["conditions"] += " This now requires an unaided response."
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        metrics = curriculum.curriculum_metrics(state)
        self.assertIsNone(metrics["lessons"][0]["readiness_status"])
        self.assertEqual(metrics["lessons"][0]["completed_activity_ids"], [])
        self.assertEqual(metrics["lessons"][1]["availability"], "waiting_for_prerequisite")

    def test_future_readiness_cannot_retroactively_authorize_participation(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][1]["prerequisite_requirements"] = {"lesson-one": "ready"}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        state["readiness_events"] = [readiness(at="2026-01-02T10:00:00Z")]
        state["lesson_events"] = [event("too-early", lesson_id="lesson-two", at="2026-01-02T09:00:00Z")]
        self.assertTrue(any("precedes prerequisite" in e for e in curriculum.validate_state(state)))
        state["lesson_events"][0]["occurred_at"] = "2026-01-02T10:01:00Z"
        self.assertEqual([], curriculum.validate_state(state))
        state["readiness_events"].append(readiness("later-support", status="needs_support", at="2026-01-02T11:00:00Z"))
        self.assertEqual([], curriculum.validate_state(state))
        self.assertEqual(curriculum.curriculum_metrics(state, at="2026-01-02T09:30:00Z")["actual_minutes"], 0)

    def test_readiness_rejects_conflicting_ids_identity_time_or_missing_evidence(self):
        for patch in ({"learner_id": "another-learner"}, {"goal_id": "another-goal"},
                      {"status": "mastered"}, {"evidence_refs": []}, {"reason": ""},
                      {"occurred_at": "2026-01-01T08:00:00Z"}, {"occurred_at": "2026-01-02T09:05:00"}):
            with self.subTest(patch=patch):
                state = fictional_state()
                item = readiness()
                item.update(patch)
                state["readiness_events"] = [item]
                self.assertTrue(curriculum.validate_state(state))
        state = fictional_state()
        state["readiness_events"] = [readiness(), readiness()]
        self.assertTrue(any("unique stable ids" in e for e in curriculum.validate_state(state)))
        state["readiness_events"] = [readiness(), readiness("conflict", status="needs_support")]
        self.assertTrue(any("same instant" in e for e in curriculum.validate_state(state)))
        revise(state)
        state["readiness_events"] = [readiness(at="2026-01-04T09:00:00Z")]
        self.assertTrue(any("superseded" in e for e in curriculum.validate_state(state)))

    def test_readiness_requirements_cannot_reference_unlisted_or_unknown_prerequisite(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][0]["prerequisite_requirements"] = {"lesson-two": "ready"}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("prerequisite_requirements" in e for e in curriculum.validate_state(state)))

    def test_revision_requires_explicit_approval_and_complete_mapping(self):
        state = fictional_state()
        plan = revise(state)
        del plan["change"]["approval_ref"]
        plan["change"]["lesson_mapping"] = {"lesson-one": "lesson-one"}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        errors = curriculum.validate_state(state)
        self.assertTrue(any("approval" in e for e in errors))
        self.assertTrue(any("every previous lesson" in e for e in errors))

    def test_no_parallel_replacement_or_silent_pointer_rollback(self):
        state = fictional_state()
        revise(state)
        state["active_curriculum_id"] = "fictional-plan-v1"
        self.assertTrue(any("roll back" in e for e in curriculum.validate_state(state)))
        state = fictional_state()
        plan = copy.deepcopy(state["curriculum_plans"][0])
        plan["id"] = "surprise-plan"
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        state["curriculum_plans"].append(plan)
        self.assertTrue(any("approved revision" in e for e in curriculum.validate_state(state)))

    def test_old_window_cannot_keep_writing_superseded_course(self):
        state = fictional_state()
        revise(state)
        state["lesson_events"] = [event(at="2026-01-04T09:00:00Z")]
        self.assertTrue(any("superseded" in e for e in curriculum.validate_state(state)))

    def test_malformed_fields_fail_closed_without_exception(self):
        state = fictional_state()
        state["active_curriculum_id"] = []
        self.assertTrue(curriculum.validate_state(state))

    def test_completed_lesson_requires_teacher_criteria_review(self):
        state = fictional_state()
        item = event()
        del item["completion_review"]
        state["lesson_events"] = [item]
        self.assertTrue(any("criteria review" in e for e in curriculum.validate_state(state)))

    def test_material_readiness_is_not_invented(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][0]["content"][0]["delivery_status"] = "ready"
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        self.assertTrue(any("actual source_ref" in e for e in curriculum.validate_state(state)))

    def test_delayed_lesson_keeps_its_place_without_early_completion(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][1]["release_condition"] = {"after_lesson_id": "lesson-one", "min_elapsed_hours": 168}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        state["lesson_events"] = [event()]
        early = curriculum.curriculum_metrics(state, at="2026-01-03T09:00:00Z")
        self.assertIsNone(early["next_lesson"])
        self.assertEqual(early["next_available_at"], "2026-01-09T09:00:00+00:00")
        ready = curriculum.curriculum_metrics(state, at="2026-01-09T09:00:00Z")
        self.assertEqual(ready["next_lesson"]["id"], "lesson-two")
        state["lesson_events"].append(event("too-early", lesson_id="lesson-two", at="2026-01-03T10:00:00Z"))
        self.assertTrue(any("release window" in e for e in curriculum.validate_state(state)))

    def test_ready_material_binding_preserves_frozen_catalogue(self):
        state = fictional_state()
        before = copy.deepcopy(state["curriculum_plans"][0])
        item = event(status="partial", activities=["act-video"], minutes=4)
        item["material_bindings"] = [{
            "content_id": "content-video", "source_ref": "fictional-original-video",
            "content_sha256": "a" * 64, "verified_at": "2026-01-02T08:59:00Z",
            "verification_ref": "fictional-media-review", "reviewer": "fictional-teacher",
            "same_spec_confirmed": True, "media_id": "media-one",
        }]
        state["lesson_events"] = [item]
        metrics = curriculum.curriculum_metrics(state)
        self.assertEqual(state["curriculum_plans"][0], before)
        self.assertEqual(metrics["lessons"][0]["material_bindings"][0]["resolved_status"], "ready")
        self.assertEqual(metrics["lessons"][0]["content"][0]["delivery_status"], "planned")
        self.assertEqual(metrics["completed_lessons"], 0)
        item["material_bindings"][0]["same_spec_confirmed"] = False
        self.assertTrue(any("equivalence" in e for e in curriculum.validate_state(state)))

    def test_early_partial_evidence_cannot_become_delayed_completion(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        plan["lessons"][1]["release_condition"] = {"after_lesson_id": "lesson-one", "min_elapsed_hours": 168}
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        early = event("early-work", status="partial", lesson_id="lesson-two", at="2026-01-03T09:00:00Z")
        finish = event("late-review", lesson_id="lesson-two", at="2026-01-09T09:00:00Z", activities=[], minutes=0)
        finish["evidence_refs"] = []
        state["lesson_events"] = [event(), early, finish]
        self.assertTrue(any("release window" in e for e in curriculum.validate_state(state)))
        early["occurred_at"] = "2026-01-09T09:00:00Z"
        finish["occurred_at"] = "2026-01-09T09:01:00Z"
        self.assertEqual([], curriculum.validate_state(state))

    def test_advance_material_preparation_does_not_bypass_lesson_gate(self):
        state = fictional_state()
        item = event("prepare", status="partial", lesson_id="lesson-two", activities=[], minutes=0)
        item.update(evidence_refs=[], activity_evidence={}, material_bindings=[{
            "content_id": "content-video", "source_ref": "fictional-prepared-media",
            "content_sha256": "b" * 64, "verified_at": "2026-01-02T08:59:00Z",
            "verification_ref": "fictional-media-review", "reviewer": "fictional-teacher",
            "same_spec_confirmed": True, "media_id": "media-one"}])
        state["lesson_events"] = [item]
        self.assertEqual([], curriculum.validate_state(state))
        item["actual_minutes"] = 1
        self.assertTrue(any("prerequisite completion" in e for e in curriculum.validate_state(state)))

    def test_active_catalogue_pointer_cannot_be_silently_removed(self):
        state = fictional_state()
        state["active_curriculum_id"] = None
        self.assertTrue(any("active_curriculum_id is required" in e for e in engine.validate(state)))

    def test_multigeneration_history_cannot_credit_one_source_to_two_lessons(self):
        """A restored task can continue once; a separately planned repetition needs new work."""
        from test_goal_management import proposal_spec, acceptance, apply, goals, BASE

        def accept_spec(state, spec, revision_id, at):
            pending = apply(state, goals.propose(state, spec, BASE))
            approved = acceptance(pending, revision_id, at, proposal_id=spec["id"])
            return apply(pending, goals.accept(pending, approved, BASE))

        for status, minutes, activities in (("completed", 10, ["act-video", "act-output"]),
                                             ("paused", 4, ["act-video"])):
            with self.subTest(status=status):
                initial = fictional_state()
                initial["lesson_events"] = [event(status=status, activities=activities, minutes=minutes)]
                original_events = copy.deepcopy(initial["lesson_events"])
                original_plan = copy.deepcopy(initial["curriculum_plans"][0])

                # Retire the task from an intermediate course without deleting its work.
                retire = proposal_spec(initial, "retire-source", at="2026-01-04T09:00:00Z")
                retire["proposed_curriculum"]["lessons"][0]["id"] = "lesson-intermediate"
                retire["proposed_curriculum"]["lessons"][1]["prerequisite_lesson_ids"] = ["lesson-intermediate"]
                retire["lesson_mapping"]["lesson-one"] = None
                middle = accept_spec(initial, retire, "retire-source-revision", "2026-01-04T09:05:00Z")

                # A later accepted rollback explicitly resumes the original historical task.
                restore = proposal_spec(middle, "restore-source", at="2026-01-06T09:00:00Z")
                restore.update(change_kind="rollback", rollback_of_goal_id=initial["active_goal_id"])
                restore["proposed_goal"] = {**copy.deepcopy(initial["goal_versions"][0]), "id": "goal-source-restored"}
                restore["proposed_curriculum"] = {**copy.deepcopy(original_plan), "id": "plan-source-restored"}
                restore["lesson_mapping"] = {"lesson-intermediate": None, "lesson-two": "lesson-two"}
                historical = {"from_plan_id": original_plan["id"],
                              "from_plan_sha256": original_plan["definition_sha256"],
                              "from_lesson_id": "lesson-one", "to_lesson_id": "lesson-one"}
                restore["historical_lesson_mappings"] = [historical]
                restored = accept_spec(middle, restore, "restore-source-revision", "2026-01-06T09:05:00Z")

                # Carry the restored task through another generation; add a fresh repetition.
                repeat = proposal_spec(restored, "new-repetition", at="2026-01-08T09:00:00Z")
                repeat["proposed_goal"]["units"][0]["planned_minutes"] = 30
                extra = copy.deepcopy(repeat["proposed_curriculum"]["lessons"][0])
                extra.update(id="lesson-separate-repetition", order=3,
                             title="A separately planned repetition requiring its own work")
                repeat["proposed_curriculum"]["lessons"].append(extra)
                current = accept_spec(restored, repeat, "new-repetition-revision", "2026-01-08T09:05:00Z")
                self.assertEqual([], curriculum.validate_state(current))
                course = curriculum.curriculum_metrics(current)
                continued = next(lesson for lesson in course["lessons"] if lesson["id"] == "lesson-one")
                separate = next(lesson for lesson in course["lessons"] if lesson["id"] == extra["id"])
                self.assertEqual(status, continued["status"])
                self.assertEqual(set(activities), set(continued["completed_activity_ids"]))
                self.assertEqual("act-output" if status == "paused" else None, continued["resume_activity_id"])
                self.assertEqual("planned", separate["status"])
                self.assertEqual([], separate["completed_activity_ids"])
                self.assertEqual(0, separate["actual_minutes"])
                self.assertEqual(minutes, course["actual_minutes"])
                self.assertEqual(minutes, sum(lesson["actual_minutes"] for lesson in course["lessons"]))
                self.assertEqual(1 if status == "completed" else 0, course["completed_lessons"])
                self.assertEqual(original_events, current["lesson_events"])
                self.assertEqual([], current["observations"])

                # A resealed hand-written target must not reuse that older ancestor a second time.
                forged = copy.deepcopy(current)
                target = forged["curriculum_plans"][-1]
                target["change"]["historical_lesson_mappings"] = [{**historical, "to_lesson_id": extra["id"]}]
                target["definition_sha256"] = curriculum.plan_digest(target)
                forged["goal_revisions"][-1]["to_plan_sha256"] = target["definition_sha256"]
                errors = curriculum.validate_state(forged)
                self.assertTrue(any("lineage" in error.lower() for error in errors), errors)
                with self.assertRaisesRegex(ValueError, "lineage"):
                    curriculum.curriculum_metrics(forged)
                self.assertEqual(original_events, forged["lesson_events"])

    def test_cli_seals_new_file_without_rewriting_original(self):
        state = fictional_state()
        del state["curriculum_plans"][0]["definition_sha256"]
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / "input.json", Path(directory) / "sealed.json"
            source.write_text(json.dumps(state), encoding="utf-8")
            original = source.read_bytes()
            result = subprocess.run([sys.executable, "-B", str(SKILL_ROOT / "scripts/curriculum_runtime.py"),
                                     "seal", str(source), "--out", str(target)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(source.read_bytes(), original)
            sealed = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual([], curriculum.validate_state(sealed))


if __name__ == "__main__":
    unittest.main()

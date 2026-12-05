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
        self.assertEqual(metrics["remaining_minutes"]["likely_minutes"], 20)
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
        self.assertEqual(metrics["actual_minutes"], 0)
        self.assertEqual(state["curriculum_plans"][0], previous)
        self.assertEqual(curriculum.curriculum_metrics(state, previous["id"])["actual_minutes"], 10)
        state = fictional_state()
        state["lesson_events"] = [event()]
        revise(state, changed=True)
        self.assertEqual(curriculum.curriculum_metrics(state)["completed_lessons"], 0)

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

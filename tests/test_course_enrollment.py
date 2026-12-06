"""New target-led courses enter the established archive and revision machinery."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import course_enrollment as enrollment
import curriculum_runtime
import goal_management
import goal_assessment
import hashlib
import learning_archive
import learning_engine
import teaching_design

EXAMPLES = json.loads((SKILL_ROOT / "assets/teaching-scenarios.example.json").read_text(encoding="utf-8"))


def fixture(identity="office"):
    example = enrollment.example_bundle(identity)
    return copy.deepcopy(example["state"]), copy.deepcopy(example["spec"])


def apply(state, delta):
    output = copy.deepcopy(state)
    learning_archive._delta_event(output, {"event": delta})
    output["revision"] += 1
    output["updated_at"] = delta["occurred_at"]
    output["event_ids"].append(delta["event_id"])
    return output


def enrolled(identity="office"):
    state, spec = fixture(identity)
    return apply(state, enrollment.enroll_course(state, spec, "a" * 64))


def teaching_snapshot(state, *, last_answer_correct=True):
    lesson = state["teaching_lessons"][0]
    payload = teaching_design.start_session(lesson, state["learner_id"])
    sequence = 0
    def add(kind, **fields):
        nonlocal payload, sequence
        sequence += 1
        item = {"id": "class-event-" + str(sequence), "at": "2026-12-06T12:00:00+08:00", "type": kind, **fields}
        payload = teaching_design.apply_event(lesson, payload, item)
    for section in teaching_design.SECTIONS:
        add("delivered", section=section)
    for media in lesson.get("media", []):
        if media.get("required_for"):
            add("media_played", media_id=media["id"], audibility_confirmed=True)
    for index, a in enumerate(lesson["activities"]):
        add("show_practice", activity_id=a["id"])
        add("response", activity_id=a["id"], text="Fictional original response " + str(index))
        correct = index < len(lesson["activities"]) - 1 or last_answer_correct
        add("feedback", activity_id=a["id"], reviewer="fictional-teacher", specific_observation="The required details were reviewed.",
            acceptable_answer=a["acceptable_answer"], explanation=a["rationale"], next_action="Continue supported practice or later transfer as appropriate.", verdict="correct" if correct else "partial", needs_repair=not correct)
    return {"id": "snapshot-one", "session_id": "fictional-class-session", "revision": 0,
            "learner_id": state["learner_id"], "occurred_at": "2026-12-06T12:01:00+08:00", "payload": payload}


def review_spec(state, *, ready=True):
    course, packet = state["teaching_courses"][0], state["teaching_lessons"][0]
    mapping = course["curriculum_node_map"][packet["node_id"]]
    activities = list(mapping["activities"].values())
    return {"id": "class-review-one", "course_id": course["id"], "node_id": packet["node_id"],
            "occurred_at": "2026-12-06T12:05:00+08:00", "reviewer": "fictional-teacher",
            "evidence_ref": "fictional-specific-feedback", "evidence_refs": ["snapshot-one"],
            "next_action": "Continue the next task" if ready else "Reteach the misunderstood time relation; continue an independent branch.",
            "status": "ready" if ready else "needs_support", "lesson_status": "completed",
            "actual_minutes": 18, "actual_time_ref": "fictional-observed-interval-one", "session_id": "fictional-actual-class-one",
            "source_teaching_snapshot_id": "snapshot-one", "completed_activity_ids": activities,
            "activity_evidence": {aid: ["fictional-observation-" + aid] for aid in activities},
            "completion_review": {"reviewer": "fictional-teacher", "criteria_met": True, "rationale": "All planned classroom activities and feedback actually occurred; accuracy is tracked separately.", "evidence_ref": "fictional-activity-review"},
            "readiness_reason": "Original and repaired responses support continuing" if ready else "The final transfer response still confuses the time condition."}


class CourseEnrollmentTests(unittest.TestCase):
    def test_public_enrollment_example_exports_exact_source_hash_and_reviewable_delta(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "separate-fictional-office"
            command = [sys.executable, str(SKILL_ROOT / "scripts/course_enrollment.py"), "example", "office", "--out-dir", str(path)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)
            report = json.loads(result.stdout)
            state, raw = learning_archive.read_object(path / "checkpoint.initial.json")
            spec = json.loads((path / "enrollment.spec.json").read_text())
            delta = json.loads((path / "enrollment.event.json").read_text())
            self.assertEqual(learning_archive.raw_hash(raw), report["base_checkpoint_sha256"])
            self.assertEqual(delta, enrollment.enroll_course(state, spec, report["base_checkpoint_sha256"]))
            self.assertFalse(report["archive_written"])
            self.assertEqual([], learning_engine.validate(apply(state, delta)))
            repeat = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(2, repeat.returncode)

    def test_example_hash_binds_exported_bytes_with_windows_text_newlines(self):
        original_open = Path.open

        def windows_text_open(path, mode="r", **kwargs):
            if "b" not in mode and any(flag in mode for flag in "wax"):
                kwargs.setdefault("newline", "\r\n")
            return original_open(path, mode, **kwargs)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fictional-windows-export"
            with mock.patch.object(Path, "open", windows_text_open):
                report = enrollment.export_example("office", path)
            _, raw = learning_archive.read_object(path / "checkpoint.initial.json")
            delta, _ = learning_archive.read_object(path / "enrollment.event.json")
            self.assertEqual(learning_archive.raw_hash(raw), report["base_checkpoint_sha256"])
            self.assertEqual(learning_archive.raw_hash(raw), delta["base_checkpoint_sha256"])

    def test_public_native_forms_have_actual_items_or_declared_rubric_dimensions(self):
        for identity in ("travel", "office", "academic"):
            example = enrollment.example_bundle(identity)
            forms = {f["id"]: f for f in example["assessment_forms"]}
            for outcome in example["spec"]["assessment_plan"]["outcomes"]:
                task = outcome["tasks"][0]
                form = forms[task["form_id"]]
                if task.get("scoring_unit") == "items":
                    self.assertEqual(task["item_count"], len(form["items"]))
                    self.assertEqual(task["max_score"], sum(i["max_score"] for i in form["items"]))
                else:
                    self.assertEqual(set(outcome["success_criteria"]["required_dimensions"]), set(form["rubric"]["dimensions"]))

    def test_three_goals_enter_the_existing_course_engine_with_no_score_rewrite(self):
        for identity in ("travel", "office", "academic"):
            with self.subTest(identity=identity):
                state, spec = fixture(identity)
                before = copy.deepcopy((state, spec))
                delta = enrollment.enroll_course(state, spec, "a" * 64)
                result = apply(state, delta)
                self.assertEqual(before, (state, spec))
                self.assertEqual([], learning_engine.validate(result))
                self.assertEqual(spec["goal"]["atoms"], result["goal_versions"][0]["atoms"])
                self.assertEqual(spec["assessment_plan"], result["goal_assessment_plans"][0])
                self.assertEqual(spec["assessment_attempts"], result["goal_assessment_attempts"])
                metrics = curriculum_runtime.curriculum_metrics(result)
                self.assertEqual(len(spec["course"]["nodes"]), metrics["total_lessons"])
                self.assertEqual(spec["course"]["planned_minutes"], metrics["planned_minutes"]["likely_minutes"])
                self.assertEqual(0, metrics["actual_minutes"])
                self.assertEqual([], result["observations"])

    def test_acceptance_and_teacher_standards_cannot_be_invented(self):
        state, spec = fixture()
        del spec["goal"]["atoms"]
        with self.assertRaisesRegex(enrollment.EnrollmentError, "teacher must specify"):
            enrollment.enroll_course(state, spec, "a" * 64)
        state, spec = fixture()
        spec["course"]["status"] = "draft"
        with self.assertRaisesRegex(enrollment.EnrollmentError, "actual learner acceptance"):
            enrollment.enroll_course(state, spec, "a" * 64)
        state, spec = fixture()
        spec["acceptance_ref"] = "unrelated-agreement"
        with self.assertRaisesRegex(enrollment.EnrollmentError, "acceptance must match"):
            enrollment.enroll_course(state, spec, "a" * 64)

    def test_first_lesson_must_be_prepared_and_identities_must_match(self):
        state, spec = fixture()
        spec["lessons"] = []
        with self.assertRaisesRegex(enrollment.EnrollmentError, "prepare the first"):
            enrollment.enroll_course(state, spec, "a" * 64)
        state, spec = fixture()
        spec["lessons"][0]["goal_id"] = "someone-elses-goal"
        with self.assertRaisesRegex(enrollment.EnrollmentError, "another course or goal"):
            enrollment.enroll_course(state, spec, "a" * 64)

    def test_existing_goal_cannot_be_replaced_by_initial_enrollment(self):
        result = enrolled()
        _, spec = fixture()
        with self.assertRaisesRegex(enrollment.EnrollmentError, "goal_management"):
            enrollment.enroll_course(result, spec, "a" * 64)

    def test_compiled_goal_can_use_the_existing_goal_revision_workflow(self):
        state = enrolled()
        old_goal, old_plan = goal_management._active(state)
        goal, plan = copy.deepcopy(old_goal), copy.deepcopy(old_plan)
        goal.update(id="REVISED-GOAL", title="Revised communication priority")
        plan.update(id="REVISED-PLAN", title="A revised bounded course")
        proposal = {"id": "goal-change-proposal", "occurred_at": "2026-12-07T10:00:00+08:00", "request_ref": "fictional-new-goal-request", "reason": "The learner requested a revised use case.", "change_kind": "goal_revision", "proposed_goal": goal, "proposed_curriculum": plan,
                    "lesson_mapping": {l["id"]: l["id"] for l in plan["lessons"]},
                    "mappings": [{"from_atom_id": a["id"], "to_atom_id": a["id"], "status": "needs_check", "reason": "Verify applicability to the revised task", "evidence_ids": [], "next_check": "Use new material under the revised conditions"} for a in goal["atoms"]],
                    "constraints": {"session_minutes": 30, "weekly_minutes": 120}}
        proposed = apply(state, goal_management.propose(state, proposal, "b" * 64))
        saved = proposed["goal_proposals"][-1]
        decision = {"id": "accepted-goal-change", "proposal_id": saved["id"], "proposal_sha256": saved["definition_sha256"], "basis_sha256": saved["basis_sha256"], "accepted_at": "2026-12-07T10:05:00+08:00", "occurred_at": "2026-12-07T10:05:00+08:00", "authorization_kind": "learner_request", "acceptance_ref": "fictional-explicit-new-goal-request"}
        changed = apply(proposed, goal_management.accept(proposed, decision, "c" * 64))
        self.assertEqual([], learning_engine.validate(changed))
        self.assertEqual("REVISED-GOAL", changed["active_goal_id"])
        self.assertEqual(old_goal, changed["goal_versions"][0])
        self.assertEqual(old_plan, changed["curriculum_plans"][0])
        self.assertIsNone(changed.get("active_teaching_course_id"))

    def test_actual_classwork_updates_progress_without_inventing_ability(self):
        state = enrolled()
        state["teaching_sessions"] = [teaching_snapshot(state)]
        spec = review_spec(state)
        result = apply(state, enrollment.node_review_bridge(state, spec, "d" * 64))
        self.assertEqual([], learning_engine.validate(result))
        metrics = curriculum_runtime.curriculum_metrics(result, at=spec["occurred_at"])
        self.assertEqual(18, metrics["actual_minutes"])
        self.assertEqual(1, metrics["completed_lessons"])
        self.assertEqual([], result["observations"])
        self.assertEqual(state["goal_assessment_attempts"], result["goal_assessment_attempts"])
        self.assertEqual("ready", result["readiness_events"][-1]["status"])

    def test_completed_activities_with_a_remaining_gap_block_only_dependent_branch(self):
        state = enrolled("travel")
        state["teaching_sessions"] = [teaching_snapshot(state, last_answer_correct=False)]
        spec = review_spec(state, ready=False)
        result = apply(state, enrollment.node_review_bridge(state, spec, "d" * 64))
        metrics = curriculum_runtime.curriculum_metrics(result, at=spec["occurred_at"])
        self.assertEqual(1, metrics["completed_lessons"])
        rows = {r["id"]: r for r in metrics["lessons"]}
        self.assertEqual("waiting_for_prerequisite", rows["TEACH-TRAVEL-02"]["availability"])
        self.assertEqual("ready", rows["TR-N02"]["availability"])
        self.assertEqual([], result["observations"])

    def test_unresolved_responses_cannot_be_declared_ready(self):
        state = enrolled()
        state["teaching_sessions"] = [teaching_snapshot(state, last_answer_correct=False)]
        with self.assertRaisesRegex(enrollment.EnrollmentError, "unresolved teaching"):
            enrollment.node_review_bridge(state, review_spec(state), "d" * 64)

    def test_minutes_and_prior_snapshot_are_required_and_cannot_be_double_counted(self):
        state = enrolled()
        state["teaching_sessions"] = [teaching_snapshot(state)]
        spec = review_spec(state)
        del spec["actual_minutes"]
        with self.assertRaisesRegex(enrollment.EnrollmentError, "actual_minutes"):
            enrollment.node_review_bridge(state, spec, "d" * 64)
        spec = review_spec(state)
        spec["source_teaching_snapshot_id"] = "missing"
        with self.assertRaisesRegex(enrollment.EnrollmentError, "actual archived session"):
            enrollment.node_review_bridge(state, spec, "d" * 64)
        spec = review_spec(state)
        result = apply(state, enrollment.node_review_bridge(state, spec, "d" * 64))
        spec["id"] = "duplicate-time-with-new-id"
        with self.assertRaisesRegex(enrollment.EnrollmentError, "already counted"):
            enrollment.node_review_bridge(result, spec, "e" * 64)


if __name__ == "__main__":
    unittest.main()

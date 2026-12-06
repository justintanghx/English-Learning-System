"""Goal changes use fictional learning records and the ordinary archive path."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_curriculum_runtime import fictional_state, event, readiness, SKILL_ROOT
import curriculum_runtime as curriculum
import goal_management as goals
import learning_archive as archive
import learning_engine as engine

BASE = "a" * 64


def observation(identity="observation-one", at="2026-01-02T09:00:00Z", correct=5):
    return {"id": identity, "goal_id": "fictional-goal", "atom_id": "atom-instruction",
        "occurred_at": at, "valid": True, "independent": True, "unseen": True,
        "review_status": "reviewed", "evidence_ref": "fictional-original-" + identity,
        "task_fingerprint": hashlib.sha256(identity.encode()).hexdigest(), "context_id": "fictional-context-" + identity,
        "checks": {"key_facts_correct": True, "within_allowed_conditions": True}, "correct": correct, "total": 5}


def completed_with_optional_activity(*, lesson_id="lesson-one", minutes=20, assessment="practice"):
    state = fictional_state()
    goal, plan = state["goal_versions"][0], state["curriculum_plans"][0]
    lesson = next(l for l in plan["lessons"] if l["id"] == lesson_id)
    lesson["activities"].append({**copy.deepcopy(lesson["activities"][1]),
        "id": "optional-output", "title": "Optional independent confirmation",
        "minutes": minutes, "required": False, "evidence_required": False})
    lesson["budget"]["likely_minutes"] += minutes
    lesson["budget"]["max_minutes"] = max(lesson["budget"]["max_minutes"], lesson["budget"]["likely_minutes"])
    lesson["assessment"]["kind"] = assessment
    goal["units"][0]["planned_minutes"] += minutes
    goal["definition_sha256"] = engine.goal_digest(goal)
    plan["goal_definition_sha256"] = goal["definition_sha256"]
    plan["definition_sha256"] = curriculum.plan_digest(plan)
    state["lesson_events"] = [event(), event("finish-two", lesson_id="lesson-two", at="2026-01-02T09:30:00Z")]
    return state


def proposal_spec(state, identity="proposal-one", *, retained=False, at="2026-01-04T09:00:00Z"):
    goal = copy.deepcopy(next(g for g in state["goal_versions"] if g["id"] == state["active_goal_id"]))
    plan = copy.deepcopy(next(p for p in state["curriculum_plans"] if p["id"] == state["active_curriculum_id"]))
    goal.update(id="goal-" + identity, title="Revised workplace instruction goal " + identity)
    plan.update(id="plan-" + identity, title="Reviewed future course " + identity)
    source_atom = state["goal_versions"][-1]["atoms"][0]["id"]
    mapping = {"from_atom_id": source_atom, "to_atom_id": goal["atoms"][0]["id"],
        "status": "retained" if retained else "needs_check", "reason": "Check relevance to the revised communication task",
        "evidence_ids": [o["id"] for o in goals._source_observations(state, state["active_goal_id"])] if retained else [],
        "next_check": "Confirm a new instruction independently under the stated conditions"}
    if retained:
        mapping["review"] = {"reviewer": "fictional-teacher", "reviewed_at": at,
            "evidence_ref": "fictional-applicability-review", "context_matches": True, "conditions_match": True}
    return {"id": identity, "occurred_at": at, "request_ref": "fictional-learner-change-request",
        "reason": "The fictional learner requested a revised workplace priority", "change_kind": "goal_revision",
        "proposed_goal": goal, "proposed_curriculum": plan,
        "lesson_mapping": {l["id"]: l["id"] for l in plan["lessons"]}, "mappings": [mapping],
        "constraints": {"session_minutes": 15, "weekly_minutes": 75}}


def apply(state, delta):
    result = copy.deepcopy(state)
    archive._delta_event(result, {"event": delta})
    result["revision"] += 1
    result["updated_at"] = delta["occurred_at"]
    result["event_ids"].append(delta["event_id"])
    return result


def acceptance(state, identity="revision-one", at="2026-01-04T09:05:00Z", proposal_id=None):
    proposal = next((p for p in state["goal_proposals"] if p["id"] == proposal_id), state["goal_proposals"][-1])
    return {"id": identity, "proposal_id": proposal["id"], "proposal_sha256": proposal["definition_sha256"],
        "basis_sha256": proposal["basis_sha256"], "accepted_at": at, "occurred_at": at,
        "authorization_kind": "learner_request", "acceptance_ref": "fictional-explicit-learner-request"}


def accepted(state, spec=None):
    spec = spec or proposal_spec(state)
    pending = apply(state, goals.propose(state, spec, BASE))
    return apply(pending, goals.accept(pending, acceptance(pending), "b" * 64))


def expanded_spec(state):
    spec = proposal_spec(state)
    goal, plan = spec["proposed_goal"], spec["proposed_curriculum"]
    writing = {"id": "atom-writing", "title": "Write a concise work confirmation", "skill": "writing",
        "weight": 1, "critical": True, "prerequisites": ["atom-instruction"],
        "criteria": {"kind": "performance", "required_dimensions": ["task", "delivery", "organization", "language"],
                     "min_dimension_score": 3, "required_checks": ["key_facts_correct", "within_allowed_conditions"]}}
    goal["atoms"].append(writing)
    goal["score_weights"] = {"listening": 0, "speaking": 0, "reading": .5, "writing": .5}
    goal["required_assessment_domains"] = ["language", "reading", "writing"]
    goal["stages"][0]["atom_ids"].append("atom-writing")
    goal["units"][0]["planned_minutes"] = 30
    plan["stages"] = copy.deepcopy(goal["stages"])
    lesson = copy.deepcopy(plan["lessons"][1])
    lesson.update(id="lesson-writing", order=3, title="Write an accurate confirmation", atom_ids=["atom-writing"],
                  outcome="Write a clear confirmation preserving the action and deadline")
    lesson["activities"][1]["instructions"] = "Write a new confirmation without copying the example"
    plan["lessons"].append(lesson)
    spec["mappings"].append({"from_atom_id": None, "to_atom_id": "atom-writing", "status": "new",
        "reason": "The learner added writing to the goal", "evidence_ids": [],
        "next_check": "Sample an independent short workplace confirmation before allocating writing practice"})
    return spec


def removed_half_lesson():
    first = fictional_state()
    first["lesson_events"] = [event()]
    middle = accepted(first, expanded_spec(first))
    middle["lesson_events"].append({**event("writing-half", status="paused", lesson_id="lesson-writing",
        activities=["act-video"], minutes=4, at="2026-01-05T09:00:00Z"), "plan_id": middle["active_curriculum_id"]})
    middle["next_actions"] = ["Retired action: continue lesson-writing from its output"]
    reduce = proposal_spec(middle, "remove-writing", at="2026-01-06T09:00:00Z")
    reduce["proposed_goal"] = {**copy.deepcopy(first["goal_versions"][0]), "id": "goal-reading-only"}
    reduce["proposed_curriculum"] = {**copy.deepcopy(first["curriculum_plans"][0]), "id": "plan-reading-only"}
    reduce["lesson_mapping"] = {"lesson-one": "lesson-one", "lesson-two": "lesson-two", "lesson-writing": None}
    reduce["mappings"].append({"from_atom_id": "atom-writing", "to_atom_id": None, "status": "out_of_scope",
        "reason": "Writing is deferred", "evidence_ids": []})
    pending = apply(middle, goals.propose(middle, reduce, BASE))
    reduced = apply(pending, goals.accept(pending, acceptance(pending, "remove-writing-revision", "2026-01-06T09:05:00Z"), BASE))
    restore = proposal_spec(reduced, "restore-writing", at="2026-01-08T09:00:00Z")
    restore.update(change_kind="rollback", rollback_of_goal_id=middle["active_goal_id"])
    restore["proposed_goal"] = {**copy.deepcopy(middle["goal_versions"][-1]), "id": "goal-writing-restored"}
    restore["proposed_curriculum"] = {**copy.deepcopy(middle["curriculum_plans"][-1]), "id": "plan-writing-restored"}
    restore["mappings"].append({"from_goal_id": middle["active_goal_id"], "from_atom_id": "atom-writing",
        "to_atom_id": "atom-writing", "status": "needs_check", "reason": "Keep classroom work, independently check writing when ready",
        "evidence_ids": [], "next_check": "Write a new independent confirmation; do not repeat the completed worked example"})
    return middle, reduced, restore


class GoalManagementTests(unittest.TestCase):
    def test_legacy_state_is_unchanged_and_diagnosis_is_not_fabricated(self):
        state = engine.new_state()
        before = copy.deepcopy(state)
        self.assertEqual([], goals.validate_state(state))
        self.assertEqual("unchanged", goals.metrics(state)["status"])
        with self.assertRaisesRegex(ValueError, "during diagnosis"):
            goals.propose(state, {}, BASE)
        self.assertEqual(before, state)

    def test_proposal_is_reviewable_without_activating_or_crediting(self):
        state = fictional_state()
        before = copy.deepcopy(state)
        pending = apply(state, goals.propose(state, proposal_spec(state), BASE))
        self.assertEqual(before, state)
        for key in ("active_goal_id", "active_curriculum_id", "goal_versions", "curriculum_plans", "observations", "assessments"):
            self.assertEqual(before[key], pending[key])
        self.assertEqual("proposed", goals.metrics(pending)["proposals"][0]["status"])
        self.assertEqual(1, len(pending["goal_proposals"][0]["impact"]["targeted_checks"]))
        self.assertFalse(pending["goal_proposals"][0]["impact"]["graduation_date_guaranteed"])

    def test_acceptance_preserves_originals_and_resumes_half_lesson(self):
        state = fictional_state()
        state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=4)]
        state["private_extension"] = {"opaque": "fictional-preserved"}
        after = accepted(state)
        self.assertEqual([], engine.validate(after))
        self.assertEqual(state["goal_versions"][0], after["goal_versions"][0])
        self.assertEqual(state["curriculum_plans"][0], after["curriculum_plans"][0])
        self.assertEqual(state["lesson_events"], after["lesson_events"])
        self.assertEqual(state["private_extension"], after["private_extension"])
        course = curriculum.curriculum_metrics(after)
        self.assertEqual("paused", course["lessons"][0]["status"])
        self.assertEqual("act-output", course["next_lesson"]["resume_activity_id"])
        self.assertEqual(4, course["actual_minutes"])
        self.assertEqual(16, course["remaining_minutes"]["likely_minutes"])
        self.assertIsNone(after["active_forecast_id"])
        self.assertEqual(15, after["profile"]["session_minutes"])

    def test_completed_lesson_optional_work_still_reports_session_constraints(self):
        for assessment, blocker in (("practice", "indivisible_activity_exceeds_session:lesson-one/optional-output"),
                                    ("stage", "indivisible_assessment_exceeds_session:lesson-one")):
            with self.subTest(assessment=assessment):
                state = completed_with_optional_activity(assessment=assessment)
                before = copy.deepcopy(state)
                pending = apply(state, goals.propose(state, proposal_spec(state), BASE))
                impact = pending["goal_proposals"][0]["impact"]
                self.assertEqual(2, impact["retained_lesson_count"])
                self.assertEqual(20, impact["new_remaining_minutes"]["likely_minutes"])
                self.assertIn(blocker, impact["blockers"])
                self.assertEqual(20, impact["original_actual_minutes"])
                self.assertEqual(before, state)
                self.assertEqual(before["lesson_events"], pending["lesson_events"])

    def test_blocked_optional_work_is_not_reported_as_all_activities_complete(self):
        state = completed_with_optional_activity(lesson_id="lesson-two", minutes=2)
        state["observations"] = [observation()]
        state["readiness_events"] = [readiness(status="needs_support", at="2026-01-02T09:35:00Z")]
        before = copy.deepcopy(state)
        after = accepted(state, proposal_spec(state, retained=True))
        course = curriculum.curriculum_metrics(after)
        self.assertEqual(100, course["course_pct"])
        self.assertEqual(0, course["remaining_lessons"])
        self.assertEqual(2, course["remaining_minutes"]["likely_minutes"])
        self.assertIsNone(course["next_lesson"])
        self.assertIn("lesson-two", after["next_actions"][0])
        self.assertIn("前置课的准备证据", after["next_actions"][0])
        self.assertIn("针对性支持", after["next_actions"][0])
        self.assertNotIn("当前课程活动已完成", " ".join(after["next_actions"]))
        self.assertEqual(before, state)
        self.assertEqual(before["lesson_events"], after["lesson_events"])
        self.assertEqual(before["readiness_events"], after["readiness_events"])

    def test_acceptance_is_exact_and_does_not_require_a_second_prompt(self):
        pending = apply(fictional_state(), goals.propose(fictional_state(), proposal_spec(fictional_state()), BASE))
        spec = acceptance(pending)
        after = apply(pending, goals.accept(pending, spec, BASE))
        self.assertEqual("learner_request", after["goal_revisions"][0]["authorization_kind"])
        for field in ("proposal_sha256", "basis_sha256"):
            wrong = {**spec, field: "f" * 64}
            with self.assertRaisesRegex(ValueError, "exact proposal"):
                goals.accept(pending, wrong, BASE)
        for field, wrong_value in (("authorization_kind", "teacher_guess"), ("acceptance_ref", "")):
            with self.assertRaisesRegex(ValueError, "explicit learner"):
                goals.accept(pending, {**spec, field: wrong_value}, BASE)

    def test_proposal_changes_do_not_stale_themselves_but_learning_does(self):
        state = fictional_state()
        pending = apply(state, goals.propose(state, proposal_spec(state), BASE))
        pending["event_history"] = [{"id": "fictional-archive-receipt"}]
        pending["restoration_history"] = [{"id": "fictional-restore"}]
        self.assertEqual([], engine.validate(pending))
        self.assertEqual(goals.basis_digest(state), goals.basis_digest(pending))
        changed = copy.deepcopy(pending)
        changed["lesson_events"].append(event(at="2026-01-04T09:02:00Z"))
        self.assertEqual([], engine.validate(changed))
        self.assertEqual("stale", goals.metrics(changed)["proposals"][0]["status"])
        with self.assertRaisesRegex(ValueError, "stale"):
            goals.accept(changed, acceptance(changed), BASE)

    def test_concurrent_proposals_can_coexist_only_one_can_be_accepted(self):
        state = fictional_state()
        state = apply(state, goals.propose(state, proposal_spec(state), BASE))
        state = apply(state, goals.propose(state, proposal_spec(state, "proposal-two"), BASE))
        self.assertEqual(2, goals.metrics(state)["pending_proposal_count"])
        after = apply(state, goals.accept(state, acceptance(state, proposal_id="proposal-one"), BASE))
        self.assertEqual("stale", goals.metrics(after)["proposals"][1]["status"])
        with self.assertRaisesRegex(ValueError, "stale"):
            goals.accept(after, acceptance(after, "revision-two", proposal_id="proposal-two"), BASE)

    def test_new_goal_does_not_inherit_graduation(self):
        state = fictional_state()
        state["status"] = "graduated"
        after = accepted(state)
        self.assertEqual("learning", after["status"])
        self.assertFalse(engine.metrics(after)["graduation_ready"])

    def test_retained_observations_are_read_only_references(self):
        state = fictional_state()
        state["observations"] = [observation()]
        after = accepted(state, proposal_spec(state, retained=True))
        self.assertEqual(state["observations"], after["observations"])
        self.assertEqual([], after["assessments"])
        view = goals.effective_observations(after, after["active_goal_id"])
        self.assertEqual(1, len(view))
        self.assertEqual("observation-one", view[0]["id"])
        self.assertEqual("fictional-goal", view[0]["source_goal_id"])
        self.assertEqual(100, engine.metrics(after)["coverage_pct"])
        self.assertIsNone(engine.metrics(after)["baseline_score"])
        self.assertFalse(engine.metrics(after)["comparison_valid"])

    def test_retained_mapping_cannot_cherry_pick_success_or_drop_failure(self):
        state = fictional_state()
        state["observations"] = [observation(), observation("failure", "2026-01-03T09:00:00Z", correct=1)]
        spec = proposal_spec(state, retained=True)
        bad = copy.deepcopy(spec)
        bad["mappings"][0]["evidence_ids"] = ["observation-one"]
        with self.assertRaisesRegex(ValueError, "full source observation"):
            goals.propose(state, bad, BASE)
        after = accepted(state, spec)
        self.assertEqual("not_met", engine.metrics(after)["atoms"][0]["status"])
        self.assertEqual(["observation-one", "failure"], engine.metrics(after)["atoms"][0]["evidence_ids"])

    def test_recorded_old_proposal_stays_valid_when_new_evidence_arrives(self):
        state = fictional_state()
        state["observations"] = [observation()]
        pending = apply(state, goals.propose(state, proposal_spec(state, retained=True), BASE))
        pending["observations"].append(observation("later", "2026-01-05T09:00:00Z"))
        self.assertEqual([], goals.validate_state(pending))
        self.assertEqual("stale", goals.metrics(pending)["proposals"][0]["status"])

    def test_changed_standard_or_modality_cannot_claim_retained_evidence(self):
        state = fictional_state()
        state["observations"] = [observation()]
        for mutate in (lambda g: g["atoms"][0].update(skill="listening"),
                       lambda g: g["atoms"][0]["criteria"].update(min_percent=100),
                       lambda g: g.update(target_cefr="C1"),
                       lambda g: g["atoms"][0].update(title="Interpret legal exceptions")):
            spec = proposal_spec(state, retained=True)
            mutate(spec["proposed_goal"])
            with self.assertRaisesRegex(ValueError, "same capability"):
                goals.propose(state, spec, BASE)

    def test_raise_standard_keeps_history_but_requires_new_evidence(self):
        state = fictional_state()
        state["observations"] = [observation()]
        state["lesson_events"] = [event()]
        spec = proposal_spec(state)
        spec["proposed_goal"]["atoms"][0]["criteria"]["min_percent"] = 100
        spec["mappings"][0]["status"] = "partial"
        after = accepted(state, spec)
        self.assertEqual(state["observations"], after["observations"])
        self.assertEqual(0, engine.metrics(after)["coverage_pct"])
        self.assertEqual(0, curriculum.curriculum_metrics(after)["completed_lessons"])
        self.assertEqual(10, curriculum.curriculum_metrics(after)["actual_minutes"])

    def test_scope_expansion_lists_only_added_domain_and_scope_reduction_is_not_completion(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        middle = accepted(state, expanded_spec(state))
        self.assertEqual(["writing"], middle["goal_revisions"][0]["impact"]["added_assessment_domains"])
        self.assertEqual(1, curriculum.curriculum_metrics(middle)["completed_lessons"])
        self.assertEqual(3, curriculum.curriculum_metrics(middle)["total_lessons"])
        spec = proposal_spec(middle, "scope-reduction", at="2026-01-06T09:00:00Z")
        original = state["goal_versions"][0]
        spec["proposed_goal"] = {**copy.deepcopy(original), "id": "goal-reduced", "title": "Reading priority accepted"}
        spec["proposed_curriculum"] = {**copy.deepcopy(state["curriculum_plans"][0]), "id": "plan-reduced"}
        spec["lesson_mapping"] = {"lesson-one": "lesson-one", "lesson-two": "lesson-two", "lesson-writing": None}
        spec["mappings"].append({"from_atom_id": "atom-writing", "to_atom_id": None, "status": "out_of_scope",
                                 "reason": "Writing is deferred by the learner", "evidence_ids": []})
        pending = apply(middle, goals.propose(middle, spec, BASE))
        final = apply(pending, goals.accept(pending, acceptance(pending, "reduction-revision", "2026-01-06T09:05:00Z"), BASE))
        self.assertEqual(1, curriculum.curriculum_metrics(final)["completed_lessons"])
        self.assertEqual(2, curriculum.curriculum_metrics(final)["total_lessons"])
        self.assertEqual(["atom-writing"], final["goal_revisions"][-1]["impact"]["removed_scope_atom_ids"])
        self.assertEqual(state["lesson_events"], final["lesson_events"])

    def test_return_to_earlier_goal_can_reuse_reviewed_historical_observations(self):
        first = fictional_state()
        first["observations"] = [observation()]
        spec = proposal_spec(first)
        # The middle goal deliberately changes the task; no reading credit is
        # transferred merely because the old identifier was reused.
        spec["proposed_goal"]["atoms"][0]["title"] = "Interpret complex exceptions"
        spec["mappings"][0]["status"] = "partial"
        middle = accepted(first, spec)
        rollback = proposal_spec(middle, "historical-return", at="2026-01-06T09:00:00Z")
        rollback.update(change_kind="rollback", rollback_of_goal_id=first["active_goal_id"])
        rollback["proposed_goal"] = {**copy.deepcopy(first["goal_versions"][0]), "id": "historical-goal-v3"}
        rollback["mappings"] = [
            {"from_goal_id": middle["active_goal_id"], "from_atom_id": "atom-instruction", "to_atom_id": None,
             "status": "out_of_scope", "reason": "The intermediate advanced task is deferred", "evidence_ids": []},
            {"from_goal_id": first["active_goal_id"], "from_atom_id": "atom-instruction", "to_atom_id": "atom-instruction",
             "status": "retained", "reason": "Review confirms the earlier task and conditions remain applicable",
             "evidence_ids": ["observation-one"], "review": {"reviewer": "fictional-teacher",
                "reviewed_at": "2026-01-06T09:00:00Z", "evidence_ref": "fictional-historical-review",
                "context_matches": True, "conditions_match": True}}]
        pending = apply(middle, goals.propose(middle, rollback, BASE))
        final = apply(pending, goals.accept(pending, acceptance(pending, "historical-return-revision", "2026-01-06T09:05:00Z"), BASE))
        self.assertEqual(first["observations"], final["observations"])
        self.assertEqual(100, engine.metrics(final)["coverage_pct"])
        self.assertEqual("observation-one", goals.effective_observations(final, final["active_goal_id"])[0]["id"])

    def test_scope_reduction_replaces_retired_next_actions(self):
        middle, reduced, _ = removed_half_lesson()
        self.assertIn("lesson-writing", middle["next_actions"][0])
        self.assertNotIn("lesson-writing", " ".join(reduced["next_actions"]))
        self.assertNotIn("Retired action", " ".join(reduced["next_actions"]))
        self.assertIn("lesson-two", reduced["next_actions"][0])

    def test_rollback_automatically_restores_a_removed_half_lesson(self):
        middle, reduced, spec = removed_half_lesson()
        pending = apply(reduced, goals.propose(reduced, spec, BASE))
        proposal = pending["goal_proposals"][-1]
        history = proposal["historical_lesson_mappings"]
        self.assertEqual([{"from_plan_id": middle["active_curriculum_id"],
            "from_plan_sha256": middle["curriculum_plans"][-1]["definition_sha256"],
            "from_lesson_id": "lesson-writing", "to_lesson_id": "lesson-writing"}], history)
        self.assertEqual(history, proposal["impact"]["historical_lesson_mappings"])
        final = apply(pending, goals.accept(pending, acceptance(pending, "restore-writing-revision", "2026-01-08T09:05:00Z"), BASE))
        course = curriculum.curriculum_metrics(final)
        writing = next(l for l in course["lessons"] if l["id"] == "lesson-writing")
        self.assertEqual("paused", writing["status"])
        self.assertEqual(["act-video"], writing["completed_activity_ids"])
        self.assertEqual("act-output", writing["resume_activity_id"])
        self.assertEqual(4, writing["actual_minutes"])
        self.assertEqual(curriculum.curriculum_metrics(middle)["remaining_minutes"], course["remaining_minutes"])
        self.assertEqual(curriculum.curriculum_metrics(middle)["actual_minutes"], course["actual_minutes"])
        self.assertEqual(middle["lesson_events"], final["lesson_events"])

    def test_historical_lesson_sources_reject_tampering_overlap_and_changed_standards(self):
        middle, reduced, spec = removed_half_lesson()
        binding = {"from_plan_id": middle["active_curriculum_id"],
            "from_plan_sha256": middle["curriculum_plans"][-1]["definition_sha256"],
            "from_lesson_id": "lesson-writing", "to_lesson_id": "lesson-writing"}
        for field, value in (("from_plan_id", "absent-plan"), ("from_plan_sha256", "f" * 64),
                             ("from_lesson_id", "absent-lesson"), ("to_lesson_id", "absent-target")):
            bad = copy.deepcopy(spec)
            bad["historical_lesson_mappings"] = [{**binding, field: value}]
            with self.assertRaisesRegex(ValueError, "source, seal"):
                goals.propose(reduced, bad, BASE)
        bad = copy.deepcopy(spec)
        bad["historical_lesson_mappings"] = [{**binding, "from_lesson_id": "lesson-one", "to_lesson_id": "lesson-one"}]
        with self.assertRaisesRegex(ValueError, "one source per target"):
            goals.propose(reduced, bad, BASE)
        bad = copy.deepcopy(spec)
        bad["historical_lesson_mappings"] = [binding]
        bad["proposed_curriculum"]["lessons"][-1]["activities"][1]["instructions"] = "Write a materially different legal analysis"
        with self.assertRaisesRegex(ValueError, "unchanged task"):
            goals.propose(reduced, bad, BASE)

    def test_changed_restored_task_does_not_automatically_gain_historical_completion(self):
        middle, reduced, spec = removed_half_lesson()
        spec["proposed_curriculum"]["lessons"][-1]["assessment"]["conditions"] = "A new independent assessment condition"
        pending = apply(reduced, goals.propose(reduced, spec, BASE))
        self.assertEqual([], pending["goal_proposals"][-1]["historical_lesson_mappings"])
        final = apply(pending, goals.accept(pending, acceptance(pending, "new-writing-task-revision", "2026-01-08T09:05:00Z"), BASE))
        writing = next(l for l in curriculum.curriculum_metrics(final)["lessons"] if l["id"] == "lesson-writing")
        self.assertEqual("planned", writing["status"])
        self.assertEqual([], writing["completed_activity_ids"])
        self.assertEqual(14, curriculum.curriculum_metrics(final)["actual_minutes"])

    def test_historical_mapping_cannot_reuse_a_directly_mapped_source(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        spec = proposal_spec(state)
        spec["proposed_goal"]["units"][0]["planned_minutes"] = 30
        duplicate = copy.deepcopy(spec["proposed_curriculum"]["lessons"][0])
        duplicate.update(id="lesson-copy", order=3, title="A separately planned repetition")
        spec["proposed_curriculum"]["lessons"].append(duplicate)
        source = state["curriculum_plans"][0]
        spec["historical_lesson_mappings"] = [{"from_plan_id": source["id"],
            "from_plan_sha256": source["definition_sha256"],
            "from_lesson_id": "lesson-one", "to_lesson_id": "lesson-copy"}]
        self.assertEqual("lesson-one", spec["lesson_mapping"]["lesson-one"])
        with self.assertRaisesRegex(ValueError, "one source per target without duplication"):
            goals.propose(state, spec, BASE)

    def test_historical_mapping_cannot_reuse_an_ancestor_through_two_revisions(self):
        initial = fictional_state()
        initial["lesson_events"] = [event()]
        middle = accepted(initial)
        spec = proposal_spec(middle, "second-successor", at="2026-01-06T09:00:00Z")
        pending = apply(middle, goals.propose(middle, spec, BASE))
        current = apply(pending, goals.accept(pending, acceptance(pending, "second-successor-revision", "2026-01-06T09:05:00Z"), BASE))
        spec = proposal_spec(current, "ancestor-duplicate", at="2026-01-08T09:00:00Z")
        spec["proposed_goal"]["units"][0]["planned_minutes"] = 30
        duplicate = copy.deepcopy(spec["proposed_curriculum"]["lessons"][0])
        duplicate.update(id="lesson-separate-repeat", order=3, title="An additional separately planned task")
        spec["proposed_curriculum"]["lessons"].append(duplicate)
        ancestor = initial["curriculum_plans"][0]
        spec["historical_lesson_mappings"] = [{"from_plan_id": ancestor["id"],
            "from_plan_sha256": ancestor["definition_sha256"], "from_lesson_id": "lesson-one",
            "to_lesson_id": "lesson-separate-repeat"}]
        with self.assertRaisesRegex(ValueError, "source lineage overlaps"):
            goals.propose(current, spec, BASE)
        self.assertEqual(1, curriculum.curriculum_metrics(current)["completed_lessons"])
        self.assertEqual(1, len(current["lesson_events"]))

    def test_automatic_rollback_does_not_reuse_a_direct_sources_ancestry(self):
        initial = fictional_state()
        initial["lesson_events"] = [event()]
        rename = proposal_spec(initial)
        rename["proposed_curriculum"]["lessons"][0]["id"] = "lesson-one-renamed"
        rename["proposed_curriculum"]["lessons"][1]["prerequisite_lesson_ids"] = ["lesson-one-renamed"]
        rename["lesson_mapping"]["lesson-one"] = "lesson-one-renamed"
        middle = accepted(initial, rename)
        spec = proposal_spec(middle, "rollback-lineage", at="2026-01-06T09:00:00Z")
        spec.update(change_kind="rollback", rollback_of_goal_id=initial["active_goal_id"])
        spec["proposed_goal"] = {**copy.deepcopy(initial["goal_versions"][0]), "id": "goal-lineage-rollback"}
        plan = {**copy.deepcopy(initial["curriculum_plans"][0]), "id": "plan-lineage-rollback"}
        extra = copy.deepcopy(plan["lessons"][0])
        extra.update(id="lesson-current-copy", order=3)
        for lesson in plan["lessons"]:
            lesson["budget"] = {"min_minutes": 5, "likely_minutes": 5, "max_minutes": 5}
            lesson["activities"][0]["minutes"] = 2
            lesson["activities"][1]["minutes"] = 3
        plan["lessons"].append(extra)
        spec["proposed_curriculum"] = plan
        spec["lesson_mapping"] = {"lesson-one-renamed": "lesson-current-copy", "lesson-two": "lesson-two"}
        pending = apply(middle, goals.propose(middle, spec, BASE))
        self.assertEqual([], pending["goal_proposals"][-1]["historical_lesson_mappings"])
        final = apply(pending, goals.accept(pending, acceptance(pending, "rollback-lineage-revision", "2026-01-06T09:05:00Z"), BASE))
        course = curriculum.curriculum_metrics(final)
        self.assertEqual(1, course["completed_lessons"])
        self.assertEqual("planned", next(l for l in course["lessons"] if l["id"] == "lesson-one")["status"])
        self.assertEqual(initial["lesson_events"], final["lesson_events"])

    def test_archive_cannot_reinstate_retired_next_actions(self):
        state = fictional_state()
        state["next_actions"] = ["A retired task from the old goal"]
        pending = apply(state, goals.propose(state, proposal_spec(state), BASE))
        delta = goals.accept(pending, acceptance(pending), BASE)
        delta["set_fields"]["next_actions"]["after"] = state["next_actions"]
        with self.assertRaisesRegex(ValueError, "Continuation must be recalculated"):
            apply(pending, delta)

    def test_restructure_keeps_ability_and_half_lesson_with_renamed_atom(self):
        state = fictional_state()
        state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=4)]
        spec = proposal_spec(state)
        spec["change_kind"] = "curriculum_restructure"
        goal, plan = spec["proposed_goal"], spec["proposed_curriculum"]
        goal["atoms"][0]["id"] = "renamed-atom"
        goal["stages"][0]["atom_ids"] = ["renamed-atom"]
        goal["stages"][0]["id"] = "restructured-stage"
        plan["stages"] = copy.deepcopy(goal["stages"])
        plan["units"][0]["stage_id"] = "restructured-stage"
        for lesson in plan["lessons"]:
            lesson["atom_ids"] = ["renamed-atom"]
        spec["mappings"][0]["to_atom_id"] = "renamed-atom"
        after = accepted(state, spec)
        self.assertEqual("paused", curriculum.curriculum_metrics(after)["lessons"][0]["status"])
        self.assertEqual(4, curriculum.curriculum_metrics(after)["actual_minutes"])
        self.assertEqual(1, goals.metrics(after)["accepted_revision_count"])

    def test_restructure_cannot_hide_an_ability_change(self):
        state = fictional_state()
        spec = proposal_spec(state)
        spec["change_kind"] = "curriculum_restructure"
        spec["proposed_goal"]["atoms"][0]["criteria"]["min_percent"] = 100
        with self.assertRaisesRegex(ValueError, "restructuring cannot"):
            goals.propose(state, spec, BASE)

    def test_unknown_scope_and_incomplete_full_curriculum_are_rejected(self):
        state = fictional_state()
        spec = proposal_spec(state)
        spec["mappings"][0]["to_atom_id"] = "not-in-goal"
        with self.assertRaisesRegex(ValueError, "unknown ability"):
            goals.propose(state, spec, BASE)
        spec = proposal_spec(state)
        spec["proposed_curriculum"]["lessons"].pop()
        spec["lesson_mapping"]["lesson-two"] = None
        with self.assertRaisesRegex(ValueError, "budgets"):
            goals.propose(state, spec, BASE)

    def test_constraints_produce_reviewable_conflict_and_prevent_activation(self):
        state = fictional_state()
        for constraints in ({"session_minutes": 15, "weekly_minutes": 75, "target_date": "2026-01-04"},
                            {"session_minutes": 15, "weekly_minutes": 75, "total_minutes_limit": 5}):
            spec = proposal_spec(state)
            spec["constraints"] = constraints
            pending = apply(state, goals.propose(state, spec, BASE))
            self.assertTrue(pending["goal_proposals"][0]["impact"]["blockers"])
            with self.assertRaisesRegex(ValueError, "Commitment conflict"):
                goals.accept(pending, acceptance(pending), BASE)
        for constraints in ({"session_minutes": 1, "weekly_minutes": 75},
                            {"session_minutes": 300, "weekly_minutes": 300},
                            {"session_minutes": 15, "weekly_minutes": 10}):
            spec = proposal_spec(state)
            spec["constraints"] = constraints
            with self.assertRaises(ValueError):
                goals.propose(state, spec, BASE)

    def test_indivisible_output_and_retention_window_are_in_the_impact(self):
        state = fictional_state()
        spec = proposal_spec(state)
        spec["constraints"]["session_minutes"] = 5
        pending = apply(state, goals.propose(state, spec, BASE))
        self.assertTrue(any("indivisible_activity" in b for b in pending["goal_proposals"][0]["impact"]["blockers"]))
        spec = proposal_spec(state)
        spec["constraints"]["target_date"] = "2026-01-05"
        spec["constraints"]["weekly_minutes"] = 1000
        second = spec["proposed_curriculum"]["lessons"][1]
        second["assessment"]["kind"] = "retention"
        second["release_condition"] = {"after_lesson_id": "lesson-one", "min_elapsed_hours": 168}
        pending = apply(state, goals.propose(state, spec, BASE))
        self.assertIn("required_release_after_target_date:lesson-two", pending["goal_proposals"][0]["impact"]["blockers"])

    def test_deadline_uses_the_learners_timezone(self):
        state = fictional_state()
        state["profile"]["timezone"] = "Asia/Shanghai"
        spec = proposal_spec(state, at="2026-01-04T23:30:00Z")
        spec["constraints"]["target_date"] = "2026-01-04"
        with self.assertRaisesRegex(ValueError, "learner's timezone"):
            goals.propose(state, spec, BASE)

    def test_noop_is_routed_to_existing_adaptive_tools(self):
        state = fictional_state()
        spec = proposal_spec(state)
        spec["proposed_goal"]["title"] = state["goal_versions"][0]["title"]
        with self.assertRaisesRegex(ValueError, "use adaptive"):
            goals.propose(state, spec, BASE)

    def test_raw_observation_or_accepted_definition_tampering_is_rejected(self):
        state = fictional_state()
        state["observations"] = [observation()]
        after = accepted(state, proposal_spec(state, retained=True))
        for tamper in (lambda s: s["observations"][0].update(correct=0),
                       lambda s: s["goal_revisions"][0].update(acceptance_ref="forged-other-ref"),
                       lambda s: s["goal_versions"][-1].update(title="Unreviewed edit")):
            bad = copy.deepcopy(after)
            tamper(bad)
            self.assertTrue(goals.validate_state(bad))

    def test_archive_rejects_handwritten_stale_acceptance(self):
        state = fictional_state()
        pending = apply(state, goals.propose(state, proposal_spec(state), BASE))
        delta = goals.accept(pending, acceptance(pending), BASE)
        changed = copy.deepcopy(pending)
        changed["observations"].append(observation("new", "2026-01-04T09:03:00Z"))
        with self.assertRaisesRegex(ValueError, "stale"):
            apply(changed, delta)

    def test_rollback_appends_new_version_and_keeps_intervening_evidence(self):
        first = fictional_state()
        middle = accepted(first)
        middle["lesson_events"].append({**event("middle-lesson", at="2026-01-05T09:00:00Z"),
                                       "plan_id": middle["active_curriculum_id"]})
        spec = proposal_spec(middle, "rollback-proposal", at="2026-01-06T09:00:00Z")
        spec["change_kind"] = "rollback"
        spec["rollback_of_goal_id"] = first["active_goal_id"]
        spec["proposed_goal"] = {**copy.deepcopy(first["goal_versions"][0]), "id": "goal-restored-definition"}
        pending = apply(middle, goals.propose(middle, spec, BASE))
        final = apply(pending, goals.accept(pending, acceptance(pending, "rollback-revision", at="2026-01-06T09:05:00Z"), BASE))
        self.assertEqual(3, len(final["goal_versions"]))
        self.assertEqual(middle["lesson_events"], final["lesson_events"])
        self.assertEqual("goal-restored-definition", final["active_goal_id"])
        self.assertEqual(10, curriculum.curriculum_metrics(final)["actual_minutes"])
        illegal = copy.deepcopy(final)
        illegal["active_goal_id"] = first["active_goal_id"]
        self.assertTrue(goals.validate_state(illegal))

    def test_cli_and_raw_checkpoint_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = fictional_state()
            source = root / "state.json"
            raw = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode()
            source.write_bytes(raw)
            spec = root / "proposal.json"
            spec.write_text(json.dumps(proposal_spec(state)), encoding="utf-8")
            output = root / "delta.json"
            command = [sys.executable, "-B", str(SKILL_ROOT / "scripts/goal_management.py"), "propose",
                "--state", str(source), "--spec", str(spec), "--base-sha256", hashlib.sha256(raw).hexdigest(), "--out", str(output)]
            run = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(0, run.returncode, run.stdout + run.stderr)
            self.assertEqual("pending_sync", json.loads(run.stdout)["status"])
            self.assertEqual({}, json.loads(output.read_text())["set_fields"])
            self.assertEqual(raw, source.read_bytes())
            command[command.index("--base-sha256") + 1] = "f" * 64
            run = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(2, run.returncode)
            self.assertIn("Checkpoint bytes changed", run.stdout)


if __name__ == "__main__":
    unittest.main()

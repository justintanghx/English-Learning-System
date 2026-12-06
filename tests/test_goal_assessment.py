"""Goal-referenced scoring, partial reports and immutable historical evidence."""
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
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import goal_assessment as scoring


def plan_fixture(*, context="museum", learner="fictional-one", goal="goal-one"):
    outcomes = []
    for domain, weight in (("reading", 40), ("writing", 25), ("listening", 20), ("speaking", 15)):
        conditions = {"independent": True, "unseen": True, "within_allowed_conditions": True}
        if domain == "listening":
            conditions.update(audio_delivered=True, transcript_exposed=False)
        if domain == "speaking":
            conditions.update(audio_observed=True)
        outcomes.append({"id": context + "-" + domain, "title": f"Use {domain} to arrange a {context} activity",
                         "domain": domain, "weight": weight, "target_conditions": conditions,
                         "success_criteria": {"minimum_percent": 80, "required_checks": ["key_facts_correct"]},
                         "teaching_focus": [f"Explain {context} dates and responsibilities", "Model a complete confirmation"],
                         "tasks": [{"id": f"{context}-{domain}-{i}", "max_score": 10, "weight": 1,
                                    "criterion": "Convey the required detail accurately", "form_id": "fictional-form-" + domain,
                                    "form_sha256": hashlib.sha256((context + domain).encode()).hexdigest(),
                                    "evidence_requirement": "Original task response and the declared scoring rationale"} for i in range(2)]})
    return scoring.seal_plan({"schema_version": "1.0", "id": "plan-" + context, "learner_id": learner, "goal_id": goal,
                              "title": "Arrange a " + context + " activity", "target_description": "Independently arrange the stated activity in the agreed conditions",
                              "frozen_at": "2026-12-06T09:00:00+08:00", "outcomes": outcomes})


def attempt_fixture(plan, *, domain_scores=None, identifier="attempt-one", assessment_id="assessment-one"):
    domain_scores = domain_scores or {"reading": 8, "writing": 5, "listening": 2}
    rows = []
    for outcome in plan["outcomes"]:
        if outcome["domain"] not in domain_scores:
            continue
        for task in outcome["tasks"]:
            rows.append({"task_id": task["id"], "score": domain_scores[outcome["domain"]], "valid": True,
                         "conditions": copy.deepcopy(outcome["target_conditions"]), "checks": {"key_facts_correct": True},
                         "evidence_ref": "fictional-original-" + task["id"], "rationale": "Fictional rubric rating",
                         "review_status": "reviewed"})
    return {"id": identifier, "assessment_id": assessment_id, "learner_id": plan["learner_id"], "goal_id": plan["goal_id"],
            "plan_id": plan["id"], "plan_sha256": plan["definition_sha256"], "kind": "baseline",
            "occurred_at": "2026-12-06T10:00:00+08:00", "responses": rows}


def state_fixture(plan, attempts):
    return {"learner_id": plan["learner_id"], "active_goal_id": plan["goal_id"], "goal_versions": [{"id": plan["goal_id"]}],
            "goal_assessment_plans": [plan], "goal_assessment_attempts": attempts}


def legacy_fixture():
    blocks = []
    for domain, correct, total in (("language_support", 12, 24), ("reading", 14, 20), ("writing", 16, 32), ("listening", 4, 20), ("speaking", None, None)):
        conditions = {"independent": True, "unseen": True, "within_allowed_conditions": True}
        if domain == "listening":
            conditions.update(audio_delivered=True, transcript_exposed=False)
        if domain == "speaking":
            conditions.update(audio_observed=False)
        blocks.append({"event_id": "fictional-" + domain, "kind": "baseline_block_completed", "domain": domain,
                       "occurred_at": "2026-12-06T10:00:00+08:00", "reserved_goal_id": "fictional-legacy-goal",
                       "score": {"correct": correct, "total": total}, "conditions": conditions})
    return {"learner_id": "fictional-legacy-learner", "goal_versions": [], "diagnostic": {"reserved_goal_id": "fictional-legacy-goal",
            "goal_intent": {"summary": "Arrange a museum event", "proposed_weights": {"reading": .4, "writing": .25, "listening": .2, "speaking": .15}}, "blocks": blocks}}



def review_fixture(state, *, replacement=10, identifier="review-one", status="reviewed"):
    original = state["goal_assessment_attempts"][0]
    row = original["responses"][0]
    effective = scoring.effective_response(state, original["id"], row["task_id"])
    return {"id": identifier, "learner_id": state["learner_id"], "attempt_id": original["id"], "task_id": row["task_id"],
            "source_response_sha256": scoring.response_digest(row), "prior_effective_sha256": effective["sha256"],
            "replacement_score": replacement, "review_status": status, "reviewer": "Fictional reviewer",
            "evidence_ref": "fictional-review-evidence", "rationale": "The original response satisfies an overlooked criterion",
            "occurred_at": "2026-12-06T11:00:00+08:00"}


def final_fixture():
    plan = plan_fixture()
    plan.pop("definition_sha256")
    atoms = []
    for outcome in plan["outcomes"]:
        performance = outcome["domain"] in ("speaking", "writing")
        criteria = {"kind": "performance" if performance else "objective", "required_checks": ["key_facts_correct", "within_allowed_conditions"]}
        if performance:
            criteria.update(required_dimensions=list(scoring.DIMENSIONS), min_dimension_score=3)
            outcome["success_criteria"].update(required_dimensions=list(scoring.DIMENSIONS), min_dimension_score=3)
        else:
            criteria.update(min_items=5, min_percent=80)
        for task in outcome["tasks"]:
            task["item_count"] = 3
        atoms.append({"id": outcome["id"], "title": outcome["title"], "skill": outcome["domain"], "weight": outcome["weight"],
                      "prerequisites": [], "criteria": criteria})
    goal = {"id": plan["goal_id"], "title": plan["title"], "assessment_mode": "goal_referenced_v1",
            "frozen_at": "2026-12-06T08:30:00+08:00", "required_assessment_domains": list(scoring.DOMAINS),
            "score_weights": {"reading": .4, "writing": .25, "listening": .2, "speaking": .15}, "atoms": atoms,
            "stages": [{"id": "stage-one", "atom_ids": [a["id"] for a in atoms]}], "units": [{"id": "unit-one", "planned_minutes": 30}], "remediation_limit": 2}
    goal["definition_sha256"] = hashlib.sha256(json.dumps(goal, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    support = copy.deepcopy(plan["outcomes"][0])
    support.update(id="language-support", domain="language", weight=0)
    for task in support["tasks"]:
        task["id"] = "support-" + task["id"]
        task["form_sha256"] = hashlib.sha256(task["id"].encode()).hexdigest()
    plan["outcomes"].append(support)
    plan["goal_definition_sha256"] = goal["definition_sha256"]
    plan["alignment_review"] = {"reviewer": "Fictional course director", "reviewed_at": "2026-12-06T08:50:00+08:00",
                                "evidence_ref": "fictional-target-alignment-review", "scope_matches": True, "conditions_match": True, "criteria_match": True}
    plan = scoring.seal_plan(plan)
    attempt = attempt_fixture(plan, domain_scores={d: 10 for d in scoring.DOMAINS})
    attempt["kind"] = "final"
    for row in attempt["responses"]:
        if "writing" in row["task_id"] or "speaking" in row["task_id"]:
            row["dimensions"] = {d: 4 for d in scoring.DIMENSIONS}
    state = state_fixture(plan, [attempt])
    state["goal_versions"] = [goal]
    return state



def observation_fixture(*, reading_correct=5):
    state = final_fixture()
    plan = state["goal_assessment_plans"][0]
    plan.pop("definition_sha256")
    item_tasks = {}
    for outcome in plan["outcomes"]:
        if outcome["domain"] in ("reading", "listening"):
            for task in outcome["tasks"]:
                task.update(max_score=5, item_count=5, scoring_unit="items")
                item_tasks[task["id"]] = reading_correct if outcome["domain"] == "reading" else 5
    plan = scoring.seal_plan(plan)
    state["goal_assessment_plans"][0] = plan
    attempt = state["goal_assessment_attempts"][0]
    attempt["plan_sha256"] = plan["definition_sha256"]
    attempt["kind"] = "baseline"
    for row in attempt["responses"]:
        if row["task_id"] in item_tasks:
            row.update(score=item_tasks[row["task_id"]], correct=item_tasks[row["task_id"]], total=5)
    return state


def observation_review(state, *, assessment_id="assessment-one", domain="reading", identifier="observation-review-one", context="context-one", at="2026-12-06T11:00:00+08:00"):
    evidence = scoring.assessment_evidence(state, assessment_id)
    return {"id": identifier, "reviewer": "Fictional independent reviewer", "reviewed_at": at,
            "evidence_ref": "fictional-observation-review-evidence", "rationale": "The source tasks match this declared goal and actual context",
            "review_status": "reviewed", "source_assessment_sha256": evidence["source_assessment_sha256"],
            "scope_matches": True, "conditions_match": True, "criteria_match": True,
            "outcomes": [{"outcome_id": "museum-" + domain, "context_id": context, "context_description": "A specified fictional visitor situation"}]}


class GoalAssessmentTests(unittest.TestCase):
    def test_missing_speaking_does_not_block_completed_goal_score(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan)
        original = copy.deepcopy((plan, attempt))
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["score_pct"], 57.1)
        self.assertEqual(report["earned_target_points"], 48.5)
        self.assertEqual(report["assessed_target_points"], 85)
        self.assertEqual(report["coverage_pct"], 85)
        self.assertIsNone(report["full_target_score_pct"])
        self.assertEqual(report["criterion_attainment_pct"], 40)
        self.assertFalse(report["all_target_criteria_met"])
        self.assertEqual((plan, attempt), original)

    def test_score_gap_and_criterion_failure_link_to_evidence_and_teaching(self):
        plan = plan_fixture()
        report = scoring.score_attempt(plan, attempt_fixture(plan))
        writing = next(o for o in report["outcomes"] if o["domain"] == "writing")
        self.assertEqual(writing["score_pct"], 50)
        self.assertEqual(writing["remaining_to_target_points"], 30)
        self.assertEqual(writing["status"], "needs_teaching")
        self.assertEqual(len(writing["evidence_refs"]), 2)
        self.assertIn("Explain museum dates", writing["next_teaching"])
        self.assertEqual([p["domain"] for p in report["priorities"]], ["writing", "listening", "speaking"])

    def test_observed_zero_is_scored_not_missing(self):
        plan = plan_fixture()
        report = scoring.score_attempt(plan, attempt_fixture(plan, domain_scores={"reading": 0}))
        self.assertEqual(report["score_pct"], 0)
        self.assertEqual(report["coverage_pct"], 40)
        self.assertEqual(report["outcomes"][0]["status"], "needs_teaching")

    def test_partial_outcome_has_score_but_no_premature_pass(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan, domain_scores={"reading": 10})
        attempt["responses"].pop()
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["score_pct"], 100)
        self.assertEqual(report["coverage_pct"], 20)
        self.assertEqual(report["outcomes"][0]["status"], "partial")
        self.assertEqual(report["criterion_attainment_pct"], 0)

    def test_critical_failure_cannot_be_hidden_by_high_numeric_score(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan, domain_scores={d: 10 for d in ("reading", "writing", "listening", "speaking")})
        attempt["responses"][0]["checks"]["key_facts_correct"] = False
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["full_target_score_pct"], 100)
        self.assertEqual(report["criterion_attainment_pct"], 60)
        self.assertFalse(report["all_target_criteria_met"])
        self.assertEqual(report["outcomes"][0]["criterion_gap"]["failed_checks"], ["key_facts_correct"])

    def test_missing_check_is_pending_not_failed(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan, domain_scores={"reading": 9})
        attempt["responses"][0]["checks"] = {}
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["score_pct"], 90)
        self.assertEqual(report["outcomes"][0]["status"], "partial")
        self.assertEqual(report["outcomes"][0]["criterion_gap"]["failed_checks"], [])

    def test_rounding_does_not_pass_a_below_threshold_score(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan, domain_scores={"reading": 7.999})
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["score_pct"], 80)
        self.assertEqual(report["outcomes"][0]["status"], "needs_teaching")

    def test_assisted_and_text_only_speech_are_preserved_but_not_target_evidence(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan, domain_scores={"reading": 8, "speaking": 8})
        attempt["responses"][0]["conditions"]["independent"] = False
        for row in attempt["responses"][2:]:
            row["conditions"]["audio_observed"] = False
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["coverage_pct"], 20)
        speaking = next(o for o in report["outcomes"] if o["domain"] == "speaking")
        self.assertEqual(speaking["status"], "unmeasured")
        self.assertEqual(speaking["tasks"][0]["recorded_score_pct"], 80)
        self.assertIsNone(speaking["tasks"][0]["score_pct"])

    def test_bool_is_not_score_and_invalid_values_fail(self):
        plan = plan_fixture()
        for value in (True, float("nan"), float("inf"), -1, 11):
            with self.subTest(value=value):
                attempt = attempt_fixture(plan)
                attempt["responses"][0]["score"] = value
                self.assertTrue(scoring.validate_attempt(plan, attempt))
                with self.assertRaises(ValueError):
                    scoring.score_attempt(plan, attempt)

    def test_wrong_learner_goal_or_frozen_plan_is_rejected(self):
        plan = plan_fixture()
        for key, value in (("learner_id", "other"), ("goal_id", "other"), ("plan_id", "other"), ("plan_sha256", "0" * 64)):
            attempt = attempt_fixture(plan)
            attempt[key] = value
            self.assertTrue(scoring.validate_attempt(plan, attempt))
        changed = copy.deepcopy(plan)
        changed["outcomes"][0]["weight"] = 999
        self.assertTrue(scoring.validate_plan(changed))
        with self.assertRaises(ValueError):
            scoring.seal_plan(changed)

    def test_posthoc_specification_cannot_be_called_predeclared(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan)
        attempt["occurred_at"] = "2026-12-06T08:00:00+08:00"
        self.assertIn("attempt predates", " ".join(scoring.validate_attempt(plan, attempt)))

    def test_continuation_combines_disjoint_blocks_without_repeating_tasks(self):
        plan = plan_fixture()
        first = attempt_fixture(plan, domain_scores={"reading": 8})
        second = attempt_fixture(plan, domain_scores={"writing": 5, "listening": 2}, identifier="attempt-two")
        second["occurred_at"] = "2026-12-06T11:00:00+08:00"
        state = state_fixture(plan, [first, second])
        original = copy.deepcopy(state)
        self.assertEqual(scoring.validate_state(state), [])
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 57.1)
        self.assertEqual(report["source_attempt_ids"], ["attempt-one", "attempt-two"])
        self.assertEqual(state, original)
        second["responses"].append(copy.deepcopy(first["responses"][0]))
        self.assertIn("unique", " ".join(scoring.validate_state(state)))

    def test_repeated_form_is_practice_not_new_target_evidence(self):
        plan = plan_fixture()
        first = attempt_fixture(plan, domain_scores={"reading": 4})
        second = attempt_fixture(plan, domain_scores={"reading": 10}, identifier="attempt-two", assessment_id="assessment-two")
        second["occurred_at"] = "2026-12-06T11:00:00+08:00"
        report = scoring.report_for_state(state_fixture(plan, [first, second]))
        self.assertEqual(report["score_pct"], 40)
        self.assertEqual(report["assessment_id"], "assessment-one")
        self.assertEqual(report["next_unscored_assessment_id"], "assessment-two")
        self.assertEqual(len(report["pending_latest_assessment"]["previously_exposed_task_ids"]), 2)

    def test_different_users_and_goals_use_same_algorithm(self):
        for context, learner, goal in (("travel", "fictional-tourist", "travel-goal"), ("scientific-talk", "fictional-researcher", "presentation-goal"), ("exam-preparation", "fictional-candidate", "exam-goal")):
            with self.subTest(context=context):
                plan = plan_fixture(context=context, learner=learner, goal=goal)
                report = scoring.report_for_state(state_fixture(plan, [attempt_fixture(plan)]))
                self.assertEqual(report["score_pct"], 57.1)
                self.assertEqual(report["learner_id"], learner)
                self.assertEqual(report["goal_id"], goal)
                self.assertTrue(all(o["id"].startswith(context) for o in report["outcomes"]))

    def test_target_change_does_not_copy_old_scores(self):
        plan = plan_fixture()
        state = state_fixture(plan, [attempt_fixture(plan)])
        state["goal_versions"].append({"id": "another-goal"})
        state["active_goal_id"] = "another-goal"
        report = scoring.report_for_state(state)
        self.assertIsNone(report["score_pct"])
        self.assertEqual(scoring.report_for_state(state, plan["goal_id"])["score_pct"], 57.1)

    def test_no_attempt_reports_target_map_and_pending_work(self):
        plan = plan_fixture()
        report = scoring.report_for_state(state_fixture(plan, []))
        self.assertIsNone(report["score_pct"])
        self.assertEqual(report["coverage_pct"], 0)
        self.assertEqual(len(report["outcomes"]), 4)
        self.assertTrue(all(o["status"] == "unmeasured" for o in report["outcomes"]))

    def test_legacy_weighted_completed_score_uses_exact_preserved_fractions(self):
        state = legacy_fixture()
        original = copy.deepcopy(state)
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 52.4)
        self.assertEqual(report["earned_target_points"], 44.5)
        self.assertEqual(report["assessed_target_points"], 85)
        self.assertEqual(report["coverage_pct"], 85)
        self.assertEqual(report["weight_basis"], "posthoc_planning")
        self.assertIsNone(report["criterion_attainment_pct"])
        self.assertEqual(report["domains"][0]["score_pct"], 50)
        self.assertEqual(state, original)

    def test_legacy_missing_weights_still_reports_completed_scores_with_explicit_basis(self):
        state = legacy_fixture()
        state["diagnostic"]["goal_intent"].pop("proposed_weights")
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 47.5)
        self.assertEqual(report["weight_basis"], "equal_domain_descriptive")
        self.assertIsNone(report["coverage_pct"])
        self.assertIn("等权", report["score_label"])

    def test_legacy_zero_counts_and_unknown_audio_does_not(self):
        state = legacy_fixture()
        state["diagnostic"]["blocks"][1]["score"]["correct"] = 0
        state["diagnostic"]["blocks"][3]["conditions"]["audio_delivered"] = False
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 19.2)
        self.assertEqual(report["coverage_pct"], 65)
        self.assertEqual(report["domains"][1]["score_pct"], 0)
        self.assertIsNone(next(d for d in report["domains"] if d["domain"] == "listening")["score_pct"])

    def test_legacy_old_target_stays_historical_after_goal_change(self):
        state = legacy_fixture()
        state["active_goal_id"] = "different-goal"
        state["goal_versions"] = [{"id": "different-goal", "score_weights": {"reading": 1}}]
        report = scoring.report_for_state(state)
        self.assertEqual(report["status"], "historical_only")
        self.assertIsNone(report["score_pct"])
        self.assertEqual(report["domains"][1]["score_pct"], 70)

    def test_native_assessments_also_report_when_diagnostic_extension_is_absent(self):
        from test_learning_engine import state_with_goal, assessment
        state = state_with_goal()
        state["assessments"] = [assessment("native-one", domains={"language", "reading", "listening", "writing"}, day="02", reading_correct=10)]
        original = copy.deepcopy(state)
        report = scoring.report_for_state(state)
        self.assertEqual(report["source"], "native_assessment")
        self.assertEqual(report["score_pct"], 83.3)
        self.assertEqual(report["coverage_pct"], 75)
        self.assertEqual(report["earned_target_points"], 62.5)
        self.assertEqual(report["assessment_id"], "native-one")
        self.assertIsNone(report["full_target_score_pct"])
        self.assertEqual(state, original)

    def test_native_future_empty_assessment_does_not_hide_completed_results(self):
        from test_learning_engine import state_with_goal, assessment
        state = state_with_goal()
        first = assessment("native-one", domains={"reading"}, day="02", reading_correct=10)
        future = assessment("native-two", kind="stage", domains=set(), day="03")
        state["assessments"] = [first, future]
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 50)
        self.assertEqual(report["next_unscored_assessment_id"], "native-two")
        self.assertEqual(report["assessment_id"], "native-one")

    def test_native_scores_do_not_mix_different_rounds(self):
        from test_learning_engine import state_with_goal, assessment
        state = state_with_goal()
        first = assessment("native-one", domains={"reading", "writing"}, day="02", reading_correct=10)
        second = assessment("native-two", kind="stage", domains={"listening"}, day="03")
        state["assessments"] = [first, second]
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 100)
        self.assertEqual(report["coverage_pct"], 25)
        self.assertIsNone(next(d for d in report["domains"] if d["domain"] == "reading")["score_pct"])

    def test_preparing_future_plan_does_not_hide_completed_goal_scores(self):
        plan = plan_fixture()
        future = plan_fixture(context="future")
        future.pop("definition_sha256")
        future["frozen_at"] = "2026-12-06T11:00:00+08:00"
        future = scoring.seal_plan(future)
        state = state_fixture(plan, [attempt_fixture(plan)])
        state["goal_assessment_plans"].append(future)
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 57.1)
        self.assertEqual(report["next_unadministered_plan_id"], future["id"])

    def test_only_language_support_still_reports_actual_completed_score(self):
        state = legacy_fixture()
        state["diagnostic"]["blocks"] = state["diagnostic"]["blocks"][:1]
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 50)
        self.assertEqual(report["coverage_pct"], 0)
        self.assertIn("支撑领域", report["score_label"])
        self.assertEqual(report["weight_basis"], "equal_domain_descriptive")

    def test_review_corrects_derived_score_without_rewriting_original(self):
        plan = plan_fixture()
        state = state_fixture(plan, [attempt_fixture(plan)])
        original = copy.deepcopy(state["goal_assessment_attempts"])
        state["goal_assessment_reviews"] = [review_fixture(state)]
        self.assertEqual(scoring.validate_state(state), [])
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 61.8)
        row = report["outcomes"][0]["tasks"][0]
        self.assertEqual(row["score"], 10)
        self.assertEqual(row["original_score"], 8)
        self.assertEqual(row["review_ids"], ["review-one"])
        self.assertEqual(state["goal_assessment_attempts"], original)

    def test_review_chain_must_bind_the_previous_effective_rating(self):
        plan = plan_fixture()
        state = state_fixture(plan, [attempt_fixture(plan)])
        first = review_fixture(state)
        state["goal_assessment_reviews"] = [first]
        second = review_fixture(state, replacement=9, identifier="review-two")
        second["occurred_at"] = "2026-12-06T12:00:00+08:00"
        state["goal_assessment_reviews"].append(second)
        self.assertEqual(scoring.validate_state(state), [])
        self.assertEqual(scoring.report_for_state(state)["outcomes"][0]["tasks"][0]["review_ids"], ["review-one", "review-two"])
        second["prior_effective_sha256"] = first["prior_effective_sha256"]
        self.assertIn("previous effective", " ".join(scoring.validate_state(state)))

    def test_disputed_review_preserves_original_and_withholds_only_affected_evidence(self):
        plan = plan_fixture()
        state = state_fixture(plan, [attempt_fixture(plan)])
        state["goal_assessment_reviews"] = [review_fixture(state, replacement=8, status="disputed")]
        report = scoring.report_for_state(state)
        self.assertEqual(report["coverage_pct"], 65)
        self.assertEqual(report["outcomes"][0]["tasks"][0]["original_score"], 8)
        self.assertIsNone(report["outcomes"][0]["tasks"][0]["score_pct"])

    def test_review_cannot_upgrade_actual_assisted_conditions(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan)
        attempt["responses"][0]["conditions"]["independent"] = False
        state = state_fixture(plan, [attempt])
        state["goal_assessment_reviews"] = [review_fixture(state)]
        report = scoring.report_for_state(state)
        self.assertEqual(report["coverage_pct"], 65)
        self.assertEqual(report["outcomes"][0]["tasks"][0]["recorded_score_pct"], 100)
        self.assertIsNone(report["outcomes"][0]["tasks"][0]["score_pct"])

    def test_cross_plan_renamed_tasks_cannot_hide_exposed_frozen_material(self):
        state = final_fixture()
        before_plan = copy.deepcopy(state["goal_assessment_plans"][0])
        before_plan.pop("definition_sha256")
        before_plan.update(id="earlier-plan", frozen_at="2026-12-06T08:55:00+08:00")
        for outcome in before_plan["outcomes"]:
            for task in outcome["tasks"]:
                task["id"] = "earlier-" + task["id"]
        before_plan = scoring.seal_plan(before_plan)
        before = attempt_fixture(before_plan, domain_scores={d: 10 for d in scoring.DOMAINS}, identifier="earlier-block", assessment_id="earlier-run")
        before["occurred_at"] = "2026-12-06T08:56:00+08:00"
        state["goal_assessment_plans"].append(before_plan)
        state["goal_assessment_attempts"].insert(0, before)
        report = scoring.report_for_state(state)
        self.assertEqual(report["assessment_id"], "earlier-run")
        self.assertEqual(len(report["pending_latest_assessment"]["previously_exposed_task_ids"]), 10)
        self.assertFalse(scoring.final_eligibility(state, "goal-one")["eligible"])

    def test_existing_native_test_exposure_also_applies_to_new_plan(self):
        plan = plan_fixture()
        state = state_fixture(plan, [attempt_fixture(plan)])
        state["assessments"] = [{"id": "native-earlier", "goal_id": plan["goal_id"], "occurred_at": "2026-12-06T08:00:00+08:00",
                                 "form_sha256": plan["outcomes"][0]["tasks"][0]["form_sha256"], "responses": [{"item_id": "old-item"}]}]
        report = scoring.report_for_state(state)
        self.assertEqual(report["coverage_pct"], 45)
        self.assertEqual(len(report["previously_exposed_task_ids"]), 2)

    def test_opted_in_fully_aligned_final_is_eligible_without_granting_mastery(self):
        state = final_fixture()
        self.assertEqual(scoring.validate_state(state), [])
        result = scoring.final_eligibility(state, "goal-one")
        self.assertTrue(result["eligible"], result["reasons"])
        self.assertNotIn("graduation_ready", result)
        self.assertEqual(result["source"]["mode"], "goal_referenced_v1")

    def test_final_missing_goal_mapping_or_review_is_ineligible(self):
        for change in ("remove_outcome", "remove_review", "weaken_threshold", "remove_dimensions"):
            with self.subTest(change=change):
                state = final_fixture()
                plan = state["goal_assessment_plans"][0]
                plan.pop("definition_sha256")
                if change == "remove_outcome":
                    removed = plan["outcomes"].pop(0)
                    removed_ids = {t["id"] for t in removed["tasks"]}
                    state["goal_assessment_attempts"][0]["responses"] = [r for r in state["goal_assessment_attempts"][0]["responses"] if r["task_id"] not in removed_ids]
                elif change == "remove_review":
                    plan.pop("alignment_review")
                elif change == "weaken_threshold":
                    plan["outcomes"][0]["success_criteria"]["minimum_percent"] = 50
                else:
                    plan["outcomes"][1]["success_criteria"].pop("required_dimensions")
                plan = scoring.seal_plan(plan)
                state["goal_assessment_plans"][0] = plan
                state["goal_assessment_attempts"][0]["plan_sha256"] = plan["definition_sha256"]
                self.assertFalse(scoring.final_eligibility(state, "goal-one")["eligible"])

    def test_final_performance_dimension_failure_cannot_be_averaged_away(self):
        state = final_fixture()
        row = next(r for r in state["goal_assessment_attempts"][0]["responses"] if "writing" in r["task_id"])
        row["dimensions"]["language"] = 2
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 100)
        self.assertFalse(report["all_target_criteria_met"])
        self.assertFalse(scoring.final_eligibility(state, "goal-one")["eligible"])

    def test_legacy_goal_does_not_silently_adopt_new_final_mode(self):
        state = final_fixture()
        state["goal_versions"][0].pop("assessment_mode")
        result = scoring.final_eligibility(state, "goal-one")
        self.assertFalse(result["eligible"])
        self.assertEqual(result["status"], "missing")

    def test_zero_weight_required_support_pending_does_not_block_score_but_blocks_final(self):
        state = final_fixture()
        state["goal_assessment_attempts"][0]["responses"] = [r for r in state["goal_assessment_attempts"][0]["responses"] if not r["task_id"].startswith("support-")]
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 100)
        self.assertEqual(report["coverage_pct"], 100)
        self.assertEqual(report["full_target_score_pct"], 100)
        self.assertFalse(report["required_tasks_complete"])
        self.assertEqual(report["required_task_coverage_pct"], 80)
        self.assertEqual(report["required_outcomes_met_count"], 4)
        self.assertEqual(report["required_outcome_count"], 5)
        self.assertFalse(report["all_target_criteria_met"])
        self.assertFalse(scoring.final_eligibility(state, "goal-one")["eligible"])

    def test_support_only_actual_score_is_reported_with_zero_goal_coverage(self):
        state = final_fixture()
        state["goal_assessment_attempts"][0]["responses"] = [r for r in state["goal_assessment_attempts"][0]["responses"] if r["task_id"].startswith("support-")]
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 100)
        self.assertEqual(report["coverage_pct"], 0)
        self.assertEqual(report["weight_basis"], "supporting_only_descriptive")
        self.assertIsNone(report["full_target_score_pct"])
        self.assertEqual(report["outcomes"][-1]["status"], "met")

    def test_all_zero_goal_weights_are_rejected(self):
        plan = plan_fixture()
        plan.pop("definition_sha256")
        for outcome in plan["outcomes"]:
            outcome["weight"] = 0
        self.assertIn("summed outcome weights", " ".join(scoring.validate_plan(plan, allow_unsealed=True)))

    def test_final_changed_goal_definition_is_not_reaccepted(self):
        state = final_fixture()
        state["goal_versions"][0]["atoms"][0]["criteria"]["min_percent"] = 50
        self.assertFalse(scoring.final_eligibility(state, "goal-one")["eligible"])

    def test_empty_later_attempt_does_not_erase_actual_score(self):
        plan = plan_fixture()
        state = state_fixture(plan, [attempt_fixture(plan)])
        future = attempt_fixture(plan, identifier="empty-later", assessment_id="later-run")
        future.update(kind="stage", occurred_at="2026-12-06T12:00:00+08:00", responses=[])
        state["goal_assessment_attempts"].append(future)
        report = scoring.report_for_state(state)
        self.assertEqual(report["score_pct"], 57.1)
        self.assertEqual(report["assessment_id"], "assessment-one")
        self.assertEqual(report["next_unscored_assessment_id"], "later-run")

    def test_large_finite_valid_scales_do_not_overflow(self):
        plan = plan_fixture()
        plan.pop("definition_sha256")
        plan["outcomes"] = plan["outcomes"][:1]
        outcome = plan["outcomes"][0]
        outcome["weight"] = 1e308
        outcome["tasks"] = outcome["tasks"][:1]
        outcome["tasks"][0].update(weight=1e308, max_score=1e308)
        plan = scoring.seal_plan(plan)
        attempt = attempt_fixture(plan, domain_scores={"reading": 1e308})
        report = scoring.score_attempt(plan, attempt)
        self.assertEqual(report["score_pct"], 100)
        self.assertEqual(report["coverage_pct"], 100)
        self.assertEqual(report["earned_target_points"], 100)
        json.dumps(report, allow_nan=False)

    def test_observation_adapter_preserves_actual_objective_failure(self):
        from learning_engine import evidence_result
        state = observation_fixture(reading_correct=2)
        original = copy.deepcopy(state)
        review = observation_review(state)
        result = scoring.observation_candidates(state, "assessment-one", review)
        obs = result["observations"][0]
        atom = state["goal_versions"][0]["atoms"][0]
        self.assertEqual((obs["correct"], obs["total"]), (4, 10))
        self.assertIs(evidence_result(atom, obs), False)
        self.assertTrue(obs["valid"])
        self.assertFalse(result["archive_written"])
        self.assertEqual(state, original)

    def test_observation_adapter_cannot_turn_rubric_points_into_objective_item_counts(self):
        state = final_fixture()
        review = observation_review(state)
        with self.assertRaisesRegex(ValueError, "item-unit"):
            scoring.observation_candidates(state, "assessment-one", review)

    def test_observation_adapter_requires_attributed_exact_source_review(self):
        state = observation_fixture()
        review = observation_review(state)
        review["source_assessment_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "exact effective"):
            scoring.observation_candidates(state, "assessment-one", review)

    def test_observation_adapter_uses_conservative_actual_performance_dimensions(self):
        from learning_engine import evidence_result
        state = observation_fixture()
        rows = [r for r in state["goal_assessment_attempts"][0]["responses"] if "writing" in r["task_id"]]
        rows[1]["dimensions"]["language"] = 2
        review = observation_review(state, domain="writing")
        obs = scoring.observation_candidates(state, "assessment-one", review)["observations"][0]
        atom = next(a for a in state["goal_versions"][0]["atoms"] if a["skill"] == "writing")
        self.assertEqual(obs["dimensions"]["language"], 2)
        self.assertEqual(obs["dimension_aggregation"], "minimum_across_observed_tasks")
        self.assertIs(evidence_result(atom, obs), False)

    def test_observation_source_is_invalidated_only_by_its_own_changed_rating(self):
        state = observation_fixture()
        review = observation_review(state)
        obs = scoring.observation_candidates(state, "assessment-one", review)["observations"][0]
        self.assertTrue(scoring.observation_source_valid(state, obs))
        state["goal_assessment_reviews"] = [review_fixture(state, replacement=4)]
        self.assertFalse(scoring.observation_source_valid(state, obs))
        self.assertTrue(scoring.observation_source_valid(state, {"id": "old-native-observation"}))

    def test_unrelated_later_oral_block_does_not_invalidate_prior_reading_observation(self):
        state = observation_fixture()
        attempt = state["goal_assessment_attempts"][0]
        other_rows = [r for r in attempt["responses"] if "speaking" in r["task_id"]]
        attempt["responses"] = [r for r in attempt["responses"] if "reading" in r["task_id"]]
        obs = scoring.observation_candidates(state, "assessment-one", observation_review(state))["observations"][0]
        later = copy.deepcopy(attempt)
        later.update(id="later-oral-block", occurred_at="2026-12-08T10:00:00+08:00", responses=other_rows)
        state["goal_assessment_attempts"].append(later)
        self.assertTrue(scoring.observation_source_valid(state, obs))
        self.assertEqual(obs["occurred_at"], "2026-12-06T10:00:00+08:00")

    def test_adapter_observations_use_real_retention_and_exposure_rules(self):
        from learning_engine import atom_status
        state = observation_fixture(reading_correct=2)
        atom = state["goal_versions"][0]["atoms"][0]
        observations = scoring.observation_candidates(state, "assessment-one", observation_review(state))["observations"]
        self.assertEqual(atom_status(atom, observations)["status"], "not_met")
        for index, day in ((2, 14), (3, 22)):
            plan = copy.deepcopy(state["goal_assessment_plans"][0])
            plan.pop("definition_sha256")
            plan.update(id=f"novel-plan-{index}", frozen_at=f"2026-12-{day}T09:00:00+08:00")
            for outcome in plan["outcomes"]:
                for task in outcome["tasks"]:
                    task["form_sha256"] = hashlib.sha256((task["id"] + str(index)).encode()).hexdigest()
            plan = scoring.seal_plan(plan)
            attempt = copy.deepcopy(state["goal_assessment_attempts"][0])
            attempt.update(id=f"novel-block-{index}", assessment_id=f"novel-run-{index}", plan_id=plan["id"], plan_sha256=plan["definition_sha256"], occurred_at=f"2026-12-{day}T10:00:00+08:00")
            for row in attempt["responses"]:
                if row["task_id"].startswith("museum-reading"):
                    row.update(score=5, correct=5)
            state["goal_assessment_plans"].append(plan)
            state["goal_assessment_attempts"].append(attempt)
            review = observation_review(state, assessment_id=attempt["assessment_id"], identifier=f"review-{index}", context=f"distinct-context-{index}", at=f"2026-12-{day}T11:00:00+08:00")
            observations += scoring.observation_candidates(state, attempt["assessment_id"], review)["observations"]
            self.assertEqual(atom_status(atom, observations)["status"], "provisional" if index == 2 else "retention_verified")
        repeated = copy.deepcopy(state["goal_assessment_attempts"][-1])
        repeated.update(id="repeated-block", assessment_id="repeated-run", occurred_at="2026-12-30T10:00:00+08:00")
        state["goal_assessment_attempts"].append(repeated)
        review = observation_review(state, assessment_id="repeated-run", identifier="review-repeat", context="misleading-new-context", at="2026-12-30T11:00:00+08:00")
        with self.assertRaisesRegex(ValueError, "complete compatible evidence"):
            scoring.observation_candidates(state, "repeated-run", review)

    def test_matching_source_hash_cannot_authorize_a_fabricated_observation_grade(self):
        state = observation_fixture(reading_correct=2)
        obs = scoring.observation_candidates(state, "assessment-one", observation_review(state))["observations"][0]
        self.assertTrue(scoring.observation_source_valid(state, obs))
        obs["correct"] = obs["total"]
        self.assertFalse(scoring.observation_source_valid(state, obs))

    def test_cli_duplicate_json_fails_without_emitting_a_score(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"learner_id":"one","learner_id":"two"}', encoding="utf-8")
            result = subprocess.run([sys.executable, str(SKILL_ROOT / "scripts/goal_assessment.py"), "report", "--state", str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("duplicate JSON key", result.stderr)

    def test_cli_roundtrip_seals_and_scores_without_writing_inputs(self):
        plan = plan_fixture()
        attempt = attempt_fixture(plan)
        with tempfile.TemporaryDirectory() as directory:
            plan_path = Path(directory) / "plan.json"
            attempt_path = Path(directory) / "attempt.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            attempt_path.write_text(json.dumps(attempt), encoding="utf-8")
            before = (plan_path.read_bytes(), attempt_path.read_bytes())
            result = subprocess.run([sys.executable, str(SKILL_ROOT / "scripts/goal_assessment.py"), "score", "--plan", str(plan_path), "--attempt", str(attempt_path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["score_pct"], 57.1)
            self.assertEqual((plan_path.read_bytes(), attempt_path.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()

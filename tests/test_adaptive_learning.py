"""Fictional end-to-end adaptation records; no real learner or cloud writes."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_curriculum_runtime import fictional_state, event, revise, SKILL_ROOT
import adaptive_learning as adaptive
import curriculum_runtime as curriculum
import learning_archive as archive
import learning_engine as engine


BASE = "a" * 64


def apply(state, delta):
    result = copy.deepcopy(state)
    archive._delta_event(result, {"event": delta})
    result["revision"] += 1
    return result


def policy_spec():
    return {"id": "fictional-policy", "occurred_at": "2026-01-02T08:00:00Z",
            "accepted_at": "2026-01-02T07:59:00Z", "acceptance_ref": "fictional-learner-policy-acceptance",
            "allowed_actions": ["scaffold", "targeted_practice", "reorder_future", "reschedule", "recheck"],
            "max_added_minutes": 10}


def decision_spec(identity="fictional-decision", at="2026-01-03T09:01:00Z"):
    return {"id": identity, "occurred_at": at, "lesson_ids": ["lesson-one"],
            "trigger": {"kind": "learner_difficulty", "detail": "Fictional learner could not explain the instruction",
                        "evidence_refs": ["fictional-original-response"]},
            "reason": "Try an annotated example, then remove the support and check a new instruction",
            "review_after_ref": "fictional-next-independent-transfer-task",
            "authorization": {"kind": "learner_request", "ref": "fictional-explicit-approval"}}


def schedule_spec(identity="fictional-forecast", minutes=8, at="2026-01-02T10:00:00Z"):
    return {"id": identity, "occurred_at": at, "request_ref": "fictional-learner-time-request",
            "session_minutes": minutes, "weekly_minutes": 40}


class AdaptiveTests(unittest.TestCase):
    def test_legacy_state_needs_no_new_fields(self):
        state = engine.new_state()
        before = copy.deepcopy(state)
        self.assertEqual([], adaptive.validate_state(state))
        self.assertEqual("not_scheduled", adaptive.metrics(state)["status"])
        self.assertEqual(before, state)

    def test_diagnosis_cannot_invent_a_formal_course(self):
        with self.assertRaisesRegex(ValueError, "Finish the required diagnosis"):
            adaptive.schedule(engine.new_state(), schedule_spec(), BASE)

    def test_schedule_changes_delivery_not_goals_or_logical_lessons(self):
        state = fictional_state()
        before = copy.deepcopy(state)
        delta = adaptive.schedule(state, schedule_spec(), BASE)
        after = apply(state, delta)
        forecast = after["planning_forecasts"][0]
        self.assertEqual(before, state)
        self.assertEqual(before["goal_versions"], after["goal_versions"])
        self.assertEqual(before["curriculum_plans"], after["curriculum_plans"])
        self.assertEqual(before["observations"], after["observations"])
        self.assertEqual(20, forecast["scheduled_minutes"])
        self.assertTrue(all(s["minutes"] <= 8 for s in forecast["sessions"]))
        self.assertEqual(4, len(forecast["sessions"]))
        self.assertEqual([], adaptive.validate_state(after))
        self.assertEqual(8, after["profile"]["session_minutes"])
        self.assertEqual("conditional", forecast["status"])

    def test_partial_activity_preserved_and_actual_time_is_not_work_completed(self):
        state = fictional_state()
        state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=100)]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual(16, forecast["remaining_minutes"]["likely_minutes"])
        first = forecast["sessions"][0]["blocks"][0]
        self.assertEqual(("lesson-one", "act-output"), (first["lesson_id"], first["activity_id"]))
        self.assertEqual(100, curriculum.curriculum_metrics(after)["actual_minutes"])
        self.assertEqual(0, curriculum.curriculum_metrics(after)["completed_lessons"])

    def test_saved_progress_marks_forecast_stale_without_destroying_it(self):
        state = fictional_state()
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        self.assertFalse(adaptive.metrics(after)["stale"])
        after["lesson_events"].append(event(at="2026-01-02T11:00:00Z"))
        self.assertEqual([], adaptive.validate_state(after))
        self.assertTrue(adaptive.metrics(after)["stale"])
        self.assertEqual("needs_refresh", adaptive.metrics(after)["status"])

    def test_latest_forecast_pointer_cannot_roll_back(self):
        state = fictional_state()
        state = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        state = apply(state, adaptive.schedule(state, schedule_spec("forecast-two", 15, "2026-01-02T12:00:00Z"), "b" * 64))
        self.assertEqual([], adaptive.validate_state(state))
        state["active_forecast_id"] = "fictional-forecast"
        self.assertTrue(adaptive.validate_state(state))

    def test_forecast_rejects_unknown_activity_and_over_budget_session(self):
        state = apply(fictional_state(), adaptive.schedule(fictional_state(), schedule_spec(), BASE))
        bad = copy.deepcopy(state)
        bad["planning_forecasts"][0]["sessions"][0]["blocks"][0]["activity_id"] = "unknown"
        self.assertTrue(adaptive.validate_state(bad))
        bad = copy.deepcopy(state)
        bad["planning_forecasts"][0]["sessions"][0]["minutes"] = 100
        self.assertTrue(adaptive.validate_state(bad))

    def test_forecast_rejects_hash_binding_and_future_revision(self):
        state = apply(fictional_state(), adaptive.schedule(fictional_state(), schedule_spec(), BASE))
        for key, value in (("plan_definition_sha256", "f" * 64), ("base_revision", 10000), ("progress_sha256", "wrong")):
            bad = copy.deepcopy(state)
            bad["planning_forecasts"][0][key] = value
            self.assertTrue(adaptive.validate_state(bad), key)

    def test_long_output_is_not_silently_split(self):
        state = fictional_state()
        after = apply(state, adaptive.schedule(state, schedule_spec(minutes=5), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual("blocked", forecast["status"])
        self.assertEqual(["lesson-one", "lesson-two"], forecast["excluded_lesson_ids"])
        self.assertFalse(any(b["activity_id"] == "act-output" for s in forecast["sessions"] for b in s["blocks"]))

    def test_input_segmentation_keeps_activity_identity(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        for lesson in plan["lessons"]:
            lesson["activities"][0]["minutes"] = 8
            lesson["activities"][1]["minutes"] = 2
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        after = apply(state, adaptive.schedule(state, schedule_spec(minutes=5), BASE))
        blocks = [b for s in after["planning_forecasts"][0]["sessions"] for b in s["blocks"]
                  if b["lesson_id"] == "lesson-one" and b["activity_id"] == "act-video"]
        self.assertEqual([1, 2], [b["part"] for b in blocks])
        self.assertEqual(8, sum(b["minutes"] for b in blocks))

    def test_explicit_needs_support_blocks_dependent_forecast(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        state["readiness_events"] = [{"id": "fictional-readiness", "learner_id": state["learner_id"],
            "goal_id": state["active_goal_id"], "plan_id": state["active_curriculum_id"], "lesson_id": "lesson-one",
            "occurred_at": "2026-01-02T09:30:00Z", "status": "needs_support",
            "evidence_refs": ["fictional-response"], "reason": "Independent transfer still needs support"}]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual("blocked", forecast["status"])
        self.assertEqual(["lesson-two"], forecast["excluded_lesson_ids"])
        self.assertEqual([], forecast["sessions"])

    def test_policy_is_goal_bound_and_does_not_activate_a_revision(self):
        state = fictional_state()
        after = apply(state, adaptive.policy(state, policy_spec(), BASE))
        self.assertEqual([], adaptive.validate_state(after))
        self.assertEqual(state["active_curriculum_id"], after["active_curriculum_id"])
        after["adaptation_policies"][0]["goal_definition_sha256"] = "f" * 64
        self.assertTrue(adaptive.validate_state(after))

    def test_decision_requires_actual_trigger_and_followup(self):
        state = fictional_state()
        for missing in ("trigger", "review_after_ref", "authorization"):
            spec = decision_spec()
            del spec[missing]
            with self.assertRaises(ValueError):
                adaptive.decide(state, spec, BASE)

    def test_followup_links_to_intervention_without_mastery_credit(self):
        state = fictional_state()
        state = apply(state, adaptive.decide(state, decision_spec(), BASE))
        self.assertEqual(["fictional-decision"], adaptive.metrics(state)["pending_follow_up_ids"])
        follow = decision_spec("fictional-follow", "2026-01-03T10:00:00Z")
        follow.update(follow_up_of="fictional-decision", outcome="resolved", action="continue")
        follow["trigger"]["kind"] = "follow_up"
        after = apply(state, adaptive.follow_up(state, follow, BASE))
        self.assertEqual([], adaptive.metrics(after)["pending_follow_up_ids"])
        self.assertEqual(state["observations"], after["observations"])
        self.assertEqual(state["lesson_events"], after["lesson_events"])

    def test_proposal_cannot_activate_a_revision(self):
        state = fictional_state()
        proposed_state = copy.deepcopy(state)
        proposed = revise(proposed_state)
        spec = decision_spec()
        spec["authorization"]["kind"] = "proposal"
        with self.assertRaisesRegex(ValueError, "proposed change"):
            adaptive.revise(state, proposed, spec, BASE)

    def test_revision_preserves_completed_and_partial_evidence(self):
        for status in ("paused", "completed"):
            state = fictional_state()
            state["lesson_events"] = [event(status=status, activities=["act-video"] if status == "paused" else None)]
            revised = copy.deepcopy(state)
            plan = revise(revised)
            plan["lessons"][1]["title"] = "Future lesson title updated"
            plan["definition_sha256"] = curriculum.plan_digest(plan)
            after = apply(state, adaptive.revise(state, plan, decision_spec(), BASE))
            first = curriculum.curriculum_metrics(after)["lessons"][0]
            self.assertEqual(status, first["status"])
            self.assertEqual(state["goal_versions"], after["goal_versions"])
            self.assertEqual(state["lesson_events"], after["lesson_events"])
            self.assertIsNone(after["active_forecast_id"])

    def test_revision_cannot_replace_learned_content(self):
        state = fictional_state()
        state["lesson_events"] = [event()]
        proposed = revise(copy.deepcopy(state), changed=True)
        with self.assertRaisesRegex(ValueError, "already completed"):
            adaptive.revise(state, proposed, decision_spec(), BASE)

    def test_policy_time_cap_and_goal_seal_are_enforced(self):
        state = apply(fictional_state(), adaptive.policy(fictional_state(), policy_spec(), BASE))
        proposed = revise(copy.deepcopy(state))
        proposed["lessons"][1]["budget"]["likely_minutes"] = 25
        proposed["lessons"][1]["budget"]["max_minutes"] = 30
        proposed["lessons"][1]["activities"][1]["minutes"] = 21
        proposed["change"]["approval_ref"] = policy_spec()["acceptance_ref"]
        proposed["teaching_budget"] = {"schema_version": "1.0", "baseline_goal_sha256": proposed["goal_definition_sha256"],
            "unit_minutes": {"unit-one": 35}, "reason": "Fictional support time", "authorization_ref": proposed["change"]["approval_ref"],
            "authorized_at": proposed["change"]["approved_at"]}
        proposed["definition_sha256"] = curriculum.plan_digest(proposed)
        spec = decision_spec()
        spec.update(policy_id="fictional-policy")
        spec["authorization"] = {"kind": "policy", "ref": policy_spec()["acceptance_ref"]}
        with self.assertRaisesRegex(ValueError, "Cumulative added teaching time"):
            adaptive.revise(state, proposed, spec, BASE)
        spec["authorization"] = {"kind": "learner_request", "ref": proposed["change"]["approval_ref"]}
        after = apply(state, adaptive.revise(state, proposed, spec, BASE))
        self.assertEqual(state["goal_versions"], after["goal_versions"])
        self.assertEqual(35, curriculum.curriculum_metrics(after)["planned_minutes"]["likely_minutes"])

    def test_support_policy_cannot_remove_required_activity_evidence(self):
        state = apply(fictional_state(), adaptive.policy(fictional_state(), policy_spec(), BASE))
        spec = decision_spec()
        spec['authorization'] = {'kind': 'policy', 'ref': policy_spec()['acceptance_ref']}
        spec['policy_id'] = 'fictional-policy'
        for key, value in (('evidence_required', False), ('required', False), ('kind', 'input')):
            proposed = revise(copy.deepcopy(state))
            proposed['change']['approval_ref'] = policy_spec()['acceptance_ref']
            proposed['lessons'][0]['activities'][1][key] = value
            proposed['definition_sha256'] = curriculum.plan_digest(proposed)
            with self.assertRaises(ValueError, msg=key):
                adaptive.revise(state, proposed, spec, BASE)

    def test_forecast_cannot_backdate_before_saved_learning(self):
        state = fictional_state()
        state['lesson_events'] = [event(at='2026-01-02T11:00:00Z')]
        with self.assertRaisesRegex(ValueError, 'predates already saved progress'):
            adaptive.schedule(state, schedule_spec(at='2026-01-02T10:00:00Z'), BASE)

    def test_an_older_time_preference_cannot_replace_newer_forecast(self):
        state = fictional_state()
        state = apply(state, adaptive.schedule(state, schedule_spec(at='2026-01-02T12:00:00Z'), BASE))
        with self.assertRaisesRegex(ValueError, 'Forecast time regresses'):
            adaptive.schedule(state, schedule_spec('older-request', 15, '2026-01-02T11:00:00Z'), BASE)

    def test_formal_assessment_never_split_by_short_session_preference(self):
        state = fictional_state()
        plan = state['curriculum_plans'][0]
        plan['lessons'][0]['assessment'].update(kind='final', conditions='One uninterrupted ten-minute independent assessment')
        plan['lessons'][0]['activities'][0]['minutes'] = 8
        plan['lessons'][0]['activities'][1]['minutes'] = 2
        plan['definition_sha256'] = curriculum.plan_digest(plan)
        after = apply(state, adaptive.schedule(state, schedule_spec(minutes=5), BASE))
        forecast = after['planning_forecasts'][0]
        self.assertIn('lesson-one', forecast['excluded_lesson_ids'])
        self.assertFalse(any(b['lesson_id'] == 'lesson-one' for s in forecast['sessions'] for b in s['blocks']))

    def test_malformed_trigger_fails_cleanly(self):
        spec = decision_spec()
        spec['trigger'] = ['invalid']
        with self.assertRaisesRegex(ValueError, 'structured objects'):
            adaptive.decide(fictional_state(), spec, BASE)

    def test_support_source_can_resume_while_dependent_branch_waits(self):
        state = fictional_state()
        state['readiness_events'] = [{'id': 'fictional-support', 'learner_id': state['learner_id'],
            'goal_id': state['active_goal_id'], 'plan_id': state['active_curriculum_id'], 'lesson_id': 'lesson-one',
            'occurred_at': '2026-01-02T09:30:00Z', 'status': 'needs_support',
            'evidence_refs': ['fictional-response'], 'reason': 'Support required before dependent task'}]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after['planning_forecasts'][0]
        self.assertEqual(['lesson-two'], forecast['excluded_lesson_ids'])
        self.assertTrue(any(b['lesson_id'] == 'lesson-one' for s in forecast['sessions'] for b in s['blocks']))

    def test_revision_protects_learning_between_decision_and_freeze(self):
        state = fictional_state()
        state['lesson_events'] = [event(at='2026-01-03T09:01:30Z')]
        proposed = revise(copy.deepcopy(state), changed=True)
        with self.assertRaisesRegex(ValueError, 'already completed'):
            adaptive.revise(state, proposed, decision_spec(at='2026-01-03T09:01:00Z'), BASE)

    def test_archive_replay_deduplicates_history_and_rejects_conflicting_id(self):
        state = fictional_state()
        delta = adaptive.decide(state, decision_spec(), BASE)
        after = apply(state, delta)
        archive._delta_event(after, {"event": delta})
        self.assertEqual(1, len(after["adaptation_events"]))
        conflict = copy.deepcopy(delta)
        conflict["append"]["adaptation_events"][0]["reason"] = "Changed record"
        with self.assertRaisesRegex(ValueError, "overwrite"):
            archive._delta_event(after, {"event": conflict})

    def test_unknown_forecast_shape_cannot_crash_validation(self):
        for value in (None, "wrong", [None], [{"id": "x"}]):
            state = fictional_state()
            state["planning_forecasts"] = value
            self.assertTrue(adaptive.validate_state(state))

    def test_cli_checks_raw_checkpoint_and_never_overwrites_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint, spec, output = root / "state.json", root / "schedule.json", root / "event.json"
            raw = json.dumps(fictional_state(), ensure_ascii=False).encode()
            checkpoint.write_bytes(raw)
            spec.write_text(json.dumps(schedule_spec()), encoding="utf-8")
            command = [sys.executable, "-B", str(SKILL_ROOT / "scripts/adaptive_learning.py"), "schedule", "--state", str(checkpoint),
                       "--spec", str(spec), "--base-sha256", hashlib.sha256(raw).hexdigest(), "--out", str(output)]
            run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(0, run.returncode, run.stdout + run.stderr)
            self.assertEqual("checkpoint_delta", json.loads(output.read_text())["kind"])
            command[-1] = str(checkpoint)
            run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(0, run.returncode)
            self.assertEqual(raw, checkpoint.read_bytes())


if __name__ == "__main__":
    unittest.main()

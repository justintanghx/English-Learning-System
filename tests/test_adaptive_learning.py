"""Fictional end-to-end adaptation records; no real learner or cloud writes."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_curriculum_runtime import fictional_state, event, revise, completed_required_only_state, SKILL_ROOT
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
        for key, value in (("plan_definition_sha256", "f" * 64), ("base_revision", 10000),
                           ("progress_sha256", "wrong"), ("progress_sha256", "f" * 64)):
            bad = copy.deepcopy(state)
            bad["planning_forecasts"][0][key] = value
            self.assertTrue(adaptive.validate_state(bad), key)

    def test_forecast_cannot_hide_unfinished_work_as_complete(self):
        state = apply(fictional_state(), adaptive.schedule(fictional_state(), schedule_spec(), BASE))
        forecast = state["planning_forecasts"][0]
        forecast.update(sessions=[], scheduled_minutes=0, excluded_lesson_ids=[], status="complete")
        self.assertTrue(any("status differs" in error for error in adaptive.validate_state(state)))

    def test_forecast_requires_every_unfinished_activity_and_all_its_minutes(self):
        state = apply(fictional_state(), adaptive.schedule(fictional_state(), schedule_spec(), BASE))
        for change in ("drop_activity", "duplicate_activity", "underallocate", "overallocate"):
            with self.subTest(change=change):
                bad = copy.deepcopy(state)
                forecast = bad["planning_forecasts"][0]
                if change == "drop_activity":
                    forecast["sessions"].pop(0)
                elif change == "duplicate_activity":
                    duplicate = copy.deepcopy(forecast["sessions"][0])
                    duplicate["id"] += "-duplicate"
                    forecast["sessions"].insert(1, duplicate)
                else:
                    amount = 3 if change == "underallocate" else 5
                    forecast["sessions"][0]["minutes"] = amount
                    forecast["sessions"][0]["blocks"][0]["minutes"] = amount
                for ordinal, session in enumerate(forecast["sessions"], 1):
                    session["ordinal"] = ordinal
                forecast["scheduled_minutes"] = sum(session["minutes"] for session in forecast["sessions"])
                self.assertTrue(adaptive.validate_state(bad))

    def test_forecast_remaining_range_cannot_be_reduced_with_matching_weeks(self):
        state = apply(fictional_state(), adaptive.schedule(fictional_state(), schedule_spec(), BASE))
        forecast = state["planning_forecasts"][0]
        forecast["remaining_minutes"] = {key: value / 2 for key, value in forecast["remaining_minutes"].items()}
        forecast["nominal_weeks"] = {key: value / 2 for key, value in forecast["nominal_weeks"].items()}
        self.assertTrue(any("unfinished evidenced activities" in error for error in adaptive.validate_state(state)))

    def test_completed_activity_without_required_evidence_remains_in_forecast(self):
        state = fictional_state()
        partial = event(status="paused", activities=["act-video"])
        partial["activity_evidence"] = {}
        state["lesson_events"] = [partial]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual(20, forecast["remaining_minutes"]["likely_minutes"])
        self.assertEqual("act-video", forecast["sessions"][0]["blocks"][0]["activity_id"])
        forecast["sessions"].pop(0)
        for ordinal, session in enumerate(forecast["sessions"], 1):
            session["ordinal"] = ordinal
        forecast["scheduled_minutes"] = sum(session["minutes"] for session in forecast["sessions"])
        self.assertTrue(adaptive.validate_state(after))

    def test_unfinished_optional_activity_cannot_disappear_from_workload(self):
        state = fictional_state()
        goal, plan = state["goal_versions"][0], state["curriculum_plans"][0]
        goal["units"][0]["planned_minutes"] = 22
        goal["definition_sha256"] = engine.goal_digest(goal)
        plan["goal_definition_sha256"] = goal["definition_sha256"]
        lesson = plan["lessons"][0]
        lesson["budget"]["likely_minutes"] = 12
        lesson["activities"].append({**copy.deepcopy(lesson["activities"][0]),
                                     "id": "optional-review", "kind": "review", "minutes": 2,
                                     "required": False, "evidence_required": False})
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual(22, forecast["remaining_minutes"]["likely_minutes"])
        for session in forecast["sessions"]:
            session["blocks"] = [block for block in session["blocks"] if block["activity_id"] != "optional-review"]
            session["minutes"] = sum(block["minutes"] for block in session["blocks"])
        forecast["scheduled_minutes"] = sum(session["minutes"] for session in forecast["sessions"])
        self.assertTrue(adaptive.validate_state(after))

    def test_completed_lessons_still_schedule_optional_work_and_reject_false_complete_forecast(self):
        state = completed_required_only_state()
        original = copy.deepcopy(state)
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual("ready", forecast["status"])
        self.assertEqual(8, forecast["scheduled_minutes"])
        self.assertEqual(8, forecast["remaining_minutes"]["likely_minutes"])
        self.assertEqual({("lesson-one", "act-video"), ("lesson-two", "act-video")},
            {(b["lesson_id"], b["activity_id"]) for s in forecast["sessions"] for b in s["blocks"]})
        self.assertEqual([], engine.validate(after))
        self.assertEqual(100, curriculum.curriculum_metrics(after)["course_pct"])
        self.assertEqual(12, curriculum.curriculum_metrics(after)["actual_minutes"])
        self.assertEqual(original, state)
        self.assertEqual(state["lesson_events"], after["lesson_events"])
        # A false historical/candidate complete forecast is rejected, not silently
        # rewritten into a new plan or credited as finished optional work.
        malformed = copy.deepcopy(after)
        bad = malformed["planning_forecasts"][0]
        bad.update(status="complete", sessions=[], scheduled_minutes=0,
                   remaining_minutes={"min_minutes": 0, "likely_minutes": 0, "max_minutes": 0},
                   nominal_weeks={"min": 0, "likely": 0, "max": 0})
        before_validation = copy.deepcopy(malformed)
        self.assertTrue(any("Forecast status differs" in e for e in adaptive.validate_state(malformed)))
        self.assertEqual(before_validation, malformed)

    def test_optional_task_recorded_without_required_evidence_stays_in_schedule(self):
        state = completed_required_only_state()
        state["lesson_events"][0]["completed_activity_ids"].append("act-video")
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual(8, forecast["scheduled_minutes"])
        self.assertEqual("act-video", forecast["sessions"][0]["blocks"][0]["activity_id"])
        self.assertEqual([], adaptive.validate_state(after))

    def test_indivisible_optional_work_can_block_a_logically_complete_course(self):
        state = completed_required_only_state()
        goal, plan = state["goal_versions"][0], state["curriculum_plans"][0]
        goal["units"][0]["planned_minutes"] = 24
        goal["definition_sha256"] = engine.goal_digest(goal)
        plan["goal_definition_sha256"] = goal["definition_sha256"]
        for lesson in plan["lessons"]:
            lesson["activities"][0].update(kind="output", minutes=6)
            lesson["budget"]["likely_minutes"] = 12
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        after = apply(state, adaptive.schedule(state, schedule_spec(minutes=5), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual("blocked", forecast["status"])
        self.assertEqual({"lesson-one", "lesson-two"}, set(forecast["excluded_lesson_ids"]))
        self.assertEqual([], forecast["sessions"])
        self.assertEqual(12, forecast["remaining_minutes"]["likely_minutes"])
        self.assertEqual(100, curriculum.curriculum_metrics(after)["course_pct"])
        self.assertEqual([], adaptive.validate_state(after))

    def test_forecast_complete_requires_actual_lesson_completion(self):
        state = fictional_state()
        state["lesson_events"] = [event(), event("finish-two", lesson_id="lesson-two", at="2026-01-02T09:30:00Z")]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual("complete", forecast["status"])
        self.assertEqual([], forecast["sessions"])
        self.assertEqual(0, forecast["remaining_minutes"]["likely_minutes"])
        self.assertEqual([], adaptive.validate_state(after))
        state["lesson_events"][-1]["status"] = "partial"
        pending_review = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = pending_review["planning_forecasts"][0]
        self.assertEqual("blocked", forecast["status"])
        self.assertEqual(0, forecast["remaining_minutes"]["likely_minutes"])
        forecast["status"] = "complete"
        self.assertTrue(adaptive.validate_state(pending_review))

    def test_practice_output_requires_explicit_permission_to_split(self):
        state = fictional_state()
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        output = forecast["sessions"][1]
        output["minutes"] = output["blocks"][0]["minutes"] = 3
        extra = copy.deepcopy(output)
        extra["id"] += "-split"
        extra["blocks"][0]["part"] = 2
        forecast["sessions"].insert(2, extra)
        for ordinal, session in enumerate(forecast["sessions"], 1):
            session["ordinal"] = ordinal
        self.assertTrue(any("cannot be segmented" in error for error in adaptive.validate_state(after)))
        plan = state["curriculum_plans"][0]
        for lesson in plan["lessons"]:
            lesson["activities"][1]["splittable"] = True
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        allowed = apply(state, adaptive.schedule(state, schedule_spec(minutes=5), BASE))
        self.assertEqual([], adaptive.validate_state(allowed))
        self.assertTrue(any(block["activity_id"] == "act-output" and block["part"] == 2
                            for session in allowed["planning_forecasts"][0]["sessions"] for block in session["blocks"]))

    def test_explicitly_indivisible_input_cannot_be_split_or_forced_into_forecast(self):
        state = fictional_state()
        plan = state["curriculum_plans"][0]
        first = plan["lessons"][0]
        first["activities"][0].update(minutes=8, splittable=False)
        first["activities"][1]["minutes"] = 2
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        after = apply(state, adaptive.schedule(state, schedule_spec(minutes=5), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertIn("lesson-one", forecast["excluded_lesson_ids"])
        self.assertFalse(any(block["lesson_id"] == "lesson-one" and block["activity_id"] == "act-video"
                             for session in forecast["sessions"] for block in session["blocks"]))
        for part in (1, 2):
            forecast["sessions"].append({"id": "forged-input-" + str(part), "ordinal": len(forecast["sessions"]) + 1,
                "minutes": 4, "blocks": [{"lesson_id": "lesson-one", "activity_id": "act-video",
                                         "minutes": 4, "part": part, "conditional": False}]})
        forecast["scheduled_minutes"] += 8
        self.assertTrue(adaptive.validate_state(after))

    def test_forecast_cannot_clear_prerequisite_or_date_conditions(self):
        for gate in ("prerequisite", "date"):
            with self.subTest(gate=gate):
                state = fictional_state()
                plan = state["curriculum_plans"][0]
                if gate == "date":
                    plan["lessons"][1].update(prerequisite_lesson_ids=[], not_before="2026-01-04T09:00:00Z")
                    plan["definition_sha256"] = curriculum.plan_digest(plan)
                after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
                self.assertEqual([], adaptive.validate_state(after))
                for session in after["planning_forecasts"][0]["sessions"]:
                    for block in session["blocks"]:
                        if block["lesson_id"] == "lesson-two":
                            block["conditional"] = False
                self.assertTrue(adaptive.validate_state(after))

    def test_blocked_branch_is_explicit_and_independent_branch_stays_available(self):
        state = fictional_state()
        goal, plan = state["goal_versions"][0], state["curriculum_plans"][0]
        goal["units"][0]["planned_minutes"] = 30
        goal["definition_sha256"] = engine.goal_digest(goal)
        plan["goal_definition_sha256"] = goal["definition_sha256"]
        third = copy.deepcopy(plan["lessons"][0])
        third.update(id="lesson-independent", order=3)
        plan["lessons"].append(third)
        plan["definition_sha256"] = curriculum.plan_digest(plan)
        state["readiness_events"] = [{"id": "support", "learner_id": state["learner_id"],
            "goal_id": state["active_goal_id"], "plan_id": plan["id"], "lesson_id": "lesson-one",
            "occurred_at": "2026-01-02T09:30:00Z", "status": "needs_support",
            "evidence_refs": ["fictional-response"], "reason": "Independent prerequisite response needs support"}]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        forecast = after["planning_forecasts"][0]
        self.assertEqual(["lesson-two"], forecast["excluded_lesson_ids"])
        self.assertTrue(any(block["lesson_id"] == "lesson-independent" and not block["conditional"]
                            for session in forecast["sessions"] for block in session["blocks"]))
        hidden = copy.deepcopy(after)
        hidden["planning_forecasts"][0]["excluded_lesson_ids"] = []
        self.assertTrue(adaptive.validate_state(hidden))
        forecast["sessions"].append({"id": "forged-dependent-work", "ordinal": len(forecast["sessions"]) + 1,
            "minutes": 4, "blocks": [{"lesson_id": "lesson-two", "activity_id": "act-video",
                                     "minutes": 4, "part": 1, "conditional": True}]})
        forecast["scheduled_minutes"] += 4
        self.assertTrue(adaptive.validate_state(after))

    def test_forecast_source_cannot_omit_existing_readiness_or_invent_counts(self):
        state = fictional_state()
        state["readiness_events"] = [{"id": "support", "learner_id": state["learner_id"],
            "goal_id": state["active_goal_id"], "plan_id": state["active_curriculum_id"], "lesson_id": "lesson-one",
            "occurred_at": "2026-01-02T09:30:00Z", "status": "needs_support",
            "evidence_refs": ["fictional-response"], "reason": "Support needed"}]
        after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
        for value in (True, -1, 2, "1"):
            bad = copy.deepcopy(after)
            bad["planning_forecasts"][0]["progress_counts"]["readiness_events"] = value
            self.assertTrue(adaptive.validate_state(bad))
        forecast = after["planning_forecasts"][0]
        forecast["progress_counts"]["readiness_events"] = 0
        omitted = copy.deepcopy(state)
        omitted["readiness_events"] = []
        forecast["progress_sha256"] = adaptive.progress_digest(omitted, state["active_curriculum_id"])
        self.assertTrue(any("omits progress" in error for error in adaptive.validate_state(after)))

    def test_later_same_time_or_backdated_progress_preserves_historical_snapshot(self):
        for at in ("2026-01-02T10:00:00Z", "2026-01-02T09:00:00Z"):
            with self.subTest(at=at):
                state = fictional_state()
                after = apply(state, adaptive.schedule(state, schedule_spec(), BASE))
                original = copy.deepcopy(after["planning_forecasts"][0])
                progress = event(at=at)
                after["lesson_events"].append(progress)
                after["event_history"] = [{"event": {"kind": "checkpoint_delta", "base_revision": after["revision"],
                    "append": {"lesson_events": [copy.deepcopy(progress)]}}}]
                after["revision"] += 1
                self.assertEqual([], adaptive.validate_state(after))
                self.assertEqual("needs_refresh", adaptive.metrics(after)["status"])
                self.assertEqual(original, after["planning_forecasts"][0])
                legacy = copy.deepcopy(after)
                del legacy["planning_forecasts"][0]["progress_counts"]
                self.assertEqual([], adaptive.validate_state(legacy))

    def test_archive_cli_rejects_empty_complete_forecast_and_split_output(self):
        """Regression for two accepted malformed deltas found by independent CLI audit."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / "state.json"
            state = fictional_state()
            raw = json.dumps(state, ensure_ascii=False).encode()
            checkpoint.write_bytes(raw)
            base_hash = hashlib.sha256(raw).hexdigest()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"learner_id": state["learner_id"], "schema_version": "1.0",
                "protocol_version": state["protocol_version"], "revision": state["revision"],
                "current_checkpoint": {"file_id": "fictional-checkpoint", "file_sha256": base_hash},
                "last_event_id": None}))
            original = adaptive.schedule(state, schedule_spec(), base_hash)
            for mutation in ("valid", "empty_complete", "split_output"):
                with self.subTest(mutation=mutation):
                    delta = copy.deepcopy(original)
                    forecast = delta["append"]["planning_forecasts"][0]
                    if mutation == "empty_complete":
                        forecast.update(sessions=[], scheduled_minutes=0, excluded_lesson_ids=[], status="complete")
                    elif mutation == "split_output":
                        first = forecast["sessions"][1]
                        first["minutes"] = first["blocks"][0]["minutes"] = 3
                        second = copy.deepcopy(first)
                        second["id"] += "-split"
                        second["blocks"][0]["part"] = 2
                        forecast["sessions"].insert(2, second)
                        for ordinal, session in enumerate(forecast["sessions"], 1):
                            session["ordinal"] = ordinal
                    events = root / mutation
                    events.mkdir()
                    (events / "event.json").write_text(json.dumps(delta))
                    output = root / (mutation + "-restored.json")
                    command = [sys.executable, "-B", str(SKILL_ROOT / "scripts/learning_archive.py"), "restore",
                        "--manifest", str(manifest), "--checkpoint", str(checkpoint), "--events", str(events),
                        "--expected-learner", state["learner_id"], "--out", str(output)]
                    run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
                    if mutation == "valid":
                        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
                        restored = json.loads(output.read_text())
                        self.assertEqual([], engine.validate(restored))
                        self.assertEqual(20, restored["planning_forecasts"][0]["scheduled_minutes"])
                    else:
                        self.assertNotEqual(0, run.returncode, run.stdout + run.stderr)
                        self.assertFalse(output.exists())
                    self.assertEqual(raw, checkpoint.read_bytes())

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

"""Formal Final applicability uses fictional records and ordinary archive deltas."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_goal_management import BASE, acceptance, apply, observation, proposal_spec
from test_curriculum_runtime import fictional_state, event, SKILL_ROOT
from test_learning_engine import assessment
import curriculum_runtime as curriculum
import goal_management as goals
import learning_engine as engine


def graduated_state():
    state = fictional_state()
    state["observations"] = [observation("early", "2026-01-02T09:00:00Z"),
                             observation("retention", "2026-01-09T09:00:00Z")]
    state["assessments"] = [assessment("original-final", kind="final", domains={"language", "reading"}, day="10")]
    state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=4)]
    state["status"] = "graduated"
    return state


def reviewed_spec(state, identity="structure-review", at="2026-01-11T09:00:00Z", source=None):
    spec = proposal_spec(state, identity, retained=True, at=at)
    spec["change_kind"] = "curriculum_restructure"
    stage_id = "stage-" + identity
    spec["proposed_goal"]["stages"][0]["id"] = stage_id
    spec["proposed_curriculum"]["stages"] = copy.deepcopy(spec["proposed_goal"]["stages"])
    spec["proposed_curriculum"]["units"][0]["stage_id"] = stage_id
    source = source or state["assessments"][0]
    spec["final_applicability"] = {
        "source_goal_id": source["goal_id"], "assessment_id": source["id"],
        "assessment_sha256": engine.digest(source),
        "comparison_key_sha256": engine.digest(source["comparison_key"]),
        "review": {"reviewer": "fictional-teaching-director", "reviewed_at": at,
                   "evidence_ref": "fictional-final-scope-review", "scope_matches": True, "conditions_match": True}}
    return spec


def restructure(state=None, spec=None, at="2026-01-11T09:05:00Z"):
    state = state or graduated_state()
    spec = spec or reviewed_spec(state)
    pending = apply(state, goals.propose(state, spec, BASE))
    return apply(pending, goals.accept(pending, acceptance(pending, "accept-" + spec["id"], at), BASE))


def revoke_spec(state, kind="revoke_reference", identity="withdraw-reference"):
    return {"id": identity, "occurred_at": "2026-01-12T09:00:00Z", "kind": kind,
            **({"revision_id": state["goal_revisions"][-1]["id"]} if kind == "revoke_reference"
               else {"assessment_id": state["assessments"][0]["id"]}),
            "reason": "A reviewed concern requires a fresh formal decision", "reviewer": "fictional-director",
            "evidence_ref": "fictional-revocation-evidence"}


class AssessmentApplicabilityTests(unittest.TestCase):
    def test_no_baseline_is_required_for_an_otherwise_complete_original_goal(self):
        state = graduated_state()
        self.assertEqual([], engine.validate(state))
        view = engine.metrics(state)
        self.assertIsNone(view["baseline_score"])
        self.assertTrue(view["graduation_ready"])
        self.assertEqual("current_goal_final", view["graduation_applicability_status"])

    def test_reviewed_structure_reuses_final_without_cloning_baseline_scores_or_time(self):
        state = graduated_state()
        before = copy.deepcopy(state)
        spec = reviewed_spec(state)
        pending = apply(state, goals.propose(state, spec, BASE))
        self.assertEqual(state["active_goal_id"], pending["active_goal_id"])
        self.assertFalse(engine.metrics(pending)["graduation_assessment_reused"])
        after = apply(pending, goals.accept(pending, acceptance(pending, "accepted-structure", "2026-01-11T09:05:00Z"), BASE))
        self.assertEqual([], engine.validate(after))
        for key in ("assessments", "observations", "lesson_events", "baseline_at"):
            self.assertEqual(before[key], after[key])
        view = engine.metrics(after)
        self.assertTrue(view["graduation_ready"])
        self.assertTrue(view["graduation_assessment_reused"])
        self.assertEqual("reused", view["graduation_applicability_status"])
        self.assertEqual("original-final", view["graduation_assessment_source"]["assessment_id"])
        self.assertEqual("fictional-goal", view["graduation_assessment_source"]["source_goal_id"])
        self.assertIsNone(view["baseline_score"])
        self.assertIsNone(view["current_score"])
        self.assertIsNone(view["current_assessment"])
        self.assertFalse(view["comparison_valid"])
        course = curriculum.curriculum_metrics(after)
        self.assertEqual(4, course["actual_minutes"])
        self.assertEqual("act-output", course["next_lesson"]["resume_activity_id"])

    def test_structural_proposal_or_accepted_revision_without_review_does_not_reuse_final(self):
        state = graduated_state()
        spec = reviewed_spec(state)
        spec.pop("final_applicability")
        after = restructure(state, spec)
        self.assertFalse(engine.metrics(after)["graduation_ready"])
        self.assertEqual("missing", engine.metrics(after)["graduation_applicability_status"])

    def test_final_reference_never_substitutes_for_retained_mastery_evidence(self):
        state = graduated_state()
        spec = reviewed_spec(state)
        row = spec["mappings"][0]
        row.update(status="needs_check", evidence_ids=[])
        row.pop("review")
        after = restructure(state, spec)
        self.assertEqual("reused", engine.metrics(after)["graduation_applicability_status"])
        self.assertFalse(engine.metrics(after)["graduation_ready"])
        self.assertEqual(0, engine.metrics(after)["coverage_pct"])

    def test_final_reference_checks_immutable_source_hash_review_and_kind(self):
        state = graduated_state()
        cases = [lambda s: s.update(change_kind="goal_revision"),
                 lambda s: s["final_applicability"].update(assessment_id="unknown"),
                 lambda s: s["final_applicability"].update(assessment_sha256="f" * 64),
                 lambda s: s["final_applicability"].update(comparison_key_sha256="f" * 64),
                 lambda s: s["final_applicability"]["review"].update(scope_matches=False),
                 lambda s: s["final_applicability"]["review"].update(conditions_match=False),
                 lambda s: s["final_applicability"]["review"].update(reviewed_at="2026-01-09T00:00:00Z"),
                 lambda s: s["final_applicability"]["review"].update(evidence_ref="")]
        for mutate in cases:
            spec = reviewed_spec(state)
            mutate(spec)
            with self.subTest(spec=spec["final_applicability"]):
                with self.assertRaises(ValueError):
                    goals.propose(state, spec, BASE)

    def test_changed_standard_weight_scope_or_modality_cannot_reuse_final(self):
        state = graduated_state()
        changes = [lambda g: g["atoms"][0]["criteria"].update(min_percent=100),
                   lambda g: g["atoms"][0].update(skill="listening"),
                   lambda g: g["atoms"][0].update(weight=2),
                   lambda g: g["required_assessment_domains"].append("listening"),
                   lambda g: g.update(target_cefr="C1"),
                   lambda g: g.update(tool_conditions="translation_allowed")]
        for mutate in changes:
            spec = reviewed_spec(state)
            mutate(spec["proposed_goal"])
            with self.assertRaises(ValueError):
                goals.propose(state, spec, BASE)

    def test_incomplete_exposed_or_nonpassing_source_final_is_rejected(self):
        mutations = [lambda a: a.update(capstone_pass=False),
                     lambda a: a.update(review_status="disputed"),
                     lambda a: a.update(independent=False),
                     lambda a: a.update(unseen=False),
                     lambda a: a["responses"].pop(),
                     lambda a: a.update(comparison_key={})]
        for mutate in mutations:
            state = graduated_state()
            mutate(state["assessments"][0])
            with self.assertRaises(ValueError):
                goals.propose(state, reviewed_spec(state), BASE)
        state = graduated_state()
        prior = assessment("prior-form-exposure", domains={"language", "reading"}, day="01")
        prior["form_sha256"] = state["assessments"][0]["form_sha256"]
        state["assessments"].insert(0, prior)
        with self.assertRaisesRegex(ValueError, "not currently eligible"):
            goals.propose(state, reviewed_spec(state, source=state["assessments"][-1]), BASE)

    def test_new_facts_stale_the_preview_without_invalidating_its_history(self):
        state = graduated_state()
        pending = apply(state, goals.propose(state, reviewed_spec(state), BASE))
        pending["observations"].append(observation("new-learning", "2026-01-11T09:01:00Z"))
        self.assertEqual([], engine.validate(pending))
        with self.assertRaisesRegex(ValueError, "stale"):
            goals.accept(pending, acceptance(pending, "stale-review", "2026-01-11T09:05:00Z"), BASE)

    def test_revocation_keeps_original_grade_and_invalidates_only_the_reference(self):
        state = restructure()
        after = apply(state, goals.revoke_final(state, revoke_spec(state), BASE))
        self.assertEqual([], engine.validate(after))
        self.assertEqual(state["assessments"], after["assessments"])
        self.assertEqual(state["goal_revisions"], after["goal_revisions"])
        self.assertEqual("revoked", engine.metrics(after)["graduation_applicability_status"])
        self.assertFalse(engine.metrics(after)["graduation_ready"])
        self.assertFalse(engine.metrics(after)["graduation_assessment_reused"])
        self.assertTrue(engine.metrics(after, "fictional-goal")["graduation_ready"])

    def test_source_withdrawal_blocks_original_and_referenced_final(self):
        state = restructure()
        after = apply(state, goals.revoke_final(state, revoke_spec(state, "withdraw_source"), BASE))
        self.assertEqual([], engine.validate(after))
        self.assertEqual(state["assessments"], after["assessments"])
        for goal_id in ("fictional-goal", after["active_goal_id"]):
            view = engine.metrics(after, goal_id)
            self.assertEqual("withdrawn", view["graduation_applicability_status"])
            self.assertFalse(view["graduation_ready"])

    def test_native_final_withdrawal_uses_the_archive_without_a_goal_revision(self):
        state = graduated_state()
        after = apply(state, goals.revoke_final(state, revoke_spec(state, "withdraw_source"), BASE))
        self.assertEqual([], engine.validate(after))
        self.assertEqual("learning", after["status"])
        self.assertIn("复核", after["next_actions"][0])
        self.assertEqual(state["assessments"], after["assessments"])
        self.assertEqual(state["goal_versions"], after["goal_versions"])
        self.assertEqual([], after.get("goal_revisions", []))
        self.assertEqual("withdrawn", engine.metrics(after)["graduation_applicability_status"])
        self.assertFalse(engine.metrics(after)["graduation_ready"])

    def test_revocation_reopens_only_the_current_effective_graduation_basis(self):
        state = restructure()
        state["status"] = "graduated"
        state["next_actions"] = ["Old graduation action: no teaching remains"]
        delta = goals.revoke_final(state, revoke_spec(state), BASE)
        after = apply(state, delta)
        self.assertEqual("learning", after["status"])
        self.assertNotEqual(state["next_actions"], after["next_actions"])
        self.assertIn("复核", after["next_actions"][0])
        forged = copy.deepcopy(delta)
        forged["set_fields"] = {}
        with self.assertRaises(ValueError):
            apply(state, forged)
        # The current goal now has its own later valid Final. Withdrawing the
        # old source must not demote this independent current graduation basis.
        state = restructure()
        native = assessment("current-independent-final", kind="final", domains={"language", "reading"}, day="12")
        native["goal_id"] = state["active_goal_id"]
        state["assessments"].append(native)
        state["status"] = "graduated"
        next_actions = copy.deepcopy(state["next_actions"])
        delta = goals.revoke_final(state, revoke_spec(state, "withdraw_source"), BASE)
        self.assertEqual({}, delta["set_fields"])
        after = apply(state, delta)
        self.assertEqual("graduated", after["status"])
        self.assertEqual(next_actions, after["next_actions"])
        self.assertTrue(engine.metrics(after)["graduation_ready"])

    def test_later_source_or_current_failure_and_dispute_overrides_old_reference(self):
        for target in ("source", "current"):
            for disputed in (False, True):
                state = restructure()
                failed = observation("later-failure", "2026-01-12T09:00:00Z", correct=1)
                if target == "current":
                    failed["goal_id"] = state["active_goal_id"]
                if disputed:
                    failed["review_status"] = "disputed"
                state["observations"].append(failed)
                self.assertEqual([], engine.validate(state))
                view = engine.metrics(state)
                self.assertFalse(view["graduation_ready"])
                self.assertEqual("needs_review" if disputed else "later_failure", view["graduation_applicability_status"])

    def test_current_failed_final_never_falls_back_and_new_success_is_its_own_record(self):
        state = restructure()
        later = assessment("new-failed-final", kind="final", domains={"language", "reading"}, day="12")
        later.update(goal_id=state["active_goal_id"], capstone_pass=False)
        state["assessments"].append(later)
        self.assertEqual([], engine.validate(state))
        view = engine.metrics(state)
        self.assertFalse(view["graduation_ready"])
        self.assertEqual("current_final_not_eligible", view["graduation_applicability_status"])
        self.assertFalse(view["graduation_assessment_reused"])
        self.assertEqual("new-failed-final", view["graduation_assessment_source"]["assessment_id"])
        success = assessment("new-reviewed-final", kind="final", domains={"language", "reading"}, day="13")
        success["goal_id"] = state["active_goal_id"]
        state["assessments"].append(success)
        self.assertTrue(engine.metrics(state)["graduation_ready"])
        self.assertEqual("current_goal_final", engine.metrics(state)["graduation_applicability_status"])

    def test_later_source_final_supersedes_reference_and_preserves_history_validity(self):
        for disputed in (False, True):
            state = restructure()
            later = assessment("source-later-final", kind="final", domains={"language", "reading"}, day="12")
            later.update(capstone_pass=False, review_status="disputed" if disputed else "reviewed")
            state["assessments"].append(later)
            self.assertEqual([], engine.validate(state))
            self.assertFalse(engine.metrics(state)["graduation_ready"])
            self.assertEqual("needs_review" if disputed else "superseded", engine.metrics(state)["graduation_applicability_status"])

    def test_equal_timestamps_follow_the_engines_stable_record_order(self):
        state = restructure()
        first = assessment("z-first-success", kind="final", domains={"language", "reading"}, day="12")
        first["goal_id"] = state["active_goal_id"]
        second = assessment("a-later-failure", kind="final", domains={"language", "reading"}, day="12")
        second.update(goal_id=state["active_goal_id"], capstone_pass=False)
        state["assessments"].extend([first, second])
        view = engine.metrics(state)
        self.assertEqual(second["id"], view["current_assessment"]["id"])
        self.assertEqual(second["id"], view["graduation_assessment_source"]["assessment_id"])
        self.assertFalse(view["graduation_ready"])
        # A different earlier form at that same time must not supersede the
        # second, passing Final that the native engine already selects.
        state = graduated_state()
        source = state["assessments"][0]
        earlier = assessment("z-earlier-failed-final", kind="final", domains={"language", "reading"}, day="10")
        earlier["capstone_pass"] = False
        state["assessments"].insert(0, earlier)
        self.assertTrue(engine.metrics(state)["graduation_ready"])
        after = restructure(state, reviewed_spec(state, source=source))
        self.assertEqual("reused", engine.metrics(after)["graduation_applicability_status"])
        self.assertTrue(engine.metrics(after)["graduation_ready"])
        # Same-time exposure must also use archive order, rather than sorting
        # IDs so that the later source appears unexposed.
        state = graduated_state()
        source = state["assessments"][0]
        earlier = assessment("z-earlier-exposure", kind="final", domains={"language", "reading"}, day="10")
        earlier["form_sha256"] = source["form_sha256"]
        state["assessments"].insert(0, earlier)
        with self.assertRaisesRegex(ValueError, "not currently eligible"):
            goals.propose(state, reviewed_spec(state, source=source), BASE)
        # A newly recorded relevant failure at exactly the source Final time
        # cannot silently disappear behind that time boundary.
        state = restructure()
        failed = observation("same-time-source-failure", state["assessments"][0]["occurred_at"], correct=1)
        state["observations"].append(failed)
        self.assertEqual([], engine.validate(state))
        self.assertEqual("later_failure", engine.metrics(state)["graduation_applicability_status"])
        self.assertFalse(engine.metrics(state)["graduation_ready"])

    def test_rollback_requires_new_review_and_does_not_recreate_a_baseline(self):
        initial = graduated_state()
        middle = restructure(initial)
        spec = proposal_spec(middle, "rollback-original", retained=True, at="2026-01-13T09:00:00Z")
        spec.update(change_kind="rollback", rollback_of_goal_id=initial["active_goal_id"])
        spec["proposed_goal"] = {**copy.deepcopy(initial["goal_versions"][0]), "id": "goal-rollback-original"}
        spec["proposed_curriculum"] = {**copy.deepcopy(initial["curriculum_plans"][0]), "id": "plan-rollback-original"}
        pending = apply(middle, goals.propose(middle, spec, BASE))
        rolled = apply(pending, goals.accept(pending, acceptance(pending, "accepted-rollback", "2026-01-13T09:05:00Z"), BASE))
        self.assertFalse(engine.metrics(rolled)["graduation_ready"])
        self.assertEqual("missing", engine.metrics(rolled)["graduation_applicability_status"])
        renewed = restructure(rolled, reviewed_spec(rolled, "rechecked-original", "2026-01-14T09:00:00Z"), "2026-01-14T09:05:00Z")
        self.assertTrue(engine.metrics(renewed)["graduation_ready"])
        self.assertEqual(initial["assessments"], renewed["assessments"])
        self.assertIsNone(engine.metrics(renewed)["baseline_score"])

    def test_forged_revocation_bindings_are_rejected(self):
        state = restructure()
        for mutate in (lambda s: s.update(revision_id="unknown-revision"),
                       lambda s: s.update(occurred_at="2026-01-01T00:00:00Z"),
                       lambda s: s.update(evidence_ref=""),
                       lambda s: s.update(kind="restore_reference")):
            spec = revoke_spec(state)
            mutate(spec)
            with self.assertRaises(ValueError):
                goals.revoke_final(state, spec, BASE)
        delta = goals.revoke_final(state, revoke_spec(state), BASE)
        delta["append"]["assessment_applicability_events"][0]["revision_sha256"] = "f" * 64
        with self.assertRaises(ValueError):
            apply(state, delta)

    def test_revoke_cli_uses_checkpoint_bytes_and_the_standard_incremental_payload(self):
        state = restructure()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "checkpoint.json"
            raw = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode()
            source.write_bytes(raw)
            spec = root / "revoke.json"
            spec.write_text(json.dumps(revoke_spec(state)), encoding="utf-8")
            output = root / "delta.json"
            command = [sys.executable, "-B", str(SKILL_ROOT / "scripts/goal_management.py"), "revoke-final",
                       "--state", str(source), "--spec", str(spec), "--base-sha256", hashlib.sha256(raw).hexdigest(),
                       "--out", str(output)]
            run = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(0, run.returncode, run.stdout + run.stderr)
            delta = json.loads(output.read_text())
            self.assertEqual("checkpoint_delta", delta["kind"])
            self.assertEqual({"assessment_applicability_events"}, set(delta["append"]))
            self.assertEqual(raw, source.read_bytes())
            after = apply(state, delta)
            self.assertFalse(engine.metrics(after)["graduation_ready"])


if __name__ == "__main__":
    unittest.main()

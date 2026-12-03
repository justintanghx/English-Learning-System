"""Learning continuity checks using fictional archives and the selected skill source."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import learning_engine as engine
import learning_dashboard as dashboard
import review_scheduler as scheduler


def goal(*, explicit_domains=None, reading_only=False):
    result = {
        "id": "fictional-goal", "title": "Read a timetable", "frozen_at": "2026-01-01T00:00:00Z",
        "score_weights": {s: (int(s == "reading") if reading_only else 0.25) for s in engine.SKILLS},
        "atoms": [{"id": "read-times", "title": "Identify five timetable facts", "skill": "reading", "weight": 1,
                   "prerequisites": [], "criteria": {"kind": "objective", "min_items": 5, "min_percent": 80,
                   "required_checks": ["key_facts_correct", "within_allowed_conditions"]}}],
        "stages": [{"id": "stage-one", "atom_ids": ["read-times"]}],
        "units": [{"id": "unit-one", "planned_minutes": 20}], "remediation_limit": 2,
    }
    if explicit_domains is not None:
        result["required_assessment_domains"] = explicit_domains
    result["definition_sha256"] = engine.goal_digest(result)
    return result


def assessment(identifier, *, kind="baseline", domains=None, day="01", reading_correct=None):
    domains = set(domains if domains is not None else engine.ASSESSMENT_DOMAINS)
    counts = engine.COUNTS[kind]
    result = {
        "id": identifier, "goal_id": "fictional-goal", "kind": kind,
        "occurred_at": f"2026-01-{day}T00:00:00Z", "form_id": "form-" + identifier,
        "form_sha256": hashlib.sha256(identifier.encode()).hexdigest(),
        "review_status": "reviewed", "rater": {"id": "fictional-rater", "rubric": "1.0"},
        "independent": True, "unseen": True, "within_allowed_conditions": True,
        "audio_delivered": True, "audio_observed": True, "transcript_exposed": False,
        "comparison_key": {"blueprint_id": "1.0.0", "level_by_skill": {s: "target" for s in engine.SKILLS},
                           "task_domain": "everyday", "mode": "independent", "tool_conditions": "none",
                           "playback_conditions": "two", "rubric_version": "1.0", "scoring_method": "fixed"},
        "responses": [], "performances": [],
        "capstone_pass": True, "capstone_evidence_refs": ["fictional-capstone"],
    }
    for domain in ("language", "reading", "listening"):
        if domain in domains:
            for index in range(counts[domain]):
                score = int(index < reading_correct) if domain == "reading" and reading_correct is not None else 1
                result["responses"].append({"item_id": f"{domain}-{index}", "domain": domain, "score": score,
                                            "max_score": 1, "valid": True, "evidence_ref": "fictional-answer"})
    for domain in ("speaking", "writing"):
        if domain in domains:
            result["performances"].extend({
                "task_id": f"{domain}-{index}", "domain": domain, "valid": True, "evidence_ref": "fictional-performance",
                "dimensions": {name: 4 for name in ("task", "delivery", "organization", "language")},
            } for index in range(counts[domain]))
    return result


def state_with_goal(**options):
    state = engine.new_state("Fictional learner", "UTC")
    state["goal_versions"] = [goal(**options)]
    state["active_goal_id"] = "fictional-goal"
    state["status"] = "learning"
    return state


def add_mastery(state):
    for index, day in enumerate(("01", "08")):
        state["observations"].append({
            "id": f"observation-{index}", "goal_id": "fictional-goal", "atom_id": "read-times",
            "occurred_at": f"2026-01-{day}T00:00:00Z", "valid": True, "independent": True, "unseen": True,
            "review_status": "reviewed", "evidence_ref": f"fictional-answer-{index}",
            "task_fingerprint": hashlib.sha256(f"fictional-task-{index}".encode()).hexdigest(),
            "context_id": f"different-context-{index}", "correct": 5, "total": 5,
            "checks": {"key_facts_correct": True, "within_allowed_conditions": True},
        })


class ArchiveValidationTests(unittest.TestCase):
    def test_legacy_state_and_extensions_survive_all_read_operations(self):
        state = state_with_goal()
        state["assessments"] = [assessment("baseline")]
        state["learning_items"] = [{"id": "word-one", "type": "word", "text": "schedule",
                                    "recognition": {}, "production": None, "future_note": {"keep": [1, "原作"]}}]
        state["external_extension"] = {"raw_answer": "Unchanged original", "pending_events": ["event-one"]}
        snapshot = copy.deepcopy(state)
        self.assertEqual(engine.validate(state), [])
        calculated = engine.metrics(state)
        with tempfile.TemporaryDirectory() as tmp:
            engine.render(state, Path(tmp) / "dashboard.html")
        self.assertEqual(state, snapshot)
        self.assertEqual(calculated["assessment_scope_source"], "legacy_full")
        self.assertEqual(state["goal_versions"][0]["definition_sha256"], engine.goal_digest(snapshot["goal_versions"][0]))

    def test_invalid_identity_state_timezone_and_sync_are_rejected(self):
        cases = [
            (lambda s: s.pop("learner_id"), "learner_id"),
            (lambda s: s.update(status="invented"), "learner status"),
            (lambda s: s["profile"].update(timezone="../invalid"), "profile.timezone"),
            (lambda s: s["sync"].update(status="invented"), "sync status"),
            (lambda s: s["sync"].update(status="verified", last_verified_at=None), "last_verified_at"),
            (lambda s: s["sync"].update(last_verified_at="2026-01-01T00:00:00"), "last_verified_at"),
        ]
        for mutate, fragment in cases:
            with self.subTest(fragment=fragment):
                state = engine.new_state("Fictional", "UTC")
                mutate(state)
                self.assertIn(fragment, "\n".join(engine.validate(state)))

    def test_missing_timezone_database_is_a_runtime_warning(self):
        state = engine.new_state("Fictional", "Asia/Shanghai")
        before = copy.deepcopy(state)
        missing = {"status": "missing_data", "timezone": "Asia/Shanghai", "message": "Missing IANA data"}
        with patch.object(engine, "check_timezone", return_value=missing):
            self.assertEqual(engine.validate(state), [])
            self.assertEqual(engine.metrics(state)["runtime_warnings"][0]["status"], "missing_data")
        with patch.object(dashboard, "check_timezone", return_value=missing):
            self.assertIn("当前环境缺少时区数据", dashboard.render_page(state, [engine.metrics(state)]))
        self.assertEqual(state, before)

    def test_existing_scheduler_track_and_optional_extensions_remain_valid(self):
        track = scheduler.update_track({"learner_timezone": "UTC", "future_note": {"kept": True}},
                                       "introduced", "2026-01-01T00:00:00Z", "fictional-evidence", "production", False, False)
        state = engine.new_state("Fictional", "UTC")
        state["learning_items"] = [{"id": "word", "production": track, "recognition": {"audio": {}, "written": {}}}]
        before = copy.deepcopy(state)
        self.assertEqual(engine.validate(state), [])
        self.assertEqual(state, before)

    def test_invalid_review_tracks_are_rejected_without_rewriting_them(self):
        cases = [
            ({"schema_version": "99.0"}, "unsupported review schema"),
            ({"track": "recognition"}, "does not match"),
            ({"review_level": 6}, "review_level"),
            ({"events": [{"event_id": "same"}, {"event_id": "same"}]}, "duplicate event_id"),
            ({"events": [{"occurred_at": "2026-01-01T00:00:00"}]}, "timestamp"),
            ({"retention_evidence": "corrupt"}, "object array"),
        ]
        for track, fragment in cases:
            with self.subTest(fragment=fragment):
                state = engine.new_state("Fictional", "UTC")
                state["learning_items"] = [{"id": "word", "production": track}]
                before = copy.deepcopy(state)
                self.assertIn(fragment, "\n".join(engine.validate(state)))
                self.assertEqual(state, before)

    def test_invalid_timezone_init_creates_no_file_and_existing_state_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "state.json"
            base = [sys.executable, "-B", str(SKILL_ROOT / "scripts/learning_engine.py"), "init", "--out", str(target)]
            invalid = subprocess.run(base + ["--timezone", "../invalid"], capture_output=True, text=True, timeout=30)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertFalse(target.exists())
            valid = subprocess.run(base + ["--timezone", "UTC"], capture_output=True, text=True, timeout=30)
            self.assertEqual(valid.returncode, 0, valid.stderr)
            original = target.read_bytes()
            repeated = subprocess.run(base + ["--timezone", "UTC"], capture_output=True, text=True, timeout=30)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertEqual(target.read_bytes(), original)


class AssessmentContinuityTests(unittest.TestCase):
    def test_new_empty_assessment_keeps_per_skill_scores_with_original_sources(self):
        state = state_with_goal()
        state["assessments"] = [assessment("baseline"), assessment("unfinished", kind="stage", domains=[], day="02")]
        before = copy.deepcopy(state)
        self.assertEqual(engine.validate(state), [])
        result = engine.metrics(state)
        self.assertEqual(result["skill_scores"]["reading"], 100)
        self.assertEqual(result["skill_score_sources"]["reading"]["id"], "baseline")
        self.assertEqual(result["skill_score_sources"]["reading"]["occurred_at"], "2026-01-01T00:00:00Z")
        self.assertIsNone(result["current_assessment_skill_scores"]["reading"])
        self.assertIsNone(result["current_score"])
        self.assertIsNone(result["score_change"])
        self.assertEqual(result["current_assessment"]["id"], "unfinished")
        html = dashboard.render_page(state, [result])
        self.assertIn("分项来源与时间", html)
        self.assertIn("本轮尚无完整有效分数", html)
        self.assertEqual(state, before)

    def test_each_skill_uses_its_latest_complete_domain_without_mixing_composites(self):
        state = state_with_goal()
        state["assessments"] = [assessment("baseline"), assessment("reading-stage", kind="stage", domains=["reading"], day="02", reading_correct=0)]
        result = engine.metrics(state)
        self.assertEqual(result["skill_scores"]["reading"], 0)
        self.assertEqual(result["skill_score_sources"]["reading"]["id"], "reading-stage")
        self.assertEqual(result["skill_scores"]["listening"], 100)
        self.assertEqual(result["skill_score_sources"]["listening"]["id"], "baseline")
        self.assertIsNone(result["current_score"])
        self.assertIsNone(result["score_change"])

    def test_incomplete_domain_missing_audio_and_exposed_form_cannot_replace_prior_evidence(self):
        state = state_with_goal()
        previous = assessment("baseline")
        incomplete = assessment("partial", kind="stage", day="02")
        incomplete["responses"] = [r for r in incomplete["responses"] if r["item_id"] != "reading-7"]
        incomplete["audio_observed"] = False
        state["assessments"] = [previous, incomplete]
        result = engine.metrics(state)
        self.assertEqual(result["skill_score_sources"]["reading"]["id"], "baseline")
        self.assertEqual(result["skill_score_sources"]["speaking"]["id"], "baseline")
        exposed = assessment("reused-final", kind="final", day="03", reading_correct=0)
        exposed["form_sha256"] = previous["form_sha256"]
        state["assessments"].append(exposed)
        result = engine.metrics(state)
        self.assertEqual(result["skill_score_sources"]["reading"]["id"], "baseline")
        self.assertIsNone(result["current_score"])

    def test_complete_same_specification_scores_keep_existing_comparison(self):
        state = state_with_goal()
        state["assessments"] = [assessment("baseline", reading_correct=10), assessment("final", kind="final", day="08")]
        result = engine.metrics(state)
        self.assertTrue(result["comparison_valid"])
        self.assertEqual(result["baseline_score"], 87.5)
        self.assertEqual(result["current_score"], 100)
        self.assertEqual(result["score_change"], 12.5)


class FrozenScopeTests(unittest.TestCase):
    def test_legacy_goal_preserves_full_exam_even_with_zero_weight_domains(self):
        state = state_with_goal(reading_only=True)
        add_mastery(state)
        state["assessments"] = [assessment("final", kind="final", domains=["reading", "language"], day="08")]
        original_goal = copy.deepcopy(state["goal_versions"][0])
        self.assertEqual(engine.validate(state), [])
        result = engine.metrics(state)
        self.assertEqual(result["mastery_pct"], 100)
        self.assertFalse(result["graduation_ready"])
        self.assertEqual(set(result["required_assessment_domains"]), set(engine.ASSESSMENT_DOMAINS))
        self.assertEqual(state["goal_versions"][0], original_goal)

    def test_explicit_specialist_goal_can_finish_without_out_of_scope_skills(self):
        state = state_with_goal(reading_only=True, explicit_domains=["language", "reading"])
        add_mastery(state)
        state["assessments"] = [assessment("final", kind="final", domains=["reading", "language"], day="08")]
        self.assertEqual(engine.validate(state), [])
        result = engine.metrics(state)
        self.assertTrue(result["graduation_ready"])
        self.assertEqual(result["assessment_scope_source"], "explicit_goal")

    def test_comprehensive_goal_still_requires_audio_and_all_declared_domains(self):
        state = state_with_goal(explicit_domains=list(engine.ASSESSMENT_DOMAINS))
        add_mastery(state)
        final = assessment("final", kind="final", day="08")
        final["audio_observed"] = False
        state["assessments"] = [final]
        self.assertEqual(engine.validate(state), [])
        self.assertFalse(engine.metrics(state)["graduation_ready"])
        final["audio_observed"] = True
        self.assertTrue(engine.metrics(state)["graduation_ready"])

    def test_scope_cannot_remove_weighted_or_atomic_skills_or_language(self):
        cases = [
            dict(reading_only=True, explicit_domains=["reading"]),
            dict(explicit_domains=["language", "reading"]),
            dict(reading_only=True, explicit_domains=["language", "writing"]),
            dict(reading_only=True, explicit_domains=["language", "reading", "reading"]),
        ]
        for options in cases:
            with self.subTest(options=options):
                self.assertTrue(engine.validate(state_with_goal(**options)))
        state = state_with_goal(reading_only=True, explicit_domains=["language", "reading"])
        state["goal_versions"][0]["atoms"][0]["skill"] = "writing"
        state["goal_versions"][0]["definition_sha256"] = engine.goal_digest(state["goal_versions"][0])
        self.assertIn("all goal-atom skills", "\n".join(engine.validate(state)))

    def test_scope_change_invalidates_existing_seal_instead_of_reinterpreting_it(self):
        state = state_with_goal(reading_only=True)
        old_digest = state["goal_versions"][0]["definition_sha256"]
        state["goal_versions"][0]["required_assessment_domains"] = ["language", "reading"]
        self.assertIn("frozen goal digest mismatch", "\n".join(engine.validate(state)))
        self.assertEqual(state["goal_versions"][0]["definition_sha256"], old_digest)


if __name__ == "__main__":
    unittest.main()

"""Transferable course design and teach-first classroom execution with fictional data."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import teaching_design as teaching
import goal_assessment
import teaching_media

EXAMPLES = json.loads((SKILL_ROOT / "assets/teaching-scenarios.example.json").read_text(encoding="utf-8"))


def scenario(name="office"):
    return copy.deepcopy(next(x for x in EXAMPLES["scenarios"] if x["id"] == name))


def source_state(item):
    plan = item["assessment_plan"]
    return {"learner_id": plan["learner_id"], "goal_versions": [],
            "diagnostic": {"reserved_goal_id": plan["goal_id"]},
            "goal_assessment_plans": [copy.deepcopy(plan)],
            "goal_assessment_attempts": [copy.deepcopy(item["assessment_attempt"])]}


def render_with_media(lesson, learner_id=None):
    with tempfile.TemporaryDirectory() as directory:
        for name in {m["source"]["path"].split("/")[0] for m in lesson.get("media", []) if m["source"]["kind"] == "local"}:
            teaching_media.extract_example(name, Path(directory) / name)
        return teaching.render_lesson(lesson, directory, learner_id)


def event(kind, n, **fields):
    return {"id": f"event-{n}", "at": "2026-12-06T10:30:00+08:00", "type": kind, **fields}


def taught(lesson):
    session = teaching.start_session(lesson, "fictional-learner")
    for i, section in enumerate(teaching.SECTIONS):
        session = teaching.apply_event(lesson, session, event("delivered", i, section=section))
    return session


def feedback(n, aid, correct=False):
    return event("feedback", n, activity_id=aid, reviewer="fictional-teacher",
                 specific_observation="The response used the final deadline instead of the promised time.",
                 acceptable_answer="I will send the agenda by 5 p.m. today.",
                 explanation="The first time is the request; the second time is Alex's commitment.",
                 next_action="Repair the time phrase and keep the original first answer.",
                 verdict="correct" if correct else "partial", needs_repair=not correct)


class TeachingCourseDesignTests(unittest.TestCase):
    def test_three_different_goals_have_traceable_finite_courses(self):
        totals, domains = set(), []
        for item in EXAMPLES["scenarios"]:
            with self.subTest(scenario=item["id"]):
                self.assertTrue(item["fictional"])
                self.assertEqual([], goal_assessment.validate_plan(item["assessment_plan"]))
                self.assertEqual([], teaching.validate_course(item["course"], item["assessment_plan"], item["assessment_report"]))
                self.assertEqual([], teaching.validate_lesson(item["lesson"]))
                recomputed = teaching.resolve_course_basis(item["course"], source_state(item), require_current=True)["report"]
                self.assertEqual(recomputed, item["assessment_report"])
                summary = teaching.course_summary(item["course"], item["assessment_plan"], recomputed)
                self.assertTrue(summary["target_binding_checked"])
                self.assertTrue(all(x["teaching_nodes"] and x["assessment_nodes"] for x in summary["coverage"]))
                totals.add(summary["planned_minutes"])
                domains.append({o["domain"] for o in item["course"]["outcomes"]})
        self.assertEqual({95, 110, 145}, totals)
        self.assertEqual([{"speaking", "listening"}, {"reading", "writing"}, {"writing"}], domains)

    def test_draft_course_cannot_claim_acceptance_without_a_record(self):
        course = scenario()["course"]
        course["status"] = "accepted"
        self.assertIn("accepted course requires actual acceptance evidence and time", teaching.validate_course(course))
        course["acceptance"] = {"evidence_ref": "fictional-learner-request", "accepted_at": "2026-12-06T11:00:00+08:00"}
        self.assertEqual([], teaching.validate_course(course))

    def test_missing_teaching_or_assessment_coverage_is_rejected(self):
        course = scenario()["course"]
        course["nodes"] = [n for n in course["nodes"] if n["kind"] != "assessment"]
        errors = teaching.validate_course(course)
        self.assertTrue(any("no assessment route" in x for x in errors))
        course = scenario()["course"]
        course["nodes"] = [n for n in course["nodes"] if n["kind"] == "assessment"]
        self.assertTrue(any("no teaching/review route" in x for x in teaching.validate_course(course)))

    def test_bad_exam_budget_cannot_hide_inside_a_lesson_slot(self):
        course = scenario()["course"]
        node = course["nodes"][-1]
        node["budget"]["assessment"] = 12
        node["assessment_spec"]["minimum_response_minutes"] = 26
        self.assertTrue(any("cannot fit" in x for x in teaching.validate_course(course)))

    def test_new_learning_requires_teaching_guidance_and_feedback_minutes(self):
        course = scenario()["course"]
        course["nodes"][0]["budget"]["teaching"] = 0
        self.assertTrue(any("must budget teaching" in x for x in teaching.validate_course(course)))

    def test_known_course_can_be_relabelled_to_an_arbitrary_custom_goal(self):
        item = scenario()
        plan = item["assessment_plan"]
        plan.pop("definition_sha256")
        plan["goal_id"] = "my-new-community-project"
        plan["id"] = "my-custom-plan"
        plan["target_description"] = "Coordinate written arrangements for a community project."
        plan = goal_assessment.seal_plan(plan)
        course = item["course"]
        course.update(goal_id=plan["goal_id"], assessment_plan_id=plan["id"], assessment_plan_sha256=plan["definition_sha256"])
        item["assessment_plan"] = plan
        item["assessment_attempt"].update(goal_id=plan["goal_id"], plan_id=plan["id"], plan_sha256=plan["definition_sha256"])
        course["assessment_basis"] = teaching.make_assessment_basis(source_state(item), plan["goal_id"], "2026-12-06T10:05:00+08:00")
        self.assertEqual([], teaching.validate_course(course, plan))

    def test_bound_report_rejects_ready_claim_without_optional_report_argument(self):
        item = scenario()
        item["course"]["learning_needs"][0]["status"] = "ready"
        errors = teaching.validate_course(item["course"], item["assessment_plan"])
        self.assertTrue(any("ready" in e for e in errors))

    def test_forged_report_and_digest_cannot_replace_actual_source_scores(self):
        item = scenario()
        course = item["course"]
        basis = course["assessment_basis"]
        basis["report_snapshot"]["score_pct"] = 100
        basis["report_sha256"] = teaching.definition_digest(basis["report_snapshot"])
        with self.assertRaisesRegex(teaching.TeachingError, "cannot be reproduced"):
            teaching.resolve_course_basis(course, source_state(item))

    def test_original_assessment_prefix_ids_hash_and_bytes_are_preserved(self):
        for change in ("id", "response", "prefix"):
            item = scenario()
            state = source_state(item)
            if change == "id":
                state["goal_assessment_attempts"][0]["id"] = "replacement"
            elif change == "response":
                state["goal_assessment_attempts"][0]["responses"][0]["score"] = 10
            else:
                item["course"]["assessment_basis"]["source_prefixes"]["goal_assessment_attempts"]["count"] = 2
            with self.subTest(change=change), self.assertRaises(teaching.TeachingError):
                teaching.resolve_course_basis(item["course"], state)

    def test_later_appended_older_review_changes_current_result_not_historical_course(self):
        item = scenario()
        state = source_state(item)
        original = state["goal_assessment_attempts"][0]
        response = original["responses"][0]
        state["goal_assessment_reviews"] = [{
            "id": "late-archived-review", "learner_id": state["learner_id"],
            "attempt_id": original["id"], "task_id": response["task_id"],
            "source_response_sha256": goal_assessment.response_digest(response),
            "prior_effective_sha256": goal_assessment.response_digest(response),
            "replacement_score": 10, "review_status": "reviewed", "reviewer": "Fictional reviewer",
            "evidence_ref": "fictional-later-review", "rationale": "Additional original-answer facts verified.",
            "occurred_at": "2026-12-06T10:03:00+08:00"}]
        self.assertEqual([], goal_assessment.validate_state(state))
        resolved = teaching.resolve_course_basis(item["course"], state)
        self.assertEqual(50, resolved["report"]["score_pct"])
        self.assertEqual(70, goal_assessment.report_for_state(state)["score_pct"])
        self.assertTrue(resolved["new_evidence_available"])
        self.assertEqual(1, resolved["later_record_counts"]["goal_assessment_reviews"])
        self.assertEqual([], teaching.validate_course(item["course"], item["assessment_plan"], resolved["report"]))
        with self.assertRaisesRegex(teaching.TeachingError, "all then-available"):
            teaching.resolve_course_basis(item["course"], state, require_current=True)

    def test_basis_capture_cannot_include_future_sources_and_accepted_plan_needs_chronology(self):
        item = scenario()
        with self.assertRaisesRegex(teaching.TeachingError, "future"):
            teaching.make_assessment_basis(source_state(item), item["course"]["goal_id"], "2026-12-06T09:30:00+08:00")
        item["course"].update(status="accepted", acceptance={"evidence_ref": "fictional-consent", "accepted_at": "2026-12-06T09:45:00+08:00"})
        self.assertTrue(any("cannot predate" in e for e in teaching.validate_course(item["course"])))
        item["course"]["acceptance"] = None
        self.assertTrue(teaching.validate_course(item["course"]))

    def test_another_goal_learner_or_tampered_plan_cannot_bind(self):
        item = scenario()
        plan = copy.deepcopy(item["assessment_plan"])
        plan["goal_id"] = "another-goal"
        errors = teaching.validate_course(item["course"], plan)
        self.assertTrue(any("does not bind" in x for x in errors))
        self.assertTrue(any("sealed digest" in x for x in errors))
        plan = copy.deepcopy(item["assessment_plan"])
        plan["learner_id"] = "another-person"
        self.assertTrue(any("different learners" in x for x in teaching.validate_course(item["course"], plan)))

    def test_same_plan_name_different_revision_report_is_rejected(self):
        item = scenario()
        item["assessment_report"]["plan_sha256"] = "0" * 64
        self.assertTrue(any("different target plan definition" in x for x in teaching.validate_course(item["course"], item["assessment_plan"], item["assessment_report"])))

    def test_unmeasured_target_is_not_a_proven_gap_or_exemption(self):
        item = scenario("travel")
        self.assertEqual(30, item["assessment_report"]["score_pct"])
        self.assertEqual(50, item["assessment_report"]["coverage_pct"])
        item["course"]["learning_needs"][1]["status"] = "gap"
        self.assertTrue(any("proven inability" in x for x in teaching.validate_course(item["course"], item["assessment_plan"], item["assessment_report"])))

    def test_unrelated_evidence_cannot_justify_a_learning_need(self):
        item = scenario()
        item["course"]["learning_needs"][0]["evidence_refs"] = ["somebody-elses-answer"]
        errors = teaching.validate_course(item["course"], item["assessment_plan"], item["assessment_report"])
        self.assertTrue(any("evidence absent" in x for x in errors))

    def test_need_must_reach_relevant_instruction_and_unknown_needs_reach_evidence(self):
        course = scenario()["course"]
        course["nodes"][1]["need_ids"] = ["NEED-OF-R01"]
        self.assertTrue(any("unrelated outcome" in x for x in teaching.validate_course(course)))
        course = scenario()["course"]
        for node in course["nodes"]:
            node["need_ids"] = []
        course["nodes"][-1]["need_ids"] = [n["id"] for n in course["learning_needs"]]
        self.assertTrue(any("not only another test" in x for x in teaching.validate_course(course)))
        course = scenario("travel")["course"]
        course["nodes"][1]["need_ids"] = []
        self.assertTrue(any("scheduled evidence collection" in x for x in teaching.validate_course(course)))

    def test_formal_module_check_requires_relevant_prior_teaching(self):
        course = scenario()["course"]
        course["nodes"][-1]["prerequisites"] = []
        self.assertTrue(any("must follow relevant teaching" in x for x in teaching.validate_course(course)))

    def test_cycle_budget_limit_and_unspecified_material_are_detected(self):
        course = scenario()["course"]
        course["nodes"][0]["prerequisites"] = [course["nodes"][1]["id"]]
        course["accepted_budget_limit_minutes"] = 10
        del course["nodes"][0]["materials"]["max_words"]
        errors = teaching.validate_course(course)
        self.assertTrue(any("cycle" in x for x in errors))
        self.assertTrue(any("accepted budget" in x for x in errors))
        self.assertTrue(any("text length or media duration" in x for x in errors))

    def test_malformed_list_fields_return_errors_without_a_crash(self):
        for field in ("outcome_ids", "need_ids", "prerequisites"):
            for bad in (3, {"x": 1}, "wrong"):
                course = scenario()["course"]
                course["nodes"][0][field] = bad
                self.assertTrue(teaching.validate_course(course))


class TeachingSessionTests(unittest.TestCase):
    def test_new_content_cannot_start_with_questions(self):
        lesson = scenario()["lesson"]
        session = teaching.start_session(lesson, "fictional-one")
        self.assertEqual("deliver_orientation", teaching.session_status(lesson, session)["next_action"])
        with self.assertRaisesRegex(teaching.TeachingError, "teach_first"):
            teaching.apply_event(lesson, session, event("show_practice", 8, activity_id="OF-P01"))
        self.assertEqual([], session["events"])

    def test_showing_explanation_does_not_infer_understanding(self):
        lesson = scenario()["lesson"]
        status = teaching.session_status(lesson, taught(lesson))
        self.assertFalse(status["mastery_inferred"])
        self.assertFalse(status["assessment_score_created"])
        self.assertFalse(status["teaching_activities_complete"])
        self.assertEqual("show_OF-P01", status["next_action"])

    def test_specific_feedback_and_reviewed_repair_precede_next_question(self):
        lesson = scenario()["lesson"]
        session = taught(lesson)
        session = teaching.apply_event(lesson, session, event("show_practice", 8, activity_id="OF-P01"))
        session = teaching.apply_event(lesson, session, event("response", 9, activity_id="OF-P01", text="Alex sends on Wednesday."))
        with self.assertRaisesRegex(teaching.TeachingError, "feedback_and_repair_first"):
            teaching.apply_event(lesson, session, event("show_practice", 10, activity_id="OF-P02"))
        session = teaching.apply_event(lesson, session, feedback(11, "OF-P01"))
        self.assertEqual("explain_then_offer_repair", teaching.session_status(lesson, session)["next_action"])
        session = teaching.apply_event(lesson, session, event("repair", 12, activity_id="OF-P01", text="Alex will send it by 5 p.m. today."))
        self.assertEqual("review_repair", teaching.session_status(lesson, session)["next_action"])
        session = teaching.apply_event(lesson, session, feedback(13, "OF-P01", correct=True))
        session = teaching.apply_event(lesson, session, event("show_practice", 14, activity_id="OF-P02"))
        self.assertEqual("OF-P02", teaching.session_status(lesson, session)["current_activity_id"])
        self.assertEqual("Alex sends on Wednesday.", session["events"][6]["text"])

    def test_feedback_cannot_be_only_a_grade_or_skip_an_incorrect_answer(self):
        lesson = scenario()["lesson"]
        session = taught(lesson)
        for row in [event("show_practice", 8, activity_id="OF-P01"), event("response", 9, activity_id="OF-P01", text="Wednesday.")]:
            session = teaching.apply_event(lesson, session, row)
        bad = feedback(10, "OF-P01")
        del bad["explanation"]
        with self.assertRaisesRegex(teaching.TeachingError, "explanation"):
            teaching.apply_event(lesson, session, bad)
        bad = feedback(10, "OF-P01")
        bad["needs_repair"] = False
        with self.assertRaisesRegex(teaching.TeachingError, "unresolved or incorrect"):
            teaching.apply_event(lesson, session, bad)

    def test_explain_only_is_respected_and_keeps_the_breakpoint(self):
        lesson = scenario()["lesson"]
        session = taught(lesson)
        session = teaching.apply_event(lesson, session, event("explanation_only", 8, learner_request="今天只解释，不要再出题。"))
        self.assertEqual("explain_and_save_breakpoint", teaching.session_status(lesson, session)["next_action"])
        with self.assertRaisesRegex(teaching.TeachingError, "explanation-only"):
            teaching.apply_event(lesson, session, event("show_practice", 9, activity_id="OF-P01"))
        session = teaching.apply_event(lesson, session, event("resume_practice", 10, learner_request="解释清楚了，现在继续练习。"))
        self.assertEqual("show_OF-P01", teaching.session_status(lesson, session)["next_action"])

    def test_support_to_independence_order_is_enforced(self):
        lesson = scenario()["lesson"]
        with self.assertRaisesRegex(teaching.TeachingError, "supported-to-independent"):
            teaching.apply_event(lesson, taught(lesson), event("show_practice", 8, activity_id="OF-P02"))

    def test_actual_required_media_conditions_precede_listening_practice(self):
        lesson = scenario()["lesson"]
        lesson["media"] = [{"id": "sound", "kind": "audio", "source": {"kind": "https", "url": "https://example.org/original.wav", "rights": "original", "attribution": "Fictional example only"}, "duration_seconds": 10, "transcript": "Please confirm.", "required_for": ["OF-P01"]}]
        session = taught(lesson)
        with self.assertRaisesRegex(teaching.TeachingError, "not confirmed available"):
            teaching.apply_event(lesson, session, event("show_practice", 8, activity_id="OF-P01"))
        session = teaching.apply_event(lesson, session, event("media_played", 9, media_id="sound", audibility_confirmed=True))
        session = teaching.apply_event(lesson, session, event("show_practice", 10, activity_id="OF-P01"))
        self.assertEqual("await_response", teaching.session_status(lesson, session)["next_action"])

    def test_idempotency_conflict_and_immutable_lesson_binding(self):
        lesson = scenario()["lesson"]
        original = teaching.start_session(lesson, "fictional-one")
        row = event("delivered", 1, section="input")
        session = teaching.apply_event(lesson, original, row)
        self.assertEqual([], original["events"])
        self.assertEqual(session, teaching.apply_event(lesson, session, row))
        with self.assertRaisesRegex(teaching.TeachingError, "conflicting duplicate"):
            teaching.apply_event(lesson, session, {**row, "section": "model"})
        lesson["explanation"] += " Additional language."
        with self.assertRaisesRegex(teaching.TeachingError, "content changed"):
            teaching.session_status(lesson, session)

    def test_course_completion_never_becomes_mastery(self):
        lesson = scenario()["lesson"]
        session = taught(lesson)
        for index, a in enumerate(lesson["activities"]):
            n = 100 + index * 3
            session = teaching.apply_event(lesson, session, event("show_practice", n, activity_id=a["id"]))
            session = teaching.apply_event(lesson, session, event("response", n+1, activity_id=a["id"], text=a["acceptable_answer"]))
            session = teaching.apply_event(lesson, session, feedback(n+2, a["id"], correct=True))
        status = teaching.session_status(lesson, session)
        self.assertTrue(status["teaching_activities_complete"])
        self.assertFalse(status["mastery_inferred"])
        self.assertFalse(status["assessment_score_created"])

    def test_half_lesson_can_continue_when_only_goal_and_course_bindings_change(self):
        source = scenario()["lesson"]
        original = taught(source)
        original = teaching.apply_event(source, original, event("show_practice", 10, activity_id="OF-P01"))
        original = teaching.apply_event(source, original, event("response", 11, activity_id="OF-P01", text="Alex sends on Wednesday."))
        target = copy.deepcopy(source)
        target.update(id="NEW-LESSON", goal_id="NEW-GOAL", course_id="NEW-COURSE", node_id="NEW-NODE", outcome_ids=["NEW-OUTCOME"])
        review = {"id": "compatibility-review", "reviewer": "fictional-teacher", "reason": "The same time-language teaching remains needed for the new goal.",
                  "reviewed_at": "2026-12-06T11:00:00+08:00", "decision": "compatible_teaching_content",
                  "source_lesson_sha256": teaching.definition_digest(source), "target_lesson_sha256": teaching.definition_digest(target),
                  "evidence_refs": ["fictional-learner-goal-change", "event-11"]}
        resumed = teaching.carry_session(source, target, original, review)
        self.assertEqual(original["events"], resumed["events"])
        self.assertEqual("give_specific_feedback", teaching.session_status(target, resumed)["next_action"])
        self.assertEqual(teaching.definition_digest(original), resumed["carry_forward"]["source_session_sha256"])
        self.assertFalse(resumed["carry_forward"]["target_achievement_transferred"])
        self.assertEqual(source["id"], original["lesson_id"])
        target["explanation"] += "New content changes what was taught."
        with self.assertRaisesRegex(teaching.TeachingError, "teaching content changed"):
            teaching.carry_session(source, target, original, review)

    def test_continuation_review_cannot_bind_different_lesson_bytes(self):
        source = scenario()["lesson"]
        target = copy.deepcopy(source)
        target["id"] = "NEW-LESSON"
        with self.assertRaisesRegex(teaching.TeachingError, "compatibility review"):
            teaching.carry_session(source, target, taught(source), {})

    def test_teaching_event_cannot_claim_it_preceded_the_delivered_model(self):
        lesson = scenario()["lesson"]
        earlier = event("show_practice", 90, activity_id="OF-P01")
        earlier["at"] = "2026-12-06T09:00:00+08:00"
        with self.assertRaisesRegex(teaching.TeachingError, "append order"):
            teaching.apply_event(lesson, taught(lesson), earlier)


class TeachingArtifactTests(unittest.TestCase):
    def test_actual_content_and_answers_are_required(self):
        for field in ("explanation", "language_points", "worked_model"):
            lesson = scenario()["lesson"]
            lesson.pop(field)
            self.assertTrue(teaching.validate_lesson(lesson))
        lesson = scenario()["lesson"]
        lesson["activities"][0]["rationale"] = ""
        self.assertTrue(teaching.validate_lesson(lesson))

    def test_exams_cannot_use_the_teaching_answer_reveal_exporter(self):
        lesson = scenario()["lesson"]
        lesson["purpose"] = "formal_exam"
        with self.assertRaisesRegex(teaching.TeachingError, "exams use sealed forms"):
            teaching.render_lesson(lesson)

    def test_html_opens_with_teaching_and_escapes_injected_content(self):
        lesson = scenario()["lesson"]
        lesson["input"]["content"] = '</script><img src=x onerror="alert(1)">'
        result = render_with_media(lesson)
        self.assertIn('<section id="practice" hidden>', result)
        self.assertLess(result.index('id="teaching"'), result.index('id="practice"'))
        self.assertNotIn('</script><img src=x', result)
        self.assertIn(r'\u003c/script\u003e', result)
        self.assertIn("not_proof_of_understanding:true", result)
        self.assertIn("pending_teacher_review:true", result)

    def test_browser_save_scope_is_explicitly_bound_to_a_learner(self):
        anon = render_with_media(scenario()["lesson"])
        personal = render_with_media(scenario()["lesson"], learner_id="fictional-person")
        self.assertIn("learnerId=null", anon)
        self.assertIn('learnerId="fictional-person"', personal)
        self.assertIn("key=learnerId?'els-teaching:'+learnerId+':'+digest:null", personal)
        self.assertIn("old.learner_id===learnerId", personal)
        self.assertIn("old.goal_id===lesson.goal_id", personal)
        self.assertIn("prefers-reduced-motion: reduce", personal)

    def test_media_hashes_and_directory_boundaries_are_enforced(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "sample.wav"
            path.write_bytes(b"RIFF-fictional-test-only")
            lesson = scenario()["lesson"]
            lesson["media"] = [{"id": "sound", "kind": "audio", "source": {"kind": "local", "path": "sample.wav", "rights": "original", "attribution": "Fictional parser fixture; not actual playable audio"}, "duration_seconds": 1, "transcript": "A fixture.", "required_for": [], "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]
            result = teaching.render_lesson(lesson, root)
            embedded = re.search(r"data:audio/(?:x-)?wav;base64,([A-Za-z0-9+/=]+)", result)
            self.assertIsNotNone(embedded)
            self.assertEqual(path.read_bytes(), base64.b64decode(embedded.group(1), validate=True))
            lesson["media"][0]["sha256"] = "0" * 64
            with self.assertRaisesRegex(teaching.TeachingError, "recorded bytes"):
                teaching.render_lesson(lesson, root)
            lesson["media"][0]["source"]["path"] = "../sample.wav"
            self.assertTrue(any("within its media directory" in x for x in teaching.validate_lesson(lesson)))

    def test_extract_validate_render_cli_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            lesson = Path(directory) / "lesson.json"
            output = Path(directory) / "lesson.html"
            tool = SKILL_ROOT / "scripts/teaching_design.py"
            teaching_media.extract_example("office", Path(directory) / "office")
            commands = [["example", "office", "--kind", "lesson", "--out", str(lesson)],
                        ["validate-lesson", str(lesson)],
                        ["render", str(lesson), "--learner-id", "fictional-one", "--media-root", directory, "--out", str(output)]]
            for command in commands:
                proc = subprocess.run([sys.executable, str(tool), *command], capture_output=True, text=True, timeout=20)
                self.assertEqual(0, proc.returncode, proc.stderr)
            before = output.read_bytes()
            proc = subprocess.run([sys.executable, str(tool), "render", str(lesson), "--media-root", directory, "--out", str(output)], capture_output=True, text=True, timeout=20)
            self.assertEqual(2, proc.returncode)
            self.assertEqual(before, output.read_bytes())


if __name__ == "__main__":
    unittest.main()

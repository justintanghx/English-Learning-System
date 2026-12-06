"""Post-diagnostic reporting regressions with wholly fictional responses."""
import copy
import hashlib
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import learning_dashboard as dashboard
import learning_engine as engine
from test_dashboard_presentation import Document


def fictional_archive(*, frozen=True, formal=True, spoken_audio=True):
    """Synthetic museum-tour tasks; no personal learning material is used."""
    state = engine.new_state("Synthetic museum learner", "UTC")
    state.update(status="learning" if frozen else "diagnosing", updated_at="2025-05-11T10:00:00Z")
    goal = {
        "id": "synthetic-museum-goal", "title": "Coordinate a museum visit",
        "frozen_at": "2025-05-10T10:00:00Z", "score_weights": {skill: .25 for skill in engine.SKILLS},
        "required_assessment_domains": list(engine.ASSESSMENT_DOMAINS),
        "atoms": [{"id": "synthetic-visit-facts", "title": "Confirm a visitor instruction",
                   "skill": "reading", "weight": 1, "prerequisites": [],
                   "criteria": {"kind": "objective", "min_items": 5, "min_percent": 80,
                                "required_checks": ["key_facts_correct", "within_allowed_conditions"]}}],
        "stages": [{"id": "synthetic-visit-stage", "atom_ids": ["synthetic-visit-facts"]}],
        "units": [{"id": "synthetic-visit-unit", "planned_minutes": 22}], "remediation_limit": 2,
    }
    goal["definition_sha256"] = engine.goal_digest(goal)
    if frozen:
        state["goal_versions"] = [goal]
        state["active_goal_id"] = goal["id"]
    assessment = {
        "id": "synthetic-visit-baseline", "goal_id": goal["id"], "kind": "baseline",
        "occurred_at": "2025-05-10T09:00:00Z", "form_id": "synthetic-visit-form",
        "form_sha256": hashlib.sha256(b"synthetic museum form").hexdigest(),
        "review_status": "reviewed", "rater": {"id": "synthetic-reviewer"},
        "independent": True, "unseen": True, "within_allowed_conditions": True,
        "audio_delivered": True, "audio_observed": spoken_audio, "transcript_exposed": False,
        "responses": [], "performances": [],
    }
    correct = {"language": 11, "reading": 9, "listening": 7}
    blocks = []
    for domain in dashboard.DIAGNOSTIC_DOMAINS:
        block = {"event_id": "synthetic-record-" + domain, "kind": "baseline_block_completed",
                 "reserved_goal_id": goal["id"], "domain": domain,
                 "occurred_at": "2025-05-10T09:00:00Z", "form_id": "synthetic-visit-form-" + domain,
                 "conditions": {"independent": True, "unseen": True, "within_allowed_conditions": True},
                 "responses": []}
        if domain in correct:
            count = engine.COUNTS["baseline"][domain]
            block["score"] = {"correct": correct[domain], "total": count}
            block["responses"] = [{"item_id": f"synthetic-{domain}-{index}", "domain": domain,
                                   "response": "Fictional submitted response kept in its archive",
                                   "score": int(index < correct[domain]), "max_score": 1, "valid": True,
                                   "evidence_ref": f"synthetic-evidence-{domain}-{index}"}
                                  for index in range(count)]
            assessment["responses"].extend(copy.deepcopy(block["responses"]))
            if domain == "listening":
                block["conditions"].update(audio_delivered=True, transcript_exposed=False)
        else:
            count = engine.COUNTS["baseline"][domain]
            for index in range(count):
                dims = {"task": 3, "delivery": 2, "organization": 3, "language": 2}
                row = {"item_id": f"synthetic-{domain}-{index}", "task_id": f"synthetic-{domain}-{index}",
                       "domain": domain, "type": "performance", "modality": "audio" if domain == "speaking" else "typed",
                       "response": "Synthetic explanation about a museum tour", "dimensions": dims,
                       "score": sum(dims.values()), "max_score": 16, "valid": True,
                       "rationale": "Fictional task rating with retained evidence",
                       "evidence_ref": f"synthetic-evidence-{domain}-{index}"}
                if domain == "speaking" and not spoken_audio:
                    row.update(modality="typed", score=None)
                    dims["delivery"] = None
                    if index == 0:
                        row.update(type="unable_to_respond", response="", score=0)
                        row["dimensions"] = {key: 0 for key in dims}
                block["responses"].append(row)
            block["performances"] = copy.deepcopy(block["responses"])
            assessment["performances"].extend(copy.deepcopy(block["performances"]))
            block["score"] = {"correct": count * 10, "total": count * 16}
            if domain == "speaking":
                block["conditions"].update(audio_observed=spoken_audio, modality_actual="mixed_oral_and_typed" if not spoken_audio else "audio")
                if not spoken_audio:
                    block["score"] = {"correct": None, "total": None, "complete_speaking_score": None}
        blocks.append(block)
    state["diagnostic"] = {"reserved_goal_id": goal["id"],
                           "goal_intent": {"summary": "Plan and discuss a fictional museum visit"}, "blocks": blocks}
    if frozen and formal:
        state["assessments"] = [assessment]
    return state


def rendered(state):
    return dashboard.render_page(state, [engine.metrics(state, goal["id"]) for goal in state["goal_versions"]] or [engine.metrics(state)])


class DiagnosticHandoffReportTests(unittest.TestCase):
    def test_freezing_a_goal_keeps_original_diagnostic_scores_and_sources_visible(self):
        state = fictional_archive(formal=False)
        snapshot = copy.deepcopy(state)
        html = rendered(state)
        self.assertIn("原始诊断记录", html)
        self.assertIn("9 / 20", html)
        self.assertIn("11 / 24", html)
        self.assertIn("synthetic-museum-goal", html)
        self.assertIn("初测综合分暂不能形成", html)
        self.assertIn("本目标尚无该轮正式测评记录", html)
        self.assertEqual(engine.metrics(state)["baseline_score"], None)
        self.assertEqual(state, snapshot)

    def test_five_formal_domains_include_language_support_without_changing_weights(self):
        state = fictional_archive()
        metrics = engine.metrics(state)
        html = rendered(state)
        self.assertEqual(engine.validate(state), [])
        self.assertIn("语言支撑", html)
        self.assertIn("45.8", html)
        self.assertIn("初测完整有效分项：5 / 5", html)
        self.assertIn("语言支撑单列诊断", html)
        self.assertEqual(metrics["baseline_score"], 51.2)
        self.assertEqual(state["goal_versions"][0]["score_weights"], {key: .25 for key in engine.SKILLS})

    def test_typed_speaking_preserves_zero_and_partial_dimensions_but_no_complete_score(self):
        state = fictional_archive(spoken_audio=False)
        snapshot = copy.deepcopy(state)
        html = rendered(state)
        doc = Document(html).root
        speaking = next(card for card in doc.find("article", "domain-card") if card.find("h3")[0].text() == "口语")
        self.assertIn("待音频", speaking.text())
        self.assertEqual(speaking.find("progress"), [])
        self.assertIn("初测完整有效分项：4 / 5", html)
        self.assertIn("缺少完整有效分数的加权域：口语", html)
        self.assertIn("0 / 16", html)
        self.assertIn("声音维度待补证或评分", html)
        self.assertIsNone(engine.metrics(state)["baseline_score"])
        self.assertIsNone(engine.metrics(state)["baseline_skill_scores"]["speaking"])
        self.assertEqual(state, snapshot)

    def test_saved_numeric_oral_aggregate_cannot_hide_missing_audio(self):
        state = fictional_archive(spoken_audio=False)
        speaking = next(block for block in state["diagnostic"]["blocks"] if block["domain"] == "speaking")
        speaking["score"] = {"correct": 19, "total": 48}
        doc = Document(rendered(state)).root
        card = next(card for card in doc.find("article", "domain-card") if card.find("h3")[0].text() == "口语")
        self.assertIn("19 / 48", card.text())
        self.assertIn("不作完整有效分数", card.text())
        self.assertEqual(card.find("progress"), [])

    def test_unanswered_placeholders_do_not_override_observed_speech_conditions(self):
        state = fictional_archive()
        original = next(block for block in state["diagnostic"]["blocks"] if block["domain"] == "speaking")
        self.assertEqual(dashboard.diagnostic_condition(original)[0], "已有记录分数")
        for marker in ({"submitted": False}, {"answered": False}, {"status": "unanswered"},
                       {"status": "not_administered"}, {"status": "pending"}):
            with self.subTest(marker=marker):
                block = copy.deepcopy(original)
                block["responses"].append({"task_id": "synthetic-unanswered-placeholder", "modality": "typed",
                                           "response": "", "audio_observed": False, **marker})
                self.assertEqual(dashboard.diagnostic_condition(block)[0], "已有记录分数")
                self.assertEqual(engine.metrics(state)["baseline_skill_scores"]["speaking"], 62.5)
        legacy = copy.deepcopy(original)
        legacy["tasks"] = [{"task_id": "synthetic-legacy-audio-conditions", "audio_observed": False}]
        self.assertEqual(dashboard.diagnostic_condition(legacy)[0], "待音频")

    def test_all_saved_blocks_do_not_claim_all_modality_requirements_are_complete(self):
        state = fictional_archive(frozen=False, formal=False, spoken_audio=False)
        html = rendered(state)
        self.assertIn("诊断记录已汇总", html)
        self.assertIn("诊断记录领域数", html)
        self.assertIn("口语：待音频", html)
        self.assertNotIn("<h2>初测进行中</h2>", html)
        self.assertNotIn("五域均已完成", html)

    def test_old_diagnostic_is_not_copied_to_a_successor_goal(self):
        state = fictional_archive()
        successor = copy.deepcopy(state["goal_versions"][0])
        successor.update(id="synthetic-new-visit-goal", title="Discuss a new exhibition",
                         frozen_at="2025-05-11T09:00:00Z")
        successor["definition_sha256"] = engine.goal_digest(successor)
        state["goal_versions"].append(successor)
        state["active_goal_id"] = successor["id"]
        snapshot = copy.deepcopy(state)
        html = rendered(state)
        self.assertIsNone(engine.metrics(state)["baseline_score"])
        self.assertTrue(all(value is None for value in engine.metrics(state)["baseline_skill_scores"].values()))
        self.assertIn("历史诊断单独展示，未复制为当前目标的初测成绩", html)
        self.assertIn("9 / 20", html)
        self.assertEqual(state, snapshot)

    def test_already_observed_audio_with_missing_rating_does_not_demand_new_audio(self):
        state = fictional_archive()
        block = next(row for row in state["diagnostic"]["blocks"] if row["domain"] == "speaking")
        block["responses"][1]["dimensions"]["delivery"] = None
        status, explanation = dashboard.diagnostic_condition(block)
        self.assertEqual(status, "声音评分待补齐")
        self.assertIn("先复核已有原音", explanation)

    def test_unanswered_items_and_private_keys_are_not_rendered(self):
        state = fictional_archive()
        state["diagnostic"]["blocks"][0]["responses"].extend([
            {"item_id": "synthetic-unanswered-secret", "submitted": False, "response": "placeholder",
             "score": 0, "max_score": 1, "valid": True, "note": "SECRET_UNANSWERED_NOTE",
             "rationale": "SECRET_UNANSWERED_KEY", "answer_key": "SECRET_KEY", "critical_fact_pass": True},
            {"item_id": "synthetic-empty-frozen-item", "answer_key": "SECRET_FROZEN_KEY"},
        ])
        html = rendered(state)
        for secret in ("synthetic-unanswered-secret", "synthetic-empty-frozen-item", "SECRET_UNANSWERED_NOTE",
                       "SECRET_UNANSWERED_KEY", "SECRET_KEY", "SECRET_FROZEN_KEY"):
            self.assertNotIn(secret, html)
        self.assertNotIn("Fictional submitted response kept in its archive", html)
        self.assertNotIn("本次关键事实检查样本", html)

    def test_teacher_descriptor_interpretation_requires_resolvable_answer_evidence(self):
        state = fictional_archive()
        state["diagnostic"]["interpretation"] = {
            "review_status": "single_rater_disclosed", "reviewer": "Synthetic reviewer",
            "reviewed_at": "2025-05-11T08:00:00Z", "skills": [
                {"domain": "reading", "summary": "Can locate an explicitly stated gallery time.",
                 "strengths": ["Finds a directly stated visitor limit"], "gaps": ["Needs support for an implied change"],
                 "evidence_refs": ["synthetic-reading-1"], "descriptor_refs": ["Fictional descriptor reference for test only"],
                 "descriptor_comment": "A tentative teaching interpretation with a stated task boundary."},
                {"domain": "speaking", "summary": "UNSUPPORTED_LEVEL_CLAIM", "evidence_refs": ["missing-source"]},
            ]}
        snapshot = copy.deepcopy(state)
        html = rendered(state)
        self.assertIn("Can locate an explicitly stated gallery time.", html)
        self.assertIn("教师依据描述项的暂定解释", html)
        self.assertIn("不是等级认证或分数换算", html)
        self.assertNotIn("UNSUPPORTED_LEVEL_CLAIM", html)
        self.assertEqual(state, snapshot)

    def test_descriptor_comment_without_descriptor_sources_is_not_displayed(self):
        state = fictional_archive()
        state["diagnostic"]["interpretation"] = {
            "review_status": "reviewed", "reviewer": "Synthetic reviewer", "reviewed_at": "2025-05-11T08:00:00Z",
            "skills": [{"domain": "reading", "summary": "A supported task observation.",
                        "evidence_refs": ["synthetic-reading-2"], "descriptor_comment": "UNLINKED_DESCRIPTOR_LABEL"}]}
        html = rendered(state)
        self.assertIn("A supported task observation.", html)
        self.assertNotIn("UNLINKED_DESCRIPTOR_LABEL", html)

    def test_empty_interpretation_does_not_count_as_a_delivered_explanation(self):
        state = fictional_archive()
        state["diagnostic"]["interpretation"] = {"review_status": "reviewed", "reviewer": "", "skills": []}
        html = rendered(state)
        self.assertIn("尚未保存带原始证据引用的教师解读", html)
        self.assertIn("未提供可核对的独立词汇量测量", html)
        self.assertIn("不能换算为总词汇量", html)

    def test_report_keeps_motion_print_and_missing_score_explanations_without_diagnostic_extension(self):
        state = fictional_archive(spoken_audio=False)
        del state["diagnostic"]
        html = rendered(state)
        self.assertIn("待音频", html)
        self.assertIn("口语", html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertIn("暂停动效", html)
        self.assertIn("@media print", html)


if __name__ == "__main__":
    unittest.main()

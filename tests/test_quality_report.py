"""Quality review summaries never replace scores or expose private assessor data."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dashboard_presentation import Document, initial_state, dashboard, engine


def review_context(revision=2):
    return {
        "checkpoint_revision": revision,
        "reviews": [{
            "form_id": "fictional-reading-form", "domain": "reading",
            "review_type": "retrospective", "reviewed_at": "2026-01-12T10:30:00Z",
            "status": "needs_review", "items_reviewed": 20, "items_total": 20,
            "unresolved_items": 2, "scoring_disputes": 1,
        }],
        "limitations": ["not copied to the learner-facing report"],
    }


def render(context=None, receipt=None, state=None):
    state = state or initial_state()
    return dashboard.render_page(state, [engine.metrics(state)],
                                 verification_receipt=receipt, quality_review=context)


class QualityReportTests(unittest.TestCase):
    def panel(self, html):
        return Document(html).root.find("section", "quality-panel")[0]

    def test_missing_review_is_not_success_and_does_not_block_existing_report(self):
        html = render()
        panel = self.panel(html)
        self.assertIn("未提供与本版档案绑定的审查记录", panel.text())
        self.assertNotIn("审查记录完整", panel.text())
        self.assertNotIn("施测前审查", panel.text())
        self.assertIn("12 / 20", html)
        self.assertIn("继续听力初测", html)
        listening = next(card for card in Document(html).root.find("article", "domain-card")
                         if card.find("h3")[0].text() == "听力")
        self.assertIn("待测", listening.text())
        self.assertEqual(listening.find("progress"), [])

    def test_bound_review_shows_actual_scope_counts_and_retrospective_date(self):
        html = render(review_context())
        panel = self.panel(html)
        self.assertIn("绑定学习档案 #2", panel.text())
        self.assertIn("事后审查", panel.text())
        self.assertIn("2026-01-12 10:30 UTC", panel.text())
        self.assertIn("20 / 20", panel.text())
        self.assertIn("有待核项目", panel.text())
        self.assertIn("尚待解决的题目2", panel.text())
        self.assertIn("评分分歧题目1", panel.text())
        self.assertIn("两列不相加", panel.text())
        self.assertIn("原题、原作答和原分数保持不变", panel.text())
        self.assertIn("12 / 20", html)
        self.assertIn("暂停动效", html)
        self.assertIn("data-filter=\"incorrect\"", html)

    def test_review_and_state_are_never_modified(self):
        state, context = initial_state(), review_context()
        before_state, before_review = copy.deepcopy(state), copy.deepcopy(context)
        render(context, state=state)
        self.assertEqual(state, before_state)
        self.assertEqual(context, before_review)

    def test_other_revision_or_malformed_scope_never_shows_review_conclusions(self):
        cases = [review_context(1), review_context(True), [],
                 {"checkpoint_revision": 2, "reviews": []},
                 {"checkpoint_revision": 2, "reviews": [None]}]
        for context in cases:
            with self.subTest(context=context):
                panel = self.panel(render(context))
                self.assertIn("未通过本版档案绑定", panel.text())
                self.assertNotIn("事后审查", panel.text())
                self.assertNotIn("20 / 20", panel.text())

    def test_private_fields_and_labels_cannot_leak_assessor_materials(self):
        context = review_context()
        secrets = {
            "form_id": "https://drive.google.com/private-form-sentinel",
            "answer_key": "private-answer-sentinel",
            "response": "private-response-sentinel",
            "basis": "private-answer-rationale-sentinel",
            "refs": ["private-evidence-sentinel"],
            "reviewer": "private-reviewer-sentinel",
            "item_reviews": [{"accepted_meanings": ["private-variant-sentinel"]}],
        }
        context["reviews"][0].update(secrets)
        context["limitations"] = ["private-limitations-sentinel"]
        html = render(context)
        for sentinel in ("private-form", "private-answer", "private-response", "private-evidence",
                         "private-reviewer", "private-variant", "private-limitations"):
            self.assertNotIn(sentinel, html)
        self.assertNotIn("fictional answer never echoed", html)

    def test_untrusted_summary_strings_are_escaped_or_replaced_with_fixed_labels(self):
        context = review_context()
        attack = '\"><img src="https://example.invalid/pixel" onerror="alert(1)"><script>bad()</script>'
        context["reviews"][0].update(domain=attack, review_type=attack,
                                     reviewed_at=attack, status=attack)
        html = render(context)
        document = Document(html).root
        self.assertEqual(len(document.find("script")), 1)
        self.assertEqual(document.find("img"), [])
        self.assertIn("&lt;script&gt;bad()&lt;/script&gt;", html)
        self.assertIn("审查类型待核对", self.panel(html).text())
        self.assertIn("记录状态待核对", self.panel(html).text())
        self.assertNotIn("审查记录完整", self.panel(html).text())

    def test_invalid_counts_are_not_rendered_as_review_success(self):
        for key, value in (("items_reviewed", True), ("items_reviewed", 21),
                           ("items_total", -1), ("unresolved_items", "0"),
                           ("unresolved_items", 21), ("scoring_disputes", -1)):
            with self.subTest(key=key, value=value):
                context = review_context()
                context["reviews"][0][key] = value
                panel = self.panel(render(context))
                self.assertIn("统计待核对", panel.text())
                self.assertNotIn("事后审查", panel.text())

    def test_complete_review_and_pointer_receipt_do_not_claim_scientific_or_html_verification(self):
        context = review_context()
        context["reviews"][0].update(status="recorded_review_complete", unresolved_items=0,
                                     scoring_disputes=0)
        receipt = {"verified": True, "revision": 2, "manifest_revision": 2,
                   "verified_at": "2026-01-11T10:30:00Z", "checkpoint_sha256": "a" * 64,
                   "derived_views": "stale"}
        html = render(context, receipt)
        self.assertIn("审查记录完整", html)
        self.assertIn("记录完整不表示教育效果已验证", html)
        self.assertIn("档案指针 #2 已核验", html)
        self.assertIn("本报告基于档案 #2", html)
        self.assertIn("不表示新生成的 HTML 已上传", html)
        self.assertIn("不自动刷新后续进度", html)
        self.assertNotIn("已云端保存", html)


if __name__ == "__main__":
    unittest.main()

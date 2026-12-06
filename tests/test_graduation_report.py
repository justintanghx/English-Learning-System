"""A reused Final must not look like a new exam, score, or private evidence export."""
import copy
import unittest

from test_assessment_applicability import restructure, revoke_spec
from test_goal_management import BASE, apply
from test_dashboard_presentation import Document, dashboard
import goal_management as goals
import learning_engine as engine


class GraduationReportTests(unittest.TestCase):
    def test_reviewed_final_discloses_its_origin_without_new_scores_or_private_evidence(self):
        state = restructure()
        before = copy.deepcopy(state)
        metric = engine.metrics(state)
        html = dashboard.render_page(state, [metric])
        document = Document(html).root
        panels = document.find('div', 'graduation-evidence')
        self.assertEqual(1, len(panels))
        text = panels[0].text()
        self.assertIn('original-final', text)
        self.assertIn('fictional-goal', text)
        self.assertIn('没有因此新增考试、初测或增分', text)
        self.assertIn('独立掌握证据仍须满足结业要求', text)
        self.assertIn('初测 待测，最新一轮 待测', html)
        self.assertNotIn('fictional-final-scope-review', html)
        self.assertIsNone(metric['baseline_score'])
        self.assertIsNone(metric['current_score'])
        self.assertEqual(before, state)

    def test_withdrawal_report_stops_claiming_current_graduation_but_keeps_source_identity(self):
        state = restructure()
        after = apply(state, goals.revoke_final(state, revoke_spec(state, 'withdraw_source'), BASE))
        before = copy.deepcopy(after)
        html = dashboard.render_page(after, [engine.metrics(after)])
        panel = Document(html).root.find('div', 'graduation-evidence')[0].text()
        self.assertIn('原终测已退出当前结业判断', panel)
        self.assertIn('original-final', panel)
        self.assertIn('原始记录继续保留', panel)
        self.assertNotIn('已满足本目标结业条件', html)
        self.assertNotIn('fictional-revocation-evidence', html)
        self.assertEqual(state['assessments'], after['assessments'])
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()

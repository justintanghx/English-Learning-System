"""Negotiated changes remain distinguishable from current progress and raw evidence."""
import copy
import unittest

from test_goal_management import BASE, accepted, apply, expanded_spec, proposal_spec
from test_curriculum_runtime import fictional_state, event
from test_dashboard_presentation import Document, dashboard
import goal_management as goals
import learning_engine as engine


class GoalReportTests(unittest.TestCase):
    def render(self, state):
        return dashboard.render_page(state, [engine.metrics(state)])

    def test_pending_proposal_is_explicitly_not_the_current_goal_or_credit(self):
        original = fictional_state()
        pending = apply(original, goals.propose(original, expanded_spec(original), BASE))
        before = copy.deepcopy(pending)
        html = self.render(pending)
        panel = Document(html).root.find('section', 'goal-change-panel')[0].text()
        self.assertIn('尚未生效', panel)
        self.assertIn('讨论中的方案不会改变当前学习目标', panel)
        self.assertNotIn('修订时累计实际投入', panel)
        self.assertEqual(original['active_goal_id'], pending['active_goal_id'])
        self.assertEqual(original['assessments'], pending['assessments'])
        self.assertEqual(before, pending)

    def test_accepted_scope_and_half_lesson_are_explained_without_new_scores(self):
        original = fictional_state()
        original['lesson_events'] = [event(status='paused', activities=['act-video'], minutes=4)]
        after = accepted(original, expanded_spec(original))
        before = copy.deepcopy(after)
        html = self.render(after)
        panel = Document(html).root.find('section', 'goal-change-panel')[0]
        rows = [[cell.text() for cell in row.children if hasattr(cell, 'tag') and cell.tag == 'td']
                for row in panel.find('tr')]
        self.assertIn(['能力条目', '1', '2'], rows)
        self.assertIn(['逻辑课程', '2', '3'], rows)
        self.assertIn('累计实际投入：4 分钟', panel.text())
        self.assertIn('可承接半课：1 项', panel.text())
        self.assertIn('历史总分不转作新目标成绩', panel.text())
        self.assertIn('活动断点：Transfer to a new instruction', html)
        self.assertNotIn('fictional-explicit-learner-request', html)
        self.assertNotIn('fictional-learner-change-request', html)
        self.assertEqual(before, after)

    def test_stale_preview_and_untrusted_titles_are_shown_safely(self):
        state = fictional_state()
        spec = proposal_spec(state)
        spec['proposed_goal']['title'] = '<img src="https://example.invalid/pixel" onerror="bad()">'
        pending = apply(state, goals.propose(state, spec, BASE))
        pending['lesson_events'].append(event(at='2026-01-04T09:02:00Z'))
        before = copy.deepcopy(pending)
        html = self.render(pending)
        self.assertIn('已有新事实，需刷新影响', html)
        self.assertIn('&lt;img', html)
        self.assertEqual(Document(html).root.find('img'), [])
        self.assertEqual(state['active_goal_id'], pending['active_goal_id'])
        self.assertEqual(before, pending)


if __name__ == '__main__':
    unittest.main()

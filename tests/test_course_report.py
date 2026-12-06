"""Course reporting uses the same frozen catalogue and evidence as the engine."""
import copy
import unittest

from test_curriculum_runtime import fictional_state, event, curriculum, engine
from test_dashboard_presentation import Document, dashboard


class CourseReportTests(unittest.TestCase):
    def render(self, state):
        return dashboard.render_page(state, [engine.metrics(state)])

    def test_complete_catalogue_and_partial_cursor_are_visible_without_mutation(self):
        state = fictional_state()
        state['lesson_events'] = [event(status='paused', activities=['act-video'], minutes=4)]
        before = copy.deepcopy(state)
        html = self.render(state)
        doc = Document(html).root
        self.assertEqual(len(doc.find('details', 'lesson-card')), 2)
        self.assertIn('活动断点：Transfer to a new instruction', html)
        self.assertIn('语言要点', html)
        self.assertIn('验收安排', html)
        self.assertIn('课次完成以必做活动和完成复核为准', html)
        self.assertEqual(state, before)
        self.assertEqual(engine.metrics(state)['curriculum']['actual_minutes'], 4)
        self.assertEqual(engine.metrics(state)['curriculum']['course_pct'], 0)

    def test_material_binding_changes_readiness_without_changing_catalogue(self):
        state = fictional_state()
        item = event(status='partial', activities=[], minutes=0)
        item.update(evidence_refs=[], activity_evidence={}, material_bindings=[{
            'content_id': 'content-video', 'source_ref': 'fictional-original-video',
            'content_sha256': 'a' * 64, 'verified_at': '2026-01-02T08:59:00Z',
            'verification_ref': 'fictional-review', 'reviewer': 'fictional-teacher',
            'same_spec_confirmed': True, 'media_id': 'media-one'}])
        state['lesson_events'] = [item]
        html = self.render(state)
        self.assertIn('已核验并绑定本课材料', html)
        self.assertIn('材料待制作或核对', html)
        self.assertEqual(state['curriculum_plans'][0]['lessons'][0]['media_slots'][0]['status'], 'planned')

    def test_contract_completion_ignores_unchecked_session_unit_claim(self):
        state = fictional_state()
        state['sessions'] = [{'id': 'fictional-session', 'goal_id': 'fictional-goal',
                              'status': 'completed', 'completed_unit_ids': ['unit-one']}]
        metric = engine.metrics(state)
        self.assertEqual(metric['curriculum']['completed_unit_ids'], [])
        self.assertEqual(metric['curriculum']['course_pct'], 0)
        self.assertEqual(metric['mastery_pct'], 0)

    def test_catalogue_labels_remain_text_and_report_does_not_fetch_sources(self):
        state = fictional_state()
        plan = state['curriculum_plans'][0]
        plan['lessons'][0]['title'] = '<img src="https://example.invalid/pixel" onerror="bad()">'
        plan['definition_sha256'] = curriculum.plan_digest(plan)
        html = self.render(state)
        self.assertIn('&lt;img', html)
        self.assertEqual(Document(html).root.find('img'), [])
        self.assertNotIn('fetch(', html)

    def test_unplanned_archive_has_no_invented_course_percentage(self):
        state = engine.new_state('Fictional learner')
        html = self.render(state)
        self.assertIn('逐课课程表尚未封存', html)
        self.assertEqual(Document(html).root.find('div', 'course-stats'), [])

    def test_adaptive_schedule_is_visible_and_staleness_is_explicit(self):
        from test_adaptive_learning import apply, schedule_spec, BASE
        import adaptive_learning
        state = fictional_state()
        state = apply(state, adaptive_learning.schedule(state, schedule_spec(), BASE))
        before = copy.deepcopy(state)
        html = self.render(state)
        self.assertIn('教学调整与学习排程', html)
        self.assertIn('fictional-forecast', html)
        self.assertIn('每次学习上限', html)
        self.assertIn('满足前置条件后', html)
        self.assertNotIn('<strong>排程待刷新', html)
        self.assertEqual(state, before)
        state['lesson_events'].append(event(at='2026-01-02T11:00:00Z'))
        self.assertIn('<strong>排程待刷新', self.render(state))


if __name__ == '__main__':
    unittest.main()

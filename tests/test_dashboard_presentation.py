"""Presentation semantics and privacy checks, using exclusively fictional learners."""
import copy
from html.parser import HTMLParser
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


class Node:
    def __init__(self, tag, attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self):
        return ''.join(child.text() if isinstance(child, Node) else child for child in self.children)

    def find(self, tag=None, css_class=None):
        found = []
        if (tag is None or tag == self.tag) and (css_class is None or css_class in self.attrs.get('class', '').split()):
            found.append(self)
        for child in self.children:
            if isinstance(child, Node):
                found.extend(child.find(tag, css_class))
        return found


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = Node('document')
        self.stack = [self.root]
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def initial_state():
    state = engine.new_state('Fictional learner', 'UTC')
    state.update(revision=2, status='diagnosing', updated_at='2026-01-10T09:00:00Z')
    state['diagnostic'] = {
        'goal_intent': {'summary': 'Read a fictional museum schedule independently.'},
        'next_block': 'baseline_listening_20',
        'blocks': [{
            'event_id': 'fictional-reading-complete', 'kind': 'baseline_block_completed',
            'domain': 'reading', 'occurred_at': '2026-01-10T09:00:00Z', 'form_id': 'fictional-reading-form',
            'score': {'correct': 12, 'total': 20},
            'breakdown_by_stratum': {'easier': {'correct': 2, 'total': 4},
                                    'core': {'correct': 8, 'total': 12}, 'stretch': {'correct': 2, 'total': 4}},
            'breakdown_by_function': {'gist': {'correct': 4, 'total': 4},
                                      'explicit_detail': {'correct': 2, 'total': 4},
                                      'reference_or_cohesion': {'correct': 2, 'total': 4},
                                      'inference_or_intent': {'correct': 3, 'total': 4},
                                      'action_or_synthesis': {'correct': 1, 'total': 4}},
            'responses': [{'item_id': f'fictional-q-{index + 1}', 'response': 'fictional answer never echoed',
                           'score': int(index < 12), 'max_score': 1, 'valid': True}
                          for index in range(20)],
        }],
    }
    state['diagnostic']['blocks'][0]['responses'][2]['note'] = '本题猜测'
    state['next_actions'] = ['继续听力初测，先检查本轮未保存的作答。']
    return state


def rendered(state=None, receipt=None):
    state = state or initial_state()
    return dashboard.render_page(state, [engine.metrics(state)], verification_receipt=receipt)


class DashboardPresentationTests(unittest.TestCase):
    def test_completed_zero_and_untested_are_distinct_without_fabricated_progress(self):
        state = initial_state()
        state['diagnostic']['blocks'][0]['score']['correct'] = 0
        html = rendered(state)
        document = Document(html).root
        cards = document.find('article', 'domain-card')
        reading = next(card for card in cards if card.find('h3')[0].text() == '阅读')
        listening = next(card for card in cards if card.find('h3')[0].text() == '听力')
        self.assertIn('0%', reading.text())
        self.assertIn('0 / 20', reading.text())
        self.assertIn('待测', listening.text())
        self.assertEqual(listening.find('progress'), [])
        self.assertIn('诊断记录领域数', html)
        self.assertNotIn('CEFR', html)
        self.assertNotIn('目标达成趋势', html)
        self.assertNotIn('40%', html)

    def test_exact_breakdowns_and_item_evidence_are_present_without_javascript(self):
        html = rendered()
        document = Document(html).root
        self.assertIn('阅读功能', html)
        self.assertIn('难度分层', html)
        self.assertIn('指代与衔接', html)
        self.assertIn('8 / 12', html)
        cards = document.find('details', 'item-card')
        self.assertEqual(len(cards), 20)
        self.assertEqual(sum(card.attrs['data-outcome'] == 'incorrect' for card in cards), 8)
        self.assertEqual(sum(card.attrs['data-guessed'] == 'true' for card in cards), 1)
        self.assertIn('本题猜测', cards[2].text())
        self.assertNotIn('fictional answer never echoed', html)
        self.assertTrue(all('hidden' not in card.attrs for card in cards))
        self.assertGreater(len(document.find('progress')), 5)
        self.assertIn('prefers-reduced-motion', html)
        self.assertIn('暂停动效', html)
        self.assertIn('@media print', html)

    def test_read_only_renderer_preserves_answers_scores_and_extensions(self):
        state = initial_state()
        state['future_extension'] = {'keep': ['original', 7]}
        before = copy.deepcopy(state)
        rendered(state)
        self.assertEqual(state, before)
        self.assertEqual(state['goal_versions'], [])
        self.assertEqual(state['learning_items'], [])

    def test_partial_and_superseded_events_do_not_become_a_second_completion(self):
        state = initial_state()
        block = state['diagnostic']['blocks'][0]
        partial = copy.deepcopy(block)
        partial.update(event_id='fictional-partial', kind='baseline_block_partial',
                       occurred_at='2026-01-11T09:00:00Z', score={'correct': 10, 'total': 10})
        block['supersedes_partial_event_id'] = partial['event_id']
        state['diagnostic']['blocks'].append(partial)
        document = Document(rendered(state)).root
        cards = document.find('article', 'domain-card')
        self.assertEqual(sum('completed' in card.attrs['class'].split() for card in cards), 1)
        reading = next(card for card in cards if card.find('h3')[0].text() == '阅读')
        self.assertIn('12 / 20', reading.text())
        self.assertNotIn('10 / 10', reading.text())
        self.assertEqual(len(document.find('section', 'diagnostic-panel')), 1)

    def test_all_untrusted_labels_are_text_and_no_external_resources_are_requested(self):
        state = initial_state()
        attack = '\"><img src="https://example.invalid/pixel" onerror="alert(1)"><script>bad()</script>'
        state['profile']['display_name'] = attack
        state['diagnostic']['goal_intent']['summary'] = attack
        block = state['diagnostic']['blocks'][0]
        block['responses'][0].update(item_id=attack, note=attack)
        block['form_id'] = attack
        block['breakdown_by_function'][attack] = {'correct': 1, 'total': 4}
        state['learning_items'] = [{'id': 'fictional-word', 'type': 'word', 'text': attack, 'meaning': attack}]
        state['next_actions'] = [attack]
        html = rendered(state)
        document = Document(html).root
        self.assertEqual(len(document.find('script')), 1)
        self.assertEqual(document.find('img'), [])
        self.assertIn('&lt;script&gt;bad()&lt;/script&gt;', html)
        for node in document.find():
            self.assertFalse(any(key.lower().startswith('on') for key in node.attrs))
            self.assertNotIn('src', node.attrs)
        self.assertNotIn('@import', html)
        self.assertNotIn('fetch(', html)

    def test_bound_receipt_is_separate_from_historical_checkpoint_state(self):
        state = initial_state()
        receipt = {'verified': True, 'revision': 2, 'manifest_revision': 2,
                   'verified_at': '2026-01-11T10:30:00Z', 'checkpoint_sha256': 'a' * 64,
                   'derived_views': 'stale'}
        before = copy.deepcopy(state)
        without = rendered(state)
        with_receipt = rendered(state, receipt)
        self.assertIn('检查点生成时的保存状态 · 待同步', without)
        self.assertNotIn('档案指针 #2 已核验', without)
        self.assertIn('档案指针 #2 已核验', with_receipt)
        self.assertIn('2026-01-11 10:30 UTC', with_receipt)
        self.assertIn('本报告基于档案 #2', with_receipt)
        self.assertNotIn('已云端保存', with_receipt)
        self.assertEqual(state, before)
        receipt['revision'] = 1
        self.assertNotIn('档案指针 #2 已核验', rendered(state, receipt))

    def test_missing_scores_and_empty_materials_remain_explicit(self):
        state = initial_state()
        state['diagnostic']['blocks'][0]['score'] = {'correct': None, 'total': 20}
        state['diagnostic']['blocks'][0]['responses'][0]['max_score'] = 0
        html = rendered(state)
        self.assertIn('分数待核对', html)
        self.assertIn('尚无记录，等待整理入库', html)
        self.assertIn('条目为 0 表示尚未整理入库', html)
        card = Document(html).root.find('details', 'item-card')[0]
        self.assertEqual(card.attrs['data-outcome'], 'unknown')
        self.assertNotIn('本次得分率</span><strong>0', html)


if __name__ == '__main__':
    unittest.main()

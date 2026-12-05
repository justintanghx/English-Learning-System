"""Quality records check evidence, while preserving frozen learning history."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/learn-english-systematically/scripts'
sys.path.insert(0, str(SCRIPTS))
import assessment_quality as quality


def encoded(value):
    return json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def language_form():
    items = []
    constructs = ['contextual_vocabulary'] * 6 + ['collocations_chunks'] * 6 + ['grammar'] * 8 + ['pragmatics'] * 4
    strata = ['easier'] * 4 + ['core'] * 16 + ['stretch'] * 4
    for i, (construct, stratum) in enumerate(zip(constructs, strata)):
        items.append({'id': f'F-L{i:02}', 'construct': construct, 'stratum': stratum,
                      'type': 'multiple_choice', 'stem': f'Fictional test item {i}.',
                      'options': {'A': 'One', 'B': 'Two'}, 'answer_key': 'A',
                      'score_max': 1, 'critical_fact': False})
    return {'form_id': 'fictional-language-v1', 'domain': 'language_support',
            'blueprint_id': 'baseline-v1', 'blueprint_version': '1.0.0', 'items': items}


def reading_form(domain='reading'):
    functions = (['gist', 'explicit_detail', 'reference_or_cohesion', 'inference_or_intent', 'action_or_synthesis']
                 if domain == 'reading' else ['gist', 'explicit_detail', 'relations', 'intent', 'action'])
    sources = []
    for i, stratum in enumerate(['easier', 'core', 'core', 'stretch']):
        source = {'source_id': f'F-R{i}', 'stratum': stratum, 'text': 'Fictional sample text.', 'items': []}
        for j, function in enumerate(functions):
            source['items'].append({'id': f'F-R{i}-{j}', 'function': function, 'stem': 'Fictional question?',
                                    'type': 'short_answer', 'accepted_meanings': ['Fictional answer'],
                                    'score_max': 1, 'critical_fact': False})
        sources.append(source)
    return {'form_id': 'fictional-' + domain, 'domain': domain, 'blueprint_id': 'baseline-v1', 'sources': sources}


def performance_form(domain='writing'):
    return {'form_id': 'fictional-' + domain, 'domain': domain, 'blueprint_id': 'baseline-v1',
            'tasks': [{'task_id': f'F-T{i}', 'learner_prompt': 'An original fictional task.',
                       'required_dimensions': sorted(quality.DIMENSIONS)} for i in range(2 if domain == 'writing' else 3)]}


def response_record(form):
    _, items, _ = quality.form_items(form, [])
    rows = [{'item_id': item['item_id'], 'response': 'fictional response', 'score': i % 2,
             'max_score': 1, 'valid': True} for i, item in enumerate(items)]
    return {'form_id': form['form_id'], 'form_sha256': digest(form), 'occurred_at': '2026-01-01T12:00:00+00:00', 'responses': rows,
            'score': {'correct': len(rows) // 2, 'total': len(rows), 'ratio': 0.5}}


def review_record(form):
    _, items, _ = quality.form_items(form, [])
    return {'schema': quality.SCHEMA, 'review_id': 'fictional-review',
            'reviewed_at': '2026-01-01T10:00:00+00:00', 'review_type': 'pre_administration',
            'reviewer': {'id': 'fictional-rater', 'kind': 'ai', 'model': 'fictional-model'},
            'form': {'form_id': form['form_id'], 'file_sha256': digest(form)},
            'conditions_review': {'status': 'checked', 'basis': 'Fictional test scenario only.'},
            'limitations': ['Fictional unit-test evidence, no external validation.'],
            'item_reviews': [{'item_id': item['item_id'], 'decision': 'supported',
                              'basis': 'Fictional evidence, private assessor material.',
                              'evidence_refs': ['fictional-material-ref'], 'ambiguity': 'checked',
                              'scoring': 'supported'} for item in items]}


def preparation(form):
    return [{'task_id': task['task_id'], 'rubric_ref': 'fictional-rubric',
             'prepared_at': '2026-01-01T09:00:00+00:00',
             'dimension_descriptors': {d: 'Task-relative fictional description.' for d in quality.DIMENSIONS},
             'anchors': [{'source_ref': 'fictional-original-anchor', 'source_kind': 'authored_illustration',
                          'modality': 'text', 'supported_dimensions': sorted(quality.DIMENSIONS)}],
             'review_plan': {'second_pass': True, 'disagreement_policy': 'reconcile_or_new_task'}}
            for task in form['tasks']]


def performance_responses(form):
    return {'form_id': form['form_id'], 'form_sha256': digest(form),
            'occurred_at': '2026-01-01T12:00:00+00:00',
            'independent': True, 'unseen': True, 'within_allowed_conditions': True,
            'audio_observed': True,
            'performances': [{'task_id': task['task_id'], 'valid': True,
                              'evidence_ref': 'fictional-original-performance',
                              'audio_ref': 'fictional-original-recording',
                              'dimensions': {dimension: 3 for dimension in quality.DIMENSIONS}}
                             for task in form['tasks']]}


def ratings(at='2026-01-01T13:00:00+00:00'):
    return [{'rater_id': name, 'evidence_ref': 'fictional-rating-' + name,
             'rated_at': at, 'scores': {dimension: 3 for dimension in quality.DIMENSIONS}}
            for name in ('fictional-first', 'fictional-second')]


class AssessmentQualityTests(unittest.TestCase):
    def evaluate(self, form, record=None, **kwargs):
        return quality.review_record(form, record or review_record(form), form_sha256=digest(form), **kwargs)

    def test_structure_and_arithmetic_do_not_rescore_answers(self):
        form = language_form()
        responses = response_record(form)
        responses['responses'][0]['response'] = 'An answer deliberately not interpreted by this code.'
        before = copy.deepcopy((form, responses))
        result = quality.inspect_form(form, responses)
        self.assertEqual(result['status'], 'structure_checked')
        self.assertEqual(result['recorded_score_arithmetic']['correct'], 12)
        self.assertFalse(result['semantic_answers_checked_by_program'])
        self.assertEqual((form, responses), before)

    def test_counts_coverage_and_duplicate_ids_rejected(self):
        form = language_form()
        form['items'][0]['id'] = form['items'][1]['id']
        form['items'][0]['construct'] = 'unplanned'
        errors = quality.inspect_form(form)['errors']
        self.assertTrue(any('duplicate' in e for e in errors))
        self.assertTrue(any('coverage' in e for e in errors))
        form['items'].pop()
        self.assertTrue(any('count' in e for e in quality.inspect_form(form)['errors']))

    def test_reading_source_functions_checked(self):
        form = reading_form()
        self.assertEqual(quality.inspect_form(form)['status'], 'structure_checked')
        form['sources'][0]['items'][0]['function'] = 'explicit_detail'
        self.assertTrue(any('functions' in e for e in quality.inspect_form(form)['errors']))

    def test_wrong_key_and_boolean_maximum_rejected(self):
        form = language_form()
        form['items'][0]['answer_key'] = 'Z'
        form['items'][1]['score_max'] = True
        self.assertEqual(quality.inspect_form(form)['status'], 'invalid')

    def test_response_duplicate_unknown_and_changed_maximum_rejected(self):
        form, response = language_form(), response_record(language_form())
        response['responses'][1]['item_id'] = response['responses'][0]['item_id']
        response['responses'][2]['item_id'] = 'outside-form'
        response['responses'][3]['max_score'] = 2
        errors = quality.inspect_form(form, response)['errors']
        self.assertTrue(any('duplicate' in e for e in errors))
        self.assertTrue(any('unknown' in e for e in errors))
        self.assertTrue(any('maximum' in e for e in errors))

    def test_missing_response_not_zero_and_not_complete(self):
        form, response = language_form(), response_record(language_form())
        response['responses'].pop()
        result = quality.inspect_form(form, response)
        self.assertEqual(result['status'], 'needs_review')
        self.assertIsNone(result['recorded_score_arithmetic'])

    def test_missing_recorded_score_remains_pending_without_rescoring(self):
        form = language_form()
        for missing in (None, 'absent'):
            with self.subTest(missing=missing):
                response = response_record(form)
                if missing == 'absent':
                    del response['responses'][0]['score']
                else:
                    response['responses'][0]['score'] = missing
                original = copy.deepcopy(response)
                result = self.evaluate(form, responses=response)
                self.assertEqual(result['status'], 'needs_review')
                self.assertIsNone(result['recorded_score_arithmetic'])
                self.assertTrue(any('recorded score is missing' in item for item in result['pending']))
                self.assertEqual(response, original)

    def test_objective_score_without_original_response_or_reference_is_pending(self):
        form = language_form()
        response = response_record(form)
        del response['responses'][0]['response']
        result = self.evaluate(form, responses=response)
        self.assertEqual(result['status'], 'needs_review')
        self.assertTrue(any('original response/evidence is missing' in item for item in result['pending']))
        response['responses'][0]['evidence_ref'] = 'fictional-explicit-zero-response'
        self.assertEqual(self.evaluate(form, responses=response)['status'], 'recorded_review_complete')

    def test_total_ratio_and_breakdown_corruption_detected(self):
        form, response = language_form(), response_record(language_form())
        response['score']['correct'] = 18
        response['score']['ratio'] = 0.7
        response['breakdown_by_stratum'] = {'easier': {'correct': 0, 'total': 0}}
        errors = quality.inspect_form(form, response)['errors']
        self.assertTrue(any('score.correct' in e for e in errors))
        self.assertTrue(any('ratio' in e for e in errors))
        self.assertTrue(any('categories' in e for e in errors))

    def test_rounded_ratio_accepted(self):
        form, response = language_form(), response_record(language_form())
        response['responses'][0]['score'] = 1
        response['score'] = {'correct': 13, 'total': 24, 'ratio': 0.5417}
        self.assertFalse(quality.inspect_form(form, response)['errors'])

    def test_quality_booleans_do_not_replace_review_evidence(self):
        form = language_form()
        form['qa'] = {'answers_checked': True, 'ambiguity_checked': True}
        record = review_record(form)
        record['item_reviews'] = []
        result = self.evaluate(form, record)
        self.assertEqual(result['status'], 'needs_review')
        self.assertEqual(result['summary']['unresolved_items'], 24)

    def test_recorded_review_complete_is_not_validation_claim(self):
        result = self.evaluate(language_form())
        self.assertEqual(result['status'], 'recorded_review_complete')
        self.assertEqual(len(result['limitations']), 3)
        self.assertFalse(result['originals_modified'])

    def test_unobserved_conditions_keep_review_pending(self):
        form = language_form()
        record = review_record(form)
        record['conditions_review']['status'] = 'unverified'
        self.assertEqual(self.evaluate(form, record)['status'], 'needs_review')

    def test_dispute_is_visible_without_mutating_original_score(self):
        form = language_form()
        record = review_record(form)
        record['item_reviews'][0]['scoring'] = 'disputed'
        result = self.evaluate(form, record, responses=response_record(form))
        self.assertEqual(result['summary']['scoring_disputes'], 1)
        self.assertEqual(result['status'], 'needs_review')
        self.assertEqual(result['recorded_score_arithmetic']['correct'], 12)

    def test_retrospective_cannot_claim_pre_response_review(self):
        form = language_form()
        record = review_record(form)
        record['reviewed_at'] = '2026-01-02T10:00:00+00:00'
        self.assertEqual(self.evaluate(form, record, responses=response_record(form))['status'], 'invalid')
        record['review_type'] = 'retrospective'
        self.assertEqual(self.evaluate(form, record)['status'], 'needs_review')

    def test_bad_time_hash_and_checkpoint_binding_rejected(self):
        form = language_form()
        record = review_record(form)
        record['reviewed_at'] = '2026-01-01T10:00:00'
        record['form']['file_sha256'] = '0' * 64
        record['checkpoint'] = {'revision': 1, 'learner_id': 'fictional', 'file_sha256': '1' * 64}
        errors = self.evaluate(form, record)['errors']
        self.assertTrue(any('timezone' in e for e in errors))
        self.assertTrue(any('form ID' in e for e in errors))
        self.assertTrue(any('checkpoint file' in e for e in errors))

    def test_listening_script_or_qa_flag_is_not_audio_verification(self):
        form = reading_form('listening')
        form['qa'] = {'actual_audio_verified': True}
        result = self.evaluate(form)
        self.assertEqual(result['status'], 'needs_review')
        self.assertTrue(any('actual audio' in e for e in result['pending']))

    def test_listening_actual_audio_record_and_conditions(self):
        form = reading_form('listening')
        record = review_record(form)
        record['audio_checks'] = [{'source_id': source['source_id'], 'audio_ref': 'fictional-audio',
                                   'reviewer_id': 'fictional-rater', 'evidence_ref': 'fictional-playback-check',
                                   'script_match': 'matched', 'playable': True, 'checked_at': record['reviewed_at']}
                                  for source in form['sources']]
        response = response_record(form)
        response['conditions'] = {'audio_delivered': True, 'transcript_exposed': False}
        self.assertEqual(self.evaluate(form, record, responses=response)['status'], 'recorded_review_complete')
        response['conditions']['transcript_exposed'] = True
        self.assertEqual(self.evaluate(form, record, responses=response)['status'], 'needs_review')

    def test_text_anchor_cannot_support_speaking_delivery(self):
        form = performance_form('speaking')
        record = review_record(form)
        record['performance_preparation'] = preparation(form)
        result = self.evaluate(form, record)
        self.assertTrue(any('text anchor' in e for e in result['pending']))
        self.assertEqual(result['status'], 'needs_review')

    def test_writing_rubric_anchors_and_disagreement_not_averaged(self):
        form = performance_form()
        record = review_record(form)
        record['performance_preparation'] = preparation(form)
        self.assertEqual(self.evaluate(form, record)['status'], 'recorded_review_complete')
        prep = record['performance_preparation'][0]
        prep['ratings'] = [{'rater_id': 'fictional-first', 'evidence_ref': 'fictional-first-report',
                            'rated_at': '2026-01-01T09:30:00+00:00',
                            'scores': {d: 3 for d in quality.DIMENSIONS}},
                           {'rater_id': 'fictional-second', 'evidence_ref': 'fictional-second-report',
                            'rated_at': '2026-01-01T09:45:00+00:00',
                            'scores': {d: 2 for d in quality.DIMENSIONS}}]
        prep['resolution'] = {'method': 'mean', 'evidence_ref': 'fictional-average'}
        result = self.evaluate(form, record)
        self.assertTrue(any('averaging' in e for e in result['pending']))
        prep['resolution'] = {'method': 'evidence_based_reconciliation', 'evidence_ref': 'fictional-reconciliation'}
        self.assertEqual(self.evaluate(form, record)['status'], 'recorded_review_complete')

    def test_performance_requires_original_response_and_actual_conditions(self):
        for domain in ('speaking', 'writing'):
            form = performance_form(domain)
            record = review_record(form)
            record.update(review_type='retrospective', reviewed_at='2026-01-02T10:00:00+00:00')
            record['performance_preparation'] = preparation(form)
            for prep in record['performance_preparation']:
                prep['ratings'] = ratings()
                if domain == 'speaking':
                    prep['anchors'][0].update(modality='audio', audio_ref='fictional-anchor-audio')
            response = performance_responses(form)

            def evaluate(value):
                checkpoint = {'learner_id': 'fictional', 'revision': 2,
                              'diagnostic': {'blocks': [value]}}
                record['checkpoint'] = {'learner_id': 'fictional', 'revision': 2,
                                        'file_sha256': digest(checkpoint)}
                return self.evaluate(form, record, responses=value, checkpoint=checkpoint,
                                     checkpoint_sha256=digest(checkpoint))

            self.assertEqual(evaluate(response)['status'], 'recorded_review_complete')
            for field in ('independent', 'unseen', 'within_allowed_conditions'):
                for value in (None, False):
                    with self.subTest(domain=domain, field=field, value=value):
                        changed = copy.deepcopy(response)
                        if value is None:
                            del changed[field]
                        else:
                            changed[field] = value
                        self.assertEqual(evaluate(changed)['status'], 'needs_review')
            for field, value in (('valid', False), ('exposed', True), ('evidence_ref', None)):
                with self.subTest(domain=domain, field=field):
                    changed = copy.deepcopy(response)
                    changed['performances'][0][field] = value
                    if field == 'evidence_ref':
                        del changed['performances'][0]['audio_ref']
                    result = evaluate(changed)
                    self.assertEqual(result['status'], 'needs_review')
            if domain == 'speaking':
                changed = copy.deepcopy(response)
                del changed['audio_observed']
                self.assertEqual(evaluate(changed)['status'], 'needs_review')

    def test_missing_or_future_modality_evidence_times_cannot_complete_review(self):
        form = reading_form('listening')
        record = review_record(form)
        record['audio_checks'] = [{'source_id': source['source_id'], 'audio_ref': 'fictional-audio',
                                   'reviewer_id': 'fictional-rater', 'evidence_ref': 'fictional-check',
                                   'script_match': 'matched', 'playable': True,
                                   'checked_at': record['reviewed_at']} for source in form['sources']]
        for changed_at, expected in ((None, 'needs_review'),
                                     ('2026-01-01T10:00:00', 'needs_review'),
                                     ('2026-01-01T13:00:00+00:00', 'invalid')):
            with self.subTest(audio_time=changed_at):
                changed = copy.deepcopy(record)
                changed['audio_checks'][0]['checked_at'] = changed_at
                self.assertEqual(self.evaluate(form, changed)['status'], expected)
        response = response_record(form)
        response['conditions'] = {'audio_delivered': True, 'transcript_exposed': False}
        record['audio_checks'][0]['checked_at'] = '2026-01-01T13:00:00+00:00'
        result = self.evaluate(form, record, responses=response)
        self.assertTrue(any('audio check follows' in error for error in result['errors']))

        form = performance_form()
        record = review_record(form)
        record['performance_preparation'] = preparation(form)
        for field in ('prepared_at', 'rated_at'):
            for changed_at, expected in ((None, 'needs_review'),
                                         ('2026-01-01T11:00:00+00:00', 'invalid')):
                with self.subTest(field=field, time=changed_at):
                    changed = copy.deepcopy(record)
                    prep = changed['performance_preparation'][0]
                    if field == 'prepared_at':
                        prep[field] = changed_at
                    else:
                        prep['ratings'] = ratings('2026-01-01T09:30:00+00:00')
                        prep['ratings'][0][field] = changed_at
                    self.assertEqual(self.evaluate(form, changed)['status'], expected)

    def test_rating_before_actual_response_is_invalid_and_late_preparation_is_pending(self):
        form = performance_form()
        response = performance_responses(form)
        checkpoint = {'learner_id': 'fictional', 'revision': 2,
                      'diagnostic': {'blocks': [response]}}
        record = review_record(form)
        record.update(review_type='retrospective', reviewed_at='2026-01-02T10:00:00+00:00')
        record['checkpoint'] = {'learner_id': 'fictional', 'revision': 2, 'file_sha256': digest(checkpoint)}
        record['performance_preparation'] = preparation(form)
        for prep in record['performance_preparation']:
            prep['ratings'] = ratings()
        record['performance_preparation'][0]['ratings'][0]['rated_at'] = '2026-01-01T11:00:00+00:00'
        result = self.evaluate(form, record, responses=response, checkpoint=checkpoint,
                               checkpoint_sha256=digest(checkpoint))
        self.assertEqual(result['status'], 'invalid')
        self.assertTrue(any('rating predates' in error for error in result['errors']))
        record['performance_preparation'][0]['ratings'] = ratings()
        record['performance_preparation'][0]['prepared_at'] = '2026-01-01T13:00:00+00:00'
        result = self.evaluate(form, record, responses=response, checkpoint=checkpoint,
                               checkpoint_sha256=digest(checkpoint))
        self.assertEqual(result['status'], 'needs_review')
        self.assertTrue(any('prepared after responses' in item for item in result['pending']))

    def test_explicit_response_must_match_selected_checkpoint_record(self):
        form = language_form()
        actual = response_record(form)
        alternate = copy.deepcopy(actual)
        alternate['responses'][0]['response'] = 'A different preserved answer.'
        record = review_record(form)
        record.update(review_type='retrospective', reviewed_at='2026-01-02T10:00:00+00:00')
        checkpoint = {'learner_id': 'fictional', 'revision': 2,
                      'diagnostic': {'blocks': [actual]}}
        record['checkpoint'] = {'learner_id': 'fictional', 'revision': 2, 'file_sha256': digest(checkpoint)}
        with tempfile.TemporaryDirectory() as directory:
            f, r, c, a = [Path(directory) / name for name in ('form.json', 'review.json', 'checkpoint.json', 'response.json')]
            for path, value in ((f, form), (r, record), (c, checkpoint), (a, alternate)):
                path.write_bytes(encoded(value))
            result = quality.review_files(f, r, c, a)
            self.assertEqual(result['status'], 'invalid')
            self.assertTrue(any('exactly match' in error for error in result['errors']))
            a.write_bytes(encoded(actual))
            self.assertEqual(quality.review_files(f, r, c, a)['status'], 'recorded_review_complete')
            checkpoint['diagnostic']['blocks'].append(alternate)
            record['checkpoint']['file_sha256'] = digest(checkpoint)
            c.write_bytes(encoded(checkpoint))
            r.write_bytes(encoded(record))
            self.assertEqual(quality.review_files(f, r, c, a)['status'], 'recorded_review_complete')
            with self.assertRaises(ValueError):
                quality.review_files(f, r, c)

    def test_invalid_response_shape_and_oversized_number_are_controlled(self):
        form = reading_form('listening')
        result = self.evaluate(form, responses=[])
        self.assertEqual(result['status'], 'invalid')
        form = language_form()
        form['items'][0]['score_max'] = 10 ** 1000
        self.assertEqual(quality.inspect_form(form)['status'], 'invalid')

    def test_strict_json_rejects_duplicate_keys_and_nonfinite_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.json'
            for raw in ('{"x":1,"x":2}', '{"x":NaN}'):
                path.write_text(raw)
                with self.assertRaises(ValueError):
                    quality.read_json(path)

    def test_report_context_binds_bytes_and_hides_private_evidence(self):
        form = language_form()
        checkpoint = {'learner_id': 'fictional-learner', 'revision': 2,
                      'diagnostic': {'blocks': [response_record(form)]}, 'assessments': []}
        record = review_record(form)
        record.update(review_type='retrospective', reviewed_at='2026-01-02T10:00:00+00:00')
        record['checkpoint'] = {'learner_id': checkpoint['learner_id'], 'revision': 2, 'file_sha256': digest(checkpoint)}
        with tempfile.TemporaryDirectory() as directory:
            f, r, c = [Path(directory) / name for name in ('form.json', 'review.json', 'checkpoint.json')]
            for path, value in ((f, form), (r, record), (c, checkpoint)):
                path.write_bytes(encoded(value))
            before = {path: path.read_bytes() for path in (f, r, c)}
            result = quality.report_context([r], [f], c)
            self.assertEqual(result['checkpoint_revision'], 2)
            self.assertEqual(result['reviews'][0]['items_reviewed'], 24)
            self.assertNotIn('private assessor', json.dumps(result))
            self.assertNotIn('evidence_refs', json.dumps(result))
            self.assertEqual(before, {path: path.read_bytes() for path in (f, r, c)})
            c.write_bytes(encoded(checkpoint) + b'\n')
            with self.assertRaises(ValueError):
                quality.report_context([r], [f], c)
            c.write_bytes(encoded(checkpoint))
            with self.assertRaises(ValueError):
                quality.report_context([r, r], [f, f], c)

    def test_response_form_hash_cannot_be_swapped_under_same_form_id(self):
        form = language_form()
        record = review_record(form)
        response = response_record(form)
        response['form_sha256'] = '0' * 64
        self.assertEqual(self.evaluate(form, record, responses=response)['status'], 'invalid')
        del response['form_sha256']
        response['verified_form_source'] = {'file_sha256': '1' * 64}
        self.assertEqual(self.evaluate(form, record, responses=response)['status'], 'invalid')
        del response['verified_form_source']
        result = self.evaluate(form, record, responses=response)
        self.assertEqual(result['status'], 'needs_review')
        self.assertTrue(any('hash is not recorded' in p for p in result['pending']))

    def test_undeclared_critical_check_is_visible_not_new_fact_evidence(self):
        form = language_form()
        response = response_record(form)
        response['responses'][0]['critical_fact_pass'] = True
        result = quality.inspect_form(form, response)
        self.assertEqual(result['status'], 'needs_review')
        self.assertTrue(any('not declared critical' in p for p in result['pending']))
        self.assertEqual(result['recorded_score_arithmetic']['correct'], 12)

    def test_backdated_retrospective_review_is_rejected(self):
        form = language_form()
        record = review_record(form)
        record['review_type'] = 'retrospective'
        result = self.evaluate(form, record, responses=response_record(form))
        self.assertEqual(result['status'], 'invalid')
        self.assertTrue(any('predates' in e for e in result['errors']))

    def test_malformed_form_structure_and_report_pairing_are_controlled(self):
        form = reading_form()
        form['sources'][0]['items'] = None
        self.assertEqual(quality.inspect_form(form)['status'], 'invalid')
        form['blueprint_id'] = []
        form['domain'] = []
        self.assertEqual(quality.inspect_form(form)['status'], 'invalid')
        for records, forms in (('a', ['b']), ([None], ['b']), (['a'], [])):
            with self.assertRaises(ValueError):
                quality.report_context(records, forms, 'unused')
        with tempfile.TemporaryDirectory() as directory:
            form = language_form()
            checkpoint = {'learner_id': 'fictional', 'revision': 2}
            record = review_record(form)
            record['form']['form_id'] = []
            f, r, c = [Path(directory) / name for name in ('form.json', 'review.json', 'checkpoint.json')]
            for path, value in ((f, form), (r, record), (c, checkpoint)):
                path.write_bytes(encoded(value))
            with self.assertRaises(ValueError):
                quality.report_context([r], [f], c)

    def test_cli_needs_review_is_zero_and_invalid_is_nonzero(self):
        with tempfile.TemporaryDirectory() as directory:
            form = language_form()
            f = Path(directory) / 'form.json'
            f.write_bytes(encoded(form))
            cmd = [sys.executable, str(SCRIPTS / 'assessment_quality.py'), 'inspect', '--form', str(f)]
            ok = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout)
            form['items'].pop()
            f.write_bytes(encoded(form))
            bad = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(json.loads(bad.stdout)['status'], 'invalid')


if __name__ == '__main__':
    unittest.main()

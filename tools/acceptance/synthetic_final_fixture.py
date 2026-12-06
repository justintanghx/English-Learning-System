"""Independent synthetic contracts and original evidence for final-applicability acceptance."""
import copy
import hashlib
from acceptance_core import active, canonical_hash, raw_hash, read, save


def observation(identity, goal_id='goal-original', at='2026-01-10T10:00:00Z', correct=5, status='reviewed'):
    return {'id': identity, 'goal_id': goal_id, 'atom_id': 'read-instruction', 'occurred_at': at,
        'valid': True, 'independent': True, 'unseen': True, 'review_status': status,
        'task_fingerprint': hashlib.sha256(identity.encode()).hexdigest(), 'context_id': 'context-' + identity,
        'evidence_ref': 'synthetic-original-' + identity + '.txt', 'correct': correct, 'total': 5,
        'checks': {'key_facts_correct': True, 'within_allowed_conditions': True},
        'original_response': 'I confirm the inspection starts at 09:30. Bring the approved drawing.'}


def assessment(root, identity, *, kind='final', goal_id='goal-original', at='2026-01-12T10:00:00Z',
               reading_correct=20, capstone=True, review_status='reviewed'):
    form = save(root / 'original-forms' / (identity + '.json'), {
        'id': 'form-' + identity, 'synthetic': True, 'instruction': 'Select and confirm the required action.',
        'items': [{'item_id': f'{domain}-{i}', 'prompt': f'{identity}: synthetic {domain} prompt {i + 1}',
                   'answer_key': 'confirm the stated action'}
                  for domain, n in (('language', 24), ('reading', 20)) for i in range(n)]})
    return {'id': identity, 'goal_id': goal_id, 'kind': kind, 'occurred_at': at,
        'form_id': 'form-' + identity, 'form_sha256': raw_hash(form), 'form_ref': form.name,
        'review_status': review_status, 'rater': {'id': 'synthetic-rater', 'rubric': '1.0'},
        'independent': True, 'unseen': True, 'within_allowed_conditions': True,
        'audio_delivered': False, 'audio_observed': False, 'transcript_exposed': False,
        'comparison_key': {'blueprint_id': '1.0.0',
            'level_by_skill': {'listening': 'target', 'speaking': 'target', 'reading': 'target', 'writing': 'target'},
            'task_domain': 'workplace-instructions', 'mode': 'independent', 'tool_conditions': 'none',
            'playback_conditions': 'not-applicable', 'rubric_version': '1.0', 'scoring_method': 'fixed'},
        'responses': [{'item_id': f'{domain}-{i}', 'domain': domain, 'score': int(domain != 'reading' or i < reading_correct),
            'max_score': 1, 'valid': True, 'evidence_ref': f'synthetic-answer-{identity}-{domain}-{i}',
            'original_response': f'First answer {identity}/{domain}/{i}: confirm the stated action.'}
            for domain, n in (('language', 24), ('reading', 20)) for i in range(n)],
        'performances': [], 'capstone_pass': capstone,
        'capstone_evidence_refs': ['synthetic-capstone-' + identity]}


def lesson_event(identity, lesson_id, at, *, status='completed', activities=None, minutes=10, plan_id='plan-original'):
    activities = activities if activities is not None else ['act-input', 'act-output']
    return {'id': identity, 'session_id': 'session-' + identity, 'plan_id': plan_id, 'lesson_id': lesson_id,
        'occurred_at': at, 'status': status, 'actual_minutes': minutes,
        'completed_activity_ids': activities, 'evidence_refs': ['synthetic-response-' + identity],
        'activity_evidence': {a: ['synthetic-response-' + identity + '-' + a] for a in activities},
        'completion_review': {'reviewer': 'synthetic-teacher', 'criteria_met': True,
            'rationale': 'Original response reviewed against the frozen completion rule.',
            'evidence_ref': 'synthetic-completion-review-' + identity},
        'resume_activity_id': None if status == 'completed' else 'act-output'}


def initial_state(h):
    blank = h.root / 'empty-synthetic-state.json'
    h.cli('learning_engine.py', 'init', '--out', blank, '--name', 'Synthetic final applicability learner', '--timezone', 'UTC')
    state = read(blank)
    state.update(learner_id='synthetic-final-applicability-learner', status='graduated',
                 updated_at='2026-01-12T10:10:00Z')
    state['profile'].update(session_minutes=15, weekly_minutes=75)
    goal = {'id': 'goal-original', 'title': 'Read and independently confirm workplace instructions',
        'frozen_at': '2026-01-01T09:00:00Z',
        'score_weights': {'listening': 0, 'speaking': 0, 'reading': 1, 'writing': 0},
        'required_assessment_domains': ['language', 'reading'],
        'atoms': [{'id': 'read-instruction', 'title': 'Identify and confirm an instruction', 'skill': 'reading',
            'weight': 1, 'critical': True, 'prerequisites': [],
            'criteria': {'kind': 'objective', 'min_items': 5, 'min_percent': 80,
                         'required_checks': ['key_facts_correct', 'within_allowed_conditions']}}],
        'stages': [{'id': 'stage-original', 'title': 'Instruction reading', 'atom_ids': ['read-instruction']}],
        'units': [{'id': 'unit-original', 'planned_minutes': 20}], 'remediation_limit': 2}
    goal['definition_sha256'] = canonical_hash(goal)
    lesson = {'id': 'lesson-one', 'unit_id': 'unit-original', 'order': 1,
        'title': 'Confirm a new instruction', 'outcome': 'Identify the actor, action and deadline accurately.',
        'language_targets': ['Imperatives', 'Dates and deadlines'], 'atom_ids': ['read-instruction'],
        'prerequisite_lesson_ids': [], 'budget': {'min_minutes': 8, 'likely_minutes': 10, 'max_minutes': 15},
        'content': [{'id': 'content-instruction', 'kind': 'worked_example', 'delivery_status': 'planned',
                     'description': 'An original instruction about an inspection with a distinct deadline.'}],
        'activities': [
            {'id': 'act-input', 'title': 'Explain the example', 'kind': 'input', 'required': True,
             'minutes': 4, 'content_ids': ['content-instruction'],
             'instructions': 'Read the example and state the actor, action and deadline.', 'evidence_required': True},
            {'id': 'act-output', 'title': 'Transfer independently', 'kind': 'output', 'required': True,
             'minutes': 6, 'content_ids': ['content-instruction'],
             'instructions': 'Read a new instruction and confirm all required facts.', 'evidence_required': True}],
        'completion': {'required_activity_ids': ['act-input', 'act-output'],
            'evidence_requirements': ['Original explanations and transfer response retained'],
            'rule': 'Complete both activities with teacher-reviewed original response evidence.'},
        'assessment': {'kind': 'practice', 'task': 'Confirm a new instruction',
            'conditions': 'Classroom practice; support is recorded and is not independent mastery evidence.'},
        'media_slots': []}
    second = copy.deepcopy(lesson)
    second.update(id='lesson-two', order=2, title='Confirm a changed deadline', prerequisite_lesson_ids=['lesson-one'])
    plan = {'schema_version': '1.0', 'id': 'plan-original', 'learner_id': state['learner_id'],
        'goal_id': goal['id'], 'goal_definition_sha256': goal['definition_sha256'], 'title': 'Synthetic reading course',
        'accepted_at': '2026-01-01T09:01:00Z', 'acceptance_ref': 'synthetic-original-acceptance',
        'frozen_at': '2026-01-01T09:02:00Z', 'stages': copy.deepcopy(goal['stages']),
        'units': [{'id': 'unit-original', 'stage_id': 'stage-original', 'title': 'Instruction tasks',
                   'outcome': 'Confirm actions and changed deadlines independently.'}], 'lessons': [lesson, second]}
    plan['definition_sha256'] = canonical_hash(plan)
    state.update(goal_versions=[goal], active_goal_id=goal['id'], curriculum_plans=[plan], active_curriculum_id=plan['id'],
        lesson_events=[lesson_event('learning-one', 'lesson-one', '2026-01-03T10:00:00Z'),
                       lesson_event('learning-two', 'lesson-two', '2026-01-04T10:00:00Z')],
        observations=[observation('observation-first', at='2026-01-02T10:00:00Z'),
                      observation('observation-delayed', at='2026-01-10T10:00:00Z')],
        assessments=[assessment(h.root, 'baseline-original', kind='baseline', at='2026-01-01T10:00:00Z', reading_correct=14),
                     assessment(h.root, 'final-original')],
        sessions=[{'id': 'session-original', 'goal_id': goal['id'], 'status': 'completed',
                   'actual_minutes': 20, 'completed_unit_ids': ['unit-original'],
                   'original_note': 'Synthetic actual learning time: twenty minutes.'}],
        next_actions=['Keep previously demonstrated reading skills active with new materials.'],
        private_extension={'original_text': 'Synthetic original retained verbatim.', 'recording_ref': None})
    source = save(h.root / 'initial-synthetic-state.json', state)
    h.cli('learning_engine.py', 'validate', source)
    return source


def restructure(state, identity, at, *, include_final=True, final_source='goal-original'):
    goal, plan = copy.deepcopy(active(state, 'goal')), copy.deepcopy(active(state, 'plan'))
    for key in ('definition_sha256', 'frozen_at', 'accepted_at', 'acceptance_ref'):
        goal.pop(key, None)
    for key in ('definition_sha256', 'frozen_at', 'accepted_at', 'acceptance_ref', 'supersedes_plan_id', 'change', 'teaching_budget'):
        plan.pop(key, None)
    goal['id'], plan['id'] = 'goal-' + identity, 'plan-' + identity
    goal['stages'] = [{'id': 'stage-' + identity, 'title': 'Reorganized instruction reading',
                        'atom_ids': [a['id'] for a in goal['atoms']]}]
    goal['units'] = [{'id': 'unit-' + identity + '-one', 'planned_minutes': 10},
                     {'id': 'unit-' + identity + '-two', 'planned_minutes': 10}]
    plan['stages'] = copy.deepcopy(goal['stages'])
    plan['units'] = [{'id': u['id'], 'stage_id': goal['stages'][0]['id'], 'title': 'Reorganized reading unit',
                      'outcome': 'Independently confirm instructions.'} for u in goal['units']]
    for lesson, unit in zip(plan['lessons'], goal['units']):
        lesson['unit_id'] = unit['id']
    mappings = []
    for atom in goal['atoms']:
        # Select the complete original observation history; do not manufacture a copied observation.
        evidence = [o['id'] for o in state['observations'] if o['goal_id'] == final_source and o['atom_id'] == atom['id']]
        if state['active_goal_id'] != final_source:
            mappings.append({'from_goal_id': state['active_goal_id'], 'from_atom_id': atom['id'], 'to_atom_id': None,
                'status': 'out_of_scope', 'reason': 'The semantic target is explicitly linked to the reviewed original source.', 'evidence_ids': []})
        mappings.append({'from_goal_id': final_source, 'from_atom_id': atom['id'], 'to_atom_id': atom['id'],
            'status': 'retained', 'reason': 'Original task, context and conditions remain unchanged.', 'evidence_ids': evidence,
            'review': {'reviewer': 'synthetic-teacher', 'reviewed_at': at, 'evidence_ref': 'synthetic-observation-review-' + identity,
                       'context_matches': True, 'conditions_match': True}})
    result = {'id': 'proposal-' + identity, 'occurred_at': at, 'request_ref': 'synthetic-request-' + identity,
        'reason': 'Synthetic learner directly requests a stage and unit reorganization with unchanged capability standards.',
        'change_kind': 'curriculum_restructure', 'proposed_goal': goal, 'proposed_curriculum': plan,
        'lesson_mapping': {l['id']: l['id'] for l in active(state, 'plan')['lessons']}, 'mappings': mappings,
        'constraints': {'session_minutes': 15, 'weekly_minutes': 75}}
    if include_final:
        final = next(a for a in state['assessments'] if a['id'] == 'final-original')
        result['final_applicability'] = {'source_goal_id': final_source, 'assessment_id': final['id'],
            'assessment_sha256': canonical_hash(final), 'comparison_key_sha256': canonical_hash(final['comparison_key']),
            'review': {'reviewer': 'synthetic-teacher', 'reviewed_at': at, 'evidence_ref': 'synthetic-final-review-' + identity,
                       'scope_matches': True, 'conditions_match': True}}
    return result

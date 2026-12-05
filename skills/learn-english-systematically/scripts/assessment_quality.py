#!/usr/bin/env python3
"""Inspect frozen forms and evidence-bound quality reviews without changing history.

Checks recorded structure, arithmetic and provenance, not actual independent
performance, semantic correctness or psychometric validity.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

SCHEMA = 'english-assessment-quality/1'
DIMENSIONS = {'task', 'delivery', 'organization', 'language'}
LIMITATIONS = [
    '程序核对文件绑定、记录完整性与已记录分数的算术；不独立认证题目语义或实际作答条件。',
    '事后审查不等于考前审核，不覆盖原试卷、原回答或原成绩。',
    '本卷成绩、目标任务证据与外部等级分别解释；本系统未建立经验证的 CEFR 分数换算。',
]


def text(value):
    return isinstance(value, str) and bool(value.strip())


def numeric(value, minimum=0, maximum=None):
    try:
        return (type(value) in (int, float) and math.isfinite(value)
                and value >= minimum and (maximum is None or value <= maximum))
    except OverflowError:
        return False


def sha256(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def timestamp(value):
    if not text(value):
        raise ValueError('timestamp must include a timezone')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('timestamp must include a timezone')
    return parsed


def _pairs(rows):
    result = {}
    for key, value in rows:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def read_json(path):
    raw = Path(path).read_bytes()
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('non-finite JSON number')))
    if not isinstance(value, dict):
        raise ValueError('JSON root must be an object')
    return value, hashlib.sha256(raw).hexdigest()


def _issue(errors, condition, message):
    if not condition:
        errors.append(message)


def _rows(value, label, errors):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        errors.append(label + ' must be an object array')
        return []
    return value


def form_items(form, errors):
    """Normalize shallow copies, preserving every original byte on disk."""
    domain = form.get('domain')
    if domain == 'language':
        domain = 'language_support'
    items, sources = [], []
    if domain in ('reading', 'listening'):
        sources = _rows(form.get('sources'), 'sources', errors)
        for source in sources:
            source_id = source.get('source_id')
            _issue(errors, text(source_id), 'source requires source_id')
            if domain == 'reading':
                _issue(errors, text(source.get('text')), 'reading source requires text')
            for item in _rows(source.get('items'), 'source.items', errors):
                row = dict(item)
                row['source_id'] = source_id
                row['stratum'] = source.get('stratum')
                items.append(row)
        ids = [source.get('source_id') for source in sources if text(source.get('source_id'))]
        _issue(errors, len(ids) == len(set(ids)), 'duplicate source_id')
    elif domain == 'language_support':
        items = [dict(row) for row in _rows(form.get('items'), 'items', errors)]
    elif domain in ('speaking', 'writing'):
        items = [dict(row) for row in _rows(form.get('tasks'), 'tasks', errors)]
    else:
        errors.append('unsupported form domain')
    for item in items:
        item['item_id'] = item.get('id', item.get('task_id'))
    return domain, items, sources


def inspect_form(form, responses=None):
    """Check the frozen blueprint and recorded arithmetic, not semantic answers."""
    errors, pending = [], []
    if not isinstance(form, dict):
        return {'status': 'invalid', 'errors': ['form must be an object'], 'pending': []}
    _issue(errors, text(form.get('form_id')), 'form_id is required')
    domain, items, sources = form_items(form, errors)
    ids = [item.get('item_id') for item in items]
    _issue(errors, bool(items), 'form must contain items/tasks')
    _issue(errors, all(text(value) for value in ids), 'every item/task requires an ID')
    valid_ids = [value for value in ids if text(value)]
    _issue(errors, len(valid_ids) == len(set(valid_ids)), 'duplicate item/task ID')
    blueprint = json.loads((Path(__file__).parent.parent / 'assets/assessment-blueprint.json').read_text(encoding='utf-8'))
    blueprint_id = form.get('blueprint_id')
    section = {'baseline-v1': 'baseline', 'final-v1': 'baseline', 'stage-v1': 'stage'}.get(blueprint_id) if text(blueprint_id) else None
    spec = blueprint.get(section, {}).get('components', {}).get(domain) if section and text(domain) else None
    if spec is None:
        pending.append('blueprint not supported for automatic count comparison')
    else:
        _issue(errors, len(items) == spec.get('items', spec.get('tasks')), 'item/task count differs from blueprint')
        if 'sources' in spec:
            _issue(errors, len(sources) == spec['sources'], 'source count differs from blueprint')
            _issue(errors, all(isinstance(s.get('items'), list) and len(s['items']) == spec['items_per_source'] for s in sources), 'items per source differ from blueprint')
        if 'coverage' in spec:
            actual = Counter(item.get('construct') for item in items if text(item.get('construct')))
            _issue(errors, dict(actual) == spec['coverage'], 'construct coverage differs from blueprint')
        if 'difficulty_strata' in spec:
            actual = Counter(item.get('stratum') for item in items if text(item.get('stratum')))
            _issue(errors, dict(actual) == spec['difficulty_strata'], 'item strata differ from blueprint')
        if 'source_difficulty_strata' in spec:
            actual = Counter(source.get('stratum') for source in sources if text(source.get('stratum')))
            _issue(errors, dict(actual) == spec['source_difficulty_strata'], 'source strata differ from blueprint')
        if 'functions' in spec:
            for source in sources:
                actual = Counter(item.get('function', item.get('construct')) for item in (source['items'] if isinstance(source.get('items'), list) else []) if isinstance(item, dict) and text(item.get('function', item.get('construct'))))
                _issue(errors, actual == Counter(spec['functions']), 'functions per source differ from blueprint')
    objective = domain in ('language_support', 'reading', 'listening')
    for item in items:
        ident = str(item.get('item_id'))
        if objective:
            _issue(errors, text(item.get('stem')), ident + ': missing stem')
            _issue(errors, numeric(item.get('score_max'), 0.000001), ident + ': invalid score_max')
            if item.get('type') == 'multiple_choice':
                options = item.get('options')
                _issue(errors, isinstance(options, dict) and len(options) >= 2 and all(text(v) for v in options.values()), ident + ': invalid options')
                _issue(errors, isinstance(options, dict) and text(item.get('answer_key')) and item['answer_key'] in options, ident + ': key is not an option')
            elif not text(item.get('answer_key')) and not (isinstance(item.get('accepted_meanings'), list) and item['accepted_meanings'] and all(text(v) for v in item['accepted_meanings'])):
                errors.append(ident + ': missing short-answer key/accepted meanings')
        else:
            dims = item.get('required_dimensions', [])
            if not isinstance(dims, list) or any(not text(d) for d in dims) or set(dims) != DIMENSIONS:
                pending.append(ident + ': four canonical rubric dimensions need definition')
            if not text(item.get('learner_prompt', item.get('prompt'))):
                errors.append(ident + ': missing task prompt')
    arithmetic = _response_arithmetic(form, domain, items, responses, errors, pending) if responses is not None else None
    return {'status': 'invalid' if errors else ('needs_review' if pending else 'structure_checked'),
            'form_id': form.get('form_id'), 'domain': domain, 'items_total': len(items),
            'errors': errors, 'pending': pending, 'recorded_score_arithmetic': arithmetic,
            'semantic_answers_checked_by_program': False}


def _response_arithmetic(form, domain, items, responses, errors, pending):
    if not isinstance(responses, dict):
        errors.append('response record must be an object')
        return None
    _issue(errors, responses.get('form_id') == form.get('form_id'), 'response form_id differs')
    if domain in ('speaking', 'writing'):
        conditions = responses.get('conditions', responses)
        for field in ('independent', 'unseen', 'within_allowed_conditions'):
            if (not isinstance(conditions, dict) or conditions.get(field) is not True
                    or (field in responses and responses[field] is not True)):
                pending.append('performance administration condition is missing/unverified: ' + field)
        rows = _rows(responses.get('performances', []), 'performances', errors)
        expected_ids = {item['item_id'] for item in items if text(item.get('item_id'))}
        seen = set()
        for row in rows:
            ident = row.get('task_id')
            if not text(ident) or ident not in expected_ids:
                errors.append('performance references unknown/missing task ID')
                continue
            if ident in seen:
                errors.append('duplicate performance task ID')
            seen.add(ident)
            if row.get('valid') is not True or row.get('exposed') is True:
                pending.append(ident + ': invalid/exposed/unverified performance condition')
            evidence_fields = ('response', 'response_text', 'evidence_ref', 'audio_ref') if domain == 'speaking' else ('response', 'response_text', 'evidence_ref')
            if not any(text(row.get(field)) for field in evidence_fields):
                pending.append(ident + ': original performance response/evidence is missing')
            dims = row.get('dimensions', {})
            if not isinstance(dims, dict) or set(dims) != DIMENSIONS:
                errors.append('performance requires four dimension keys')
                continue
            if any(value is None for value in dims.values()):
                pending.append('performance has missing dimension evidence; do not replace by zero')
            if any(value is not None and not numeric(value, 0, 4) for value in dims.values()):
                errors.append('performance dimension out of range')
            if domain == 'speaking' and dims.get('delivery') is not None:
                if not text(row.get('audio_ref', responses.get('audio_ref'))) or responses.get('audio_observed') is not True:
                    pending.append('speaking delivery score lacks recorded observable audio evidence')
        if seen != expected_ids:
            pending.append('performance response set is incomplete')
        return None
    rows = _rows(responses.get('responses'), 'responses', errors)
    by_id = {item.get('item_id'): item for item in items if text(item.get('item_id'))}
    seen, complete = set(), True
    for row in rows:
        ident = row.get('item_id')
        if not text(ident) or ident not in by_id:
            errors.append('response references an unknown/missing item ID')
            continue
        if ident in seen:
            errors.append('duplicate response item ID')
        seen.add(ident)
        maximum = by_id[ident].get('score_max')
        _issue(errors, numeric(row.get('max_score'), 0.000001) and row['max_score'] == maximum, ident + ': response maximum differs from frozen form')
        if row.get('score') is None:
            complete = False
            pending.append(ident + ': recorded score is missing; do not replace by zero')
        elif not numeric(row.get('score'), 0, maximum if numeric(maximum) else 0):
            errors.append(ident + ': invalid response score')
        if not any(text(row.get(field)) for field in ('response', 'response_text', 'evidence_ref')):
            pending.append(ident + ': original response/evidence is missing')
        if row.get('valid') is not True or row.get('exposed') is True:
            pending.append(ident + ': invalid/exposed/unverified response condition')
        if by_id[ident].get('critical_fact') is True and type(row.get('critical_fact_pass')) is not bool:
            pending.append(ident + ': critical fact result is missing')
        if by_id[ident].get('critical_fact') is not True and 'critical_fact_pass' in row:
            pending.append(ident + ': response marks a fact not declared critical in the frozen form')
    if seen != set(by_id):
        pending.append('response set is incomplete; missing items must not become zero')
        complete = False
    if not complete or errors:
        return None
    numerator = sum(row['score'] for row in rows)
    denominator = sum(item['score_max'] for item in items)
    declared = responses.get('score')
    if isinstance(declared, dict):
        for field, computed in (('correct', numerator), ('total', denominator)):
            _issue(errors, numeric(declared.get(field)) and math.isclose(declared[field], computed, abs_tol=1e-9), 'declared score.' + field + ' differs from recorded item arithmetic')
        if 'ratio' in declared:
            _issue(errors, numeric(declared['ratio'], 0, 1) and math.isclose(declared['ratio'], numerator / denominator, abs_tol=0.000051), 'declared ratio differs from recorded item arithmetic')
    for field, attribute in (('breakdown_by_construct', 'construct'), ('breakdown_by_function', 'function'), ('breakdown_by_stratum', 'stratum')):
        if field not in responses:
            continue
        totals = {}
        for row in rows:
            category = by_id[row['item_id']].get(attribute)
            if not text(category):
                errors.append(field + ': missing form category')
                continue
            group = totals.setdefault(category, {'correct': 0, 'total': 0})
            group['correct'] += row['score']
            group['total'] += row['max_score']
        observed = responses[field]
        if not isinstance(observed, dict) or set(observed) != set(totals):
            errors.append(field + ': categories differ from frozen form')
        else:
            for category, expected in totals.items():
                actual = observed[category]
                if not isinstance(actual, dict) or any(not numeric(actual.get(k)) or not math.isclose(actual[k], v, abs_tol=1e-9) for k, v in expected.items()):
                    errors.append(field + ': arithmetic differs for ' + category)
    return {'correct': numerator, 'total': denominator, 'ratio': numerator / denominator,
            'meaning': 'sum_of_original_recorded_scores_not_rescoring'}


def _checkpoint_candidates(checkpoint, form_id):
    diagnostic = checkpoint.get('diagnostic', {})
    candidates = []
    for rows in (diagnostic.get('blocks', []) if isinstance(diagnostic, dict) else [], checkpoint.get('assessments', [])):
        if isinstance(rows, list):
            candidates.extend(row for row in rows if isinstance(row, dict) and row.get('form_id') == form_id)
    return candidates


def checkpoint_responses(checkpoint, form_id):
    candidates = _checkpoint_candidates(checkpoint, form_id)
    if len(candidates) > 1:
        raise ValueError('multiple checkpoint records for form; provide explicit response record')
    return candidates[0] if candidates else None


def review_files(form_path, record_path, checkpoint_path=None, responses_path=None):
    form, form_sha = read_json(form_path)
    record, _ = read_json(record_path)
    checkpoint, checkpoint_sha = read_json(checkpoint_path) if checkpoint_path else (None, None)
    responses = read_json(responses_path)[0] if responses_path else (checkpoint_responses(checkpoint, form.get('form_id')) if checkpoint is not None else None)
    return review_record(form, record, form_sha256=form_sha, checkpoint=checkpoint,
                         checkpoint_sha256=checkpoint_sha, responses=responses)


def review_record(form, record, *, form_sha256, checkpoint=None, checkpoint_sha256=None, responses=None):
    inspected = inspect_form(form, responses)
    errors, pending = list(inspected['errors']), list(inspected['pending'])
    if not isinstance(record, dict):
        raise ValueError('review record must be an object')
    _issue(errors, record.get('schema') == SCHEMA, 'unsupported review schema')
    _issue(errors, sha256(form_sha256), 'invalid supplied form byte hash')
    _issue(errors, text(record.get('review_id')), 'review_id is required')
    review_type = record.get('review_type')
    _issue(errors, review_type in ('pre_administration', 'retrospective'), 'invalid review_type')
    reviewed = None
    try:
        reviewed = timestamp(record.get('reviewed_at'))
    except (ValueError, TypeError):
        errors.append('reviewed_at must be timezone-aware')
    reviewer = record.get('reviewer', {})
    _issue(errors, isinstance(reviewer, dict) and text(reviewer.get('id')) and reviewer.get('kind') in ('ai', 'human'), 'reviewer identity/kind is required')
    if isinstance(reviewer, dict) and reviewer.get('kind') == 'ai':
        _issue(errors, text(reviewer.get('model')), 'AI reviewer requires model identity')
    bound = record.get('form', {})
    _issue(errors, isinstance(bound, dict) and bound.get('form_id') == form.get('form_id') and bound.get('file_sha256') == form_sha256, 'review form ID/original-byte hash differs')
    bound_checkpoint = record.get('checkpoint')
    if bound_checkpoint is not None:
        _issue(errors, isinstance(checkpoint, dict) and isinstance(bound_checkpoint, dict), 'bound checkpoint file is required')
        if isinstance(checkpoint, dict) and isinstance(bound_checkpoint, dict):
            _issue(errors, sha256(checkpoint_sha256) and text(checkpoint.get('learner_id')) and type(checkpoint.get('revision')) is int and checkpoint['revision'] >= 0 and type(bound_checkpoint.get('revision')) is int and bound_checkpoint.get('revision') == checkpoint.get('revision') and bound_checkpoint.get('learner_id') == checkpoint.get('learner_id') and bound_checkpoint.get('file_sha256') == checkpoint_sha256, 'review checkpoint identity/revision/original-byte hash differs')
    if checkpoint is not None and responses is not None:
        matches = [row for row in _checkpoint_candidates(checkpoint, form.get('form_id')) if row == responses] if isinstance(checkpoint, dict) else []
        _issue(errors, len(matches) == 1, 'selected response must exactly match one original checkpoint record')
    if review_type == 'retrospective':
        if bound_checkpoint is None:
            pending.append('retrospective review lacks checkpoint binding')
        if responses is None:
            pending.append('retrospective response evidence is unavailable')
    responded = None
    if responses is not None:
        if isinstance(responses, dict):
            hashes = []
            if 'form_sha256' in responses:
                hashes.append(responses['form_sha256'])
            source = responses.get('verified_form_source')
            if isinstance(source, dict) and 'file_sha256' in source:
                hashes.append(source['file_sha256'])
            if not hashes:
                pending.append('original response form hash is not recorded')
            elif any(value != form_sha256 for value in hashes):
                errors.append('response form original-byte hash differs from reviewed form')
            try:
                responded = timestamp(responses.get('occurred_at'))
                if reviewed and review_type == 'pre_administration' and reviewed > responded:
                    errors.append('review after recorded responses cannot be pre_administration')
                if reviewed and review_type == 'retrospective' and reviewed < responded:
                    errors.append('retrospective review predates recorded responses')
            except (ValueError, TypeError):
                pending.append('response time unavailable; review chronology cannot be checked')
    conditions = record.get('conditions_review', {})
    if not isinstance(conditions, dict) or conditions.get('status') != 'checked' or not text(conditions.get('basis')):
        pending.append('actual conditions remain unverified or need review')
    limitations = record.get('limitations')
    _issue(errors, isinstance(limitations, list) and bool(limitations) and all(text(value) for value in limitations), 'record explicit review limitations')
    _, items, sources = form_items(form, [])
    ids = {item.get('item_id') for item in items if text(item.get('item_id'))}
    reviews = _rows(record.get('item_reviews', []), 'item_reviews', errors)
    seen, unresolved, disputes = set(), set(), set()
    for row in reviews:
        ident = row.get('item_id')
        if not text(ident) or ident not in ids:
            errors.append('review references an unknown/missing item ID')
            continue
        if ident in seen:
            errors.append('duplicate item review')
        seen.add(ident)
        decision, scoring = row.get('decision'), row.get('scoring')
        _issue(errors, decision in ('supported', 'needs_review', 'defective', 'unverified'), ident + ': invalid review decision')
        _issue(errors, scoring in ('supported', 'disputed', 'not_reviewed', 'not_applicable'), ident + ': invalid scoring review')
        refs = row.get('evidence_refs')
        sufficient = text(row.get('basis')) and isinstance(refs, list) and bool(refs) and all(text(ref) for ref in refs)
        if not sufficient or decision != 'supported' or row.get('ambiguity') != 'checked':
            unresolved.add(ident)
        if responses is not None and scoring in ('not_reviewed', 'not_applicable'):
            unresolved.add(ident)
        if scoring == 'disputed':
            disputes.add(ident)
            unresolved.add(ident)
        if decision in ('defective', 'needs_review') and not text(row.get('next_action')):
            pending.append(ident + ': unresolved finding requires a next action')
    unresolved.update(ids - seen)
    if unresolved:
        pending.append('item interpretation/scoring has unresolved or missing review evidence')
    _modality_checks(inspected.get('domain'), items, sources, record, responses, pending, errors,
                     reviewed=reviewed, responded=responded)
    status = 'invalid' if errors else ('needs_review' if pending else 'recorded_review_complete')
    return {'schema': 'english-assessment-quality-result/1', 'status': status,
            'errors': errors, 'pending': pending, 'recorded_score_arithmetic': inspected.get('recorded_score_arithmetic'),
            'summary': {'form_id': form.get('form_id'), 'domain': inspected.get('domain'),
                        'review_type': review_type, 'reviewed_at': record.get('reviewed_at'), 'status': status,
                        'items_reviewed': len(seen), 'items_total': len(items),
                        'unresolved_items': len(unresolved), 'scoring_disputes': len(disputes)},
            'limitations': list(LIMITATIONS), 'originals_modified': False}


def _evidence_time(value, label, reviewed, pending, errors):
    try:
        moment = timestamp(value)
    except (ValueError, TypeError):
        pending.append(label + ': evidence time missing or not timezone-aware')
        return None
    if reviewed and moment > reviewed:
        errors.append(label + ': evidence time is later than the review')
    return moment


def _modality_checks(domain, items, sources, record, responses, pending, errors, *, reviewed=None, responded=None):
    if domain == 'listening':
        checks = _rows(record.get('audio_checks', []), 'audio_checks', errors)
        checked_ids = [row.get('source_id') for row in checks if text(row.get('source_id'))]
        if len(checked_ids) != len(set(checked_ids)):
            errors.append('duplicate audio source check')
        for source in sources:
            matches = [row for row in checks if row.get('source_id') == source.get('source_id')]
            row = matches[0] if len(matches) == 1 else {}
            if not (text(row.get('audio_ref')) and text(row.get('reviewer_id')) and text(row.get('evidence_ref'))
                    and row.get('script_match') == 'matched' and row.get('playable') is True):
                pending.append(str(source.get('source_id')) + ': actual audio/playability/script verification missing')
            checked = _evidence_time(row.get('checked_at'), str(source.get('source_id')) + ': audio verification', reviewed, pending, errors)
            if checked and responded and record.get('review_type') == 'pre_administration' and checked > responded:
                errors.append(str(source.get('source_id')) + ': pre-administration audio check follows recorded responses')
        if isinstance(responses, dict):
            conditions = responses.get('conditions', responses)
            if not isinstance(conditions, dict) or conditions.get('audio_delivered') is not True or conditions.get('transcript_exposed') is not False:
                pending.append('listening administration audio/transcript conditions not verified')
    if domain not in ('speaking', 'writing'):
        return
    prepared = _rows(record.get('performance_preparation', []), 'performance_preparation', errors)
    ids = [row.get('task_id') for row in prepared if text(row.get('task_id'))]
    _issue(errors, len(ids) == len(set(ids)), 'duplicate performance preparation')
    for item in items:
        ident = item.get('item_id')
        matches = [row for row in prepared if row.get('task_id') == ident]
        row = matches[0] if len(matches) == 1 else {}
        prepared_at = _evidence_time(row.get('prepared_at'), str(ident) + ': rubric/anchor preparation', reviewed, pending, errors)
        if prepared_at and responded and prepared_at > responded:
            if record.get('review_type') == 'pre_administration':
                errors.append(str(ident) + ': pre-administration preparation follows recorded responses')
            else:
                pending.append(str(ident) + ': rubric/anchors were prepared after responses; not pre-administration evidence')
        descriptors = row.get('dimension_descriptors', {})
        if not isinstance(descriptors, dict) or set(descriptors) != DIMENSIONS or not all(text(v) for v in descriptors.values()) or not text(row.get('rubric_ref')):
            pending.append(str(ident) + ': task-relative four-dimension rubric evidence missing')
        anchors = row.get('anchors', [])
        supported = set()
        if not isinstance(anchors, list):
            errors.append('anchors must be an array')
            anchors = []
        for anchor in anchors:
            if not isinstance(anchor, dict) or not text(anchor.get('source_ref')) or anchor.get('source_kind') not in ('authored_illustration', 'published_reference', 'consented_real_work'):
                pending.append(str(ident) + ': anchor provenance missing')
                continue
            dimensions = anchor.get('supported_dimensions', [])
            if not isinstance(dimensions, list) or any(not text(d) or d not in DIMENSIONS for d in dimensions):
                errors.append('anchor dimensions are invalid')
                continue
            if domain == 'speaking' and 'delivery' in dimensions and (anchor.get('modality') != 'audio' or not text(anchor.get('audio_ref'))):
                pending.append(str(ident) + ': text anchor cannot verify acoustic delivery')
                dimensions = [d for d in dimensions if d != 'delivery']
            supported.update(dimensions)
        if supported != DIMENSIONS:
            pending.append(str(ident) + ': applicable scoring anchors incomplete')
        plan = row.get('review_plan', {})
        if not isinstance(plan, dict) or plan.get('second_pass') is not True or plan.get('disagreement_policy') != 'reconcile_or_new_task':
            pending.append(str(ident) + ': second review/disagreement handling not specified')
        ratings = row.get('ratings', [])
        if not isinstance(ratings, list) or any(not isinstance(r, dict) for r in ratings):
            errors.append('ratings must be an object array')
            ratings = []
        if responses is not None and len(ratings) < 2:
            pending.append(str(ident) + ': recorded second rating evidence is missing')
        if len(ratings) >= 2:
            first, second = ratings[:2]
            for rating in ratings:
                rated_at = _evidence_time(rating.get('rated_at'), str(ident) + ': performance rating', reviewed, pending, errors)
                if rated_at and responded and rated_at < responded:
                    errors.append(str(ident) + ': performance rating predates recorded responses')
            valid_ratings = all(text(r.get('rater_id')) and text(r.get('evidence_ref'))
                                and isinstance(r.get('scores'), dict) and set(r['scores']) == DIMENSIONS
                                and all(numeric(r['scores'][d], 0, 4) for d in DIMENSIONS)
                                for r in (first, second))
            if not valid_ratings:
                pending.append(str(ident) + ': complete rating identities, scores and evidence are required')
            else:
                if row.get('review_kind') == 'independent_blind_review' and (
                        first['rater_id'] == second['rater_id'] or second.get('blind_to_first_score') is not True):
                    errors.append(str(ident) + ': independent blind review metadata is inconsistent')
                one, two = first['scores'], second['scores']
                disputed = any(abs(one[d] - two[d]) > 1 or (one[d] >= 3) != (two[d] >= 3) for d in DIMENSIONS)
                resolution = row.get('resolution', {})
                if disputed and (not isinstance(resolution, dict) or resolution.get('method') not in ('evidence_based_reconciliation', 'fresh_comparable_task') or not text(resolution.get('evidence_ref'))):
                    pending.append(str(ident) + ': rating disagreement cannot be resolved by averaging')


def report_context(record_paths, form_paths, checkpoint_path):
    """Return only dashboard-safe summaries bound to the exact checkpoint bytes."""
    if not isinstance(record_paths, (list, tuple)) or not isinstance(form_paths, (list, tuple)):
        raise ValueError('quality review/form paths must be lists')
    if any(not isinstance(path, (str, Path)) for path in (*record_paths, *form_paths)):
        raise ValueError('quality review/form path is invalid')
    if not record_paths or len(record_paths) != len(form_paths):
        raise ValueError('provide one unique frozen form for each quality review')
    try:
        checkpoint, checkpoint_sha = read_json(checkpoint_path)
    except (TypeError, OSError) as exc:
        raise ValueError('invalid checkpoint path') from exc
    if not text(checkpoint.get('learner_id')) or type(checkpoint.get('revision')) is not int or checkpoint['revision'] < 0:
        raise ValueError('invalid checkpoint identity/revision')
    forms = {}
    for path in form_paths:
        form, checksum = read_json(path)
        ident = form.get('form_id')
        if not text(ident) or ident in forms:
            raise ValueError('missing/duplicate quality form ID')
        forms[ident] = (form, checksum)
    summaries, seen = [], set()
    for path in record_paths:
        record, _ = read_json(path)
        ident = record.get('form', {}).get('form_id') if isinstance(record.get('form'), dict) else None
        if not text(ident) or ident not in forms or ident in seen:
            raise ValueError('missing/duplicate quality review form binding')
        seen.add(ident)
        if record.get('review_type') == 'retrospective' and not isinstance(record.get('checkpoint'), dict):
            raise ValueError('retrospective report requires checkpoint binding')
        form, checksum = forms[ident]
        result = review_record(form, record, form_sha256=checksum, checkpoint=checkpoint,
                               checkpoint_sha256=checkpoint_sha,
                               responses=checkpoint_responses(checkpoint, ident))
        if result['errors']:
            raise ValueError('invalid quality review: ' + '; '.join(result['errors']))
        summaries.append(result['summary'])
    return {'checkpoint_revision': checkpoint.get('revision'), 'reviews': summaries,
            'limitations': list(LIMITATIONS)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    inspect = sub.add_parser('inspect')
    inspect.add_argument('--form', required=True)
    inspect.add_argument('--responses')
    review = sub.add_parser('review')
    review.add_argument('--form', required=True)
    review.add_argument('--record', required=True)
    review.add_argument('--checkpoint')
    review.add_argument('--responses')
    args = parser.parse_args()
    try:
        if args.command == 'inspect':
            form, checksum = read_json(args.form)
            result = inspect_form(form, read_json(args.responses)[0] if args.responses else None)
            result['form_sha256'] = checksum
        else:
            result = review_files(args.form, args.record, args.checkpoint, args.responses)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        result = {'status': 'invalid', 'errors': [str(exc)], 'originals_modified': False}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 2 if result['status'] == 'invalid' else 0


if __name__ == '__main__':
    raise SystemExit(main())

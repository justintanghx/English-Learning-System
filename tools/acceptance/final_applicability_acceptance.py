#!/usr/bin/env python3
"""Rebuilt final-assessment applicability acceptance using real CLIs and archive restore.

The historical scratch harness was lost. This is a newly authored independent
suite, not an assertion of byte-identical reproduction of that earlier suite.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import traceback

from acceptance_core import Harness, active, canonical_hash, raw_hash, read, save
from synthetic_final_fixture import assessment, initial_state, observation, restructure


def rejected_variant(h, source, name, change):
    spec = restructure(read(source), name, '2026-01-15T09:00:00Z')
    change(spec)
    return h.propose(source, spec, 'negative-' + name, reject=True)


def revoke(h, source, name, kind, *, revision_id=None, assessment_id=None):
    spec = {'id': 'revocation-' + name, 'occurred_at': '2026-01-17T09:00:00Z', 'kind': kind,
        'reason': 'Synthetic teacher withdraws the applicability decision after a documented review.',
        'reviewer': 'synthetic-independent-reviewer', 'evidence_ref': 'synthetic-review-withdrawal-' + name}
    if revision_id is not None:
        spec['revision_id'] = revision_id
    if assessment_id is not None:
        spec['assessment_id'] = assessment_id
    spec_path = save(h.root / name / 'revocation-spec.json', spec)
    delta = h.root / name / 'revocation-event.json'
    h.cli('goal_management.py', 'revoke-final', '--state', source, '--spec', spec_path,
          '--base-sha256', raw_hash(source), '--out', delta)
    return h.archive(source, delta, name + '-saved')


def check_no_score_copy(h, m, label):
    h.check(label + ': no copied baseline score', m['baseline_score'], None)
    h.check(label + ': no copied current composite score', m['current_score'], None)
    h.check(label + ': no manufactured score gain', m['score_change'], None)
    h.check(label + ': no fabricated comparable assessment pair', m['comparison_valid'], False)


def run(h):
    initial_path = initial_state(h)
    initial = read(initial_path)
    initial_form_bytes = {p.name: p.read_bytes() for p in (h.root / 'original-forms').glob('*.json')}
    m, c, _, _ = h.inspect(initial_path, '00-initial')
    h.check('Initial synthetic baseline', m['baseline_score'], 70.0)
    h.check('Initial synthetic final score', m['current_score'], 100.0)
    h.check('Initial original goal meets graduation conditions', m['graduation_ready'], True)
    h.check('Initial actual learning minutes', c['actual_minutes'], 20)

    # A concrete proposal remains a proposal, even though a complete final review is attached.
    proposed_spec = restructure(initial, 'organized', '2026-01-15T09:00:00Z')
    pending = h.propose(initial_path, proposed_spec, '01-proposal-only')
    ps = read(pending)
    for key in ('active_goal_id', 'active_curriculum_id', 'status', 'goal_versions', 'curriculum_plans', 'profile'):
        h.check('Proposal alone does not activate ' + key, ps[key], initial[key])
    h.check('Proposal alone has no accepted revisions', ps.get('goal_revisions', []), [])
    h.preserve(pending, initial, 'Proposal only')
    pm, _, pg, _ = h.inspect(pending, '01-proposal-only')
    h.check('Original goal remains current after proposal', pm['goal_id'], initial['active_goal_id'])
    h.check('Exactly one pending proposal', pg['pending_proposal_count'], 1)

    accepted = h.accept(pending, 'organized', '2026-01-15T09:05:00Z')
    state = read(accepted)
    am, ac, _, report = h.inspect(accepted, '02-accepted-restructure')
    h.preserve(accepted, initial, 'Accepted structure reorganization')
    h.check('Reviewed compatible final supports new-goal graduation', am['graduation_ready'], True)
    h.check('Graduation explicitly marks reused evidence', am['graduation_assessment_reused'], True)
    source = am['graduation_assessment_source']
    h.check('Graduation names original final evidence', 'final-original' in json.dumps(source), True)
    h.check('Graduation names original source goal', 'goal-original' in json.dumps(source), True)
    h.check('Report exposes the original final identity', 'final-original' in report.read_text(), True)
    h.check('No new assessment record was created', len(state['assessments']), 2)
    h.check('No new learning event was created', len(state['lesson_events']), 2)
    h.check('Actual time remains twenty minutes', ac['actual_minutes'], 20)
    h.check('Capability mastery remains complete', am['mastery_pct'], 100.0)
    h.check('Accepted reference is immutable proposal data', state['goal_revisions'][-1]['final_applicability'],
            ps['goal_proposals'][-1]['final_applicability'])
    check_no_score_copy(h, am, 'Accepted structure reorganization')

    # Equivalent structure without the explicit final review cannot silently inherit graduation.
    no_ref = restructure(initial, 'without-final-reference', '2026-01-15T09:00:00Z', include_final=False)
    no_ref_state = h.accept(h.propose(initial_path, no_ref, '03-no-final-reference'),
                            'without-final-reference', '2026-01-15T09:05:00Z')
    nm, _, _, _ = h.inspect(no_ref_state, '03-no-final-reference')
    h.check('No implicit final inheritance', nm['graduation_ready'], False)
    h.check('No implicit evidence reuse marker', nm['graduation_assessment_reused'], False)
    check_no_score_copy(h, nm, 'No explicit final reference')

    # Positive stable-order boundary within assessments: an earlier array entry at the same instant
    # must not supersede the later original passing final. Preserve actual existing form bytes/hash.
    tied = copy.deepcopy(initial)
    earlier_failed_final = copy.deepcopy(initial['assessments'][0])
    earlier_failed_final.update(id='earlier-ineligible-final-at-same-time', kind='final',
        occurred_at=initial['assessments'][-1]['occurred_at'], capstone_pass=False)
    tied['assessments'].insert(1, earlier_failed_final)
    tied_path = save(h.root / 'alternative-synthetic-fixtures' / 'earlier-same-time-ineligible-final.json', tied)
    h.cli('learning_engine.py', 'validate', tied_path)
    tm, _, _, _ = h.inspect(tied_path, 'same-time-earlier-final-source')
    h.check('Native goal keeps later array-position passing final eligible', tm['graduation_ready'], True)
    h.check('Native passing final score stays the original one hundred', tm['current_score'], 100.0)
    h.check('Earlier tied ineligible final preserves actual different-form hash',
            earlier_failed_final['form_sha256'], raw_hash(h.root / 'original-forms' / 'baseline-original.json'))
    h.check('Original passing final bytes remain unchanged in the tied fixture', tied['assessments'][-1], initial['assessments'][-1])
    tied_spec = restructure(tied, 'same-time-earlier-final', '2026-01-15T09:00:00Z')
    tied_accepted = h.accept(h.propose(tied_path, tied_spec, 'same-time-earlier-final-proposal'),
                             'same-time-earlier-final', '2026-01-15T09:05:00Z')
    tam, tac, _, _ = h.inspect(tied_accepted, 'same-time-earlier-final-accepted')
    h.check('Earlier tied failed final does not wrongly supersede the reviewed source', tam['graduation_ready'], True)
    h.check('Later original passing final is explicitly reused', tam['graduation_assessment_reused'], True)
    h.check('Stable-order positive case retains all twenty original minutes', tac['actual_minutes'], 20)
    h.preserve(tied_accepted, tied, 'Earlier tied ineligible final positive case')
    check_no_score_copy(h, tam, 'Earlier tied ineligible final positive case')

    # Review, kind and raw-record bindings are independently necessary.
    rejected_variant(h, initial_path, 'missing-review', lambda s: s['final_applicability'].pop('review'))
    rejected_variant(h, initial_path, 'wrong-assessment-digest',
                     lambda s: s['final_applicability'].update(assessment_sha256='f' * 64))
    rejected_variant(h, initial_path, 'wrong-comparison-digest',
                     lambda s: s['final_applicability'].update(comparison_key_sha256='e' * 64))
    rejected_variant(h, initial_path, 'conditions-not-confirmed',
                     lambda s: s['final_applicability']['review'].update(conditions_match=False))
    rejected_variant(h, initial_path, 'review-before-original-final',
                     lambda s: s['final_applicability']['review'].update(reviewed_at='2026-01-11T09:00:00Z'))
    def use_baseline(spec):
        baseline = initial['assessments'][0]
        spec['final_applicability'].update(assessment_id=baseline['id'], assessment_sha256=canonical_hash(baseline),
            comparison_key_sha256=canonical_hash(baseline['comparison_key']))
    rejected_variant(h, initial_path, 'baseline-is-not-a-final', use_baseline)

    def changed_standard(spec):
        spec['change_kind'] = 'goal_revision'
        spec['proposed_goal']['atoms'][0]['criteria']['min_percent'] = 100
        spec['mappings'][0].update(status='partial', evidence_ids=[], next_check='Check the higher independent accuracy standard.')
        spec['mappings'][0].pop('review', None)
    rejected_variant(h, initial_path, 'higher-standard', changed_standard)
    def changed_modality(spec):
        changed_standard(spec)
        spec['proposed_goal']['atoms'][0]['skill'] = 'listening'
        spec['proposed_goal']['score_weights'] = {'listening': 1, 'speaking': 0, 'reading': 0, 'writing': 0}
        spec['proposed_goal']['required_assessment_domains'] = ['language', 'listening']
    rejected_variant(h, initial_path, 'different-modality', changed_modality)
    def changed_scope(spec):
        spec['change_kind'] = 'goal_revision'
        spec['proposed_goal']['required_assessment_domains'] = ['language', 'reading', 'writing']
    rejected_variant(h, initial_path, 'expanded-assessment-scope', changed_scope)

    # Alternative synthetic fixtures contain an inadequate original final, rather than editing a saved real assessment.
    for label, mutate in (
        ('incomplete-final', lambda a: a['responses'].pop()),
        ('disputed-final', lambda a: a.update(review_status='disputed')),
        ('nonindependent-final', lambda a: a.update(independent=False)),
        ('failed-capstone', lambda a: a.update(capstone_pass=False)),
        ('missing-comparison-key', lambda a: a.update(comparison_key={})),
    ):
        variant = copy.deepcopy(initial)
        mutate(variant['assessments'][-1])
        variant_path = save(h.root / 'alternative-synthetic-fixtures' / (label + '.json'), variant)
        spec = restructure(variant, label, '2026-01-15T09:00:00Z')
        h.propose(variant_path, spec, 'negative-' + label, reject=True)

    # New learning facts stale the exact proposal. Time passing alone is not automatic withdrawal.
    stale = h.append(pending, '04-learning-after-proposal', '2026-01-15T09:02:00Z', {'sessions': [{
        'id': 'synthetic-later-session', 'goal_id': initial['active_goal_id'], 'status': 'completed',
        'actual_minutes': 5, 'completed_unit_ids': [], 'original_note': 'A real synthetic follow-up interaction.'}]})
    h.accept(stale, 'stale-rejected', '2026-01-15T09:06:00Z', reject=True, reason_fragment='stale')
    sm, _, sg, _ = h.inspect(stale, '04-stale-proposal')
    h.check('Later facts leave original goal current', sm['goal_id'], initial['active_goal_id'])
    h.check('Later facts label proposal stale', sg['proposals'][-1]['status'], 'stale')
    late = h.accept(pending, 'same-facts-later-date', '2026-10-15T09:05:00Z')
    lm, _, _, _ = h.inspect(late, '05-no-arbitrary-expiry')
    h.check('Time alone does not fabricate final expiry', lm['graduation_ready'], True)

    # A later valid failure or unresolved dispute must defeat a previously accepted final reference.
    for label, goal_id, correct, review in (
        ('current-goal-failure', state['active_goal_id'], 1, 'reviewed'),
        ('current-goal-dispute', state['active_goal_id'], 5, 'disputed'),
        ('source-goal-later-failure', 'goal-original', 1, 'reviewed'),
        ('source-goal-failure-at-final-time', 'goal-original', 1, 'reviewed'),
    ):
        # The failure is appended after acceptance, but its actual occurrence is exactly the source final's instant.
        observed_at = '2026-01-12T10:00:00Z' if label == 'source-goal-failure-at-final-time' else '2026-01-16T10:00:00Z'
        changed = h.append(accepted, label, '2026-01-16T10:00:00Z', {'observations': [
            observation('observation-' + label, goal_id=goal_id, at=observed_at, correct=correct, status=review)]})
        cm, cc, _, _ = h.inspect(changed, label)
        h.check(label + ': graduation blocked by later evidence', cm['graduation_ready'], False)
        h.check(label + ': accepted reference history retained', read(changed)['goal_revisions'], state['goal_revisions'])
        h.check(label + ': original assessments unchanged', read(changed)['assessments'], initial['assessments'])
        h.check(label + ': no invented learning minutes', cc['actual_minutes'], 20)

    for label, goal_id, review_status in (
        ('current-goal-failed-final', state['active_goal_id'], 'reviewed'),
        ('source-goal-failed-final', 'goal-original', 'reviewed'),
        ('source-goal-disputed-final', 'goal-original', 'disputed'),
    ):
        later = assessment(h.root, 'later-' + label, goal_id=goal_id, at='2026-01-16T11:00:00Z',
                           reading_correct=10, capstone=False, review_status=review_status)
        changed = h.append(accepted, label, later['occurred_at'], {'assessments': [later]})
        cm, _, _, _ = h.inspect(changed, label)
        h.check(label + ': no fallback to the old successful final', cm['graduation_ready'], False)
        h.check(label + ': original assessment prefix remains intact', read(changed)['assessments'][:2], initial['assessments'])

    # Withdraw only an accepted reference, then withdraw its source assessment in an independent branch.
    revoked = revoke(h, accepted, '06-revoke-reference', 'revoke_reference', revision_id=state['goal_revisions'][-1]['id'])
    rm, _, _, _ = h.inspect(revoked, '06-revoked-reference')
    h.check('Revoked reference no longer supports graduation', rm['graduation_ready'], False)
    h.preserve(revoked, initial, 'Reference revocation')
    withdrawn = revoke(h, accepted, '07-withdraw-source', 'withdraw_source', assessment_id='final-original')
    wm, _, _, _ = h.inspect(withdrawn, '07-withdrawn-source')
    h.check('Withdrawn source no longer supports graduation', wm['graduation_ready'], False)
    h.preserve(withdrawn, initial, 'Source withdrawal')
    retry = restructure(read(withdrawn), 'withdrawn-cannot-be-reused', '2026-01-18T09:00:00Z')
    h.propose(withdrawn, retry, 'negative-withdrawn-source-reuse', reject=True)

    # Change capability standards, then restore the earlier direction. Rollback alone has no final credit.
    pivot = restructure(state, 'higher-standard-pivot', '2026-01-18T09:00:00Z', include_final=False)
    changed_standard(pivot)
    pivot['mappings'] = [{'from_atom_id': 'read-instruction', 'to_atom_id': 'read-instruction',
        'status': 'partial', 'reason': 'The learner chose a stricter independent accuracy requirement.',
        'evidence_ids': [], 'next_check': 'Collect new independent evidence at the higher standard.'}]
    pivot_state = h.accept(h.propose(accepted, pivot, '08-higher-standard-pivot'),
                           'higher-standard-pivot', '2026-01-18T09:05:00Z')
    vm, _, _, _ = h.inspect(pivot_state, '08-pivot-no-graduation')
    h.check('Changed standard cannot inherit graduation', vm['graduation_ready'], False)
    back = restructure(read(pivot_state), 'return-earlier-direction', '2026-01-19T09:00:00Z', include_final=False)
    back['change_kind'] = 'rollback'
    back['rollback_of_goal_id'] = state['active_goal_id']
    back['proposed_goal'] = {k: copy.deepcopy(v) for k, v in active(state, 'goal').items()
                              if k not in ('definition_sha256', 'frozen_at', 'accepted_at', 'acceptance_ref')}
    back['proposed_goal']['id'] = 'goal-return-earlier-direction'
    back['proposed_curriculum'] = {k: copy.deepcopy(v) for k, v in active(state, 'plan').items()
                                    if k not in ('definition_sha256', 'frozen_at', 'accepted_at', 'acceptance_ref',
                                                 'supersedes_plan_id', 'change', 'teaching_budget')}
    back['proposed_curriculum']['id'] = 'plan-return-earlier-direction'
    back_state = h.accept(h.propose(pivot_state, back, '09-rollback'),
                          'return-earlier-direction', '2026-01-19T09:05:00Z')
    bm, _, _, _ = h.inspect(back_state, '09-rollback-no-implicit-final')
    h.check('Rollback restores reviewed ability evidence', bm['mastery_pct'], 100.0)
    h.check('Rollback does not silently inherit final graduation credit', bm['graduation_ready'], False)
    h.preserve(back_state, initial, 'Restored earlier direction')
    final_reorg = restructure(read(back_state), 'reorganize-restored-direction', '2026-01-20T09:00:00Z')
    returned = h.accept(h.propose(back_state, final_reorg, '10-reviewed-restored-direction'),
                        'reorganize-restored-direction', '2026-01-20T09:05:00Z')
    fm, fc, _, _ = h.inspect(returned, '10-restored-direction-reviewed-final')
    h.check('Fresh compatible review can reference the original final after rollback', fm['graduation_ready'], True)
    check_no_score_copy(h, fm, 'Restored direction plus explicit final review')
    h.preserve(returned, initial, 'Restored direction plus final review')
    h.check('All goal successors retain actual time exactly once', fc['actual_minutes'], 20)

    for name, original_bytes in initial_form_bytes.items():
        h.check('Original frozen form byte preservation: ' + name, (h.root / 'original-forms' / name).read_bytes(), original_bytes)
    h.check('All archived original assessments remain under their original goal',
            {a['goal_id'] for a in read(returned)['assessments']}, {'goal-original'})
    return returned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', default=str(Path(__file__).resolve().parents[2]))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    folder = root / ('run-' + str(len(list(root.glob('run-*'))) + 1).zfill(2))
    h = Harness(args.repository, folder)
    try:
        if not (h.scripts / 'goal_management.py').is_file():
            raise RuntimeError('Goal implementation is not restored yet; no acceptance was executed.')
        result = run(h)
        save(folder / 'last-state-location.json', {'path': str(result)})
    except Exception as exc:
        h.findings.append({'label': 'Acceptance interrupted', 'error': str(exc), 'traceback': traceback.format_exc()})
    success = h.finish()
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())

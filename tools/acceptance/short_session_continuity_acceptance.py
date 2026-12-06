#!/usr/bin/env python3
"""Independent public-CLI continuity: a 30-minute lesson delivered in 15-minute sessions.

Newly authored synthetic acceptance; no repository test helper is imported.
No functionality commands run on import. Run only after the source is frozen.
"""
import argparse
import copy
import json
from pathlib import Path
import traceback

from acceptance_core import Harness, canonical_hash, raw_hash, read, save
from synthetic_final_fixture import initial_state


def synthetic_thirty_minute_course(h):
    # The common independently authored fixture provides full original forms and score records.
    # Construct this scenario's starting synthetic checkpoint before any tested state transition.
    template = read(initial_state(h))
    state = copy.deepcopy(template)
    state.update(status='learning', lesson_events=[], sessions=[])
    state['profile'].update(session_minutes=30, weekly_minutes=150)
    state['next_actions'] = ['Start the instruction example, then confirm a new instruction independently.']
    goal = state['goal_versions'][0]
    goal['units'][0]['planned_minutes'] = 30
    goal.pop('definition_sha256')
    goal['definition_sha256'] = canonical_hash(goal)
    plan = state['curriculum_plans'][0]
    plan['goal_definition_sha256'] = goal['definition_sha256']
    plan['title'] = 'Synthetic thirty-minute logical lesson'
    lesson = plan['lessons'][0]
    lesson['title'] = 'A thirty-minute instruction lesson'
    lesson['budget'] = {'min_minutes': 25, 'likely_minutes': 30, 'max_minutes': 40}
    lesson['activities'][0].update(id='act-video', title='Observe the original instruction example', minutes=4)
    lesson['activities'][1].update(id='act-output', title='Confirm a new instruction independently', minutes=6)
    lesson['activities'].append({
        'id': 'act-practice', 'title': 'Guided retrieval and transfer practice', 'kind': 'practice',
        'required': True, 'minutes': 20, 'splittable': True, 'content_ids': ['content-instruction'],
        'instructions': 'Retrieve the target language and practise varied instructions across short sessions.',
        'evidence_required': True})
    lesson['completion'] = {
        'required_activity_ids': ['act-video', 'act-output', 'act-practice'],
        'evidence_requirements': ['Original explanation, independent response and varied practice retained'],
        'rule': 'Complete the three activities and retain reviewed original responses.'}
    plan['lessons'] = [lesson]
    plan.pop('definition_sha256')
    plan['definition_sha256'] = canonical_hash(plan)
    path = save(h.root / 'thirty-minute-starting-checkpoint.json', state)
    h.cli('learning_engine.py', 'validate', path)
    return path


def schedule(h, source, label, at, cap):
    spec = save(h.root / label / 'schedule-spec.json', {
        'id': 'forecast-' + label, 'occurred_at': at,
        'request_ref': 'synthetic-time-request-' + label,
        'session_minutes': cap, 'weekly_minutes': 150})
    delta = h.root / label / 'schedule-event.json'
    h.cli('adaptive_learning.py', 'schedule', '--state', source, '--spec', spec,
          '--base-sha256', raw_hash(source), '--out', delta)
    return h.archive(source, delta, label + '-saved')


def actual_activity_event(identity, at, activity_id, minutes, next_activity_id):
    return {
        'id': identity, 'session_id': 'session-' + identity, 'plan_id': 'plan-original',
        'lesson_id': 'lesson-one', 'occurred_at': at, 'status': 'paused', 'actual_minutes': minutes,
        'completed_activity_ids': [activity_id], 'evidence_refs': ['synthetic-original-' + identity],
        'activity_evidence': {activity_id: ['synthetic-original-' + identity + '-' + activity_id]},
        'completion_review': {'reviewer': 'synthetic-teacher', 'criteria_met': True,
            'rationale': 'The named completed activity was reviewed; the whole lesson remains unfinished.',
            'evidence_ref': 'synthetic-activity-review-' + identity},
        'resume_activity_id': next_activity_id,
        'original_response': 'The inspection begins at 09:30. I will bring the approved drawing.'}


def append_activity(h, source, label, event):
    session = {'id': event['session_id'], 'goal_id': read(source)['active_goal_id'],
        'status': 'paused', 'actual_minutes': event['actual_minutes'], 'completed_unit_ids': [],
        'original_note': 'The same real synthetic session is indexed here; do not double-count its lesson event.'}
    return h.append(source, label, event['occurred_at'], {'lesson_events': [event], 'sessions': [session]})


def invariant_learning_facts(h, source, original, label):
    state = read(source)
    for key in ('active_goal_id', 'active_curriculum_id', 'goal_versions', 'curriculum_plans',
                'observations', 'assessments', 'baseline_at', 'private_extension'):
        h.check(label + ': preserves ' + key, state[key], original[key])


def run(h):
    initial_path = synthetic_thirty_minute_course(h)
    original = read(initial_path)
    original_forms = {p.name: p.read_bytes() for p in (h.root / 'original-forms').glob('*.json')}
    initial_m, initial_c, _, _ = h.inspect(initial_path, '00-thirty-minute-course')
    h.check('Original logical lesson budget is thirty minutes', initial_c['planned_minutes']['likely_minutes'], 30)
    h.check('Original lesson is not complete', initial_c['completed_lessons'], 0)
    h.check('No time recorded before the actual activity', initial_c['actual_minutes'], 0)
    h.check('Existing baseline score before rescheduling', initial_m['baseline_score'], 70.0)
    h.check('Existing current score before rescheduling', initial_m['current_score'], 100.0)

    old_schedule = schedule(h, initial_path, '01-original-thirty-minute-schedule', '2026-01-13T08:00:00Z', 30)
    old_forecast = read(old_schedule)['planning_forecasts'][-1]
    h.check('Original forecast fits one thirty-minute session', [s['minutes'] for s in old_forecast['sessions']], [30])

    # Save an actual four-minute activity, retain the exact act-output cursor, then restore and read back.
    first_event = actual_activity_event('activity-video-original', '2026-01-13T09:00:00Z', 'act-video', 4, 'act-output')
    half = append_activity(h, old_schedule, '02-save-four-minute-half-lesson', first_event)
    hm, hc, _, _ = h.inspect(half, '02-restored-half-lesson')
    h.check('Restored lesson remains paused', hc['lessons'][0]['status'], 'paused')
    h.check('Restored completed activity is precisely act-video', hc['lessons'][0]['completed_activity_ids'], ['act-video'])
    h.check('Restored activity cursor is act-output', hc['next_lesson']['resume_activity_id'], 'act-output')
    h.check('Half-lesson real time counted once despite its session index', hc['actual_minutes'], 4)
    h.check('Four-minute half lesson leaves twenty-six planned minutes', hc['remaining_minutes']['likely_minutes'], 26)
    h.check('Partial work does not complete a logical lesson', hc['completed_lessons'], 0)
    invariant_learning_facts(h, half, original, 'Half-lesson restore')

    # An explicit preference changes delivery to fifteen-minute sessions, preserving the thirty-minute contract.
    shorter = schedule(h, half, '03-future-fifteen-minute-schedule', '2026-01-13T09:05:00Z', 15)
    shortened = read(shorter)
    forecast = shortened['planning_forecasts'][-1]
    blocks = [b for s in forecast['sessions'] for b in s['blocks']]
    h.check('New session preference is fifteen minutes', shortened['profile']['session_minutes'], 15)
    h.check('Known weekly budget is retained', shortened['profile']['weekly_minutes'], 150)
    h.check('Old forecast snapshot remains immutable', shortened['planning_forecasts'][0], old_forecast)
    h.check('Every future session respects fifteen minutes', all(s['minutes'] <= 15 for s in forecast['sessions']), True)
    h.check('Future sessions cover exactly the unfinished twenty-six minutes', forecast['scheduled_minutes'], 26)
    h.check('Next forecast block resumes act-output', blocks[0]['activity_id'], 'act-output')
    h.check('Completed act-video is not scheduled again', any(b['activity_id'] == 'act-video' for b in blocks), False)
    h.check('No logical lesson is duplicated by splitting sessions', {b['lesson_id'] for b in blocks}, {'lesson-one'})
    invariant_learning_facts(h, shorter, original, 'Fifteen-minute schedule')
    h.check('Scheduling preserves the original actual lesson event', shortened['lesson_events'], [first_event])
    h.check('Scheduling preserves the completed activity evidence', shortened['lesson_events'][0]['activity_evidence'], first_event['activity_evidence'])

    # Resume only the next unfinished activity. This is a new six-minute fact, not a replay of the first four.
    output_event = actual_activity_event('activity-output-followup', '2026-01-14T09:00:00Z', 'act-output', 6, 'act-practice')
    resumed = append_activity(h, shorter, '04-continue-next-unfinished-activity', output_event)
    rm, rc, _, first_report = h.inspect(resumed, '04-resumed-and-restored')
    h.check('Actual total is four plus six, without double counting', rc['actual_minutes'], 10)
    h.check('Old video event is retained exactly', read(resumed)['lesson_events'][0], first_event)
    h.check('Only two real lesson events exist', len(read(resumed)['lesson_events']), 2)
    h.check('Activity completion is the union of two distinct real outputs',
            sorted(rc['lessons'][0]['completed_activity_ids']), ['act-output', 'act-video'])
    h.check('Next cursor advances to the still-unfinished practice activity', rc['next_lesson']['resume_activity_id'], 'act-practice')
    h.check('Logical lesson remains unfinished', rc['completed_lessons'], 0)
    h.check('Remaining work is the twenty-minute practice', rc['remaining_minutes']['likely_minutes'], 20)
    h.check('Original video evidence stays attached once', rc['lessons'][0]['activity_evidence']['act-video'],
            first_event['activity_evidence']['act-video'])
    h.check('New output evidence belongs only to its actual new activity', rc['lessons'][0]['activity_evidence']['act-output'],
            output_event['activity_evidence']['act-output'])
    stale = json.loads(h.cli('adaptive_learning.py', 'metrics', '--state', resumed).stdout)
    h.check('New learning makes the earlier forecast need refresh', stale['status'], 'needs_refresh')
    h.check('Report displays the actual next practice activity', 'Guided retrieval and transfer practice' in first_report.read_text(), True)
    invariant_learning_facts(h, resumed, original, 'Resumed next activity')

    final_path = schedule(h, resumed, '05-refreshed-fifteen-minute-schedule', '2026-01-14T09:05:00Z', 15)
    fm, fc, _, report = h.inspect(final_path, '05-final-report')
    final_state = read(final_path)
    refreshed = final_state['planning_forecasts'][-1]
    fresh_blocks = [b for s in refreshed['sessions'] for b in s['blocks']]
    h.check('Refreshed forecast schedules only remaining practice', {b['activity_id'] for b in fresh_blocks}, {'act-practice'})
    h.check('Refreshed forecast schedules twenty minutes', refreshed['scheduled_minutes'], 20)
    h.check('Refreshed sessions are fifteen minutes and five minutes', [s['minutes'] for s in refreshed['sessions']], [15, 5])
    h.check('Forecast refresh adds no actual learning minutes', fc['actual_minutes'], 10)
    h.check('Final report retains the real activity breakpoint', fc['next_lesson']['resume_activity_id'], 'act-practice')
    h.check('Final lesson denominator remains one logical lesson', fc['total_lessons'], 1)
    h.check('Final frozen lesson budget remains thirty minutes', fc['planned_minutes']['likely_minutes'], 30)
    h.check('Final baseline remains exactly seventy', fm['baseline_score'], 70.0)
    h.check('Final current score remains exactly one hundred', fm['current_score'], 100.0)
    h.check('Rescheduling creates no assessment records', len(final_state['assessments']), 2)
    h.check('Rescheduling creates no mastery observations', final_state['observations'], original['observations'])
    h.check('Final report gives actual total ten minutes', '全档案课程累计 10 分钟' in report.read_text(), True)
    invariant_learning_facts(h, final_path, original, 'Final refreshed report')
    for name, original_bytes in original_forms.items():
        h.check('Original form bytes preserved: ' + name, (h.root / 'original-forms' / name).read_bytes(), original_bytes)
    save(h.root / 'scenario-result.json', {
        'original_logical_lesson_minutes': 30, 'new_session_minutes': 15,
        'saved_half_lesson_minutes': hc['actual_minutes'], 'saved_resume_activity_id': hc['next_lesson']['resume_activity_id'],
        'continued_activity_minutes': output_event['actual_minutes'], 'final_actual_minutes': fc['actual_minutes'],
        'remaining_planned_minutes': fc['remaining_minutes']['likely_minutes'],
        'final_baseline_score': fm['baseline_score'], 'final_current_score': fm['current_score'],
        'logical_lesson_completed': fc['completed_lessons'], 'local_save_status': final_state['sync']['status']})
    return final_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', default=str(Path(__file__).resolve().parents[2]))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    folder = root / ('session-run-' + str(len(list(root.glob('session-run-*'))) + 1).zfill(2))
    h = Harness(args.repository, folder, suite='rebuilt_short_session_continuity_acceptance')
    try:
        result = run(h)
        save(folder / 'last-state-location.json', {'path': str(result)})
    except Exception as exc:
        h.findings.append({'label': 'Acceptance interrupted', 'error': str(exc), 'traceback': traceback.format_exc()})
    return 0 if h.finish() else 1


if __name__ == '__main__':
    raise SystemExit(main())

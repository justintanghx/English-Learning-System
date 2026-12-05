#!/usr/bin/env python3
"""Generate a fictional adaptive course report; never read a learner archive."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_curriculum_runtime import fictional_state, event, revise
from test_adaptive_learning import apply, policy_spec, decision_spec
import adaptive_learning
import curriculum_runtime
import learning_engine


def build(destination):
    if destination.exists():
        raise ValueError("Choose a new destination; the demonstration never replaces an existing file")
    state = fictional_state()
    state['profile'].update(display_name='虚构示例 · 有记忆的教学调整', timezone='Asia/Shanghai')
    state['created_at'] = '2026-01-01T09:00:00Z'
    state['updated_at'] = '2026-01-03T10:00:00Z'
    state['lesson_events'] = [event(status='paused', activities=['act-video'], minutes=4)]
    base = lambda: hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    state = apply(state, adaptive_learning.policy(state, policy_spec(), base()))
    plan = revise(copy.deepcopy(state))
    lesson = plan['lessons'][1]
    lesson['activities'].insert(0, {'id':'act-support', 'title':'在新情境中对比两个时间安排', 'kind':'practice',
        'required':True, 'minutes':5, 'content_ids':['content-video'], 'evidence_required':True,
        'instructions':'先判断日期、时间与地点，再独立口头确认变化；记录提示与首答。'})
    lesson['completion']['required_activity_ids'].insert(0, 'act-support')
    lesson['budget'] = {'min_minutes':12, 'likely_minutes':15, 'max_minutes':20}
    plan['change'].update(reason='根据已保存的困难证据，在未来课程增加五分钟对比练习；当前半课继续原断点。',
                          approval_ref=policy_spec()['acceptance_ref'])
    plan['teaching_budget'] = {'schema_version':'1.0', 'baseline_goal_sha256':plan['goal_definition_sha256'],
        'unit_minutes':{'unit-one':25}, 'reason':plan['change']['reason'],
        'authorization_ref':plan['change']['approval_ref'], 'authorized_at':plan['change']['approved_at']}
    plan['definition_sha256'] = curriculum_runtime.plan_digest(plan)
    decision = decision_spec()
    decision.update(action='targeted_practice', policy_id='fictional-policy', reason=plan['change']['reason'],
        review_after_ref='完成新增对比练习后，使用另一条未见安排核对独立确认能力。')
    decision['authorization'] = {'kind':'policy','ref':policy_spec()['acceptance_ref']}
    state = apply(state, adaptive_learning.revise(state, plan, decision, base()))
    schedule = {'id':'fictional-15-minute-forecast','occurred_at':'2026-01-03T10:00:00Z',
        'request_ref':'fictional-learner-request-for-15-minute-sessions','session_minutes':15,'weekly_minutes':60}
    state = apply(state, adaptive_learning.schedule(state, schedule, base()))
    state['next_actions'] = ['从 lesson-one 的 act-output 继续；已完成的观察活动和四分钟投入已保留。',
                            '未来第二课增加五分钟对比练习；随后检查支持效果，能力证据另行记录。']
    errors = learning_engine.validate(state)
    if errors:
        raise ValueError('; '.join(errors))
    destination.parent.mkdir(parents=True, exist_ok=True)
    learning_engine.render(state, destination)
    return {'fictional_only':True,'goal_unchanged':True,'original_minutes':20,'current_minutes':25,
            'actual_minutes':4,'remaining_likely_minutes':21,'session_cap':15,'session_count':2,
            'resume_activity':'act-output','mastery_credit_created':False,
            'html_sha256':hashlib.sha256(destination.read_bytes()).hexdigest()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.out), ensure_ascii=False, indent=2))

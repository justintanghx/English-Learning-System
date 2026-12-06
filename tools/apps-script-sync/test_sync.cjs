#!/usr/bin/env node
'use strict';
// No network, third-party packages, credentials, or real learner data.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const context = vm.createContext({console});
vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), context, {filename: 'Code.gs'});
const core = context.EnglishSync;
const copy = v => JSON.parse(JSON.stringify(v));
const json = v => JSON.stringify(v, null, 2) + '\n';
const hash = t => crypto.createHash('sha256').update(t, 'utf8').digest('hex');
const now = () => Date.parse('2026-01-01T12:00:00Z');

class Store {
  constructor(c) { this.c = c; this.files = new Map(); this.writes = 0; this.created = 0; this.currentReads = 0; this.hooks = {}; }
  fromText(id, name, parent, text) { return {id, name, parents: [parent], mime_type: 'application/json', trashed: false, byte_length: Buffer.byteLength(text), text, sha256: hash(text)}; }
  put(id, parent, name, data) { const r = this.fromText(id, name, parent, typeof data === 'string' ? data : json(data)); this.files.set(id, r); return r; }
  rewrite(id, fn) { const r = this.files.get(id); const value = JSON.parse(r.text); fn(value); return this.put(id, r.parents[0], r.name, value); }
  read(id) { if (this.hooks.read) this.hooks.read(id, this); if (!this.files.has(id)) core.fail('file_not_found'); return copy(this.files.get(id)); }
  findOne(parent, name) { const found = [...this.files.values()].filter(r => !r.trashed && r.parents[0] === parent && r.name === name); if (found.length > 1) core.fail('duplicate_named_evidence'); return found.length ? copy(found[0]) : null; }
  hashText(text) { return hash(text); }
  verifyConfiguration(c) {
    if (this.hooks.verifyConfiguration) this.hooks.verifyConfiguration(c, this);
    const m = core.record(this.read(c.manifest_file_id), [c.hub_folder_id]); core.manifest(m, c);
    const s = core.record(this.read(m.current_checkpoint.file_id), [c.checkpoints_folder_id], m.current_checkpoint.file_sha256); core.checkpoint(s, m, c);
  }
  listRequests(parent, maximum) {
    const result = [...this.files.values()].filter(r => r.parents[0] === parent && !r.trashed && /^sync-request-[A-Za-z0-9_-]+\.json$/.test(r.name));
    if (result.length > maximum) core.fail('inbox_limit'); return result.map(r => ({id: r.id}));
  }
  readCurrent(c) { this.currentReads++; if (this.hooks.readCurrent) this.hooks.readCurrent(this.currentReads, this); return this.read(c.manifest_file_id); }
  writeManifest(c, text) {
    if (this.hooks.beforeWrite) this.hooks.beforeWrite(this);
    this.put(c.manifest_file_id, c.hub_folder_id, 'manifest.json', text); this.writes++;
    if (this.hooks.afterWrite) this.hooks.afterWrite(this);
  }
  createVerified(parent, name, text) {
    if (this.hooks.beforeCreate) this.hooks.beforeCreate(name, this);
    const prior = this.findOne(parent, name);
    if (prior) { if (prior.sha256 !== hash(text)) core.fail('immutable_record_collision'); return prior; }
    const r = this.put('created-' + (++this.created), parent, name, text);
    if (this.hooks.afterCreate) this.hooks.afterCreate(name, this);
    return this.read(r.id);
  }
  archiveInputs(c, request, candidate) {
    for (const id of [candidate, request]) {
      const r = this.files.get(id); if (!r || ![c.inbox_folder_id, c.journal_folder_id].includes(r.parents[0])) core.fail('archive_input_outside_queue');
      r.parents = [c.journal_folder_id];
      if (this.hooks.archive) this.hooks.archive(id, this);
    }
  }
  named(prefix) { return [...this.files.values()].filter(r => r.name.startsWith(prefix)); }
}
function fixture(learnerId = 'FICTIONAL-LEARNER', initialFields = {}) {
  const c = {config_version: '1', enabled: true, publisher_mode: 'apps_script', write_transport: 'driveapp_single_writer', trigger_interval_minutes: 15, learner_id: learnerId, protocol_version: '1.0.1', schema_version: '1.0', hub_folder_id: 'hub-folder', manifest_file_id: 'manifest-file', checkpoints_folder_id: 'checkpoints-folder', events_folder_id: 'events-folder', inbox_folder_id: 'inbox-folder', receipts_folder_id: 'receipts-folder', journal_folder_id: 'journal-folder'};
  const s = new Store(c);
  const base = {learner_id: c.learner_id, protocol_version: c.protocol_version, schema_version: c.schema_version, revision: 1, status: 'diagnosing', event_ids: ['event-fictional-before'], sync: {manifest_file_id: c.manifest_file_id, status: 'pending_sync'}, fictional_note: 'Storage fixture only; no teaching or assessment.', goal_versions: [{id: 'goal-fictional', intent: 'fictional preservation test'}], sessions: [{id: 'session-fictional', responses: [{item_id: 'item-fictional', response: 'ORIGINAL', score: 1}]}], observations: [], assessments: [], learning_items: [], event_history: [{event_id: 'event-fictional-before', event: {note: 'retain this evidence'}}], restoration_history: [{base_revision: 0, note: 'retain prior provenance'}], profile: {display_name: 'Fictional', custom: {must_survive: true}}, baseline_at: {reading: '2025-12-31T12:00:00Z'}, diagnostic: {next_block: 'fictional-next', goal_intent: {intent: 'fictional'}, blocks: [{responses: ['ORIGINAL']}]}, custom_extension: {prior_records: [{value: 'ORIGINAL'}]}};
  Object.assign(base, copy(initialFields));
  const baseRecord = s.put('checkpoint-base', c.checkpoints_folder_id, 'state-r0001-fictional.json', base);
  const m = {learner_id: c.learner_id, protocol_version: c.protocol_version, schema_version: c.schema_version, revision: 1, status: 'diagnosing', current_checkpoint: {file_id: baseRecord.id, file_sha256: baseRecord.sha256, url: 'https://example.invalid/base'}, last_event_id: base.event_ids[0], folders: {hub: c.hub_folder_id, checkpoints: c.checkpoints_folder_id, events: c.events_folder_id}, files: {}, derived_views: {status: 'verified', checkpoint_revision: 1}};
  const manifestRecord = s.put(c.manifest_file_id, c.hub_folder_id, 'manifest.json', m);
  const event = {event_id: 'event-fictional-next', learner_id: c.learner_id, protocol_version: c.protocol_version, base_revision: 1, base_checkpoint_sha256: baseRecord.sha256, kind: 'fictional_transport_test', occurred_at: '2026-01-01T12:00:00Z'};
  const eventRecord = s.put('event-next-file', c.events_folder_id, 'event-fictional-next.json', event);
  const next = copy(base); next.revision = 2; next.event_ids.push(event.event_id); next.restoration_history.push({base_revision: 1, base_checkpoint_sha256: baseRecord.sha256, source_manifest_sha256: manifestRecord.sha256, applied_event_ids: [event.event_id]});
  const nextRecord = s.put('checkpoint-next', c.checkpoints_folder_id, 'state-r0002-fictional.json', next);
  const candidate = copy(m); candidate.revision = 2; candidate.current_checkpoint = {file_id: nextRecord.id, file_sha256: nextRecord.sha256}; candidate.previous_checkpoint = {...m.current_checkpoint, revision: 1}; candidate.last_event_id = event.event_id; candidate.written_at = '2026-01-01T12:00:00Z'; candidate.derived_views = {...m.derived_views, status: 'pending_refresh', target_checkpoint_revision: 2};
  const candidateRecord = s.put('candidate-file', c.inbox_folder_id, 'manifest-candidate-fictional.json', candidate);
  const q = {request_schema: 'english-sync-request/1', request_id: 'fictional-request-0001', learner_id: c.learner_id, manifest_file_id: c.manifest_file_id, base_revision: 1, expected_manifest_sha256: manifestRecord.sha256, base_checkpoint: {file_id: baseRecord.id, file_sha256: baseRecord.sha256}, candidate_manifest: {file_id: candidateRecord.id, file_sha256: candidateRecord.sha256}, events: [{file_id: eventRecord.id, file_sha256: eventRecord.sha256, event_id: event.event_id}]};
  s.put('request-file', c.inbox_folder_id, 'sync-request-' + q.request_id + '.json', q);
  return {c, s, q, m, base, next, candidate, baseRecord, manifestRecord, eventRecord, nextRecord, candidateRecord};
}
function run(f, clock = now) { return core.process(f.c, f.s, clock); }
function reason(result, code) { assert(result.results.some(r => r.reason === code), JSON.stringify(result)); }
function updateRequest(f, fn) { f.s.rewrite('request-file', fn); }
function updateCandidate(f, fn) { const r = f.s.rewrite('candidate-file', fn); updateRequest(f, q => { q.candidate_manifest.file_sha256 = r.sha256; }); }
function updateCheckpoint(f, fn) { const r = f.s.rewrite('checkpoint-next', fn); updateCandidate(f, m => { m.current_checkpoint.file_sha256 = r.sha256; }); }
// Publication-binding fixtures only. Full catalogue/lesson semantics and digest
// validation remain covered by the canonical Python curriculum tests.
function coursePlan(id = 'course-fictional-v1', prior = null, goalId = 'goal-fictional') {
  const p = {schema_version: '1.0', id, learner_id: 'FICTIONAL-LEARNER', goal_id: goalId, goal_definition_sha256: hash('fictional sealed goal ' + goalId), title: 'Fictional course', acceptance_ref: 'fictional-acceptance', accepted_at: prior ? '2026-01-03T09:01:00Z' : '2026-01-01T09:01:00Z', frozen_at: prior ? '2026-01-03T09:02:00Z' : '2026-01-01T09:02:00Z', lessons: [{id: 'fictional-lesson', title: 'Preserve the original lesson'}]};
  if (prior) { p.supersedes_plan_id = prior.id; p.change = {prior_plan_sha256: prior.definition_sha256, reason: 'Fictional approved revision', approval_ref: 'fictional-approval', approved_at: '2026-01-03T09:01:00Z', lesson_mapping: {'fictional-lesson': 'fictional-lesson'}}; }
  p.definition_sha256 = hash(json(p)); return p;
}
function courseFixture(plans = [], active = null) {
  return fixture('FICTIONAL-LEARNER', {active_goal_id: 'goal-fictional', goal_versions: [{id: 'goal-fictional', definition_sha256: hash('fictional sealed goal goal-fictional'), frozen_at: '2026-01-01T09:00:00Z'}], curriculum_plans: plans, active_curriculum_id: active, lesson_events: [], voice_sessions: []});
}
function teachingBudget(plan) {
  return {schema_version: '1.0', baseline_goal_sha256: plan.goal_definition_sha256, unit_minutes: {'fictional-unit': 65}, reason: 'Fictional approved future teaching time', authorization_ref: plan.change.approval_ref, authorized_at: plan.change.approved_at};
}
function adaptationPolicy(id = 'fictional-policy') {
  const p = coursePlan();
  return {id, learner_id: p.learner_id, goal_id: p.goal_id, goal_definition_sha256: p.goal_definition_sha256, occurred_at: '2026-01-01T09:03:00Z', accepted_at: '2026-01-01T09:03:00Z', acceptance_ref: 'fictional-policy-acceptance', allowed_actions: ['scaffold', 'reschedule', 'recheck'], max_added_minutes: 30};
}
function planningForecast(id = 'fictional-forecast', p = coursePlan(), baseRevision = 1) {
  return {id, learner_id: p.learner_id, goal_id: p.goal_id, plan_id: p.id, plan_definition_sha256: p.definition_sha256, occurred_at: new Date(Date.parse(p.frozen_at) + 3600000).toISOString(), base_revision: baseRevision, base_checkpoint_sha256: hash('fictional checkpoint only'), progress_sha256: hash('fictional progress only'), request_ref: 'fictional-time-request', constraints: {session_minutes: 15, weekly_minutes: 90}, sessions: [{id: 'fictional-planned-session', ordinal: 1, minutes: 15, blocks: [{lesson_id: 'fictional-lesson', activity_id: 'fictional-activity', minutes: 15, part: 1, conditional: false}]}], remaining_minutes: {min_minutes: 15, likely_minutes: 15, max_minutes: 15}, nominal_weeks: {min: 1 / 6, likely: 1 / 6, max: 1 / 6}, excluded_lesson_ids: [], status: 'ready'};
}
function readinessEvent(id = 'fictional-readiness', p = coursePlan()) {
  return {id, learner_id: p.learner_id, goal_id: p.goal_id, plan_id: p.id, lesson_id: 'fictional-lesson', occurred_at: new Date(Date.parse(p.frozen_at) + 7200000).toISOString(), status: 'needs_support', evidence_refs: ['fictional-evidence'], reason: 'Fictional support check'};
}
function adaptationEvent(id = 'fictional-decision', p = coursePlan()) {
  return {id, learner_id: p.learner_id, goal_id: p.goal_id, plan_id: p.id, occurred_at: new Date(Date.parse(p.frozen_at) + 10800000).toISOString(), kind: 'decision', action: 'scaffold', reason: 'Fictional support decision', lesson_ids: ['fictional-lesson'], trigger: {kind: 'learner_difficulty', detail: 'Fictional difficulty feedback', evidence_refs: ['fictional-evidence']}, authorization: {kind: 'learner_request', ref: 'fictional-feedback'}, review_after_ref: 'fictional-next-check'};
}
function adaptiveFixture(extra = {}) {
  const p = coursePlan();
  return fixture('FICTIONAL-LEARNER', {active_goal_id: p.goal_id, goal_versions: [{id: p.goal_id, definition_sha256: p.goal_definition_sha256}], curriculum_plans: [p], active_curriculum_id: p.id, lesson_events: [], voice_sessions: [], adaptation_policies: [], adaptation_events: [], planning_forecasts: [], readiness_events: [], active_forecast_id: null, ...extra});
}
function goalChangeFixture() {
  const first = coursePlan(), target = {id: 'goal-fictional-new', definition_sha256: hash('fictional sealed goal goal-fictional-new')};
  const second = coursePlan('course-fictional-new', first, target.id);
  second.change.goal_revision_id = 'fictional-goal-revision';
  const proposal = {id: 'fictional-goal-proposal', schema_version: '1.0', learner_id: first.learner_id, status: 'proposed', occurred_at: '2026-01-02T09:00:00Z', request_ref: 'fictional-learner-question', reason: 'Fictional change of course', basis_sha256: hash('fictional current evidence'), from_goal_id: first.goal_id, from_goal_sha256: first.goal_definition_sha256, from_plan_id: first.id, from_plan_sha256: first.definition_sha256, proposed_goal: target, proposed_curriculum: second, impact: {scope: 'publication binding fixture'}, mappings: [], definition_sha256: hash('fictional proposal')};
  const revision = {id: second.change.goal_revision_id, schema_version: '1.0', learner_id: first.learner_id, status: 'accepted', occurred_at: second.accepted_at, accepted_at: second.accepted_at, acceptance_ref: second.change.approval_ref, authorization_kind: 'learner_request', proposal_id: proposal.id, proposal_sha256: proposal.definition_sha256, basis_sha256: proposal.basis_sha256, from_goal_id: first.goal_id, from_goal_sha256: first.goal_definition_sha256, from_plan_id: first.id, from_plan_sha256: first.definition_sha256, to_goal_id: target.id, to_goal_sha256: target.definition_sha256, to_plan_id: second.id, to_plan_sha256: second.definition_sha256, mappings: [], impact: copy(proposal.impact)};
  const f = adaptiveFixture({goal_proposals: [proposal], goal_revisions: []});
  return {f, first, target, second, proposal, revision};
}
function acceptGoalFixture(g) {
  updateCheckpoint(g.f, n => {
    n.goal_versions.push(copy(g.target)); n.curriculum_plans.push(copy(g.second)); n.goal_revisions.push(copy(g.revision));
    n.active_goal_id = g.target.id; n.active_curriculum_id = g.second.id; n.active_forecast_id = null;
  });
}
function finalReferenceFixture() {
  const g = goalChangeFixture();
  const source = {id: 'fictional-original-final', goal_id: g.first.goal_id, kind: 'final', occurred_at: '2026-01-01T10:00:00Z', original_answers: ['UNCHANGED']};
  g.proposal.change_kind = 'curriculum_restructure';
  g.revision.change_kind = g.proposal.change_kind;
  g.proposal.final_applicability = {source_goal_id: source.goal_id, assessment_id: source.id, assessment_sha256: hash(json(source)), comparison_key_sha256: hash('fictional equivalent comparison conditions'), review: {reviewer: 'Fictional reviewer', reviewed_at: '2026-01-02T08:50:00Z', evidence_ref: 'fictional-review', scope_matches: true, conditions_match: true}};
  g.revision.final_applicability = copy(g.proposal.final_applicability);
  g.f = adaptiveFixture({assessments: [source], goal_proposals: [g.proposal], goal_revisions: [], assessment_applicability_events: []});
  g.source = source;
  return g;
}
function finalApplicabilityEvent(g, kind = 'revoke_reference') {
  const row = {schema_version: '1.0', id: 'fictional-final-applicability-event', learner_id: g.first.learner_id, occurred_at: '2026-01-04T10:00:00Z', kind, assessment_id: g.source.id, assessment_sha256: g.proposal.final_applicability.assessment_sha256, reason: 'Fictional subsequent evidence review', reviewer: 'Fictional reviewer', evidence_ref: 'fictional-later-evidence'};
  if (kind === 'revoke_reference') Object.assign(row, {revision_id: g.revision.id, revision_sha256: hash(json(g.revision))});
  return row;
}
function advanceAgain(f) {
  const state = copy(f.next); state.revision = 3; state.event_ids.push('event-fictional-later');
  const r = f.s.put('checkpoint-later', f.c.checkpoints_folder_id, 'state-r0003-fictional.json', state);
  const m = copy(f.candidate); m.revision = 3; m.current_checkpoint = {file_id: r.id, file_sha256: r.sha256}; m.last_event_id = 'event-fictional-later';
  return f.s.put(f.c.manifest_file_id, f.c.hub_folder_id, 'manifest.json', m);
}
const educationFields = ['goal_assessment_plans', 'goal_assessment_attempts', 'goal_assessment_reviews', 'teaching_courses', 'teaching_lessons', 'teaching_sessions', 'vocabulary_banks', 'vocabulary_sessions', 'education_events'];
function educationRecords(goalId = 'goal-fictional', nativeId = 'course-fictional-v1', suffix = 'one') {
  const learner = 'FICTIONAL-LEARNER', planId = 'school-plan-' + suffix, courseId = 'school-course-' + suffix, lessonId = 'school-lesson-' + suffix;
  const plan = {schema_version: '1.0', id: planId, learner_id: learner, goal_id: goalId, definition_sha256: hash('school target plan ' + suffix), goal_definition_sha256: hash('fictional sealed goal ' + goalId), frozen_at: '2026-01-01T10:00:00Z', outcomes: [{id: 'school-notice', tasks: [{id: 'school-deadline'}]}]};
  const attempt = {id: 'school-original-' + suffix, assessment_id: 'school-baseline-' + suffix, learner_id: learner, goal_id: goalId, plan_id: planId, plan_sha256: plan.definition_sha256, kind: 'baseline', occurred_at: '2026-01-01T10:10:00Z', responses: [{task_id: 'school-deadline', original_answer: 'Wednesday', score: 1, conditions: {independent: true}}]};
  const review = {id: 'school-review-' + suffix, learner_id: learner, attempt_id: attempt.id, task_id: 'school-deadline', occurred_at: '2026-01-01T10:11:00Z', source_response_sha256: hash(json(attempt.responses[0])), prior_effective_sha256: hash(json(attempt.responses[0])), replacement_score: 1};
  const course = {schema: 'english-teaching-course/1', id: courseId, learner_id: learner, goal_id: goalId, assessment_plan_id: planId, assessment_plan_sha256: plan.definition_sha256, status: 'accepted', acceptance: {accepted_at: '2026-01-01T10:15:00Z', evidence_ref: 'fictional-school-course-request'}, nodes: [{id: 'school-node', lesson_id: lessonId, outcome_ids: ['school-notice']}], assessment_basis: {schema: 'transport-preserves-python-validated-basis', source_attempt_ids: [attempt.id], report_sha256: hash('fictional frozen course report')}};
  if (nativeId !== null) course.curriculum_id = nativeId;
  const lesson = {schema: 'english-teaching-lesson/1', id: lessonId, course_id: courseId, goal_id: goalId, node_id: 'school-node', outcome_ids: ['school-notice'], input: {content: 'Sports day is on Friday. Return the form by Wednesday.'}};
  const teaching = {id: 'school-session-' + suffix + '-r0', session_id: 'school-session-' + suffix, revision: 0, learner_id: learner, occurred_at: '2026-01-01T10:20:00Z', payload: {schema: 'english-teaching-session/1', learner_id: learner, lesson_id: lessonId, lesson_sha256: hash(json(lesson)), events: [{id: 'school-response', at: '2026-01-01T10:20:00Z', type: 'response', text: 'Wednesday'}]}};
  const bank = {id: 'school-bank-' + suffix, learner_id: learner, bank_sha256: hash('fictional private bank ' + suffix), payload: {schema: 'vocabulary-bank-1.0', bank_id: 'school-bank-' + suffix, unit: 'NGSL_headwords', items: [{id: 'word-one', word: 'school'}]}};
  const vocabulary = {id: 'school-vocab-' + suffix + '-r0', session_id: 'school-vocab-' + suffix, revision: 0, learner_id: learner, occurred_at: '2026-01-01T10:25:00Z', payload: {schema: 'vocabulary-session-1.0', session_id: 'school-vocab-' + suffix, learner_id: learner, bank_id: bank.payload.bank_id, bank_sha256: bank.bank_sha256, plan_sha256: hash('fictional frozen sample ' + suffix), conditions: {mode: 'diagnostic', dictionary_used: false}, responses: [{item_id: 'word-one', answer: 'a place where children learn', response_sha256: hash('original vocabulary response')}], ratings: []}};
  const event = {id: 'school-report-' + suffix, learner_id: learner, type: 'report_delivered', occurred_at: '2026-01-01T10:12:00Z', evidence_ref: 'fictional-school-report-explanation', report_sha256: course.assessment_basis.report_sha256};
  return {goal_assessment_plans: [plan], goal_assessment_attempts: [attempt], goal_assessment_reviews: [review], teaching_courses: [course], teaching_lessons: [lesson], teaching_sessions: [teaching], vocabulary_banks: [bank], vocabulary_sessions: [vocabulary], education_events: [event]};
}
function educationFixture(extra = {}) {
  const p = coursePlan();
  return adaptiveFixture({goal_versions: [{id: p.goal_id, definition_sha256: p.goal_definition_sha256, assessment_mode: 'goal_referenced_v1'}], ...educationRecords(), active_teaching_course_id: 'school-course-one', ...extra});
}
function appendEducation(n, records) { for (const field of educationFields) n[field] = (n[field] || []).concat(copy(records[field])); }
function resumedEducationSnapshot(source, teaching) {
  const row = copy(source); row.id += '-continued'; row.revision++; row.occurred_at = '2026-01-01T11:00:00Z';
  if (teaching) row.payload.events.push({id: 'school-feedback', at: row.occurred_at, type: 'feedback', explanation: 'By Wednesday names the deadline.'});
  else row.payload.ratings.push({item_id: 'word-one', response_sha256: row.payload.responses[0].response_sha256, correct: true, rater: 'Fictional teacher'});
  return row;
}
let passed = 0;
function test(name, fn) {
  try { fn(); passed++; console.log('ok ' + passed + ' - ' + name); }
  catch (e) { console.error('FAIL - ' + name); throw e; }
}

test('publishes original manifest ID, verifies bytes and preserves immutable sources', () => {
  const f = fixture(); const originals = ['checkpoint-base', 'checkpoint-next', 'event-next-file'].map(id => f.s.read(id));
  const out = run(f); assert.equal(out.status, 'verified'); assert.equal(f.s.writes, 1);
  assert.equal(f.s.read(f.c.manifest_file_id).sha256, f.candidateRecord.sha256);
  originals.forEach(r => assert.equal(f.s.read(r.id).text, r.text));
  const receipt = JSON.parse(f.s.named('verification-')[0].text);
  assert.equal(receipt.scope, 'archive_pointer'); assert.equal(receipt.status, 'verified'); assert.equal(receipt.provider, 'google_drive');
  assert.equal(receipt.checkpoint_sha256, f.nextRecord.sha256); assert.equal(receipt.revision, 2); assert.equal(receipt.derived_views, 'stale');
  assert.equal(receipt.concurrency, 'single_script_publisher_no_cross_client_atomicity');
  assert.equal(f.s.read('request-file').parents[0], f.c.journal_folder_id);
  assert.equal(run(f).writes, 0); assert.equal(f.s.writes, 1);
});
test('disabled and direct_api configurations never call storage or publish', () => {
  for (const change of [{enabled: false}, {publisher_mode: 'direct_api'}]) {
    const f = fixture(); Object.assign(f.c, change); f.s.hooks.verifyConfiguration = () => { throw Error('must not inspect'); };
    assert.equal(run(f).status, 'inactive'); assert.equal(f.s.created, 0); assert.equal(f.s.writes, 0);
  }
});
test('unknown transport, invalid intervals, and numeric file IDs are rejected', () => {
  const f = fixture(); assert.throws(() => core.config({...f.c, write_transport: 'drive_mcp_etag'}), /invalid_write_transport/);
  assert.throws(() => core.config({...f.c, trigger_interval_minutes: 1}), /invalid_trigger_interval/);
  updateRequest(f, q => { q.candidate_manifest.file_id = 123; }); reason(run(f), 'invalid_checkpoint_pointer'); assert.equal(f.s.writes, 0);
});
test('missing checkpoint or event byte hashes fail closed', () => {
  for (const fn of [q => delete q.candidate_manifest.file_sha256, q => delete q.events[0].file_sha256]) {
    const f = fixture(); updateRequest(f, fn); reason(run(f), 'invalid_checkpoint_pointer'); assert.equal(f.s.writes, 0);
  }
});
test('wrong learner, folder, or converted Workspace MIME never publishes', () => {
  const badLearner = fixture(); updateCheckpoint(badLearner, n => { n.learner_id = 'OTHER-FICTIONAL-LEARNER'; }); reason(run(badLearner), 'archive_identity_mismatch');
  const badFolder = fixture(); badFolder.s.files.get('event-next-file').parents = ['outside-folder']; reason(run(badFolder), 'file_outside_allowed_folder');
  const badMime = fixture(); badMime.s.files.get('candidate-file').mime_type = 'application/vnd.google-apps.document'; reason(run(badMime), 'file_must_be_untrashed_blob');
  for (const f of [badLearner, badFolder, badMime]) assert.equal(f.s.writes, 0);
});
test('changed raw bytes, including whitespace, invalidate uploaded hashes', () => {
  for (const id of ['checkpoint-next', 'candidate-file', 'event-next-file']) {
    const f = fixture(); const r = f.s.read(id); f.s.put(id, r.parents[0], r.name, r.text + ' ');
    reason(run(f), 'file_sha256_mismatch'); assert.equal(f.s.writes, 0);
  }
});
test('revision gaps, previous pointer changes, and configuration changes are rejected', () => {
  const cases = [[m => m.revision = 3, 'revision_must_advance_once'], [m => m.previous_checkpoint.url = 'https://example.invalid/changed', 'previous_checkpoint_mismatch'], [m => m.folders.events = 'wrong-folder', 'manifest_configuration_changed'], [m => m.derived_views.status = 'verified', 'derived_views_must_remain_stale']];
  for (const [fn, code] of cases) { const f = fixture(); updateCandidate(f, fn); reason(run(f), code); assert.equal(f.s.writes, 0); }
});
test('history truncation and wrong restoration provenance are rejected', () => {
  const prefix = fixture(); updateCheckpoint(prefix, n => { n.event_ids = ['event-fictional-next']; }); reason(run(prefix), 'prior_event_ids_changed');
  const history = fixture(); updateCheckpoint(history, n => { n.restoration_history[n.restoration_history.length - 1].source_manifest_sha256 = '0'.repeat(64); }); reason(run(history), 'restoration_provenance_mismatch');
});
test('existing goals, answers, scores, history and unknown extensions cannot be lost or rewritten', () => {
  const cases = [[n => { n.goal_versions = []; }, 'existing_checkpoint_history_lost'], [n => { n.sessions = []; }, 'existing_checkpoint_history_lost'], [n => { n.sessions[0].responses[0].response = 'ALTERED'; }, 'existing_checkpoint_content_changed'], [n => { n.sessions[0].responses[0].score = 0; }, 'existing_checkpoint_content_changed'], [n => { n.event_history[0].event.note = 'ALTERED'; }, 'existing_checkpoint_content_changed'], [n => { n.restoration_history[0].note = 'ALTERED'; }, 'existing_checkpoint_content_changed'], [n => { n.diagnostic.blocks = []; }, 'existing_checkpoint_history_lost'], [n => { delete n.custom_extension; }, 'existing_checkpoint_field_lost'], [n => { n.profile.custom.must_survive = false; }, 'existing_checkpoint_content_changed'], [n => { n.baseline_at = {}; }, 'existing_checkpoint_field_lost']];
  for (const [change, expected] of cases) { const f = fixture(); updateCheckpoint(f, change); reason(run(f), expected); assert.equal(f.s.writes, 0); }
});
test('current preferences and diagnostic cursor may advance while historical fields remain', () => {
  const f = fixture(); updateCheckpoint(f, n => { n.profile.display_name = 'New fictional preference'; n.diagnostic.next_block = 'fictional-later'; n.learning_items.push({id: 'new-fictional-item'}); });
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
});
test('target assessment, lessons, vocabulary and course pointer round-trip through the real publisher', () => {
  const p = coursePlan(), added = educationRecords();
  const f = adaptiveFixture({goal_versions: [{id: p.goal_id, definition_sha256: p.goal_definition_sha256, assessment_mode: 'goal_referenced_v1'}], active_teaching_course_id: null});
  updateCheckpoint(f, n => { appendEducation(n, added); n.active_teaching_course_id = added.teaching_courses[0].id; });
  const original = f.s.read('checkpoint-base').text, candidate = f.s.read('checkpoint-next');
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
  const manifest = JSON.parse(f.s.read(f.c.manifest_file_id).text), saved = JSON.parse(f.s.read(manifest.current_checkpoint.file_id).text);
  assert.equal(manifest.current_checkpoint.file_sha256, candidate.sha256);
  assert.equal(saved.active_teaching_course_id, 'school-course-one');
  assert.equal(saved.goal_versions[0].assessment_mode, 'goal_referenced_v1');
  for (const field of educationFields) assert.deepEqual(saved[field], added[field]);
  assert.equal(f.s.read('checkpoint-base').text, original);
  assert.equal(JSON.parse(f.s.named('verification-')[0].text).checkpoint_sha256, candidate.sha256);
  assert.equal(run(f).writes, 0);
});
test('a reserved diagnostic goal can store target records before native goal enrollment', () => {
  const added = educationRecords('school-reserved-goal', null);
  delete added.goal_assessment_plans[0].goal_definition_sha256;
  const f = fixture('FICTIONAL-LEARNER', {diagnostic: {reserved_goal_id: 'school-reserved-goal', blocks: []}, active_teaching_course_id: null});
  updateCheckpoint(f, n => { appendEducation(n, added); n.active_teaching_course_id = added.teaching_courses[0].id; });
  assert.equal(run(f).status, 'verified');
});
test('all education histories reject duplicate IDs and edits inside frozen records', () => {
  for (const field of educationFields) {
    const duplicate = educationFixture();
    updateCheckpoint(duplicate, n => { n[field].push(copy(n[field][0])); });
    reason(run(duplicate), 'education_record_id_invalid'); assert.equal(duplicate.s.writes, 0);
    const extended = educationFixture();
    updateCheckpoint(extended, n => { n[field][0].unreviewed_addition = 'Must be a new record'; });
    reason(run(extended), 'frozen_education_history_changed'); assert.equal(extended.s.writes, 0);
  }
  const mode = educationFixture(); updateCheckpoint(mode, n => { n.goal_versions[0].assessment_mode = 'legacy_fixed'; });
  reason(run(mode), 'existing_checkpoint_content_changed'); assert.equal(mode.s.writes, 0);
  const retrofitted = adaptiveFixture(); updateCheckpoint(retrofitted, n => { appendEducation(n, educationRecords()); n.goal_versions[0].assessment_mode = 'goal_referenced_v1'; });
  reason(run(retrofitted), 'frozen_education_goal_history_changed'); assert.equal(retrofitted.s.writes, 0);
});
test('education records must retain learner, goal, plan, course, lesson and source bindings', () => {
  const changes = [
    [r => { r.goal_assessment_plans[0].learner_id = 'OTHER-LEARNER'; }, 'education_learner_mismatch'],
    [r => { r.goal_assessment_plans[0].goal_id = 'missing-goal'; }, 'education_assessment_plan_binding_invalid'],
    [r => { r.goal_assessment_plans[0].goal_definition_sha256 = hash('wrong goal'); }, 'education_goal_seal_mismatch'],
    [r => { r.goal_assessment_attempts[0].plan_sha256 = hash('wrong plan'); }, 'education_attempt_binding_invalid'],
    [r => { r.goal_assessment_attempts[0].responses[0].task_id = 'not-on-the-form'; }, 'education_response_binding_invalid'],
    [r => { r.goal_assessment_reviews[0].attempt_id = 'missing-original'; }, 'education_review_binding_invalid'],
    [r => { r.teaching_courses[0].goal_id = 'missing-goal'; }, 'education_course_binding_invalid'],
    [r => { r.teaching_courses[0].acceptance.evidence_ref = ''; }, 'education_course_acceptance_invalid'],
    [r => { r.teaching_courses[0].curriculum_id = 'missing-curriculum'; }, 'education_curriculum_binding_invalid'],
    [r => { r.teaching_lessons[0].course_id = 'missing-course'; }, 'education_lesson_binding_invalid'],
    [r => { r.teaching_sessions[0].payload.learner_id = 'OTHER-LEARNER'; }, 'education_session_binding_invalid'],
    [r => { r.teaching_sessions[0].payload.lesson_id = 'missing-lesson'; }, 'education_session_binding_invalid'],
    [r => { r.vocabulary_banks[0].learner_id = 'OTHER-LEARNER'; }, 'education_learner_mismatch'],
    [r => { r.vocabulary_sessions[0].payload.bank_id = 'different-bank'; }, 'education_vocabulary_binding_invalid'],
    [r => { r.education_events[0].report_sha256 = 'not-a-hash'; }, 'education_event_binding_invalid']
  ];
  for (const [change, expected] of changes) {
    const f = adaptiveFixture(), rows = educationRecords(); change(rows);
    updateCheckpoint(f, n => { appendEducation(n, rows); }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('continued assessment blocks cannot repeat an original task or change run identity', () => {
  for (const kind of ['baseline', 'diagnostic']) {
    const rows = educationRecords(); rows.goal_assessment_attempts[0].kind = kind;
    const f = educationFixture(rows);
    updateCheckpoint(f, n => { const repeat = copy(n.goal_assessment_attempts[0]); repeat.id += '-repeat'; n.goal_assessment_attempts.push(repeat); });
    reason(run(f), 'education_response_binding_invalid'); assert.equal(f.s.writes, 0);
  }
  const f = educationFixture(); updateCheckpoint(f, n => { const mixed = copy(n.goal_assessment_attempts[0]); mixed.id += '-changed-kind'; mixed.kind = 'stage'; mixed.responses = []; n.goal_assessment_attempts.push(mixed); });
  reason(run(f), 'education_assessment_run_changed'); assert.equal(f.s.writes, 0);
});
test('resumed teaching and vocabulary snapshots retain exact original answers and conditions', () => {
  const f = educationFixture();
  updateCheckpoint(f, n => { n.teaching_sessions.push(resumedEducationSnapshot(n.teaching_sessions[0], true)); n.vocabulary_sessions.push(resumedEducationSnapshot(n.vocabulary_sessions[0], false)); });
  assert.equal(run(f).status, 'verified');
  const saved = JSON.parse(f.s.read('checkpoint-next').text);
  assert.deepEqual(saved.teaching_sessions[1].payload.events[0], f.base.teaching_sessions[0].payload.events[0]);
  assert.deepEqual(saved.vocabulary_sessions[1].payload.responses, f.base.vocabulary_sessions[0].payload.responses);
  for (const [field, teaching] of [['teaching_sessions', true], ['vocabulary_sessions', false]]) {
    for (const attack of ['rewrite', 'extend', 'gap', 'time']) {
      const bad = educationFixture();
      updateCheckpoint(bad, n => {
        const row = resumedEducationSnapshot(n[field][0], teaching), original = teaching ? row.payload.events[0] : row.payload.responses[0];
        if (attack === 'rewrite') original[teaching ? 'text' : 'answer'] = 'REPLACED ORIGINAL';
        if (attack === 'extend') original.after_the_fact = true;
        if (attack === 'gap') row.revision = 2;
        if (attack === 'time') row.occurred_at = '2025-12-31T10:00:00Z';
        n[field].push(row);
      });
      const code = {rewrite: 'existing_checkpoint_content_changed', extend: 'education_session_history_changed', gap: 'education_session_revision_invalid', time: 'education_session_time_regressed'}[attack];
      reason(run(bad), code); assert.equal(bad.s.writes, 0);
    }
  }
});
test('accepted teaching courses can switch within a goal without replacing earlier records', () => {
  const f = educationFixture(), next = educationRecords('goal-fictional', 'course-fictional-v1', 'two');
  updateCheckpoint(f, n => { appendEducation(n, next); n.active_teaching_course_id = next.teaching_courses[0].id; });
  assert.equal(run(f).status, 'verified');
  const saved = JSON.parse(f.s.read('checkpoint-next').text);
  assert.equal(saved.active_teaching_course_id, next.teaching_courses[0].id);
  for (const field of educationFields) assert.deepEqual(saved[field][0], f.base[field][0]);
  for (const target of ['missing-course', [], 'draft-course']) {
    const bad = educationFixture(); updateCheckpoint(bad, n => {
      if (target === 'draft-course') { const draft = copy(n.teaching_courses[0]); draft.id = target; draft.status = 'draft'; n.teaching_courses.push(draft); }
      n.active_teaching_course_id = target;
    }); reason(run(bad), 'active_teaching_course_binding_invalid'); assert.equal(bad.s.writes, 0);
  }
});
test('accepted goal change clears or switches teaching pointer while keeping old scores and half-lessons', () => {
  for (const switchCourse of [false, true]) {
    const g = goalChangeFixture();
    g.target.assessment_mode = 'goal_referenced_v1';
    g.f = educationFixture({goal_proposals: [g.proposal], goal_revisions: []});
    acceptGoalFixture(g);
    updateCheckpoint(g.f, n => {
      n.active_teaching_course_id = null;
      if (switchCourse) { const next = educationRecords(g.target.id, g.second.id, 'two'); appendEducation(n, next); n.active_teaching_course_id = next.teaching_courses[0].id; }
    });
    assert.equal(run(g.f).status, 'verified');
    const saved = JSON.parse(g.f.s.read('checkpoint-next').text);
    assert.equal(saved.active_teaching_course_id, switchCourse ? 'school-course-two' : null);
    for (const field of educationFields) assert.deepEqual(saved[field][0], g.f.base[field][0]);
  }
  const stale = goalChangeFixture(); stale.f = educationFixture({goal_proposals: [stale.proposal], goal_revisions: []}); acceptGoalFixture(stale);
  reason(run(stale.f), 'active_teaching_course_binding_invalid'); assert.equal(stale.f.s.writes, 0);
  const unaccepted = educationFixture();
  updateCheckpoint(unaccepted, n => { n.active_goal_id = 'unaccepted-goal'; n.active_teaching_course_id = null; });
  reason(run(unaccepted), 'accepted_goal_revision_required'); assert.equal(unaccepted.s.writes, 0);
});
test('callable education compatibility smoke needs no Google services or learner records', () => {
  const result = context.testEnglishEducationCompatibility();
  assert.equal(result.status, 'fictional_education_compatibility_verified');
  assert.equal(result.checks, 20); assert.equal(result.drive_writes, 0);
  assert.equal(result.production_configuration_changed, false); assert.equal(result.trigger_changes, 0);
});
test('runtime visit pauses publish and remain valid in the next genuine learner checkpoint', () => {
  const pause = copy(context.englishSyncFictionalVisitPause_());
  const fields = {active_goal_id: pause.goal_id, goal_versions: [{id: pause.goal_id}], education_events: []};
  const first = fixture(pause.learner_id, fields);
  updateCheckpoint(first, n => { n.education_events.push(pause); });
  assert.equal(run(first).status, 'verified');
  assert.deepEqual(JSON.parse(first.s.read('checkpoint-next').text).education_events, [pause]);
  const later = fixture(pause.learner_id, {...fields, education_events: [pause]});
  const input = {id: 'fictional-next-visit-input', type: 'teaching_orchestration', action: 'learner_input', learner_id: pause.learner_id, occurred_at: '2026-12-06T11:18:03+08:00', evidence_ref: 'fictional-next-visit', input: {type: 'continue_learning', learner_id: pause.learner_id, goal_id: pause.goal_id, evidence_ref: 'fictional-next-visit', text: 'Fictional learner: I can begin another visit.'}};
  updateCheckpoint(later, n => { n.education_events.push(input); });
  assert.equal(run(later).status, 'verified');
  const saved = JSON.parse(later.s.read('checkpoint-next').text);
  assert.deepEqual(saved.education_events, [pause, input]);
  assert.deepEqual(saved.sessions, later.base.sessions);
  assert.deepEqual(saved.observations, later.base.observations);
});
test('malformed visit pauses never publish fabricated time or an unbound clock observation', () => {
  const original = copy(context.englishSyncFictionalVisitPause_());
  const changes = [
    e => { e.visit_budget = null; }, e => { e.visit_budget = []; }, e => { e.breakpoint = null; },
    e => { e.visit_budget.id = 'wrong-visit'; }, e => { e.evidence_ref = 'different-evidence'; },
    e => { e.visit_budget.exhausted = false; }, e => { e.visit_budget.exhausted = 'true'; },
    e => { e.actual_learning_minutes_created = true; }, e => { delete e.actual_learning_minutes_created; },
    e => { e.visit_budget.actual_learning_minutes_inferred = true; },
    e => { e.visit_budget.limit_minutes = 0; }, e => { e.visit_budget.limit_minutes = -15; },
    e => { e.visit_budget.limit_minutes = true; }, e => { e.visit_budget.limit_minutes = '15'; },
    e => { e.visit_budget.limit_minutes = null; }, e => { e.visit_budget.elapsed_wallclock_minutes = '16'; },
    e => { e.visit_budget.elapsed_wallclock_minutes = 14; }, e => { e.visit_budget.elapsed_wallclock_minutes = -1; },
    e => { e.visit_budget.observed_at = '2026-12-06T11:16:02+08:00'; e.visit_budget.elapsed_wallclock_minutes = 14; },
    e => { e.visit_budget.visit_started_at = '2026-12-06T11:19:02+08:00'; },
    e => { e.visit_budget.observed_at = 'invalid'; }, e => { e.visit_budget.visit_started_at = '2026-12-06T11:02:02'; },
    e => { e.occurred_at = '2026-12-06T11:17:02+08:00'; },
  ];
  for (const change of changes) {
    const event = copy(original); change(event);
    const f = fixture(original.learner_id, {education_events: []});
    updateCheckpoint(f, n => { n.education_events.push(event); });
    reason(run(f), 'education_orchestration_binding_invalid'); assert.equal(f.s.writes, 0);
  }
  for (const value of [NaN, Infinity, -Infinity]) {
    const before = {learner_id: original.learner_id, education_events: []};
    const after = copy(before), event = copy(original); event.visit_budget.limit_minutes = value; after.education_events.push(event);
    assert.throws(() => core.preserveState(before, after), e => e.code === 'education_orchestration_binding_invalid');
  }
});
test('archived visit pauses retain their original clock and breakpoint without history rewrites', () => {
  const pause = copy(context.englishSyncFictionalVisitPause_());
  const before = {learner_id: pause.learner_id, education_events: [pause]};
  for (const change of [e => { e.visit_budget.limit_minutes = 14; }, e => { e.breakpoint.lesson_id = 'replacement'; }]) {
    const after = copy(before); change(after.education_events[0]);
    assert.throws(() => core.preserveState(before, after), e => e.code === 'existing_checkpoint_content_changed');
  }
});
test('teacher production and genuine learner-input receipts survive the existing publisher', () => {
  const f = educationFixture();
  const learner = f.base.learner_id, at = '2026-01-01T11:00:00Z';
  const order = {schema: 'english-teaching-work-order/1', id: 'fictional-work-later-lesson', learner_id: learner, kind: 'author_lesson', input_sha256: hash('fictional-course-input'), context: {node_id: 'school-node'}};
  const work = {id: 'fictional-produced-later-lesson', type: 'teaching_orchestration', action: 'work_result', learner_id: learner, occurred_at: at, evidence_ref: 'fictional-content-production', order, result: {schema: 'english-teaching-work-result/1', learner_id: learner, work_order_id: order.id, work_order_sha256: hash(json(order)), occurred_at: at, payload: {lesson: {id: 'later-lesson'}}}};
  const input = {id: 'fictional-actual-response', type: 'teaching_orchestration', action: 'learner_input', learner_id: learner, occurred_at: at, evidence_ref: 'fictional-original-answer', input: {type: 'classroom_response', learner_id: learner, evidence_ref: 'fictional-original-answer', text: 'Wednesday'}};
  const evidenceReview = {id: 'fictional-course-evidence-review', type: 'course_evidence_review', learner_id: learner, occurred_at: at, evidence_ref: 'fictional-new-score', course_id: 'school-course-one', report_sha256: hash('fictional-report'), decision: 'retain_course', reviewer: 'Fictional teacher', reason: 'Actual new evidence remains within the existing task scope.', next_action: 'Continue the prepared second lesson.'};
  updateCheckpoint(f, n => { n.education_events.push(work, input, evidenceReview); });
  assert.equal(run(f).status, 'verified');
  const saved = JSON.parse(f.s.read(JSON.parse(f.s.read(f.c.manifest_file_id).text).current_checkpoint.file_id).text);
  assert.deepEqual(saved.education_events.slice(-3), [work, input, evidenceReview]);
  for (const mutate of [r => { r.result.learner_id = 'WRONG'; }, r => { r.result.work_order_id = 'wrong-order'; }, r => { r.result.work_order_sha256 = 'missing'; }, r => { r.action = 'invent_consent'; }]) {
    const bad = educationFixture(); const altered = copy(work); mutate(altered);
    updateCheckpoint(bad, n => { n.education_events.push(altered); });
    reason(run(bad), 'education_orchestration_binding_invalid'); assert.equal(bad.s.writes, 0);
  }
});
test('optional catalogue activates from an absent or null pointer and empty legacy extensions remain valid', () => {
  const p = coursePlan();
  for (const present of [false, true]) {
    const initial = {active_goal_id: p.goal_id, goal_versions: [{id: p.goal_id, definition_sha256: p.goal_definition_sha256}], curriculum_plans: []};
    if (present) initial.active_curriculum_id = null;
    const f = fixture('FICTIONAL-LEARNER', initial);
    updateCheckpoint(f, n => { n.curriculum_plans.push(p); n.active_curriculum_id = p.id; });
    assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
  }
  const empty = courseFixture(); assert.equal(run(empty).status, 'verified');
});
test('approved course revision advances its pointer while preserving the complete old plan', () => {
  const first = coursePlan(), second = coursePlan('course-fictional-v2', first), f = courseFixture([first], first.id);
  const original = f.s.read('checkpoint-base').text;
  updateCheckpoint(f, n => { n.curriculum_plans.push(second); n.active_curriculum_id = second.id; });
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1); assert.equal(f.s.read('checkpoint-base').text, original);
  assert.deepEqual(JSON.parse(f.s.read('checkpoint-next').text).curriculum_plans[0], first);
});
test('approved teaching budget changes preserve goal seals, old course bytes and assessment evidence', () => {
  const first = coursePlan(), second = coursePlan('course-fictional-v2', first), f = courseFixture([first], first.id);
  second.teaching_budget = teachingBudget(second);
  second.teaching_budget.authorized_at = '2026-01-03T17:01:00+08:00';
  const original = f.s.read('checkpoint-base').text;
  updateCheckpoint(f, n => { n.curriculum_plans.push(second); n.active_curriculum_id = second.id; });
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
  const result = JSON.parse(f.s.read('checkpoint-next').text);
  assert.equal(f.s.read('checkpoint-base').text, original);
  assert.deepEqual(result.goal_versions, f.base.goal_versions);
  assert.deepEqual(result.sessions, f.base.sessions);
  assert.deepEqual(result.observations, f.base.observations);
});
test('teaching budgets require a revision and matching goal seal, approval and authorization instant', () => {
  const first = coursePlan();
  const cases = [
    [p => { p.teaching_budget.schema_version = '2.0'; }, 'curriculum_teaching_budget_invalid'],
    [p => { p.teaching_budget.baseline_goal_sha256 = hash('another goal'); }, 'curriculum_teaching_budget_binding_invalid'],
    [p => { p.teaching_budget.authorization_ref = 'unapproved'; }, 'curriculum_teaching_budget_binding_invalid'],
    [p => { p.teaching_budget.authorized_at = '2026-01-03T09:00:59Z'; }, 'curriculum_teaching_budget_binding_invalid'],
    [p => { p.teaching_budget.authorized_at = '2026-01-03T09:01:00'; }, 'curriculum_teaching_budget_binding_invalid'],
    [p => { p.teaching_budget.authorized_at = p.change.approved_at = '2025-12-31T09:01:00Z'; }, 'curriculum_teaching_budget_binding_invalid'],
    [p => { p.teaching_budget.reason = ''; }, 'curriculum_teaching_budget_binding_invalid'],
    [p => { p.teaching_budget.unit_minutes = {}; }, 'curriculum_teaching_budget_invalid'],
    [p => { p.teaching_budget.unit_minutes['fictional-unit'] = 0; }, 'curriculum_teaching_budget_invalid'],
    [p => { p.teaching_budget.unit_minutes['fictional-unit'] = '65'; }, 'curriculum_teaching_budget_invalid']
  ];
  for (const [change, expected] of cases) {
    const f = courseFixture([first], first.id), second = coursePlan('course-fictional-v2', first);
    second.teaching_budget = teachingBudget(second); change(second);
    updateCheckpoint(f, n => { n.curriculum_plans.push(second); n.active_curriculum_id = second.id; });
    reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
  const f = courseFixture(), p = coursePlan(), revised = coursePlan('course-fictional-v2', p);
  p.teaching_budget = teachingBudget(revised);
  updateCheckpoint(f, n => { n.curriculum_plans.push(p); n.active_curriculum_id = p.id; });
  reason(run(f), 'curriculum_teaching_budget_invalid'); assert.equal(f.s.writes, 0);
});
test('a revision cannot borrow a different goal course as its parent', () => {
  const first = coursePlan(), other = coursePlan('course-other-goal', first, 'goal-other'), f = courseFixture([first], first.id);
  updateCheckpoint(f, n => { n.goal_versions.push({id: other.goal_id, definition_sha256: other.goal_definition_sha256}); n.active_goal_id = other.goal_id; n.curriculum_plans.push(other); n.active_curriculum_id = other.id; });
  reason(run(f), 'accepted_goal_revision_required'); assert.equal(f.s.writes, 0);
});
test('current catalogue pointer cannot be cleared, deleted, malformed or directed outside the active goal', () => {
  const first = coursePlan();
  for (const [change, expected] of [[n => { n.active_curriculum_id = null; }, 'active_curriculum_required'], [n => { delete n.active_curriculum_id; }, 'existing_checkpoint_field_lost'], [n => { n.active_curriculum_id = 'missing-course'; }, 'active_curriculum_reference_invalid'], [n => { n.active_curriculum_id = []; }, 'active_curriculum_reference_invalid']]) {
    const f = courseFixture([first], first.id); updateCheckpoint(f, change); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
  const f = courseFixture([first], first.id), other = coursePlan('course-other-goal', null, 'goal-other');
  updateCheckpoint(f, n => { n.goal_versions.push({id: other.goal_id, definition_sha256: other.goal_definition_sha256}); n.curriculum_plans.push(other); n.active_curriculum_id = other.id; });
  reason(run(f), 'active_curriculum_reference_invalid'); assert.equal(f.s.writes, 0);
});
test('new catalogue needs learner, schema, seal binding and accepted-before-frozen evidence', () => {
  const cases = [[p => { p.learner_id = 'another-fictional-learner'; }, 'curriculum_identity_mismatch'], [p => { p.schema_version = '2.0'; }, 'curriculum_identity_mismatch'], [p => { delete p.definition_sha256; }, 'curriculum_seal_binding_required'], [p => { p.goal_definition_sha256 = '0'.repeat(64); }, 'curriculum_seal_binding_required'], [p => { p.acceptance_ref = ''; }, 'curriculum_acceptance_required'], [p => { p.accepted_at = '2026-01-02T09:00:00Z'; }, 'curriculum_acceptance_required']];
  for (const [change, expected] of cases) {
    const f = courseFixture(), p = coursePlan(); change(p); updateCheckpoint(f, n => { n.curriculum_plans.push(p); n.active_curriculum_id = p.id; });
    reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('replacement course cannot bypass an approved revision or its parent hash', () => {
  const first = coursePlan();
  const cases = [[p => { delete p.supersedes_plan_id; delete p.change; }, 'curriculum_revision_required'], [p => { delete p.change.approval_ref; }, 'curriculum_revision_approval_required'], [p => { p.change.prior_plan_sha256 = '0'.repeat(64); }, 'curriculum_revision_approval_required'], [p => { p.change.approved_at = '2026-01-04T09:00:00Z'; }, 'curriculum_revision_approval_required']];
  for (const [change, expected] of cases) {
    const f = courseFixture([first], first.id), second = coursePlan('course-fictional-v2', first); change(second);
    updateCheckpoint(f, n => { n.curriculum_plans.push(second); n.active_curriculum_id = second.id; });
    reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('superseded, duplicated and branched catalogues never become the active pointer', () => {
  const first = coursePlan(), second = coursePlan('course-fictional-v2', first);
  const rollback = courseFixture([first, second], second.id); updateCheckpoint(rollback, n => { n.active_curriculum_id = first.id; }); reason(run(rollback), 'active_curriculum_superseded');
  const duplicate = courseFixture([first], first.id); updateCheckpoint(duplicate, n => { n.curriculum_plans.push(copy(first)); }); reason(run(duplicate), 'curriculum_plan_id_invalid');
  const branch = courseFixture([first, second], second.id), third = coursePlan('course-fictional-other-branch', first);
  updateCheckpoint(branch, n => { n.curriculum_plans.push(third); n.active_curriculum_id = third.id; }); reason(run(branch), 'curriculum_revision_branch');
  for (const f of [rollback, duplicate, branch]) assert.equal(f.s.writes, 0);
});
test('frozen course content cannot be rewritten, extended in place or resealed under its old ID', () => {
  const first = coursePlan();
  const cases = [[p => { p.lessons[0].title = 'Silently changed'; }, 'existing_checkpoint_content_changed'], [p => { p.lessons.push({id: 'extra-lesson'}); }, 'frozen_curriculum_history_changed'], [p => { p.new_field = 'Silent extension'; }, 'frozen_curriculum_history_changed'], [p => { p.definition_sha256 = hash('different sealed content'); }, 'existing_checkpoint_content_changed']];
  for (const [change, expected] of cases) {
    const f = courseFixture([first], first.id); updateCheckpoint(f, n => { change(n.curriculum_plans[0]); }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('lesson and voice histories append normally while retaining every existing response and field', () => {
  const p = coursePlan(), initial = {active_goal_id: p.goal_id, goal_versions: [{id: p.goal_id, definition_sha256: p.goal_definition_sha256}], curriculum_plans: [p], active_curriculum_id: p.id, lesson_events: [{id: 'lesson-record-one', responses: ['ORIGINAL']}], voice_sessions: [{id: 'voice-record-one', transcript: 'ORIGINAL'}]};
  const good = fixture('FICTIONAL-LEARNER', initial);
  updateCheckpoint(good, n => { n.lesson_events.push({id: 'lesson-record-two'}); n.voice_sessions.push({id: 'voice-record-two'}); });
  assert.equal(run(good).status, 'verified'); assert.equal(good.s.writes, 1);
  const cases = [[n => { n.lesson_events = []; }, 'existing_checkpoint_history_lost'], [n => { n.voice_sessions[0].transcript = 'ALTERED'; }, 'existing_checkpoint_content_changed'], [n => { n.lesson_events[0].responses.push('EXTRA'); }, 'frozen_curriculum_history_changed']];
  for (const [change, expected] of cases) { const f = fixture('FICTIONAL-LEARNER', initial); updateCheckpoint(f, change); reason(run(f), expected); assert.equal(f.s.writes, 0); }
});
test('an active-goal switch without a bound accepted revision is rejected', () => {
  const first = coursePlan(), other = coursePlan('course-other-goal', null, 'goal-other'), f = courseFixture([first], first.id);
  updateCheckpoint(f, n => { n.goal_versions.push({id: other.goal_id, definition_sha256: other.goal_definition_sha256}); n.active_goal_id = other.goal_id; n.curriculum_plans.push(other); n.active_curriculum_id = other.id; });
  reason(run(f), 'accepted_goal_revision_required'); assert.equal(f.s.writes, 0);
});
test('a goal proposal can be archived without activating its goal, course, scores or forecast', () => {
  const g = goalChangeFixture(), f = adaptiveFixture();
  updateCheckpoint(f, n => { n.goal_proposals = [copy(g.proposal)]; n.goal_revisions = []; });
  assert.equal(run(f).status, 'verified');
  const state = JSON.parse(f.s.read('checkpoint-next').text);
  for (const field of ['active_goal_id', 'active_curriculum_id', 'active_forecast_id', 'goal_versions', 'observations', 'assessments', 'sessions', 'baseline_at']) assert.deepEqual(state[field], f.base[field]);
});
test('an accepted goal revision binds proposal, goal and course while preserving original evidence', () => {
  const g = goalChangeFixture(); acceptGoalFixture(g);
  assert.equal(run(g.f).status, 'verified'); assert.equal(g.f.s.writes, 1);
  const state = JSON.parse(g.f.s.read('checkpoint-next').text);
  assert.equal(state.active_goal_id, g.target.id);
  for (const field of ['observations', 'assessments', 'sessions', 'baseline_at', 'lesson_events', 'voice_sessions']) assert.deepEqual(state[field], g.f.base[field]);
  assert.deepEqual(state.goal_versions[0], g.f.base.goal_versions[0]);
});
test('forged acceptance, proposal binding, target binding and impact never publish', () => {
  const cases = [
    [n => { n.goal_revisions[0].authorization_kind = 'proposal'; }, 'goal_revision_acceptance_invalid'],
    [n => { n.goal_revisions[0].proposal_sha256 = '0'.repeat(64); }, 'goal_revision_proposal_invalid'],
    [n => { n.goal_revisions[0].to_plan_sha256 = '0'.repeat(64); }, 'goal_revision_target_invalid'],
    [n => { n.goal_revisions[0].mappings.push({unreviewed: true}); }, 'goal_revision_preview_changed'],
    [n => { n.goal_revisions[0].impact.scope = 'silently expanded'; }, 'goal_revision_preview_changed']
  ];
  for (const [change, expected] of cases) { const g = goalChangeFixture(); acceptGoalFixture(g); updateCheckpoint(g.f, change); reason(run(g.f), expected); assert.equal(g.f.s.writes, 0); }
});
test('goal proposals are immutable and accepted histories cannot branch', () => {
  const changed = goalChangeFixture(); acceptGoalFixture(changed);
  updateCheckpoint(changed.f, n => { n.goal_proposals[0].extra = 'silent edit'; });
  reason(run(changed.f), 'frozen_goal_change_history_changed'); assert.equal(changed.f.s.writes, 0);
  const branch = goalChangeFixture(); acceptGoalFixture(branch);
  updateCheckpoint(branch.f, n => { const duplicate = copy(n.goal_revisions[0]); duplicate.id += '-duplicate'; n.goal_revisions.push(duplicate); });
  reason(run(branch.f), 'goal_revision_branch'); assert.equal(branch.f.s.writes, 0);
});
test('goal changes invalidate the old active forecast before publication', () => {
  const g = goalChangeFixture(); acceptGoalFixture(g);
  updateCheckpoint(g.f, n => { n.active_forecast_id = 'fictional-old-forecast'; });
  reason(run(g.f), 'goal_change_forecast_must_refresh'); assert.equal(g.f.s.writes, 0);
});
test('historical lesson mappings in an accepted course must match the reviewed proposal', () => {
  const g = goalChangeFixture(); acceptGoalFixture(g);
  updateCheckpoint(g.f, n => { n.curriculum_plans[1].change.historical_lesson_mappings = [{from_plan_id: 'unreviewed-plan', from_plan_sha256: '0'.repeat(64), from_lesson_id: 'old', to_lesson_id: 'new'}]; });
  reason(run(g.f), 'goal_revision_historical_lessons_changed'); assert.equal(g.f.s.writes, 0);
});
test('a goal rollback cannot be performed by moving pointers back to historical records', () => {
  const g = goalChangeFixture(); acceptGoalFixture(g);
  const accepted = JSON.parse(g.f.s.read('checkpoint-next').text), rolledBack = copy(accepted);
  rolledBack.active_goal_id = g.first.goal_id; rolledBack.active_curriculum_id = g.first.id;
  assert.throws(() => core.preserveState(accepted, rolledBack), e => e.code === 'accepted_goal_revision_required');
});
test('callable goal cloud smoke leaves all Google services and learner state unused', () => {
  const isolated = vm.createContext({console});
  for (const service of ['DriveApp', 'PropertiesService', 'LockService', 'ScriptApp', 'Utilities', 'CacheService']) {
    Object.defineProperty(isolated, service, {get() { throw Error('Goal smoke attempted Google service access: ' + service); }});
  }
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), isolated);
  const result = isolated.testEnglishGoalChangeCompatibility();
  assert.equal(result.status, 'fictional_goal_change_compatibility_verified'); assert.equal(result.checks, 7);
  assert.equal(result.drive_writes, 0); assert.equal(result.production_configuration_changed, false); assert.equal(result.trigger_changes, 0);
});
test('a reviewed final reference publishes without copying or rewriting the original assessment', () => {
  const g = finalReferenceFixture(); acceptGoalFixture(g);
  assert.equal(run(g.f).status, 'verified'); assert.equal(g.f.s.writes, 1);
  const state = JSON.parse(g.f.s.read('checkpoint-next').text);
  assert.deepEqual(state.assessments, g.f.base.assessments);
  assert.deepEqual(state.goal_revisions[0].final_applicability, g.proposal.final_applicability);
});
test('final references require a structural revision, an original final and a prior explicit review', () => {
  const cases = [
    [p => { p.change_kind = 'goal_revision'; }, 'final_applicability_reference_invalid'],
    [p => { p.final_applicability.assessment_sha256 = ''; }, 'final_applicability_reference_invalid'],
    [p => { p.final_applicability.assessment_id = 'missing-final'; }, 'final_applicability_source_invalid'],
    [p => { p.final_applicability.review.conditions_match = false; }, 'final_applicability_review_invalid'],
    [p => { p.final_applicability.review.reviewed_at = '2026-01-05T10:00:00Z'; }, 'final_applicability_review_invalid']
  ];
  for (const [change, expected] of cases) {
    const g = finalReferenceFixture(), f = adaptiveFixture({assessments: [g.source], goal_proposals: [], goal_revisions: []});
    const proposal = copy(g.proposal); change(proposal);
    updateCheckpoint(f, n => { n.goal_proposals.push(proposal); }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('accepted final applicability must match the immutable proposal exactly', () => {
  for (const change of [n => { delete n.goal_revisions[0].final_applicability; }, n => { n.goal_revisions[0].final_applicability.review.reviewer = 'unreviewed substitution'; }]) {
    const g = finalReferenceFixture(); acceptGoalFixture(g); updateCheckpoint(g.f, change);
    reason(run(g.f), 'goal_revision_final_applicability_changed'); assert.equal(g.f.s.writes, 0);
  }
});
test('an accepted revision cannot change or omit the reviewed proposal kind', () => {
  for (const kind of ['goal_revision', 'rollback', undefined]) {
    const g = finalReferenceFixture(); acceptGoalFixture(g);
    updateCheckpoint(g.f, n => {
      if (kind === undefined) delete n.goal_revisions[0].change_kind;
      else n.goal_revisions[0].change_kind = kind;
    });
    reason(run(g.f), 'goal_revision_kind_changed'); assert.equal(g.f.s.writes, 0);
  }
});
test('reference revocation and source withdrawal append without altering original answers or scores', () => {
  for (const kind of ['revoke_reference', 'withdraw_source']) {
    const g = finalReferenceFixture(); acceptGoalFixture(g);
    updateCheckpoint(g.f, n => { n.assessment_applicability_events.push(finalApplicabilityEvent(g, kind)); });
    assert.equal(run(g.f).status, 'verified'); assert.equal(g.f.s.writes, 1);
    const state = JSON.parse(g.f.s.read('checkpoint-next').text);
    assert.deepEqual(state.assessments, g.f.base.assessments);
    assert.equal(state.assessment_applicability_events[0].kind, kind);
  }
});
test('invalid withdrawal identity, source, revision or chronology cannot publish', () => {
  const cases = [
    [r => { r.learner_id = 'ANOTHER-LEARNER'; }, 'assessment_applicability_event_invalid'],
    [r => { r.assessment_id = 'missing'; }, 'assessment_applicability_source_invalid'],
    [r => { r.revision_id = 'missing'; }, 'assessment_applicability_revision_invalid'],
    [r => { r.assessment_sha256 = 'f'.repeat(64); }, 'assessment_applicability_revision_invalid'],
    [r => { r.occurred_at = '2026-01-02T10:00:00Z'; }, 'assessment_applicability_revision_invalid'],
    [r => { r.kind = 'withdraw_source'; }, 'assessment_applicability_revision_invalid']
  ];
  for (const [change, expected] of cases) {
    const g = finalReferenceFixture(); acceptGoalFixture(g); const row = finalApplicabilityEvent(g); change(row);
    updateCheckpoint(g.f, n => { n.assessment_applicability_events.push(row); }); reason(run(g.f), expected); assert.equal(g.f.s.writes, 0);
  }
});
test('applicability withdrawal history is append-only and rejects duplicate IDs', () => {
  const g = finalReferenceFixture(); acceptGoalFixture(g);
  updateCheckpoint(g.f, n => { n.assessment_applicability_events.push(finalApplicabilityEvent(g)); });
  const prior = JSON.parse(g.f.s.read('checkpoint-next').text);
  const edit = copy(prior); edit.assessment_applicability_events[0].extra = 'silent amendment';
  assert.throws(() => core.preserveState(prior, edit), e => e.code === 'frozen_assessment_applicability_history_changed');
  const duplicate = copy(prior); duplicate.assessment_applicability_events.push(copy(duplicate.assessment_applicability_events[0]));
  assert.throws(() => core.preserveState(prior, duplicate), e => e.code === 'assessment_applicability_id_invalid');
});
test('callable final applicability cloud smoke requires no Google services or real learning records', () => {
  const isolated = vm.createContext({console});
  for (const service of ['DriveApp', 'PropertiesService', 'LockService', 'ScriptApp', 'Utilities', 'CacheService']) {
    Object.defineProperty(isolated, service, {get() { throw Error('Final smoke attempted Google service access: ' + service); }});
  }
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), isolated);
  const result = isolated.testEnglishFinalApplicabilityCompatibility();
  assert.equal(result.status, 'fictional_final_applicability_compatibility_verified'); assert.equal(result.checks, 9);
  assert.equal(result.drive_writes, 0); assert.equal(result.production_configuration_changed, false); assert.equal(result.trigger_changes, 0);
});
test('callable curriculum cloud smoke test uses no Google services or persistent state', () => {
  const isolated = vm.createContext({console});
  for (const service of ['DriveApp', 'PropertiesService', 'LockService', 'ScriptApp', 'Utilities']) {
    Object.defineProperty(isolated, service, {get() { throw Error('Smoke test attempted Google service access: ' + service); }});
  }
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), isolated);
  const result = isolated.testEnglishCurriculumCompatibility();
  assert.equal(result.status, 'fictional_curriculum_compatibility_verified'); assert.equal(result.checks, 6);
  assert.equal(result.drive_writes, 0); assert.equal(result.production_configuration_changed, false); assert.equal(result.trigger_changes, 0);
});
test('adaptive records publish through the same original manifest without changing goals or scores', () => {
  const f = adaptiveFixture(), policy = adaptationPolicy(), forecast = planningForecast(), event = adaptationEvent();
  event.authorization = {kind: 'policy', ref: policy.acceptance_ref}; event.policy_id = policy.id;
  const schedule = {...adaptationEvent('fictional-schedule'), kind: 'schedule', action: 'reschedule', lesson_ids: [], forecast_id: forecast.id, authorization: {kind: 'learner_request', ref: forecast.request_ref}};
  updateCheckpoint(f, n => { n.adaptation_policies.push(policy); n.planning_forecasts.push(forecast); n.active_forecast_id = forecast.id; n.readiness_events.push(readinessEvent()); n.adaptation_events.push(event, schedule); });
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
  assert.equal(f.s.read(f.c.manifest_file_id).sha256, f.s.read('candidate-file').sha256);
  const next = JSON.parse(f.s.read('checkpoint-next').text);
  for (const field of ['goal_versions', 'observations', 'assessments', 'sessions', 'learning_items']) assert.deepEqual(next[field], f.base[field]);
  assert.equal(f.s.read('checkpoint-base').text, f.baseRecord.text);
});
test('all optional adaptive arrays retain immutable prefixes and unique saved IDs', () => {
  const records = {adaptation_policies: adaptationPolicy(), adaptation_events: adaptationEvent(), planning_forecasts: planningForecast(), readiness_events: readinessEvent()};
  for (const [field, record] of Object.entries(records)) {
    const initial = {[field]: [record]}; if (field === 'planning_forecasts') initial.active_forecast_id = record.id;
    for (const [change, expected] of [
      [n => { n[field][0].silent_addition = true; }, 'frozen_adaptive_history_changed'],
      [n => { n[field].push(copy(record)); }, 'adaptive_record_id_invalid'],
      [n => { n[field] = []; }, 'existing_checkpoint_history_lost'],
      [n => { delete n[field]; }, 'existing_checkpoint_field_lost']
    ]) {
      const f = adaptiveFixture(initial); updateCheckpoint(f, change); reason(run(f), expected); assert.equal(f.s.writes, 0);
    }
    const malformed = adaptiveFixture(); updateCheckpoint(malformed, n => { n[field] = {}; }); reason(run(malformed), 'existing_checkpoint_content_changed'); assert.equal(malformed.s.writes, 0);
  }
  const legacy = courseFixture([coursePlan()], coursePlan().id);
  updateCheckpoint(legacy, n => { n.adaptation_policies = []; n.adaptation_events = []; n.planning_forecasts = []; n.readiness_events = []; n.active_forecast_id = null; });
  assert.equal(run(legacy).status, 'verified');
});
test('adaptive identity, optional schema and plan bindings fail closed before publishing', () => {
  const records = {adaptation_policies: adaptationPolicy(), adaptation_events: adaptationEvent(), planning_forecasts: planningForecast(), readiness_events: readinessEvent()};
  for (const [field, record] of Object.entries(records)) {
    for (const change of [r => { r.learner_id = 'FICTIONAL-OTHER'; }, r => { r.goal_id = 'missing-goal'; }, r => { r.schema_version = '2.0'; }]) {
      const f = adaptiveFixture(), bad = copy(record); change(bad);
      updateCheckpoint(f, n => { n[field].push(bad); if (field === 'planning_forecasts') n.active_forecast_id = bad.id; });
      reason(run(f), 'adaptive_identity_mismatch'); assert.equal(f.s.writes, 0);
    }
    if (field !== 'adaptation_policies') {
      const f = adaptiveFixture(), bad = {...record, plan_id: 'missing-plan'};
      updateCheckpoint(f, n => { n[field].push(bad); if (field === 'planning_forecasts') n.active_forecast_id = bad.id; });
      reason(run(f), 'adaptive_plan_binding_invalid'); assert.equal(f.s.writes, 0);
    }
  }
});
test('forecast pointer follows the latest current-plan record, permits stale history, and clears only for an inapplicable plan', () => {
  const first = planningForecast(), later = planningForecast('fictional-forecast-next', coursePlan(), 2);
  const good = adaptiveFixture({planning_forecasts: [first], active_forecast_id: first.id});
  updateCheckpoint(good, n => { n.planning_forecasts.push(later); n.active_forecast_id = later.id; }); assert.equal(run(good).status, 'verified');
  for (const pointer of [null, first.id, 'missing-forecast']) {
    const f = adaptiveFixture({planning_forecasts: [first], active_forecast_id: first.id});
    updateCheckpoint(f, n => { n.planning_forecasts.push(later); n.active_forecast_id = pointer; }); reason(run(f), 'active_forecast_latest_required'); assert.equal(f.s.writes, 0);
  }
  const stale = adaptiveFixture({planning_forecasts: [first], active_forecast_id: first.id});
  updateCheckpoint(stale, n => { n.readiness_events.push(readinessEvent()); }); assert.equal(run(stale).status, 'verified');
  const previous = coursePlan(), revised = coursePlan('fictional-plan-revised', previous);
  for (const [pointer, success] of [[null, true], [first.id, false]]) {
    const f = adaptiveFixture({planning_forecasts: [first], active_forecast_id: first.id});
    updateCheckpoint(f, n => { n.curriculum_plans.push(revised); n.active_curriculum_id = revised.id; n.active_forecast_id = pointer; });
    const out = run(f); if (success) assert.equal(out.status, 'verified'); else { reason(out, 'active_forecast_reference_invalid'); assert.equal(f.s.writes, 0); }
  }
});
test('forecast baselines never regress and hash, constraints and ordered ranges remain bound', () => {
  const first = planningForecast();
  const cases = [
    [r => { r.base_revision = 0; }, 'adaptive_forecast_revision_regressed'],
    [r => { r.base_revision = 3; }, 'adaptive_forecast_base_invalid'],
    [r => { r.base_checkpoint_sha256 = 'not-a-hash'; }, 'adaptive_forecast_base_invalid'],
    [r => { r.progress_sha256 = 'not-a-hash'; }, 'adaptive_forecast_progress_invalid'],
    [r => { r.plan_definition_sha256 = hash('another course'); }, 'adaptive_forecast_seal_invalid'],
    [r => { r.constraints.session_minutes = 4; }, 'adaptive_forecast_constraints_invalid'],
    [r => { r.constraints.weekly_minutes = 10; }, 'adaptive_forecast_constraints_invalid'],
    [r => { r.remaining_minutes.max_minutes = 1; }, 'adaptive_forecast_range_invalid']
  ];
  for (const [change, expected] of cases) {
    const f = adaptiveFixture({planning_forecasts: [first], active_forecast_id: first.id}), next = planningForecast('fictional-forecast-next'); change(next);
    updateCheckpoint(f, n => { n.planning_forecasts.push(next); n.active_forecast_id = next.id; }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
  const equal = adaptiveFixture({planning_forecasts: [first], active_forecast_id: first.id}), next = planningForecast('fictional-forecast-equal'); delete next.progress_sha256;
  updateCheckpoint(equal, n => { n.planning_forecasts.push(next); n.active_forecast_id = next.id; }); assert.equal(run(equal).status, 'verified');
});
test('policies keep goal seals, explicit acceptance, supported actions and chronological append order', () => {
  const first = adaptationPolicy();
  const cases = [
    [p => { p.goal_definition_sha256 = hash('another goal'); }, 'adaptive_policy_seal_invalid'],
    [p => { p.accepted_at = '2026-01-02T09:03:00Z'; }, 'adaptive_policy_acceptance_invalid'],
    [p => { p.acceptance_ref = ''; }, 'adaptive_policy_acceptance_invalid'],
    [p => { p.allowed_actions = ['grant_mastery']; }, 'adaptive_policy_bounds_invalid'],
    [p => { p.max_added_minutes = -1; }, 'adaptive_policy_bounds_invalid'],
    [p => { p.occurred_at = p.accepted_at = '2026-01-01T09:02:59Z'; }, 'adaptive_policy_order_invalid']
  ];
  for (const [change, expected] of cases) {
    const f = adaptiveFixture({adaptation_policies: [first]}), next = adaptationPolicy('fictional-policy-next'); change(next);
    updateCheckpoint(f, n => { n.adaptation_policies.push(next); }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('readiness evidence stays tied to an existing lesson and that plan active lifetime', () => {
  const first = coursePlan(), second = coursePlan('fictional-plan-revised', first);
  const cases = [
    [r => { r.lesson_id = 'missing-lesson'; }, 'adaptive_lesson_binding_invalid'],
    [r => { r.evidence_refs = []; }, 'adaptive_readiness_evidence_invalid'],
    [r => { r.evidence_refs = ['same', 'same']; }, 'adaptive_readiness_evidence_invalid'],
    [r => { r.status = 'mastered'; }, 'adaptive_readiness_evidence_invalid'],
    [r => { r.occurred_at = '2026-01-01T09:01:00Z'; }, 'adaptive_plan_time_invalid'],
    [r => { r.occurred_at = '2026-01-03T09:03:00Z'; }, 'adaptive_plan_time_invalid']
  ];
  for (const [change, expected] of cases) {
    const f = adaptiveFixture({curriculum_plans: [first, second], active_curriculum_id: second.id}), event = readinessEvent(); change(event);
    updateCheckpoint(f, n => { n.readiness_events.push(event); }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
  const f = adaptiveFixture({curriculum_plans: [first, second], active_curriculum_id: second.id});
  updateCheckpoint(f, n => { n.readiness_events.push(readinessEvent()); }); assert.equal(run(f).status, 'verified');
});
test('revision, policy, schedule and follow-up references bind to the same learner and goal', () => {
  const first = coursePlan(), second = coursePlan('fictional-plan-revised', first), policy = adaptationPolicy(), forecast = planningForecast(), decision = adaptationEvent();
  const revision = {...adaptationEvent('fictional-revision'), kind: 'revision', target_plan_id: second.id, added_minutes: 15, occurred_at: second.frozen_at, authorization: {kind: 'learner_request', ref: second.change.approval_ref}};
  const schedule = {...adaptationEvent('fictional-schedule'), kind: 'schedule', action: 'reschedule', lesson_ids: [], forecast_id: forecast.id, authorization: {kind: 'learner_request', ref: forecast.request_ref}};
  const follow = {...adaptationEvent('fictional-follow-up'), kind: 'follow_up', trigger: {kind: 'follow_up', detail: 'Fictional follow-up', evidence_refs: ['fictional-evidence']}, follow_up_of: decision.id, outcome: 'still_needs_support'};
  const cases = [
    [revision, e => { e.target_plan_id = first.id; }, 'adaptive_target_plan_invalid'],
    [revision, e => { e.added_minutes = -1; }, 'adaptive_revision_budget_invalid'],
    [revision, e => { e.authorization.ref = 'another-approval'; }, 'adaptive_authorization_invalid'],
    [revision, e => { e.authorization.kind = 'proposal'; }, 'adaptive_authorization_invalid'],
    [schedule, e => { e.forecast_id = 'missing-forecast'; }, 'adaptive_forecast_binding_invalid'],
    [schedule, e => { e.authorization.ref = 'another-request'; }, 'adaptive_authorization_invalid'],
    [follow, e => { e.follow_up_of = e.id; }, 'adaptive_follow_up_binding_invalid'],
    [follow, e => { e.outcome = 'mastered'; }, 'adaptive_follow_up_binding_invalid'],
    [decision, e => { e.id += '-invalid'; e.authorization = {kind: 'policy', ref: policy.acceptance_ref}; e.policy_id = 'missing-policy'; }, 'adaptive_policy_binding_invalid'],
    [decision, e => { e.id += '-invalid'; e.trigger.evidence_refs = []; }, 'adaptive_trigger_evidence_invalid']
  ];
  const initial = {curriculum_plans: [first, second], active_curriculum_id: second.id, adaptation_policies: [policy], adaptation_events: [decision], planning_forecasts: [forecast]};
  const good = adaptiveFixture(initial);
  updateCheckpoint(good, n => { n.adaptation_events.push(revision, schedule, follow); }); assert.equal(run(good).status, 'verified');
  for (const [record, change, expected] of cases) {
    const f = adaptiveFixture(initial), bad = copy(record); change(bad);
    updateCheckpoint(f, n => { n.adaptation_events.push(bad); }); reason(run(f), expected); assert.equal(f.s.writes, 0);
  }
});
test('callable adaptive cloud smoke is pure memory, preserves evidence and leaves every Google service unused', () => {
  const isolated = vm.createContext({console});
  for (const service of ['DriveApp', 'PropertiesService', 'LockService', 'ScriptApp', 'Utilities', 'CacheService']) {
    Object.defineProperty(isolated, service, {get() { throw Error('Adaptive smoke attempted Google service access: ' + service); }});
  }
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), isolated);
  const result = isolated.testEnglishAdaptiveCompatibility();
  assert.equal(result.status, 'fictional_adaptive_compatibility_verified'); assert.equal(result.checks, 12);
  assert.equal(result.drive_writes, 0); assert.equal(result.production_configuration_changed, false); assert.equal(result.trigger_changes, 0); assert.equal(result.mastery_changes, 0);
});
test('same ID with identical bytes across Drive IDs coalesces and archives every alias', () => {
  const f = fixture(); const r = f.s.read('request-file'); f.s.put('duplicate-request-file', f.c.inbox_folder_id, r.name, r.text);
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
  assert.equal(f.s.read('duplicate-request-file').parents[0], f.c.journal_folder_id);
  assert.equal(f.s.read('request-file').parents[0], f.c.journal_folder_id);
  assert.equal(f.s.named('verification-').length, 1);
});
test('same logical request ID with divergent bytes stays pending', () => {
  const f = fixture(); const q = copy(f.q); q.note = 'different bytes'; f.s.put('duplicate-request-file', f.c.inbox_folder_id, 'sync-request-' + q.request_id + '.json', q);
  reason(run(f), 'duplicate_request_identity'); assert.equal(f.s.writes, 0); assert.equal(f.s.named('sync-status-').length, 2);
});
test('different valid branches from one baseline remain pending without choosing a winner', () => {
  const f = fixture(); const next = {...copy(f.next), fictional_branch: 'other'}; const cp = f.s.put('checkpoint-other', f.c.checkpoints_folder_id, 'other.json', next);
  const candidate = copy(f.candidate); candidate.current_checkpoint = {file_id: cp.id, file_sha256: cp.sha256}; const m = f.s.put('candidate-other', f.c.inbox_folder_id, 'candidate-other.json', candidate);
  const q = copy(f.q); q.request_id = 'fictional-request-0002'; q.candidate_manifest = {file_id: m.id, file_sha256: m.sha256}; f.s.put('request-other', f.c.inbox_folder_id, 'sync-request-' + q.request_id + '.json', q);
  const out = run(f); reason(out, 'competing_candidates'); assert.equal(f.s.writes, 0); assert.equal(f.s.named('sync-journal-').length, 0);
});
test('receipt failure after committed content recovers without another manifest write', () => {
  const f = fixture(); f.s.hooks.beforeCreate = name => { if (name.startsWith('verification-')) throw Error('injected receipt outage'); };
  const first = run(f); assert.equal(first.status, 'pending'); assert.equal(first.write_attempted, true); assert.equal(f.s.writes, 1); assert.equal(f.s.named('sync-journal-').length, 1); assert.equal(f.s.named('verification-').length, 0);
  delete f.s.hooks.beforeCreate;
  assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1); assert.equal(f.s.named('verification-').length, 1);
});
test('recovery accepts an identical reuploaded alias after the original request vanished from inbox', () => {
  const f = fixture(); f.s.hooks.beforeCreate = name => { if (name.startsWith('verification-')) throw Error('receipt outage'); }; run(f);
  const r = f.s.read('request-file'); f.s.files.get(r.id).parents = [f.c.journal_folder_id]; f.s.put('retry-alias-file', f.c.inbox_folder_id, r.name, r.text);
  delete f.s.hooks.beforeCreate; assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1); assert.equal(f.s.read('retry-alias-file').parents[0], f.c.journal_folder_id);
});
test('uncertain provider exception after actual write is distinguished and safely recovered', () => {
  const f = fixture(); f.s.hooks.afterWrite = () => { throw Error('network response lost'); };
  const first = run(f); assert.equal(first.write_attempted, true); assert.equal(first.writes, 0); assert.equal(f.s.writes, 1);
  delete f.s.hooks.afterWrite; assert.equal(run(f).status, 'verified'); assert.equal(f.s.writes, 1);
});
test('receipt already created before response loss is reused on retry', () => {
  const f = fixture(); f.s.hooks.afterCreate = name => { if (name.startsWith('verification-')) throw Error('receipt response lost'); };
  run(f); delete f.s.hooks.afterCreate;
  const second = run(f); assert(second.results.some(r => r.status === 'already_verified')); assert.equal(f.s.writes, 1); assert.equal(f.s.named('verification-').length, 1);
});
test('fresh baseline change immediately before write stops publication', () => {
  const f = fixture(); f.s.hooks.readCurrent = (n, s) => { if (n === 2) s.rewrite(f.c.manifest_file_id, m => { m.external_change = true; }); };
  reason(run(f), 'baseline_changed'); assert.equal(f.s.writes, 0); assert.equal(f.s.named('verification-').length, 0);
});
test('readback mismatch never emits a verified receipt or rolls back newer bytes', () => {
  const f = fixture(); f.s.hooks.afterWrite = s => { s.rewrite(f.c.manifest_file_id, m => { m.external_change = true; }); };
  reason(run(f), 'manifest_readback_mismatch'); assert.equal(f.s.named('verification-').length, 0);
  const observed = f.s.read(f.c.manifest_file_id).sha256; delete f.s.hooks.afterWrite;
  reason(run(f), 'publication_outcome_needs_reconciliation'); assert.equal(f.s.read(f.c.manifest_file_id).sha256, observed); assert.equal(f.s.writes, 1);
});
test('old verified retries never roll the manifest backward after a later revision', () => {
  const f = fixture(); run(f); const later = advanceAgain(f); f.s.files.get('request-file').parents = [f.c.inbox_folder_id];
  const out = run(f); assert(out.results.some(r => r.status === 'already_verified')); assert.equal(f.s.read(f.c.manifest_file_id).sha256, later.sha256); assert.equal(f.s.writes, 1);
});
test('old prepared requests without receipts cannot overwrite a later revision', () => {
  const f = fixture(); f.s.hooks.beforeCreate = name => { if (name.startsWith('verification-')) throw Error('receipt outage'); }; run(f); delete f.s.hooks.beforeCreate;
  const later = advanceAgain(f); reason(run(f), 'publication_outcome_needs_reconciliation'); assert.equal(f.s.read(f.c.manifest_file_id).sha256, later.sha256); assert.equal(f.s.writes, 1);
});
test('pending status is durable, explicitly unverified, and deduplicates repeated polls', () => {
  const f = fixture(); f.s.rewrite(f.c.manifest_file_id, m => { m.external_change = true; });
  const first = run(f); reason(first, 'baseline_changed'); assert.equal(f.s.named('sync-status-').length, 1);
  const notice = JSON.parse(f.s.named('sync-status-')[0].text); assert.equal(notice.status, 'pending_sync'); assert.equal(notice.request_sha256, f.s.read('request-file').sha256);
  const count = f.s.created; run(f); assert.equal(f.s.created, count); assert.equal(f.s.writes, 0); assert.equal(f.s.read('request-file').parents[0], f.c.inbox_folder_id);
});
test('provider failure while saving pending notice retains queue without claiming durable status', () => {
  const f = fixture(); updateRequest(f, q => { q.base_revision = 99; }); f.s.hooks.beforeCreate = () => { throw Error('provider offline'); };
  const out = run(f); assert(out.results.some(r => r.status_record_pending)); assert.equal(f.s.writes, 0); assert.equal(f.s.read('request-file').parents[0], f.c.inbox_folder_id);
});
test('execution budget expires after journal preparation without writing manifest', () => {
  const f = fixture(); let ticks = 0; const out = run(f, () => now() + 50000 * ticks++);
  reason(out, 'execution_budget_exhausted'); assert.equal(f.s.writes, 0); assert.equal(f.s.named('sync-journal-').length, 1);
});
test('partial archive failure leaves verified receipt and allows cleanup retry', () => {
  const f = fixture(); f.s.hooks.archive = () => { throw Error('move interrupted'); };
  assert.equal(run(f).status, 'pending'); assert.equal(f.s.named('verification-').length, 1); delete f.s.hooks.archive;
  assert(run(f).results.some(r => r.status === 'already_verified')); assert.equal(f.s.writes, 1); assert.equal(f.s.read('request-file').parents[0], f.c.journal_folder_id);
});
test('duplicate named journals and malformed JSON are rejected', () => {
  const f = fixture(); const name = 'sync-journal-' + f.q.request_id + '.json'; f.s.put('journal-one', f.c.journal_folder_id, name, {}); f.s.put('journal-two', f.c.journal_folder_id, name, {});
  reason(run(f), 'duplicate_named_evidence'); assert.equal(f.s.writes, 0);
  for (const text of ['{"key":1,"key":2}', '{"nested":{"key":1,"key":2}}', '{"__proto__":1,"__proto__":2}']) assert.throws(() => core.parse(text), /duplicate_json_key/);
  assert.throws(() => core.parse('{"value":1e400}'), /nonfinite_json_number/);
  assert.throws(() => core.parse('{"value":1,}'), /invalid_json/);
  assert.equal(core.parse('{"unicode":"示例", "values":[true,null,3]}').unicode, '示例');
});

// Exercise the real Apps Script adapter boundary with minimal fake Google APIs.
test('adapter refuses out-of-folder or converted files before downloading their bytes', () => {
  const f = fixture(); let blobReads = 0;
  const iterator = values => { let i = 0; return {hasNext: () => i < values.length, next: () => values[i++]}; };
  let parent = 'outside-folder', mime = 'application/json';
  context.DriveApp = {getFileById: () => ({getParents: () => iterator([{getId: () => parent}]), isTrashed: () => false, getMimeType: () => mime, getSize: () => 5, getBlob: () => { blobReads++; throw Error('must not download'); }})};
  const adapter = context.englishSyncStore_(f.c);
  assert.throws(() => adapter.read('untrusted-id'), /file_outside_allowed_folder/); assert.equal(blobReads, 0);
  parent = f.c.inbox_folder_id; mime = 'application/vnd.google-apps.document'; assert.throws(() => adapter.read('untrusted-id'), /file_must_be_untrashed_blob/); assert.equal(blobReads, 0);
});
test('manifest writer is guarded, has no network client and no public web endpoint', () => {
  const f = fixture(); let writes = 0;
  context.DriveApp = {getFileById: id => { assert.equal(id, f.c.manifest_file_id); return {setContent: () => writes++}; }};
  const adapter = context.englishSyncStore_(f.c);
  assert.throws(() => adapter.writeManifest({...f.c, publisher_mode: 'direct_api'}, '{}'), /publisher_inactive/);
  assert.throws(() => adapter.writeManifest({...f.c, enabled: false}, '{}'), /publisher_inactive/);
  adapter.writeManifest(f.c, '{}'); assert.equal(writes, 1);
  const source = fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8');
  assert(!/function\s+do(?:Get|Post)\s*\(/.test(source)); assert(!/UrlFetchApp|script\.external_request/.test(source));
  const scopes = JSON.parse(fs.readFileSync(path.join(__dirname, 'appsscript.json'))).oauthScopes;
  assert.equal(scopes.length, 2); assert(!scopes.some(s => s.includes('external_request')));
});

// Host wrappers use the same real publishing core and an isolated fake store.
// Production configuration and every trigger are observed for unintended edits.
const resourceFields = ['hub_folder_id', 'manifest_file_id', 'checkpoints_folder_id', 'events_folder_id', 'inbox_folder_id', 'receipts_folder_id', 'journal_folder_id'];
function sandboxHost() {
  const f = fixture('FICTIONAL-SYNC-TEST-HOST');
  const production = {...f.c, learner_id: 'FICTIONAL-PRODUCTION-CONFIG-ONLY'};
  resourceFields.forEach(key => { production[key] = 'production-' + f.c[key]; });
  const state = {properties: {ENGLISH_SYNC_CONFIG: json(production), ENGLISH_SYNC_SANDBOX_CONFIG: json(f.c)}, propertyReads: [], propertyWrites: [], storeRequests: [], triggers: [], created: [], deleted: [], held: false, releases: 0, busy: false};
  const trigger = handler => ({getHandlerFunction: () => handler});
  state.triggers.push(trigger('runEnglishSyncOnce'), trigger('unrelatedTask'));
  const lock = {
    tryLock(ms) { assert.equal(ms, 1000); assert.equal(state.held, false); if (state.busy) return false; state.held = true; return true; },
    waitLock(ms) { assert.equal(ms, 1000); assert.equal(state.held, false); state.held = true; },
    releaseLock() { assert.equal(state.held, true); state.held = false; state.releases++; }
  };
  const host = vm.createContext({console: {log() {}}, LockService: {getScriptLock: () => lock},
    PropertiesService: {getScriptProperties: () => ({
      getProperty(key) { assert.equal(state.held, true); state.propertyReads.push(key); return state.properties[key] || null; },
      setProperty(key, value) { state.propertyWrites.push({key, value}); throw Error('configuration must remain unchanged'); }
    })},
    ScriptApp: {
      getProjectTriggers() { assert.equal(state.held, true); return state.triggers.slice(); },
      newTrigger(handler) {
        assert.equal(state.held, true); let delay;
        const builder = {timeBased() { return builder; }, after(ms) { delay = ms; return builder; }, create() {
          assert.equal(state.held, true); const t = trigger(handler); state.triggers.push(t); state.created.push({handler, delay}); return t;
        }};
        return builder;
      },
      deleteTrigger(t) { assert.equal(state.held, true); state.deleted.push(t); state.triggers = state.triggers.filter(value => value !== t); }
    }
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), host, {filename: 'Code.gs'});
  host.englishSyncStore_ = c => {
    assert.equal(state.held, true); state.storeRequests.push(copy(c)); assert.deepEqual(copy(c), f.c); return f.s;
  };
  return {f, production, state, host, trigger};
}
function queueSandboxAdvance(h) {
  const {f} = h, baseRecord = f.s.read(f.c.manifest_file_id), base = JSON.parse(baseRecord.text);
  const checkpoint = JSON.parse(f.s.read(base.current_checkpoint.file_id).text);
  const revision = base.revision + 1, eventId = 'event-fictional-host-' + revision;
  const event = f.s.put('host-event-' + revision, f.c.events_folder_id, eventId + '.json', {event_id: eventId, learner_id: f.c.learner_id, protocol_version: f.c.protocol_version, base_revision: base.revision, base_checkpoint_sha256: base.current_checkpoint.file_sha256, kind: 'fictional_host_transport_test', occurred_at: '2026-01-02T12:00:00Z'});
  checkpoint.revision = revision; checkpoint.event_ids.push(eventId);
  checkpoint.restoration_history.push({base_revision: base.revision, base_checkpoint_sha256: base.current_checkpoint.file_sha256, source_manifest_sha256: baseRecord.sha256, applied_event_ids: [eventId]});
  const next = f.s.put('host-checkpoint-' + revision, f.c.checkpoints_folder_id, 'host-state-' + revision + '.json', checkpoint);
  const candidate = copy(base); candidate.revision = revision; candidate.previous_checkpoint = {...base.current_checkpoint, revision: base.revision}; candidate.current_checkpoint = {file_id: next.id, file_sha256: next.sha256}; candidate.last_event_id = eventId; candidate.written_at = '2026-01-02T12:00:00Z'; candidate.derived_views = {...base.derived_views, status: 'pending_refresh', target_checkpoint_revision: revision};
  const candidateRecord = f.s.put('host-candidate-' + revision, f.c.inbox_folder_id, 'host-candidate-' + revision + '.json', candidate);
  const requestId = 'fictional-host-request-' + revision;
  const request = f.s.put('host-request-' + revision, f.c.inbox_folder_id, 'sync-request-' + requestId + '.json', {request_schema: 'english-sync-request/1', request_id: requestId, learner_id: f.c.learner_id, manifest_file_id: f.c.manifest_file_id, base_revision: base.revision, expected_manifest_sha256: baseRecord.sha256, base_checkpoint: {file_id: base.current_checkpoint.file_id, file_sha256: base.current_checkpoint.file_sha256}, candidate_manifest: {file_id: candidateRecord.id, file_sha256: candidateRecord.sha256}, events: [{event_id: eventId, file_id: event.id, file_sha256: event.sha256}]});
  return {request, candidateRecord, next, event};
}

test('generic sandbox queue advances beyond the fixed smoke test and retries without production changes', () => {
  const h = sandboxHost(), properties = copy(h.state.properties), triggers = h.state.triggers.slice();
  assert.equal(h.host.runEnglishSyncSandboxQueueOnce().status, 'verified');
  const next = queueSandboxAdvance(h);
  const out = h.host.runEnglishSyncSandboxQueueOnce(); assert.equal(out.status, 'verified'); assert.equal(out.writes, 1);
  assert.equal(JSON.parse(h.f.s.read(h.f.c.manifest_file_id).text).revision, 3);
  assert.equal(h.f.s.read(h.f.c.manifest_file_id).sha256, next.candidateRecord.sha256);
  for (const r of [h.f.baseRecord, h.f.nextRecord, h.f.eventRecord, next.next, next.event]) assert.equal(h.f.s.read(r.id).text, r.text);
  h.f.s.put('host-identical-retry', h.f.c.inbox_folder_id, next.request.name, next.request.text);
  const retry = h.host.runEnglishSyncSandboxQueueOnce(); assert.equal(retry.writes, 0); assert(retry.results.some(r => r.status === 'already_verified'));
  assert.equal(h.f.s.writes, 2); assert.equal(h.f.s.read(h.f.c.manifest_file_id).sha256, next.candidateRecord.sha256);
  assert.deepEqual(h.state.properties, properties); assert.deepEqual(h.state.propertyWrites, []); assert.deepEqual(h.state.triggers, triggers);
  assert.equal(h.state.releases, 3); assert.equal(h.state.held, false);
});
test('every sandbox resource is isolated from every production resource before storage access', () => {
  for (const sandboxField of resourceFields) for (const productionField of resourceFields) {
    const h = sandboxHost(), c = copy(h.f.c); c[sandboxField] = h.production[productionField]; h.state.properties.ENGLISH_SYNC_SANDBOX_CONFIG = json(c);
    assert.throws(() => h.host.runEnglishSyncSandboxQueueOnce(), /sandbox_resource_overlap/);
    assert.equal(h.state.storeRequests.length, 0); assert.equal(h.f.s.writes, 0); assert.equal(h.state.propertyWrites.length, 0); assert.equal(h.state.releases, 1);
  }
});
test('sandbox rejects missing configurations, non-fictional identities and the production learner', () => {
  for (const [key, error] of [['ENGLISH_SYNC_SANDBOX_CONFIG', /sandbox_configuration_required/], ['ENGLISH_SYNC_CONFIG', /production_configuration_required/]]) {
    const h = sandboxHost(); delete h.state.properties[key]; assert.throws(() => h.host.runEnglishSyncSandboxQueueOnce(), error); assert.equal(h.state.storeRequests.length, 0); assert.equal(h.state.releases, 1);
  }
  for (const learner of ['REAL-LEARNER', 'FICTIONAL-SYNC-TEST-', 'X-FICTIONAL-SYNC-TEST-valid', 'FICTIONAL-SYNC-TEST-valid extra']) {
    const h = sandboxHost(); h.state.properties.ENGLISH_SYNC_SANDBOX_CONFIG = json({...h.f.c, learner_id: learner});
    assert.throws(() => h.host.runEnglishSyncSandboxQueueOnce(), /sandbox_identity_required/); assert.equal(h.state.storeRequests.length, 0); assert.equal(h.state.releases, 1);
  }
  const h = sandboxHost(); h.state.properties.ENGLISH_SYNC_CONFIG = json({...h.production, learner_id: h.f.c.learner_id});
  assert.throws(() => h.host.runEnglishSyncSandboxQueueOnce(), /sandbox_identity_must_differ/); assert.equal(h.state.storeRequests.length, 0);
});
test('sandbox runner respects a busy project lock and releases it after storage failure', () => {
  const h = sandboxHost(); h.state.busy = true; assert.deepEqual(copy(h.host.runEnglishSyncSandboxQueueOnce()), {status: 'busy', writes: 0});
  assert.equal(h.state.propertyReads.length, 0); assert.equal(h.state.storeRequests.length, 0); assert.equal(h.state.releases, 0);
  h.state.busy = false; h.host.englishSyncStore_ = () => { throw Error('injected storage failure'); };
  assert.throws(() => h.host.runEnglishSyncSandboxQueueOnce(), /injected storage failure/); assert.equal(h.state.held, false); assert.equal(h.state.releases, 1);
});
test('sandbox one-shot trigger installation is idempotent and preserves production schedules', () => {
  const h = sandboxHost(), originals = h.state.triggers.slice(), properties = copy(h.state.properties);
  const first = h.host.installEnglishSyncSandboxOnceTrigger(); assert.equal(first.status, 'installed'); assert.equal(first.minimum_delay_ms, 60000);
  assert.equal(h.host.installEnglishSyncSandboxOnceTrigger().status, 'unchanged');
  assert.deepEqual(h.state.created, [{handler: 'runEnglishSyncSandboxQueueOnce', delay: 60000}]); assert.equal(h.state.deleted.length, 0);
  originals.forEach(t => assert(h.state.triggers.includes(t))); assert.equal(h.state.triggers.length, originals.length + 1);
  assert.deepEqual(h.state.properties, properties); assert.equal(h.state.propertyWrites.length, 0); assert.equal(h.state.releases, 2);
});
test('sandbox trigger installation fails closed on duplicate, inactive or overlapping configuration', () => {
  const duplicate = sandboxHost(); duplicate.state.triggers.push(duplicate.trigger('runEnglishSyncSandboxQueueOnce'), duplicate.trigger('runEnglishSyncSandboxQueueOnce'));
  assert.throws(() => duplicate.host.installEnglishSyncSandboxOnceTrigger(), /duplicate_sandbox_triggers/); assert.equal(duplicate.state.created.length, 0); assert.equal(duplicate.state.deleted.length, 0);
  for (const change of [{enabled: false}, {publisher_mode: 'direct_api'}]) {
    const h = sandboxHost(); h.state.properties.ENGLISH_SYNC_SANDBOX_CONFIG = json({...h.f.c, ...change});
    assert.throws(() => h.host.installEnglishSyncSandboxOnceTrigger(), /publisher_inactive/); assert.equal(h.state.created.length, 0); assert.equal(h.state.storeRequests.length, 0); assert.equal(h.state.releases, 1);
  }
  const overlap = sandboxHost(); overlap.state.properties.ENGLISH_SYNC_SANDBOX_CONFIG = json({...overlap.f.c, events_folder_id: overlap.production.manifest_file_id});
  assert.throws(() => overlap.host.installEnglishSyncSandboxOnceTrigger(), /sandbox_resource_overlap/); assert.equal(overlap.state.created.length, 0); assert.equal(overlap.state.storeRequests.length, 0);
});
test('sandbox trigger cleanup removes only its handler even when configurations are unavailable', () => {
  const h = sandboxHost(), originals = h.state.triggers.slice(); h.state.properties = {};
  h.state.triggers.push(h.trigger('runEnglishSyncSandboxQueueOnce'), h.trigger('runEnglishSyncSandboxQueueOnce'));
  const out = h.host.removeEnglishSyncSandboxTriggers(); assert.equal(out.count, 2); assert.equal(out.production_triggers_changed, false);
  assert.deepEqual(h.state.triggers, originals); assert.equal(h.state.propertyReads.length, 0); assert.equal(h.state.propertyWrites.length, 0);
  assert(h.state.deleted.every(t => t.getHandlerFunction() === 'runEnglishSyncSandboxQueueOnce'));
  assert.equal(h.host.removeEnglishSyncSandboxTriggers().count, 0); assert.equal(h.state.releases, 2);
});
console.log('\n' + passed + ' local tests passed. No cloud deployment or real learner publication performed.');

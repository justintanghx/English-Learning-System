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
function fixture() {
  const c = {config_version: '1', enabled: true, publisher_mode: 'apps_script', write_transport: 'driveapp_single_writer', trigger_interval_minutes: 15, learner_id: 'FICTIONAL-LEARNER', protocol_version: '1.0.1', schema_version: '1.0', hub_folder_id: 'hub-folder', manifest_file_id: 'manifest-file', checkpoints_folder_id: 'checkpoints-folder', events_folder_id: 'events-folder', inbox_folder_id: 'inbox-folder', receipts_folder_id: 'receipts-folder', journal_folder_id: 'journal-folder'};
  const s = new Store(c);
  const base = {learner_id: c.learner_id, protocol_version: c.protocol_version, schema_version: c.schema_version, revision: 1, status: 'diagnosing', event_ids: ['event-fictional-before'], sync: {manifest_file_id: c.manifest_file_id, status: 'pending_sync'}, fictional_note: 'Storage fixture only; no teaching or assessment.', goal_versions: [{id: 'goal-fictional', intent: 'fictional preservation test'}], sessions: [{id: 'session-fictional', responses: [{item_id: 'item-fictional', response: 'ORIGINAL', score: 1}]}], observations: [], assessments: [], learning_items: [], event_history: [{event_id: 'event-fictional-before', event: {note: 'retain this evidence'}}], restoration_history: [{base_revision: 0, note: 'retain prior provenance'}], profile: {display_name: 'Fictional', custom: {must_survive: true}}, baseline_at: {reading: '2025-12-31T12:00:00Z'}, diagnostic: {next_block: 'fictional-next', goal_intent: {intent: 'fictional'}, blocks: [{responses: ['ORIGINAL']}]}, custom_extension: {prior_records: [{value: 'ORIGINAL'}]}};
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
function advanceAgain(f) {
  const state = copy(f.next); state.revision = 3; state.event_ids.push('event-fictional-later');
  const r = f.s.put('checkpoint-later', f.c.checkpoints_folder_id, 'state-r0003-fictional.json', state);
  const m = copy(f.candidate); m.revision = 3; m.current_checkpoint = {file_id: r.id, file_sha256: r.sha256}; m.last_event_id = 'event-fictional-later';
  return f.s.put(f.c.manifest_file_id, f.c.hub_folder_id, 'manifest.json', m);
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
console.log('\n' + passed + ' local tests passed. No cloud deployment or real learner publication performed.');

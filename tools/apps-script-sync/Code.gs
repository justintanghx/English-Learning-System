/* English archive publisher. Private script; no doGet/doPost endpoint.
 * Configuration belongs in ScriptProperties.ENGLISH_SYNC_CONFIG, never source.
 * All content checks bind raw UTF-8 bytes. No teaching or scoring is performed.
 */
var EnglishSync = (function () {
  'use strict';
  var HASH = /^[0-9a-f]{64}$/;
  var ID = /^[A-Za-z0-9_-]{3,200}$/;
  var REQUEST_ID = /^[A-Za-z0-9_-]{8,100}$/;
  var MIME = ['application/json', 'text/plain', 'application/octet-stream'];
  function fail(code) { var e = new Error(code); e.code = code; throw e; }
  function requireThat(test, code) { if (!test) fail(code); }
  function object(v) { return v !== null && typeof v === 'object' && !Array.isArray(v); }
  function integer(v) { return Number.isSafeInteger(v) && v >= 0; }
  function same(a, b) {
    if (a === b) return true;
    if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every(function (v, i) { return same(v, b[i]); });
    if (!object(a) || !object(b)) return false;
    var ak = Object.keys(a).sort(), bk = Object.keys(b).sort();
    return same(ak, bk) && ak.every(function (k) { return same(a[k], b[k]); });
  }
  function keepExisting(before, after) {
    // Same conservative structural rule as learning_archive.keep_existing:
    // old records and extension values survive; new keys/records may be added.
    if (object(before) && object(after)) {
      Object.keys(before).forEach(function (key) {
        requireThat(Object.prototype.hasOwnProperty.call(after, key), 'existing_checkpoint_field_lost');
        keepExisting(before[key], after[key]);
      });
    } else if (Array.isArray(before) && Array.isArray(after)) {
      requireThat(after.length >= before.length, 'existing_checkpoint_history_lost');
      before.forEach(function (value, i) { keepExisting(value, after[i]); });
    } else requireThat(same(before, after), 'existing_checkpoint_content_changed');
  }
  function curriculumPointer(before, after) {
    var extensions = ['curriculum_plans', 'active_curriculum_id', 'lesson_events', 'voice_sessions'];
    if (!extensions.some(function (key) { return before[key] !== undefined || after[key] !== undefined; })) return;
    function text(value) { return typeof value === 'string' && value.trim().length > 0; }
    function time(value) { return text(value) && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value)); }
    ['curriculum_plans', 'lesson_events', 'voice_sessions'].forEach(function (field) {
      if (after[field] === undefined) return;
      requireThat(Array.isArray(after[field]) && after[field].every(object), 'invalid_curriculum_history');
      if (before[field] !== undefined) {
        requireThat(Array.isArray(before[field]) && same(after[field].slice(0, before[field].length), before[field]), 'frozen_curriculum_history_changed');
      }
    });
    var plans = after.curriculum_plans || [], byId = Object.create(null), roots = Object.create(null), children = Object.create(null);
    plans.forEach(function (plan) {
      requireThat(text(plan.id) && !Object.prototype.hasOwnProperty.call(byId, plan.id), 'curriculum_plan_id_invalid');
      byId[plan.id] = plan;
    });
    plans.forEach(function (plan) {
      var goals = (after.goal_versions || []).filter(function (goal) { return object(goal) && goal.id === plan.goal_id; });
      requireThat(goals.length === 1 && plan.learner_id === after.learner_id && plan.schema_version === after.schema_version, 'curriculum_identity_mismatch');
      requireThat(typeof plan.definition_sha256 === 'string' && HASH.test(plan.definition_sha256) && typeof plan.goal_definition_sha256 === 'string' && HASH.test(plan.goal_definition_sha256) && plan.goal_definition_sha256 === goals[0].definition_sha256, 'curriculum_seal_binding_required');
      requireThat(text(plan.acceptance_ref) && time(plan.accepted_at) && time(plan.frozen_at) && Date.parse(plan.accepted_at) <= Date.parse(plan.frozen_at), 'curriculum_acceptance_required');
      var priorId = plan.supersedes_plan_id;
      if (priorId === undefined || priorId === null) {
        requireThat(!Object.prototype.hasOwnProperty.call(roots, plan.goal_id) && !Object.prototype.hasOwnProperty.call(plan, 'change'), 'curriculum_revision_required');
        roots[plan.goal_id] = plan.id;
      } else {
        var prior = typeof priorId === 'string' ? byId[priorId] : null, change = plan.change;
        requireThat(!!prior && priorId !== plan.id && object(change), 'curriculum_revision_required');
        requireThat(change.prior_plan_sha256 === prior.definition_sha256 && text(change.reason) && text(change.approval_ref) && time(change.approved_at) && Date.parse(change.approved_at) <= Date.parse(plan.frozen_at) && time(prior.frozen_at) && Date.parse(prior.frozen_at) < Date.parse(plan.frozen_at), 'curriculum_revision_approval_required');
        requireThat(!Object.prototype.hasOwnProperty.call(children, priorId), 'curriculum_revision_branch');
        children[priorId] = plan.id;
      }
    });
    var active = after.active_curriculum_id === undefined ? null : after.active_curriculum_id;
    var currentPlans = plans.filter(function (plan) { return plan.goal_id === after.active_goal_id; });
    if (active === null) { requireThat(currentPlans.length === 0, 'active_curriculum_required'); return; }
    requireThat(text(active) && !!byId[active] && byId[active].goal_id === after.active_goal_id, 'active_curriculum_reference_invalid');
    requireThat(!Object.prototype.hasOwnProperty.call(children, active), 'active_curriculum_superseded');
    var previous = before.active_curriculum_id;
    if (previous !== undefined && previous !== null && before.active_goal_id === after.active_goal_id && previous !== active) {
      var cursor = active, seen = Object.create(null);
      while (cursor !== previous && byId[cursor] && !seen[cursor]) { seen[cursor] = true; cursor = byId[cursor].supersedes_plan_id; }
      requireThat(cursor === previous, 'active_curriculum_revision_required');
    }
    // This is publication binding/preservation only. The canonical Python
    // validator checks full catalogue digests, lesson semantics and approvals.
    // Do not hash JSON.stringify(plan): Python's numeric serialization differs.
  }
  function preserveState(before, after) {
    var dynamic = ['status', 'active_goal_id', 'active_curriculum_id', 'next_actions', 'profile', 'baseline_at', 'revision', 'updated_at', 'event_ids', 'sync', 'diagnostic'];
    Object.keys(before).forEach(function (key) {
      requireThat(Object.prototype.hasOwnProperty.call(after, key), 'existing_checkpoint_field_lost');
      if (dynamic.indexOf(key) < 0) keepExisting(before[key], after[key]);
    });
    // Includes goal_versions, observations, assessments, sessions, learning_items,
    // event_history, restoration_history and all unknown extensions above.
    curriculumPointer(before, after);
    if (before.profile !== undefined) {
      requireThat(object(before.profile) && object(after.profile), 'profile_must_remain_object');
      var preferences = ['display_name', 'instruction_language', 'timezone', 'weekly_minutes', 'session_minutes', 'audio_input', 'audio_output', 'weekly_minutes_range'];
      Object.keys(before.profile).forEach(function (key) {
        requireThat(Object.prototype.hasOwnProperty.call(after.profile, key), 'existing_profile_field_lost');
        if (preferences.indexOf(key) < 0) keepExisting(before.profile[key], after.profile[key]);
      });
    }
    if (before.baseline_at !== undefined) keepExisting(before.baseline_at, after.baseline_at);
    ['diagnostic', 'sync'].forEach(function (field) {
      if (before[field] === undefined) return;
      requireThat(object(before[field]) && object(after[field]), 'invalid_checkpoint_extension');
      var old = Object.create(null);
      Object.keys(before[field]).forEach(function (key) { if (key !== (field === 'diagnostic' ? 'next_block' : 'status')) old[key] = before[field][key]; });
      keepExisting(old, after[field]);
    });
  }
  // JSON.parse alone silently accepts duplicate keys. Check their occurrence at
  // every nesting level before returning its result; reject non-finite numbers.
  function parse(text) {
    requireThat(typeof text === 'string', 'json_text_required');
    var p = 0, nodes = 0;
    function ws() { while (/\s/.test(text.charAt(p)) && p < text.length) p++; }
    function string() {
      var start = p++;
      while (p < text.length) {
        var c = text.charAt(p++);
        if (c === '\\') p++;
        else if (c === '"') return JSON.parse(text.slice(start, p));
      }
      fail('invalid_json');
    }
    function walk(depth) {
      requireThat(++nodes <= 100000 && depth <= 64, 'json_complexity_limit');
      ws(); var c = text.charAt(p);
      if (c === '{') {
        p++; ws(); var keys = Object.create(null);
        if (text.charAt(p) === '}') { p++; return; }
        while (true) {
          ws(); requireThat(text.charAt(p) === '"', 'invalid_json');
          var key = string(); requireThat(!Object.prototype.hasOwnProperty.call(keys, key), 'duplicate_json_key');
          keys[key] = true; ws(); requireThat(text.charAt(p++) === ':', 'invalid_json');
          walk(depth + 1); ws(); c = text.charAt(p++);
          if (c === '}') return;
          requireThat(c === ',', 'invalid_json');
        }
      }
      if (c === '[') {
        p++; ws(); if (text.charAt(p) === ']') { p++; return; }
        while (true) { walk(depth + 1); ws(); c = text.charAt(p++); if (c === ']') return; requireThat(c === ',', 'invalid_json'); }
      }
      if (c === '"') { string(); return; }
      var token = /^(?:true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)/.exec(text.slice(p));
      requireThat(token !== null, 'invalid_json');
      var v = JSON.parse(token[0]); requireThat(typeof v !== 'number' || Number.isFinite(v), 'nonfinite_json_number');
      p += token[0].length;
    }
    try { walk(0); ws(); requireThat(p === text.length, 'invalid_json'); return JSON.parse(text); }
    catch (e) { if (e.code) throw e; fail('invalid_json'); }
  }
  function config(raw) {
    var c = typeof raw === 'string' ? parse(raw) : raw;
    requireThat(object(c) && c.config_version === '1', 'invalid_config');
    requireThat(['apps_script', 'direct_api'].indexOf(c.publisher_mode) >= 0, 'invalid_publisher_mode');
    requireThat(c.write_transport === 'driveapp_single_writer', 'invalid_write_transport');
    requireThat(typeof c.enabled === 'boolean', 'enabled_boolean_required');
    if (c.trigger_interval_minutes !== undefined) requireThat([5, 10, 15, 30].indexOf(c.trigger_interval_minutes) >= 0, 'invalid_trigger_interval');
    ['hub_folder_id', 'manifest_file_id', 'checkpoints_folder_id', 'events_folder_id', 'inbox_folder_id', 'receipts_folder_id', 'journal_folder_id'].forEach(function (k) {
      requireThat(typeof c[k] === 'string' && ID.test(c[k]), 'invalid_config_id');
    });
    var ids = ['hub_folder_id', 'manifest_file_id', 'checkpoints_folder_id', 'events_folder_id', 'inbox_folder_id', 'receipts_folder_id', 'journal_folder_id'].map(function (k) { return c[k]; });
    requireThat(new Set(ids).size === ids.length, 'config_ids_must_be_distinct');
    requireThat(typeof c.learner_id === 'string' && c.learner_id.length > 0 && c.learner_id.length <= 200, 'learner_required');
    requireThat(c.protocol_version === '1.0.1' && c.schema_version === '1.0', 'unsupported_archive_protocol');
    return c;
  }
  function record(r, parents, hash) {
    requireThat(object(r) && typeof r.id === 'string' && ID.test(r.id), 'invalid_file_record');
    requireThat(r.trashed === false && MIME.indexOf(r.mime_type) >= 0, 'file_must_be_untrashed_blob');
    requireThat(Array.isArray(r.parents) && r.parents.length === 1 && parents.indexOf(r.parents[0]) >= 0, 'file_outside_allowed_folder');
    requireThat(integer(r.byte_length) && r.byte_length > 0 && r.byte_length <= 1000000, 'file_size_limit');
    requireThat(typeof r.sha256 === 'string' && HASH.test(r.sha256), 'raw_sha256_required');
    if (hash !== undefined) requireThat(typeof hash === 'string' && HASH.test(hash) && r.sha256 === hash, 'file_sha256_mismatch');
    var v = parse(r.text); requireThat(object(v), 'json_object_required'); return v;
  }
  function identity(v, c) {
    requireThat(v.learner_id === c.learner_id && v.protocol_version === c.protocol_version, 'archive_identity_mismatch');
  }
  function pointer(p) { requireThat(object(p) && typeof p.file_id === 'string' && ID.test(p.file_id) && typeof p.file_sha256 === 'string' && HASH.test(p.file_sha256), 'invalid_checkpoint_pointer'); }
  function manifest(v, c) {
    identity(v, c); requireThat(v.schema_version === c.schema_version && integer(v.revision), 'invalid_manifest_version'); pointer(v.current_checkpoint);
  }
  function events(v) {
    requireThat(Array.isArray(v.event_ids) && v.event_ids.length <= 50000, 'checkpoint_event_ids_required');
    requireThat(v.event_ids.every(function (id) { return typeof id === 'string' && id.length > 0 && id.length <= 300; }), 'invalid_event_id');
    requireThat(new Set(v.event_ids).size === v.event_ids.length, 'duplicate_checkpoint_events');
    return v.event_ids;
  }
  function checkpoint(v, m, c) {
    identity(v, c); requireThat(v.schema_version === c.schema_version && v.revision === m.revision, 'checkpoint_version_mismatch');
    events(v);
    requireThat((v.event_ids.length ? v.event_ids[v.event_ids.length - 1] : null) === m.last_event_id, 'last_event_mismatch');
    if (object(v.sync) && v.sync.manifest_file_id) requireThat(v.sync.manifest_file_id === c.manifest_file_id, 'checkpoint_archive_mismatch');
  }
  function request(v, c) {
    requireThat(object(v) && v.request_schema === 'english-sync-request/1', 'unsupported_request_schema');
    requireThat(typeof v.request_id === 'string' && REQUEST_ID.test(v.request_id), 'invalid_request_id');
    requireThat(v.learner_id === c.learner_id && v.manifest_file_id === c.manifest_file_id, 'request_archive_mismatch');
    requireThat(integer(v.base_revision) && typeof v.expected_manifest_sha256 === 'string' && HASH.test(v.expected_manifest_sha256), 'request_baseline_required');
    pointer(v.base_checkpoint); pointer(v.candidate_manifest);
    requireThat(Array.isArray(v.events) && v.events.length > 0 && v.events.length <= 64, 'new_events_required');
    var eids = [], fids = [];
    v.events.forEach(function (e) { pointer(e); requireThat(typeof e.event_id === 'string' && e.event_id.length > 0, 'request_event_id_required'); eids.push(e.event_id); fids.push(e.file_id); });
    requireThat(new Set(eids).size === eids.length && new Set(fids).size === fids.length, 'duplicate_request_events');
    return v;
  }
  function verify(r, c, store, baseRecord, journalExists) {
    var q = request(record(r, [c.inbox_folder_id, c.journal_folder_id]), c);
    requireThat(r.name === 'sync-request-' + q.request_id + '.json', 'request_name_mismatch');
    requireThat(q.expected_manifest_sha256 === baseRecord.sha256, 'baseline_changed');
    var before = record(baseRecord, [c.hub_folder_id]); manifest(before, c);
    requireThat(before.revision === q.base_revision, 'base_revision_mismatch');
    requireThat(before.current_checkpoint.file_id === q.base_checkpoint.file_id && before.current_checkpoint.file_sha256 === q.base_checkpoint.file_sha256, 'base_checkpoint_mismatch');
    var baseStateRecord = store.read(q.base_checkpoint.file_id);
    var baseState = record(baseStateRecord, [c.checkpoints_folder_id], q.base_checkpoint.file_sha256); checkpoint(baseState, before, c);
    var candidateRecord = store.read(q.candidate_manifest.file_id);
    var candidate = record(candidateRecord, journalExists ? [c.inbox_folder_id, c.journal_folder_id] : [c.inbox_folder_id], q.candidate_manifest.file_sha256);
    requireThat(candidateRecord.id !== c.manifest_file_id, 'candidate_must_be_separate'); manifest(candidate, c);
    requireThat(candidate.revision === before.revision + 1, 'revision_must_advance_once');
    var expectedPrevious = JSON.parse(JSON.stringify(before.current_checkpoint)); expectedPrevious.revision = before.revision;
    requireThat(same(candidate.previous_checkpoint, expectedPrevious), 'previous_checkpoint_mismatch');
    requireThat(candidate.current_checkpoint.file_id !== before.current_checkpoint.file_id, 'checkpoint_must_be_new');
    // Permit only fields the existing publish_manifest() intentionally changes.
    var changed = ['current_checkpoint', 'previous_checkpoint', 'revision', 'written_at', 'status', 'last_event_id', 'derived_views'];
    var invariantKeys = Array.from(new Set(Object.keys(before).concat(Object.keys(candidate)))).filter(function (k) { return changed.indexOf(k) < 0; });
    requireThat(invariantKeys.every(function (k) { return same(before[k], candidate[k]); }), 'manifest_configuration_changed');
    requireThat(typeof candidate.written_at === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(candidate.written_at) && Number.isFinite(Date.parse(candidate.written_at)), 'manifest_time_required');
    if (before.derived_views !== undefined) {
      requireThat(object(before.derived_views) && object(candidate.derived_views), 'invalid_derived_views');
      var expectedViews = JSON.parse(JSON.stringify(before.derived_views)); expectedViews.status = 'pending_refresh'; expectedViews.target_checkpoint_revision = candidate.revision;
      requireThat(same(expectedViews, candidate.derived_views), 'derived_views_must_remain_stale');
    } else requireThat(candidate.derived_views === undefined, 'unexpected_derived_views');
    var nextRecord = store.read(candidate.current_checkpoint.file_id);
    var next = record(nextRecord, [c.checkpoints_folder_id], candidate.current_checkpoint.file_sha256); checkpoint(next, candidate, c);
    requireThat(candidate.status === next.status, 'checkpoint_status_mismatch');
    preserveState(baseState, next);
    var oldIds = events(baseState), nextIds = events(next);
    requireThat(same(nextIds.slice(0, oldIds.length), oldIds), 'prior_event_ids_changed');
    var added = nextIds.slice(oldIds.length);
    requireThat(same(added, q.events.map(function (e) { return e.event_id; })), 'new_event_ids_mismatch');
    q.events.forEach(function (source) {
      var e = record(store.read(source.file_id), [c.events_folder_id], source.file_sha256); identity(e, c);
      requireThat(e.event_id === source.event_id && e.base_revision === before.revision && e.base_checkpoint_sha256 === q.base_checkpoint.file_sha256, 'event_origin_mismatch');
      requireThat(typeof e.kind === 'string' && e.kind.length > 0 && typeof e.occurred_at === 'string' && Number.isFinite(Date.parse(e.occurred_at)) && /(?:Z|[+-]\d\d:\d\d)$/.test(e.occurred_at), 'event_metadata_required');
    });
    var history = next.restoration_history;
    requireThat(Array.isArray(history) && history.length > 0, 'restoration_provenance_required');
    var h = history[history.length - 1];
    requireThat(object(h) && h.base_revision === before.revision && h.base_checkpoint_sha256 === q.base_checkpoint.file_sha256 && h.source_manifest_sha256 === q.expected_manifest_sha256 && same(h.applied_event_ids, added), 'restoration_provenance_mismatch');
    return {request: q, requestRecord: r, baseRecord: baseRecord, candidateRecord: candidateRecord, candidate: candidate, checkpoint: next, checkpointRecord: nextRecord};
  }
  function journalName(id) { return 'sync-journal-' + id + '.json'; }
  function receiptName(id) { return 'verification-' + id + '.json'; }
  function journalBase(j, r, q, c, store) {
    var v = record(j, [c.journal_folder_id]);
    // A lost upload response may cause an identical request to have a second
    // Drive file ID. Bind logical request identity and exact bytes, while keeping
    // the first file ID in the immutable journal for provenance.
    requireThat(v.journal_schema === 'english-sync-journal/1' && v.request_id === q.request_id && typeof v.request_file_id === 'string' && ID.test(v.request_file_id) && v.request_sha256 === r.sha256 && v.manifest_file_id === c.manifest_file_id && v.learner_id === c.learner_id, 'journal_binding_mismatch');
    requireThat(object(v.base_manifest) && typeof v.base_manifest.text === 'string' && v.base_manifest.sha256 === q.expected_manifest_sha256 && store.hashText(v.base_manifest.text) === q.expected_manifest_sha256, 'journal_baseline_corrupt');
    requireThat(v.candidate_manifest_sha256 === q.candidate_manifest.file_sha256, 'journal_candidate_mismatch');
    return store.fromText(c.manifest_file_id, 'manifest.json', c.hub_folder_id, v.base_manifest.text);
  }
  function validReceipt(r, q, requestRecord, c) {
    var v = record(r, [c.receipts_folder_id]);
    requireThat(v.scope === 'archive_pointer' && v.status === 'verified' && v.provider === 'google_drive' && v.request_id === q.request_id && v.request_sha256 === requestRecord.sha256 && v.manifest_file_id === c.manifest_file_id && v.learner_id === c.learner_id && v.revision === q.base_revision + 1 && v.manifest_snapshot_sha256 === q.candidate_manifest.file_sha256, 'receipt_binding_mismatch');
    requireThat(typeof v.checkpoint_file_id === 'string' && ID.test(v.checkpoint_file_id) && typeof v.checkpoint_sha256 === 'string' && HASH.test(v.checkpoint_sha256), 'receipt_checkpoint_required');
    requireThat(typeof v.verified_at === 'string' && Number.isFinite(Date.parse(v.verified_at)) && /(?:Z|[+-]\d\d:\d\d)$/.test(v.verified_at), 'receipt_time_required');
    return v;
  }
  function process(c, store, clock) {
    c = config(c);
    if (!c.enabled || c.publisher_mode !== 'apps_script') return {status: 'inactive', writes: 0};
    var started = clock(), deadline = started + 150000;
    function budget(margin) { requireThat(clock() + (margin || 0) < deadline, 'execution_budget_exhausted'); }
    store.verifyConfiguration(c);
    var pending = store.listRequests(c.inbox_folder_id, 100), current = store.readCurrent(c), valid = [], results = [], notices = [];
    requireThat(pending.length <= 100, 'inbox_limit');
    function pendingResult(r, q, reason) {
      var summary = {request_file_id: r.id, status: 'pending', reason: reason};
      if (q) summary.request_id = q.request_id;
      results.push(summary); notices.push({file: r, request: q, reason: reason, summary: summary});
    }
    function finish(result) {
      // Immutable, deduplicated status records are readable by a queue-only host.
      // A pending notice is historical evidence; it is never a verified receipt.
      notices.forEach(function (notice) {
        try {
          budget();
          var binding = {status_schema: 'english-sync-status/1', scope: 'archive_pointer', status: 'pending_sync', provider: 'google_drive', learner_id: c.learner_id, manifest_file_id: c.manifest_file_id, request_file_id: notice.file.id, request_id: notice.request ? notice.request.request_id : null, request_sha256: notice.file.sha256 || null, observed_manifest_sha256: current.sha256, reason: notice.reason};
          var name = 'sync-status-' + store.hashText(JSON.stringify(binding)) + '.json';
          var saved = store.findOne(c.receipts_folder_id, name);
          if (saved) {
            var previous = record(saved, [c.receipts_folder_id]);
            requireThat(Object.keys(binding).every(function (k) { return same(previous[k], binding[k]); }), 'pending_status_collision');
          } else {
            binding.first_observed_at = new Date(clock()).toISOString();
            saved = store.createVerified(c.receipts_folder_id, name, JSON.stringify(binding, null, 2) + '\n');
          }
          notice.summary.status_file_id = saved.id;
        } catch (e) { notice.summary.status_record_pending = true; }
      });
      return result;
    }
    // Entire inbox enumeration must finish before any publication. Otherwise a
    // competing request on a later Drive page could be silently missed.
    pending.forEach(function (r) {
      budget(20000);
      try {
        r = store.read(r.id); var q = request(record(r, [c.inbox_folder_id]), c);
        requireThat(r.name === 'sync-request-' + q.request_id + '.json', 'request_name_mismatch');
        var done = store.findOne(c.receipts_folder_id, receiptName(q.request_id));
        if (done) {
          validReceipt(done, q, r, c);
          store.archiveInputs(c, r.id, q.candidate_manifest.file_id);
          results.push({request_id: q.request_id, status: 'already_verified'}); return;
        }
        var prepared = store.findOne(c.journal_folder_id, journalName(q.request_id));
        var base = prepared ? journalBase(prepared, r, q, c, store) : current;
        if (!prepared && q.expected_manifest_sha256 !== current.sha256) { pendingResult(r, q, 'baseline_changed'); return; }
        var plan = verify(r, c, store, base, !!prepared); plan.prepared = prepared;
        if (current.sha256 !== q.expected_manifest_sha256 && current.sha256 !== q.candidate_manifest.file_sha256) { pendingResult(r, q, 'publication_outcome_needs_reconciliation'); return; }
        valid.push(plan);
      } catch (e) { pendingResult(r, null, e.code || 'provider_error'); }
    });
    // Same request ID with divergent bytes is a conflict. Identical uploads with
    // distinct Drive IDs are aliases of one logical request, not competing work.
    var idGroups = Object.create(null), baseGroups = Object.create(null);
    valid.forEach(function (p) {
      var q = p.request;
      (idGroups[q.request_id] || (idGroups[q.request_id] = [])).push(p);
      (baseGroups[q.expected_manifest_sha256] || (baseGroups[q.expected_manifest_sha256] = [])).push(p);
    });
    valid = valid.filter(function (p) {
      var q = p.request;
      var aliases = idGroups[q.request_id];
      var idConflict = new Set(aliases.map(function (x) { return x.requestRecord.sha256; })).size > 1;
      var targetConflict = new Set(baseGroups[q.expected_manifest_sha256].map(function (x) { return x.request.candidate_manifest.file_sha256; })).size > 1;
      if (idConflict || targetConflict) { pendingResult(p.requestRecord, q, idConflict ? 'duplicate_request_identity' : 'competing_candidates'); return false; }
      var canonical = aliases.slice().sort(function (a, b) { return a.requestRecord.id < b.requestRecord.id ? -1 : a.requestRecord.id > b.requestRecord.id ? 1 : 0; })[0];
      if (p !== canonical) return false;
      p.aliases = aliases.map(function (x) { return x.requestRecord; });
      return true;
    });
    if (!valid.length) return finish({status: 'idle_or_pending', writes: 0, results: results});
    // One publication per invocation bounds runtime and avoids implicit merging.
    var plan = valid[0], q = plan.request, aliases = plan.aliases, writes = 0, writeAttempted = false;
    try {
      budget(30000);
      if (!plan.prepared) {
        var journal = {journal_schema: 'english-sync-journal/1', request_id: q.request_id, request_file_id: plan.requestRecord.id, request_sha256: plan.requestRecord.sha256, learner_id: c.learner_id, manifest_file_id: c.manifest_file_id, candidate_manifest_sha256: q.candidate_manifest.file_sha256, prepared_at: new Date(clock()).toISOString(), base_manifest: {sha256: plan.baseRecord.sha256, text: plan.baseRecord.text}};
        plan.prepared = store.createVerified(c.journal_folder_id, journalName(q.request_id), JSON.stringify(journal, null, 2) + '\n');
        journalBase(plan.prepared, plan.requestRecord, q, c, store);
      }
      budget(20000);
      // Re-read all referenced bytes after journaling; immutable is a convention,
      // not a Drive permission. Catch edits made while validation was in progress.
      var requestAgain = store.read(plan.requestRecord.id);
      requireThat(requestAgain.sha256 === plan.requestRecord.sha256, 'request_changed');
      plan = verify(requestAgain, c, store, plan.baseRecord, true);
      var fresh = store.readCurrent(c); current = fresh;
      if (fresh.sha256 === q.candidate_manifest.file_sha256) {
        // A prior attempt wrote the pointer but failed before its receipt.
        requireThat(!!store.findOne(c.journal_folder_id, journalName(q.request_id)), 'journal_required_for_recovery');
      } else {
        requireThat(fresh.sha256 === q.expected_manifest_sha256, 'baseline_changed');
        budget(15000); writeAttempted = true; store.writeManifest(c, plan.candidateRecord.text, fresh); writes++;
      }
      var after = store.readCurrent(c); current = after;
      requireThat(after.id === c.manifest_file_id && after.sha256 === q.candidate_manifest.file_sha256 && after.text === plan.candidateRecord.text, 'manifest_readback_mismatch');
      record(store.read(plan.checkpointRecord.id), [c.checkpoints_folder_id], plan.checkpointRecord.sha256);
      var receipt = {scope: 'archive_pointer', status: 'verified', provider: 'google_drive', learner_id: c.learner_id, revision: plan.candidate.revision, manifest_file_id: c.manifest_file_id, checkpoint_file_id: plan.checkpointRecord.id, checkpoint_sha256: plan.checkpointRecord.sha256, last_event_id: plan.candidate.last_event_id, verified_at: new Date(clock()).toISOString(), derived_views: 'stale', request_id: q.request_id, request_sha256: plan.requestRecord.sha256, manifest_snapshot_sha256: after.sha256, manifest_snapshot_scope: 'publication_readback', concurrency: 'single_script_publisher_no_cross_client_atomicity', writer: 'english-apps-script-sync/1'};
      var stored = store.createVerified(c.receipts_folder_id, receiptName(q.request_id), JSON.stringify(receipt, null, 2) + '\n');
      validReceipt(stored, q, plan.requestRecord, c);
      store.archiveInputs(c, plan.requestRecord.id, q.candidate_manifest.file_id);
      aliases.forEach(function (r) { if (r.id !== plan.requestRecord.id) store.archiveInputs(c, r.id, q.candidate_manifest.file_id); });
      results.push({request_id: q.request_id, status: 'verified', revision: receipt.revision, receipt_file_id: stored.id});
      return finish({status: 'verified', writes: writes, write_attempted: writeAttempted, results: results});
    } catch (e) {
      pendingResult(plan.requestRecord, q, e.code || 'provider_error');
      return finish({status: 'pending', writes: writes, write_attempted: writeAttempted, results: results});
    }
  }
  return {config: config, parse: parse, same: same, keepExisting: keepExisting, preserveState: preserveState, fail: fail, requireThat: requireThat, record: record, manifest: manifest, checkpoint: checkpoint, process: process};
}());

function englishSyncConfig_() {
  var raw = PropertiesService.getScriptProperties().getProperty('ENGLISH_SYNC_CONFIG');
  EnglishSync.requireThat(!!raw, 'configuration_required'); return EnglishSync.config(raw);
}
function englishSyncSha_(bytes) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, bytes).map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}
function englishSyncBytes_(text) { return Utilities.newBlob(text, 'application/json').getBytes(); }
function englishSyncParents_(file) {
  var it = file.getParents(), out = []; while (it.hasNext()) out.push(it.next().getId()); return out;
}
function englishSyncStore_(configuration) {
  var allowedParents = ['hub_folder_id', 'checkpoints_folder_id', 'events_folder_id', 'inbox_folder_id', 'receipts_folder_id', 'journal_folder_id'].map(function (k) { return configuration[k]; });
  function read(id) {
    var f = DriveApp.getFileById(id), parents = englishSyncParents_(f);
    // Check metadata before fetching any content, including an untrusted ID in
    // a request. The OAuth grant is broad; this whitelist is an application rule.
    EnglishSync.requireThat(!f.isTrashed() && parents.length === 1 && allowedParents.indexOf(parents[0]) >= 0, 'file_outside_allowed_folder');
    EnglishSync.requireThat(['application/json', 'text/plain', 'application/octet-stream'].indexOf(f.getMimeType()) >= 0, 'file_must_be_untrashed_blob');
    EnglishSync.requireThat(f.getSize() > 0 && f.getSize() <= 1000000, 'file_size_limit');
    var bytes = f.getBlob().getBytes();
    EnglishSync.requireThat(bytes.length <= 1000000, 'file_size_limit');
    var text = Utilities.newBlob(bytes).getDataAsString('UTF-8'), sha = englishSyncSha_(bytes);
    EnglishSync.requireThat(englishSyncSha_(englishSyncBytes_(text)) === sha, 'utf8_roundtrip_mismatch');
    return {id: f.getId(), name: f.getName(), mime_type: f.getMimeType(), parents: englishSyncParents_(f), trashed: f.isTrashed(), byte_length: bytes.length, text: text, sha256: sha};
  }
  function findOne(folder, name) {
    var it = DriveApp.getFolderById(folder).getFilesByName(name), result = null;
    while (it.hasNext()) { var f = it.next(); if (f.isTrashed()) continue; EnglishSync.requireThat(result === null, 'duplicate_named_evidence'); result = read(f.getId()); }
    return result;
  }
  return {
    read: read, findOne: findOne,
    hashText: function (text) { return englishSyncSha_(englishSyncBytes_(text)); },
    fromText: function (id, name, parent, text) { var bytes = englishSyncBytes_(text); return {id: id, name: name, parents: [parent], mime_type: 'application/json', trashed: false, byte_length: bytes.length, text: text, sha256: englishSyncSha_(bytes)}; },
    verifyConfiguration: function (c) {
      var hub = DriveApp.getFolderById(c.hub_folder_id); EnglishSync.requireThat(!hub.isTrashed(), 'hub_trashed');
      ['checkpoints_folder_id', 'events_folder_id', 'inbox_folder_id', 'receipts_folder_id', 'journal_folder_id'].forEach(function (k) {
        var f = DriveApp.getFolderById(c[k]); EnglishSync.requireThat(!f.isTrashed() && EnglishSync.same(englishSyncParents_(f), [c.hub_folder_id]), 'configured_folder_outside_hub');
      });
      var current = EnglishSync.record(read(c.manifest_file_id), [c.hub_folder_id]); EnglishSync.manifest(current, c);
      var checkpoint = EnglishSync.record(read(current.current_checkpoint.file_id), [c.checkpoints_folder_id], current.current_checkpoint.file_sha256); EnglishSync.checkpoint(checkpoint, current, c);
    },
    listRequests: function (folder, maximum) {
      var it = DriveApp.getFolderById(folder).getFiles(), out = [], inspected = 0;
      while (it.hasNext()) {
        EnglishSync.requireThat(++inspected <= 500, 'inbox_enumeration_limit');
        var f = it.next(); if (f.isTrashed() || !/^sync-request-[A-Za-z0-9_-]+\.json$/.test(f.getName())) continue;
        out.push({id: f.getId()}); EnglishSync.requireThat(out.length <= maximum, 'inbox_limit');
      }
      return out;
    },
    readCurrent: function (c) {
      var r = read(c.manifest_file_id); EnglishSync.record(r, [c.hub_folder_id]); return r;
    },
    writeManifest: function (c, text) {
      EnglishSync.requireThat(c.publisher_mode === 'apps_script' && c.enabled && c.write_transport === 'driveapp_single_writer', 'publisher_inactive');
      // DriveApp supplies no conditional compare-and-swap here. All other
      // clients must submit queue requests, not write this manifest directly.
      DriveApp.getFileById(c.manifest_file_id).setContent(text);
    },
    createVerified: function (folder, name, text) {
      EnglishSync.requireThat(allowedParents.indexOf(folder) >= 0, 'file_outside_allowed_folder');
      EnglishSync.requireThat(englishSyncBytes_(text).length <= 1000000, 'file_size_limit');
      var hash = englishSyncSha_(englishSyncBytes_(text)), existing = findOne(folder, name);
      if (existing) { EnglishSync.requireThat(existing.sha256 === hash, 'immutable_record_collision'); return existing; }
      var f = DriveApp.getFolderById(folder).createFile(Utilities.newBlob(text, 'application/json', name));
      var r = read(f.getId()); EnglishSync.requireThat(r.sha256 === hash && r.text === text && EnglishSync.same(r.parents, [folder]), 'created_file_readback_mismatch'); return r;
    },
    archiveInputs: function (c, requestId, candidateId) {
      // Moving occurs only after a verified receipt. It changes no file content.
      [candidateId, requestId].forEach(function (id) {
        var f = DriveApp.getFileById(id), parents = englishSyncParents_(f);
        EnglishSync.requireThat(parents.length === 1 && [c.inbox_folder_id, c.journal_folder_id].indexOf(parents[0]) >= 0, 'archive_input_outside_queue');
        if (parents[0] === c.inbox_folder_id) f.moveTo(DriveApp.getFolderById(c.journal_folder_id));
      });
    }
  };
}

function testEnglishCurriculumCompatibility() {
  // Pure fictional in-memory publication checks. No Google services or config.
  function clone(value) { return JSON.parse(JSON.stringify(value)); }
  var goalHash = 'a'.repeat(64), firstHash = 'b'.repeat(64);
  var base = {learner_id: 'FICTIONAL-CURRICULUM-SMOKE', schema_version: '1.0', active_goal_id: 'fictional-goal', goal_versions: [{id: 'fictional-goal', definition_sha256: goalHash}], curriculum_plans: [], active_curriculum_id: null, lesson_events: [], voice_sessions: []};
  var first = {id: 'fictional-plan-one', learner_id: base.learner_id, schema_version: '1.0', goal_id: base.active_goal_id, goal_definition_sha256: goalHash, definition_sha256: firstHash, acceptance_ref: 'fictional-acceptance', accepted_at: '2026-01-01T09:00:00Z', frozen_at: '2026-01-01T09:01:00Z'};
  var activated = clone(base); activated.curriculum_plans.push(first); activated.active_curriculum_id = first.id;
  EnglishSync.preserveState(base, activated);
  var second = clone(first); second.id = 'fictional-plan-two'; second.definition_sha256 = 'c'.repeat(64); second.supersedes_plan_id = first.id;
  second.accepted_at = '2026-01-02T09:00:00Z'; second.frozen_at = '2026-01-02T09:01:00Z';
  second.change = {prior_plan_sha256: firstHash, reason: 'fictional approved revision', approval_ref: 'fictional-approval', approved_at: second.accepted_at};
  var revised = clone(activated); revised.curriculum_plans.push(second); revised.active_curriculum_id = second.id;
  revised.lesson_events.push({id: 'fictional-lesson-record', response: 'ORIGINAL'}); revised.voice_sessions.push({id: 'fictional-voice-record', transcript: 'ORIGINAL'});
  EnglishSync.preserveState(activated, revised);
  var checks = 2;
  function rejected(change, expected) {
    var candidate = clone(revised), rejectedCode = null; change(candidate);
    try { EnglishSync.preserveState(revised, candidate); } catch (e) { rejectedCode = e.code; }
    EnglishSync.requireThat(rejectedCode === expected, 'curriculum_smoke_check_failed'); checks++;
  }
  rejected(function (s) { s.active_curriculum_id = null; }, 'active_curriculum_required');
  rejected(function (s) { s.active_curriculum_id = 'missing-plan'; }, 'active_curriculum_reference_invalid');
  rejected(function (s) { s.curriculum_plans[0].silent_addition = true; }, 'frozen_curriculum_history_changed');
  rejected(function (s) { s.voice_sessions[0].transcript = 'ALTERED'; }, 'existing_checkpoint_content_changed');
  var result = {status: 'fictional_curriculum_compatibility_verified', checks: checks, drive_writes: 0, production_configuration_changed: false, trigger_changes: 0, scope: 'publication_binding_and_history_only'};
  console.log(JSON.stringify(result)); return result;
}

function diagnoseEnglishSync() {
  var c = englishSyncConfig_(), store = englishSyncStore_(c); store.verifyConfiguration(c);
  var current = store.readCurrent(c), manifest = EnglishSync.parse(current.text);
  var result = {status: 'configuration_verified', enabled: c.enabled, publisher_mode: c.publisher_mode, write_transport: c.write_transport, revision: manifest.revision, content_write_tested: false, trigger_count: ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === 'runEnglishSyncOnce'; }).length};
  console.log(JSON.stringify(result)); return result;
}
function runEnglishSyncOnce() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return {status: 'busy', writes: 0};
  try {
    var c = englishSyncConfig_();
    var result = EnglishSync.process(c, englishSyncStore_(c), Date.now);
    console.log(JSON.stringify(result)); return result;
  } finally { lock.releaseLock(); }
}
function installEnglishSyncTrigger() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var c = englishSyncConfig_(); EnglishSync.requireThat(c.enabled && c.publisher_mode === 'apps_script', 'publisher_inactive');
    englishSyncStore_(c).verifyConfiguration(c);
    var existing = ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === 'runEnglishSyncOnce'; });
    EnglishSync.requireThat(existing.length <= 1, 'duplicate_sync_triggers');
    var interval = c.trigger_interval_minutes || 15;
    if (!existing.length) ScriptApp.newTrigger('runEnglishSyncOnce').timeBased().everyMinutes(interval).create();
    return {status: existing.length ? 'unchanged' : 'installed', configured_interval_minutes: interval, existing_schedule_modified: false};
  } finally { lock.releaseLock(); }
}
function pauseEnglishSync() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var c = englishSyncConfig_(); c.enabled = false;
    PropertiesService.getScriptProperties().setProperty('ENGLISH_SYNC_CONFIG', JSON.stringify(c));
    return {status: 'paused'};
  } finally { lock.releaseLock(); }
}
function removeEnglishSyncTriggers() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var n = 0; ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'runEnglishSyncOnce') { ScriptApp.deleteTrigger(t); n++; } });
    return {status: 'removed', count: n};
  } finally { lock.releaseLock(); }
}

// Optional, explicitly invoked cloud smoke test. It never reads or sets the
// production ENGLISH_SYNC_CONFIG property, installs triggers, or removes files.
function createEnglishSyncSandbox() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var properties = PropertiesService.getScriptProperties();
    if (properties.getProperty('ENGLISH_SYNC_SANDBOX_CONFIG')) return {status: 'sandbox_already_configured', next: 'runEnglishSyncSandboxTest'};
    var hub = DriveApp.createFolder('English Sync FICTIONAL Sandbox ' + new Date().toISOString());
    var folder = {};
    ['checkpoints', 'events', 'inbox', 'receipts', 'journal'].forEach(function (name) { folder[name] = hub.createFolder(name); });
    function save(parent, name, data) {
      var text = JSON.stringify(data, null, 2) + '\n';
      var file = parent.createFile(Utilities.newBlob(text, 'application/json', name));
      var expected = englishSyncSha_(englishSyncBytes_(text));
      EnglishSync.requireThat(englishSyncSha_(file.getBlob().getBytes()) === expected, 'sandbox_upload_readback_failed');
      return {file_id: file.getId(), file_sha256: expected};
    }
    var learner = 'FICTIONAL-SYNC-TEST-' + Utilities.getUuid();
    var initial = {learner_id: learner, protocol_version: '1.0.1', schema_version: '1.0', revision: 1, status: 'diagnosing', event_ids: []};
    var baseCheckpoint = save(folder.checkpoints, 'state-r0001-fictional.json', initial);
    var manifest = {learner_id: learner, protocol_version: '1.0.1', schema_version: '1.0', revision: 1, current_checkpoint: baseCheckpoint, last_event_id: null, status: 'diagnosing', derived_views: {status: 'unknown'}};
    var originalManifest = save(hub, 'manifest.json', manifest);
    var eventId = 'event-fictional-sync-smoke-test';
    var event = {learner_id: learner, protocol_version: '1.0.1', event_id: eventId, kind: 'fictional_transport_smoke_test', occurred_at: new Date().toISOString(), base_revision: 1, base_checkpoint_sha256: baseCheckpoint.file_sha256};
    var eventFile = save(folder.events, eventId + '.json', event);
    var next = JSON.parse(JSON.stringify(initial)); next.revision = 2; next.event_ids = [eventId];
    next.restoration_history = [{base_revision: 1, base_checkpoint_sha256: baseCheckpoint.file_sha256, source_manifest_sha256: originalManifest.file_sha256, applied_event_ids: [eventId]}];
    var nextFile = save(folder.checkpoints, 'state-r0002-fictional.json', next);
    var candidate = JSON.parse(JSON.stringify(manifest));
    candidate.revision = 2; candidate.current_checkpoint = nextFile;
    candidate.previous_checkpoint = JSON.parse(JSON.stringify(baseCheckpoint)); candidate.previous_checkpoint.revision = 1;
    candidate.last_event_id = eventId; candidate.written_at = new Date().toISOString();
    candidate.derived_views.status = 'pending_refresh'; candidate.derived_views.target_checkpoint_revision = 2;
    var candidateFile = save(folder.inbox, 'manifest-candidate-fictional.json', candidate);
    var requestId = 'fictional-smoke-test-0001';
    save(folder.inbox, 'sync-request-' + requestId + '.json', {request_schema: 'english-sync-request/1', request_id: requestId, learner_id: learner, manifest_file_id: originalManifest.file_id, base_revision: 1, expected_manifest_sha256: originalManifest.file_sha256, base_checkpoint: baseCheckpoint, candidate_manifest: candidateFile, events: [{file_id: eventFile.file_id, file_sha256: eventFile.file_sha256, event_id: eventId}]});
    var c = {config_version: '1', enabled: true, publisher_mode: 'apps_script', write_transport: 'driveapp_single_writer', learner_id: learner, protocol_version: '1.0.1', schema_version: '1.0', hub_folder_id: hub.getId(), manifest_file_id: originalManifest.file_id, checkpoints_folder_id: folder.checkpoints.getId(), events_folder_id: folder.events.getId(), inbox_folder_id: folder.inbox.getId(), receipts_folder_id: folder.receipts.getId(), journal_folder_id: folder.journal.getId()};
    properties.setProperty('ENGLISH_SYNC_SANDBOX_CONFIG', JSON.stringify(c));
    properties.setProperty('ENGLISH_SYNC_SANDBOX_FIXTURE', JSON.stringify({request_id: requestId, candidate_sha256: candidateFile.file_sha256, base_checkpoint: baseCheckpoint, next_checkpoint: nextFile, event: eventFile}));
    var result = {status: 'fictional_sandbox_created', hub_folder_id: hub.getId(), production_configuration_changed: false, trigger_installed: false, next: 'runEnglishSyncSandboxTest'};
    console.log(JSON.stringify(result)); return result;
  } finally { lock.releaseLock(); }
}
function runEnglishSyncSandboxTest() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var properties = PropertiesService.getScriptProperties();
    var c = EnglishSync.config(properties.getProperty('ENGLISH_SYNC_SANDBOX_CONFIG'));
    EnglishSync.requireThat(c.learner_id.indexOf('FICTIONAL-SYNC-TEST-') === 0, 'sandbox_identity_required');
    var fixture = EnglishSync.parse(properties.getProperty('ENGLISH_SYNC_SANDBOX_FIXTURE'));
    var store = englishSyncStore_(c), outcome = EnglishSync.process(c, store, Date.now), current = store.readCurrent(c);
    EnglishSync.requireThat(current.sha256 === fixture.candidate_sha256 && EnglishSync.parse(current.text).revision === 2, 'sandbox_publication_not_verified');
    [fixture.base_checkpoint, fixture.next_checkpoint, fixture.event].forEach(function (p) { EnglishSync.requireThat(store.read(p.file_id).sha256 === p.file_sha256, 'sandbox_immutable_file_changed'); });
    var receipt = store.findOne(c.receipts_folder_id, 'verification-' + fixture.request_id + '.json');
    EnglishSync.requireThat(!!receipt && EnglishSync.parse(receipt.text).manifest_snapshot_sha256 === current.sha256, 'sandbox_receipt_missing');
    var result = {status: 'fictional_cloud_smoke_test_verified', revision: 2, fixed_manifest_id_preserved: true, immutable_evidence_preserved: true, execution: outcome, receipt_file_id: receipt.id, production_configuration_changed: false, trigger_installed: false};
    console.log(JSON.stringify(result)); return result;
  } finally { lock.releaseLock(); }
}

// Generic host-to-queue acceptance after the fixed revision-2 smoke test.
// Production configuration is read only to enforce disjoint resources. Neither
// configuration is changed, and only the sandbox store reaches the publisher.
function englishSyncSandboxQueueConfig_() {
  var properties = PropertiesService.getScriptProperties();
  var sandboxRaw = properties.getProperty('ENGLISH_SYNC_SANDBOX_CONFIG');
  var productionRaw = properties.getProperty('ENGLISH_SYNC_CONFIG');
  EnglishSync.requireThat(!!sandboxRaw, 'sandbox_configuration_required');
  EnglishSync.requireThat(!!productionRaw, 'production_configuration_required');
  var c = EnglishSync.config(sandboxRaw), production = EnglishSync.config(productionRaw);
  EnglishSync.requireThat(/^FICTIONAL-SYNC-TEST-[A-Za-z0-9_-]+$/.test(c.learner_id), 'sandbox_identity_required');
  EnglishSync.requireThat(c.learner_id !== production.learner_id, 'sandbox_identity_must_differ');
  var fields = ['hub_folder_id', 'manifest_file_id', 'checkpoints_folder_id', 'events_folder_id', 'inbox_folder_id', 'receipts_folder_id', 'journal_folder_id'];
  var productionIds = fields.map(function (key) { return production[key]; });
  fields.forEach(function (key) { EnglishSync.requireThat(productionIds.indexOf(c[key]) < 0, 'sandbox_resource_overlap'); });
  return c;
}
function runEnglishSyncSandboxQueueOnce() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return {status: 'busy', writes: 0};
  try {
    var c = englishSyncSandboxQueueConfig_();
    var result = EnglishSync.process(c, englishSyncStore_(c), Date.now);
    console.log(JSON.stringify({scope: 'fictional_sandbox', execution: result})); return result;
  } finally { lock.releaseLock(); }
}
function installEnglishSyncSandboxOnceTrigger() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var c = englishSyncSandboxQueueConfig_();
    EnglishSync.requireThat(c.enabled && c.publisher_mode === 'apps_script', 'publisher_inactive');
    englishSyncStore_(c).verifyConfiguration(c);
    var existing = ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === 'runEnglishSyncSandboxQueueOnce'; });
    EnglishSync.requireThat(existing.length <= 1, 'duplicate_sandbox_triggers');
    if (!existing.length) ScriptApp.newTrigger('runEnglishSyncSandboxQueueOnce').timeBased().after(60000).create();
    return {status: existing.length ? 'unchanged' : 'installed', handler: 'runEnglishSyncSandboxQueueOnce', minimum_delay_ms: 60000, production_triggers_changed: false};
  } finally { lock.releaseLock(); }
}
function removeEnglishSyncSandboxTriggers() {
  var lock = LockService.getScriptLock(); lock.waitLock(1000);
  try {
    var n = 0;
    ScriptApp.getProjectTriggers().forEach(function (t) {
      if (t.getHandlerFunction() === 'runEnglishSyncSandboxQueueOnce') { ScriptApp.deleteTrigger(t); n++; }
    });
    return {status: 'removed', count: n, production_triggers_changed: false};
  } finally { lock.releaseLock(); }
}

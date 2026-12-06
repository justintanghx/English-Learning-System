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
        requireThat(!!prior && priorId !== plan.id && prior.learner_id === plan.learner_id && object(change), 'curriculum_revision_required');
        if (prior.goal_id !== plan.goal_id || prior.goal_definition_sha256 !== plan.goal_definition_sha256) {
          var revisions = (after.goal_revisions || []).filter(function (row) {
            return object(row) && row.status === 'accepted' && row.id === change.goal_revision_id && row.learner_id === after.learner_id && row.from_goal_id === prior.goal_id && row.to_goal_id === plan.goal_id && row.from_plan_id === prior.id && row.to_plan_id === plan.id && row.from_goal_sha256 === prior.goal_definition_sha256 && row.to_goal_sha256 === plan.goal_definition_sha256 && row.from_plan_sha256 === prior.definition_sha256 && row.to_plan_sha256 === plan.definition_sha256 && row.acceptance_ref === change.approval_ref;
          });
          requireThat(revisions.length === 1, 'accepted_goal_revision_required');
        }
        requireThat(change.prior_plan_sha256 === prior.definition_sha256 && text(change.reason) && text(change.approval_ref) && time(change.approved_at) && Date.parse(change.approved_at) <= Date.parse(plan.frozen_at) && time(prior.frozen_at) && Date.parse(prior.frozen_at) < Date.parse(plan.frozen_at), 'curriculum_revision_approval_required');
        requireThat(!Object.prototype.hasOwnProperty.call(children, priorId), 'curriculum_revision_branch');
        children[priorId] = plan.id;
      }
      if (plan.teaching_budget !== undefined) {
        var budget = plan.teaching_budget, parent = byId[priorId];
        requireThat(object(budget) && budget.schema_version === '1.0' && !!parent && object(plan.change), 'curriculum_teaching_budget_invalid');
        requireThat(budget.baseline_goal_sha256 === plan.goal_definition_sha256 && text(budget.reason) && text(budget.authorization_ref) && budget.authorization_ref === plan.change.approval_ref, 'curriculum_teaching_budget_binding_invalid');
        requireThat(time(budget.authorized_at) && Date.parse(budget.authorized_at) === Date.parse(plan.change.approved_at) && Date.parse(budget.authorized_at) >= Date.parse(parent.frozen_at) && Date.parse(budget.authorized_at) <= Date.parse(plan.frozen_at), 'curriculum_teaching_budget_binding_invalid');
        requireThat(object(budget.unit_minutes) && Object.keys(budget.unit_minutes).length > 0 && Object.keys(budget.unit_minutes).every(function (unit) { return text(unit) && typeof budget.unit_minutes[unit] === 'number' && Number.isFinite(budget.unit_minutes[unit]) && budget.unit_minutes[unit] >= 0.1; }), 'curriculum_teaching_budget_invalid');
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
  function adaptivePointer(before, after) {
    var fields = ['adaptation_policies', 'adaptation_events', 'planning_forecasts', 'readiness_events'];
    if (!fields.concat(['active_forecast_id']).some(function (key) { return before[key] !== undefined || after[key] !== undefined; })) return;
    function text(value) { return typeof value === 'string' && value.trim().length > 0; }
    function time(value) { return text(value) && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value)); }
    function number(value) { return typeof value === 'number' && Number.isFinite(value) && value >= 0; }
    function strings(values, allowEmpty) { return Array.isArray(values) && (allowEmpty || values.length > 0) && values.every(function (value, i) { return text(value) && values.indexOf(value) === i; }); }
    var indexes = Object.create(null), plans = Object.create(null), children = Object.create(null);
    (after.curriculum_plans || []).forEach(function (plan) { plans[plan.id] = plan; if (plan.supersedes_plan_id) children[plan.supersedes_plan_id] = plan; });
    fields.forEach(function (field) {
      var records = after[field] === undefined ? [] : after[field], byId = Object.create(null);
      requireThat(Array.isArray(records) && records.every(object), 'invalid_adaptive_history');
      if (before[field] !== undefined) requireThat(Array.isArray(before[field]) && same(records.slice(0, before[field].length), before[field]), 'frozen_adaptive_history_changed');
      records.forEach(function (record) {
        requireThat(text(record.id) && !Object.prototype.hasOwnProperty.call(byId, record.id), 'adaptive_record_id_invalid');
        byId[record.id] = record;
        var goals = (after.goal_versions || []).filter(function (goal) { return object(goal) && goal.id === record.goal_id; });
        requireThat(record.learner_id === after.learner_id && goals.length === 1 && (record.schema_version === undefined || record.schema_version === '1.0'), 'adaptive_identity_mismatch');
        requireThat(time(record.occurred_at), 'adaptive_record_time_invalid');
      });
      indexes[field] = byId;
    });
    function boundPlan(record) {
      var plan = plans[record.plan_id];
      requireThat(!!plan && plan.learner_id === record.learner_id && plan.goal_id === record.goal_id, 'adaptive_plan_binding_invalid');
      var occurred = Date.parse(record.occurred_at), successor = children[plan.id];
      requireThat(occurred >= Date.parse(plan.frozen_at) && (!successor || occurred <= Date.parse(successor.frozen_at)), 'adaptive_plan_time_invalid');
      return plan;
    }
    function lessonIds(record, plan, allowEmpty) {
      requireThat(strings(record.lesson_ids, allowEmpty) && record.lesson_ids.every(function (id) { return (plan.lessons || []).some(function (lesson) { return lesson.id === id; }); }), 'adaptive_lesson_binding_invalid');
    }
    var policyTimes = Object.create(null), forecastRevisions = Object.create(null), forecastTimes = Object.create(null), latest = null;
    (after.adaptation_policies || []).forEach(function (policy) {
      var goal = (after.goal_versions || []).filter(function (value) { return object(value) && value.id === policy.goal_id; })[0];
      requireThat(HASH.test(policy.goal_definition_sha256) && policy.goal_definition_sha256 === goal.definition_sha256, 'adaptive_policy_seal_invalid');
      requireThat(time(policy.accepted_at) && Date.parse(policy.accepted_at) <= Date.parse(policy.occurred_at) && text(policy.acceptance_ref), 'adaptive_policy_acceptance_invalid');
      requireThat(strings(policy.allowed_actions, false) && policy.allowed_actions.every(function (action) { return ['scaffold', 'targeted_practice', 'reorder_future', 'reschedule', 'recheck'].indexOf(action) >= 0; }) && number(policy.max_added_minutes), 'adaptive_policy_bounds_invalid');
      requireThat(policyTimes[policy.goal_id] === undefined || policyTimes[policy.goal_id] <= Date.parse(policy.occurred_at), 'adaptive_policy_order_invalid');
      policyTimes[policy.goal_id] = Date.parse(policy.occurred_at);
    });
    (after.planning_forecasts || []).forEach(function (forecast) {
      var plan = boundPlan(forecast);
      requireThat(forecast.plan_definition_sha256 === plan.definition_sha256 && HASH.test(forecast.plan_definition_sha256), 'adaptive_forecast_seal_invalid');
      requireThat(integer(forecast.base_revision) && integer(after.revision) && forecast.base_revision <= after.revision && HASH.test(forecast.base_checkpoint_sha256) && text(forecast.request_ref), 'adaptive_forecast_base_invalid');
      requireThat(forecast.progress_sha256 === undefined || (typeof forecast.progress_sha256 === 'string' && HASH.test(forecast.progress_sha256)), 'adaptive_forecast_progress_invalid');
      requireThat(forecastRevisions[plan.id] === undefined || forecastRevisions[plan.id] <= forecast.base_revision, 'adaptive_forecast_revision_regressed');
      forecastRevisions[plan.id] = forecast.base_revision;
      requireThat(forecastTimes[forecast.goal_id] === undefined || forecastTimes[forecast.goal_id] <= Date.parse(forecast.occurred_at), 'adaptive_forecast_time_regressed');
      forecastTimes[forecast.goal_id] = Date.parse(forecast.occurred_at);
      requireThat(object(forecast.constraints) && number(forecast.constraints.session_minutes) && forecast.constraints.session_minutes >= 5 && forecast.constraints.session_minutes <= 240 && number(forecast.constraints.weekly_minutes) && forecast.constraints.weekly_minutes >= forecast.constraints.session_minutes, 'adaptive_forecast_constraints_invalid');
      requireThat(Array.isArray(forecast.sessions) && forecast.sessions.every(object) && strings(forecast.excluded_lesson_ids, true) && ['ready', 'conditional', 'complete', 'blocked'].indexOf(forecast.status) >= 0, 'adaptive_forecast_structure_invalid');
      ['remaining_minutes', 'nominal_weeks'].forEach(function (field) {
        var range = forecast[field], suffix = field === 'remaining_minutes' ? '_minutes' : '';
        requireThat(object(range) && ['min', 'likely', 'max'].every(function (key) { return number(range[key + suffix]); }) && range['min' + suffix] <= range['likely' + suffix] && range['likely' + suffix] <= range['max' + suffix], 'adaptive_forecast_range_invalid');
      });
      if (forecast.goal_id === after.active_goal_id && forecast.plan_id === after.active_curriculum_id) latest = forecast.id;
    });
    (after.readiness_events || []).forEach(function (event) {
      var plan = boundPlan(event);
      requireThat(text(event.lesson_id) && (plan.lessons || []).some(function (lesson) { return lesson.id === event.lesson_id; }), 'adaptive_lesson_binding_invalid');
      requireThat(['ready', 'needs_support'].indexOf(event.status) >= 0 && strings(event.evidence_refs, false) && text(event.reason), 'adaptive_readiness_evidence_invalid');
    });
    (after.adaptation_events || []).forEach(function (event) {
      var plan = boundPlan(event), authorization = event.authorization, trigger = event.trigger;
      requireThat(['decision', 'revision', 'follow_up', 'schedule'].indexOf(event.kind) >= 0 && ['scaffold', 'targeted_practice', 'reorder_future', 'reschedule', 'recheck', 'escalate', 'continue'].indexOf(event.action) >= 0 && text(event.reason) && text(event.review_after_ref), 'adaptive_event_structure_invalid');
      lessonIds(event, plan, true);
      requireThat(object(trigger) && ['learner_difficulty', 'performance_gap', 'time_preference', 'follow_up'].indexOf(trigger.kind) >= 0 && text(trigger.detail) && strings(trigger.evidence_refs, false), 'adaptive_trigger_evidence_invalid');
      requireThat(object(authorization) && ['learner_request', 'policy', 'proposal'].indexOf(authorization.kind) >= 0 && text(authorization.ref), 'adaptive_authorization_invalid');
      if (authorization.kind === 'policy' || event.policy_id !== undefined) {
        var policy = indexes.adaptation_policies[event.policy_id];
        requireThat(!!policy && policy.learner_id === event.learner_id && policy.goal_id === event.goal_id && Date.parse(policy.occurred_at) <= Date.parse(event.occurred_at), 'adaptive_policy_binding_invalid');
        if (authorization.kind === 'policy') requireThat(authorization.ref === policy.acceptance_ref, 'adaptive_policy_binding_invalid');
      }
      if (event.kind === 'revision' || event.target_plan_id !== undefined) {
        var target = plans[event.target_plan_id];
        requireThat(!!target && target.learner_id === event.learner_id && target.goal_id === event.goal_id && target.supersedes_plan_id === plan.id && Date.parse(event.occurred_at) <= Date.parse(target.frozen_at), 'adaptive_target_plan_invalid');
        if (event.kind === 'revision') requireThat(authorization.kind !== 'proposal' && authorization.ref === target.change.approval_ref, 'adaptive_authorization_invalid');
        requireThat(number(event.added_minutes), 'adaptive_revision_budget_invalid');
      }
      if (event.kind === 'schedule' || event.forecast_id !== undefined) {
        var forecast = indexes.planning_forecasts[event.forecast_id];
        requireThat(!!forecast && forecast.learner_id === event.learner_id && forecast.goal_id === event.goal_id && forecast.plan_id === event.plan_id, 'adaptive_forecast_binding_invalid');
        if (event.kind === 'schedule') requireThat(authorization.kind === 'learner_request' && authorization.ref === forecast.request_ref, 'adaptive_authorization_invalid');
      }
      if (event.kind === 'follow_up' || event.follow_up_of !== undefined) {
        var original = indexes.adaptation_events[event.follow_up_of];
        requireThat(!!original && original.id !== event.id && original.learner_id === event.learner_id && original.goal_id === event.goal_id && Date.parse(original.occurred_at) <= Date.parse(event.occurred_at) && ['resolved', 'still_needs_support', 'inconclusive'].indexOf(event.outcome) >= 0, 'adaptive_follow_up_binding_invalid');
      }
    });
    var active = after.active_forecast_id === undefined ? null : after.active_forecast_id;
    requireThat(active === latest, latest === null ? 'active_forecast_reference_invalid' : 'active_forecast_latest_required');
    // This is storage binding only. Python validates schedule coverage, evidence
    // semantics, authorization limits, progress fingerprints and stale forecasts.
    // No minutes, timestamps, forecasts or readiness records grant mastery here.
  }
  function goalPointer(before, after) {
    function text(value) { return typeof value === 'string' && value.trim().length > 0; }
    function time(value) { return text(value) && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value)); }
    var changed = before.active_goal_id !== undefined && before.active_goal_id !== null && before.active_goal_id !== after.active_goal_id;
    var fields = ['goal_proposals', 'goal_revisions'];
    if (!changed && !fields.some(function (key) { return before[key] !== undefined || after[key] !== undefined; })) return;
    var indexes = Object.create(null), goals = Object.create(null), plans = Object.create(null);
    (after.goal_versions || []).forEach(function (goal) { goals[goal.id] = goal; });
    (after.curriculum_plans || []).forEach(function (plan) { plans[plan.id] = plan; });
    fields.forEach(function (field) {
      var records = after[field] === undefined ? [] : after[field], byId = Object.create(null);
      requireThat(Array.isArray(records) && records.every(object), 'invalid_goal_change_history');
      if (before[field] !== undefined) requireThat(Array.isArray(before[field]) && same(records.slice(0, before[field].length), before[field]), 'frozen_goal_change_history_changed');
      records.forEach(function (row) {
        requireThat(text(row.id) && !Object.prototype.hasOwnProperty.call(byId, row.id), 'goal_change_id_invalid');
        requireThat(row.schema_version === '1.0' && row.learner_id === after.learner_id && time(row.occurred_at), 'goal_change_identity_invalid');
        requireThat(HASH.test(row.basis_sha256), 'goal_change_basis_invalid');
        requireThat(!!goals[row.from_goal_id] && row.from_goal_sha256 === goals[row.from_goal_id].definition_sha256 && !!plans[row.from_plan_id] && row.from_plan_sha256 === plans[row.from_plan_id].definition_sha256 && plans[row.from_plan_id].goal_id === row.from_goal_id, 'goal_change_source_invalid');
        byId[row.id] = row;
      });
      indexes[field] = byId;
    });
    Object.keys(indexes.goal_proposals).forEach(function (id) {
      var row = indexes.goal_proposals[id];
      requireThat(row.status === 'proposed' && HASH.test(row.definition_sha256) && text(row.request_ref) && text(row.reason) && object(row.proposed_goal) && object(row.proposed_curriculum) && object(row.impact) && Array.isArray(row.mappings), 'goal_proposal_invalid');
      if (row.final_applicability !== undefined) {
        var ref = row.final_applicability, review = ref && ref.review;
        requireThat(row.change_kind === 'curriculum_restructure' && object(ref) && text(ref.source_goal_id) && text(ref.assessment_id) && HASH.test(ref.assessment_sha256) && HASH.test(ref.comparison_key_sha256), 'final_applicability_reference_invalid');
        var sources = (after.assessments || []).filter(function (assessment) { return object(assessment) && assessment.id === ref.assessment_id && assessment.goal_id === ref.source_goal_id && assessment.kind === 'final'; });
        requireThat(sources.length === 1 && !!goals[ref.source_goal_id], 'final_applicability_source_invalid');
        requireThat(object(review) && text(review.reviewer) && text(review.evidence_ref) && time(review.reviewed_at) && review.scope_matches === true && review.conditions_match === true && Date.parse(sources[0].occurred_at) <= Date.parse(review.reviewed_at) && Date.parse(review.reviewed_at) <= Date.parse(row.occurred_at), 'final_applicability_review_invalid');
      }
    });
    var acceptedProposals = Object.create(null), acceptedFrom = Object.create(null);
    Object.keys(indexes.goal_revisions).forEach(function (id) {
      var row = indexes.goal_revisions[id], proposal = indexes.goal_proposals[row.proposal_id], target = goals[row.to_goal_id], plan = plans[row.to_plan_id];
      requireThat(row.status === 'accepted' && !!proposal && row.proposal_sha256 === proposal.definition_sha256 && row.basis_sha256 === proposal.basis_sha256, 'goal_revision_proposal_invalid');
      requireThat(!acceptedProposals[row.proposal_id] && !acceptedFrom[row.from_goal_id], 'goal_revision_branch');
      acceptedProposals[row.proposal_id] = true; acceptedFrom[row.from_goal_id] = true;
      requireThat(time(row.accepted_at) && Date.parse(row.accepted_at) >= Date.parse(proposal.occurred_at) && Date.parse(row.occurred_at) === Date.parse(row.accepted_at) && text(row.acceptance_ref) && ['learner_request', 'explicit_acceptance'].indexOf(row.authorization_kind) >= 0, 'goal_revision_acceptance_invalid');
      requireThat(row.from_goal_id === proposal.from_goal_id && row.from_plan_id === proposal.from_plan_id && row.from_goal_sha256 === proposal.from_goal_sha256 && row.from_plan_sha256 === proposal.from_plan_sha256, 'goal_revision_source_invalid');
      requireThat(!!target && row.to_goal_id !== row.from_goal_id && row.to_goal_sha256 === target.definition_sha256 && !!plan && row.to_plan_sha256 === plan.definition_sha256 && plan.goal_id === row.to_goal_id && plan.supersedes_plan_id === row.from_plan_id && object(plan.change) && plan.change.goal_revision_id === row.id && plan.change.approval_ref === row.acceptance_ref && Date.parse(plan.accepted_at) === Date.parse(row.accepted_at), 'goal_revision_target_invalid');
      requireThat(same(row.mappings, proposal.mappings) && same(row.impact, proposal.impact), 'goal_revision_preview_changed');
      requireThat(row.change_kind === proposal.change_kind, 'goal_revision_kind_changed');
      requireThat(same(row.final_applicability, proposal.final_applicability), 'goal_revision_final_applicability_changed');
      var history = proposal.historical_lesson_mappings || [];
      requireThat(Array.isArray(history) && history.every(object) && same(plan.change.historical_lesson_mappings || [], history), 'goal_revision_historical_lessons_changed');
    });
    if (changed) {
      var transitions = (after.goal_revisions || []).filter(function (row) {
        return row.from_goal_id === before.active_goal_id && row.to_goal_id === after.active_goal_id && row.from_plan_id === before.active_curriculum_id && row.to_plan_id === after.active_curriculum_id && !(before.goal_revisions || []).some(function (old) { return old.id === row.id; });
      });
      requireThat(transitions.length === 1, 'accepted_goal_revision_required');
      requireThat(after.active_forecast_id === null || after.active_forecast_id === undefined, 'goal_change_forecast_must_refresh');
    }
    // This verifies publication bindings and immutable history, never teaching
    // validity. Python verifies canonical hashes, equivalent evidence, stale
    // proposal bases, goal coverage and accepted constraint tradeoffs.
  }
  function assessmentApplicabilityHistory(before, after) {
    var field = 'assessment_applicability_events';
    if (before[field] === undefined && after[field] === undefined) return;
    function text(value) { return typeof value === 'string' && value.trim().length > 0; }
    function time(value) { return text(value) && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value)); }
    var records = after[field] === undefined ? [] : after[field], ids = Object.create(null);
    requireThat(Array.isArray(records) && records.every(object), 'invalid_assessment_applicability_history');
    if (before[field] !== undefined) requireThat(Array.isArray(before[field]) && same(records.slice(0, before[field].length), before[field]), 'frozen_assessment_applicability_history_changed');
    records.forEach(function (row) {
      requireThat(text(row.id) && !Object.prototype.hasOwnProperty.call(ids, row.id), 'assessment_applicability_id_invalid'); ids[row.id] = true;
      requireThat(row.schema_version === '1.0' && row.learner_id === after.learner_id && time(row.occurred_at) && text(row.reason) && text(row.reviewer) && text(row.evidence_ref), 'assessment_applicability_event_invalid');
      requireThat(['revoke_reference', 'withdraw_source'].indexOf(row.kind) >= 0 && text(row.assessment_id) && HASH.test(row.assessment_sha256), 'assessment_applicability_event_invalid');
      var sources = (after.assessments || []).filter(function (assessment) { return object(assessment) && assessment.id === row.assessment_id && assessment.kind === 'final'; });
      requireThat(sources.length === 1 && time(sources[0].occurred_at) && Date.parse(sources[0].occurred_at) <= Date.parse(row.occurred_at), 'assessment_applicability_source_invalid');
      if (row.kind === 'revoke_reference') {
        var revisions = (after.goal_revisions || []).filter(function (revision) { return revision.id === row.revision_id && revision.status === 'accepted'; });
        var revision = revisions[0], ref = revision && revision.final_applicability;
        requireThat(revisions.length === 1 && HASH.test(row.revision_sha256) && object(ref) && ref.assessment_id === row.assessment_id && ref.assessment_sha256 === row.assessment_sha256 && Date.parse(revision.accepted_at) <= Date.parse(row.occurred_at), 'assessment_applicability_revision_invalid');
      } else requireThat(row.revision_id === undefined && row.revision_sha256 === undefined, 'assessment_applicability_revision_invalid');
    });
    // Publication validates links and immutable history. Python additionally
    // checks canonical object digests, equivalent conditions and live evidence.
    // A withdrawal changes applicability only; the original assessment remains.
  }
  function educationHistory(before, after) {
    var fields = ['goal_assessment_plans', 'goal_assessment_attempts', 'goal_assessment_reviews', 'teaching_courses', 'teaching_lessons', 'teaching_sessions', 'vocabulary_banks', 'vocabulary_sessions', 'education_events'];
    if (!fields.concat(['active_teaching_course_id']).some(function (key) { return before[key] !== undefined || after[key] !== undefined; })) return;
    function text(value) { return typeof value === 'string' && value.trim().length > 0; }
    function time(value) { return text(value) && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value)); }
    function seal(value) { return typeof value === 'string' && HASH.test(value); }
    function index(rows, code) {
      requireThat(Array.isArray(rows) && rows.every(object), code);
      var result = Object.create(null);
      rows.forEach(function (row) { requireThat(text(row.id) && !Object.prototype.hasOwnProperty.call(result, row.id), code); result[row.id] = row; });
      return result;
    }
    var records = Object.create(null), maps = Object.create(null);
    fields.forEach(function (field) {
      records[field] = after[field] === undefined ? [] : after[field];
      maps[field] = index(records[field], 'education_record_id_invalid');
      if (before[field] !== undefined) requireThat(Array.isArray(before[field]) && same(records[field].slice(0, before[field].length), before[field]), 'frozen_education_history_changed');
      records[field].forEach(function (row) {
        if (field !== 'teaching_courses' && field !== 'teaching_lessons' || row.learner_id !== undefined) requireThat(row.learner_id === after.learner_id, 'education_learner_mismatch');
      });
    });
    // An assessment mode belongs to a new goal definition, never a frozen edit.
    if (before.goal_versions !== undefined) requireThat(Array.isArray(before.goal_versions) && Array.isArray(after.goal_versions) && same(after.goal_versions.slice(0, before.goal_versions.length), before.goal_versions), 'frozen_education_goal_history_changed');
    var goals = index(after.goal_versions || [], 'education_goal_id_invalid'), reserved = Object.create(null), diagnostic = after.diagnostic || {};
    ['goal_id', 'reserved_goal_id'].forEach(function (key) { if (text(diagnostic[key])) reserved[diagnostic[key]] = true; });
    var plans = maps.goal_assessment_plans, tasks = Object.create(null);
    records.goal_assessment_plans.forEach(function (plan) {
      requireThat(plan.schema_version === '1.0' && (goals[plan.goal_id] || reserved[plan.goal_id]) && seal(plan.definition_sha256) && time(plan.frozen_at), 'education_assessment_plan_binding_invalid');
      if (plan.goal_definition_sha256 !== undefined) requireThat(!!goals[plan.goal_id] && plan.goal_definition_sha256 === goals[plan.goal_id].definition_sha256, 'education_goal_seal_mismatch');
      requireThat(Array.isArray(plan.outcomes) && plan.outcomes.length > 0 && plan.outcomes.every(object), 'education_assessment_tasks_invalid');
      var planTasks = Object.create(null), outcomes = index(plan.outcomes, 'education_assessment_tasks_invalid');
      Object.keys(outcomes).forEach(function (id) {
        requireThat(Array.isArray(outcomes[id].tasks) && outcomes[id].tasks.length > 0 && outcomes[id].tasks.every(object), 'education_assessment_tasks_invalid');
        outcomes[id].tasks.forEach(function (task) { requireThat(text(task.id) && !planTasks[task.id], 'education_assessment_tasks_invalid'); planTasks[task.id] = true; });
      });
      tasks[plan.id] = planTasks;
    });
    var runs = Object.create(null);
    records.goal_assessment_attempts.forEach(function (attempt) {
      var plan = plans[attempt.plan_id];
      requireThat(!!plan && attempt.goal_id === plan.goal_id && attempt.plan_sha256 === plan.definition_sha256 && text(attempt.assessment_id) && ['baseline', 'diagnostic', 'stage', 'final'].indexOf(attempt.kind) >= 0 && time(attempt.occurred_at) && Date.parse(attempt.occurred_at) >= Date.parse(plan.frozen_at), 'education_attempt_binding_invalid');
      var run = runs[attempt.assessment_id];
      if (!run) run = runs[attempt.assessment_id] = {plan_id: attempt.plan_id, goal_id: attempt.goal_id, kind: attempt.kind, tasks: Object.create(null)};
      requireThat(run.plan_id === attempt.plan_id && run.goal_id === attempt.goal_id && run.kind === attempt.kind, 'education_assessment_run_changed');
      requireThat(Array.isArray(attempt.responses) && attempt.responses.every(object), 'education_response_binding_invalid');
      attempt.responses.forEach(function (response) { requireThat(tasks[plan.id][response.task_id] && !run.tasks[response.task_id], 'education_response_binding_invalid'); run.tasks[response.task_id] = true; });
    });
    records.goal_assessment_reviews.forEach(function (review) {
      var attempt = maps.goal_assessment_attempts[review.attempt_id];
      requireThat(!!attempt && attempt.responses.some(function (response) { return response.task_id === review.task_id; }) && seal(review.source_response_sha256) && seal(review.prior_effective_sha256) && time(review.occurred_at) && Date.parse(review.occurred_at) >= Date.parse(attempt.occurred_at), 'education_review_binding_invalid');
    });
    var nodes = Object.create(null);
    records.teaching_courses.forEach(function (course) {
      var plan = plans[course.assessment_plan_id];
      requireThat(course.schema === 'english-teaching-course/1' && !!plan && course.goal_id === plan.goal_id && course.assessment_plan_sha256 === plan.definition_sha256, 'education_course_binding_invalid');
      requireThat(['draft', 'accepted'].indexOf(course.status) >= 0, 'education_course_acceptance_invalid');
      if (course.status === 'accepted') requireThat(object(course.acceptance) && text(course.acceptance.evidence_ref) && time(course.acceptance.accepted_at), 'education_course_acceptance_invalid');
      if (course.curriculum_id !== undefined) requireThat((after.curriculum_plans || []).some(function (native) { return native.id === course.curriculum_id && native.goal_id === course.goal_id; }), 'education_curriculum_binding_invalid');
      nodes[course.id] = index(course.nodes, 'education_course_nodes_invalid');
    });
    records.teaching_lessons.forEach(function (lesson) {
      var course = maps.teaching_courses[lesson.course_id], node = course && nodes[course.id][lesson.node_id];
      requireThat(lesson.schema === 'english-teaching-lesson/1' && !!course && lesson.goal_id === course.goal_id && !!node && node.lesson_id === lesson.id && Array.isArray(lesson.outcome_ids) && Array.isArray(node.outcome_ids) && same(lesson.outcome_ids.slice().sort(), node.outcome_ids.slice().sort()), 'education_lesson_binding_invalid');
    });
    function snapshots(field, teaching) {
      var chains = Object.create(null);
      records[field].forEach(function (row) {
        var payload = row.payload;
        requireThat(text(row.session_id) && integer(row.revision) && time(row.occurred_at) && object(payload) && payload.learner_id === after.learner_id, 'education_session_binding_invalid');
        if (teaching) requireThat(payload.schema === 'english-teaching-session/1' && !!maps.teaching_lessons[payload.lesson_id] && seal(payload.lesson_sha256) && Array.isArray(payload.events) && payload.events.every(object), 'education_session_binding_invalid');
        else {
          requireThat(payload.schema === 'vocabulary-session-1.0' && text(payload.session_id) && text(payload.bank_id) && seal(payload.bank_sha256) && seal(payload.plan_sha256) && Array.isArray(payload.responses) && Array.isArray(payload.ratings), 'education_vocabulary_binding_invalid');
          records.vocabulary_banks.forEach(function (bank) { if (bank.bank_sha256 === payload.bank_sha256) requireThat(bank.payload.bank_id === payload.bank_id, 'education_vocabulary_binding_invalid'); });
        }
        (chains[row.session_id] || (chains[row.session_id] = [])).push(row);
      });
      Object.keys(chains).forEach(function (id) {
        var chain = chains[id].sort(function (a, b) { return a.revision - b.revision; });
        chain.forEach(function (row, revision) {
          requireThat(row.revision === revision, 'education_session_revision_invalid');
          if (!revision) return;
          var previous = chain[revision - 1], frozen = Object.create(null);
          requireThat(Date.parse(row.occurred_at) >= Date.parse(previous.occurred_at), 'education_session_time_regressed');
          Object.keys(previous.payload).forEach(function (key) { if (['updated_at', 'status', 'revision', 'next_index', 'completed_at'].indexOf(key) < 0) frozen[key] = previous.payload[key]; });
          keepExisting(frozen, row.payload);
          (teaching ? ['events'] : ['responses', 'ratings']).forEach(function (key) {
            requireThat(Array.isArray(row.payload[key]) && same(row.payload[key].slice(0, previous.payload[key].length), previous.payload[key]), 'education_session_history_changed');
          });
        });
      });
    }
    records.vocabulary_banks.forEach(function (bank) { requireThat(seal(bank.bank_sha256) && object(bank.payload) && text(bank.payload.bank_id), 'education_vocabulary_binding_invalid'); });
    snapshots('teaching_sessions', true);
    snapshots('vocabulary_sessions', false);
    records.education_events.forEach(function (event) {
      requireThat(time(event.occurred_at) && text(event.evidence_ref), 'education_event_binding_invalid');
      if (event.type === 'report_delivered') requireThat(seal(event.report_sha256), 'education_event_binding_invalid');
      else if (event.type === 'node_review') requireThat(!!nodes[event.course_id] && !!nodes[event.course_id][event.node_id], 'education_event_binding_invalid');
      else if (event.type === 'assessment_task_status') requireThat(!!tasks[event.plan_id] && !!tasks[event.plan_id][event.task_id] && text(event.assessment_id) && ['available', 'blocked', 'deferred'].indexOf(event.status) >= 0 && text(event.reason), 'education_event_binding_invalid');
      else if (event.type === 'course_evidence_review') requireThat(!!maps.teaching_courses[event.course_id] && seal(event.report_sha256) && ['retain_course', 'revise_course'].indexOf(event.decision) >= 0 && text(event.reviewer) && text(event.reason) && text(event.next_action), 'education_event_binding_invalid');
      else if (event.type === 'teaching_orchestration') {
        if (event.action === 'visit_pause') {
          var budget = event.visit_budget;
          requireThat(object(budget) && object(event.breakpoint), 'education_orchestration_binding_invalid');
          requireThat(budget.id === event.id && event.evidence_ref === 'observed-session-clock:' + event.id, 'education_orchestration_binding_invalid');
          requireThat(budget.exhausted === true && budget.actual_learning_minutes_inferred === false && event.actual_learning_minutes_created === false, 'education_orchestration_binding_invalid');
          requireThat(Number.isFinite(budget.limit_minutes) && budget.limit_minutes > 0 && Number.isFinite(budget.elapsed_wallclock_minutes) && budget.elapsed_wallclock_minutes >= 0, 'education_orchestration_binding_invalid');
          requireThat(time(budget.visit_started_at) && time(budget.observed_at) && Date.parse(event.occurred_at) >= Date.parse(budget.observed_at), 'education_orchestration_binding_invalid');
          var elapsed = (Date.parse(budget.observed_at) - Date.parse(budget.visit_started_at)) / 60000;
          requireThat(elapsed >= budget.limit_minutes && Math.abs(elapsed - budget.elapsed_wallclock_minutes) <= 0.001, 'education_orchestration_binding_invalid');
        } else if (event.action === 'learner_input') {
          requireThat(object(event.input) && event.input.learner_id === event.learner_id && event.input.evidence_ref === event.evidence_ref && text(event.input.type), 'education_orchestration_binding_invalid');
        } else if (event.action === 'work_result') {
          var order = event.order, result = event.result;
          requireThat(object(order) && object(result) && order.schema === 'english-teaching-work-order/1' && result.schema === 'english-teaching-work-result/1', 'education_orchestration_binding_invalid');
          requireThat(order.learner_id === event.learner_id && result.learner_id === event.learner_id && text(order.id) && result.work_order_id === order.id && seal(order.input_sha256) && seal(result.work_order_sha256), 'education_orchestration_binding_invalid');
          requireThat(text(order.kind) && object(order.context) && object(result.payload) && time(result.occurred_at) && Date.parse(result.occurred_at) <= Date.parse(event.occurred_at), 'education_orchestration_binding_invalid');
        } else fail('education_orchestration_binding_invalid');
      }
      else fail('education_event_binding_invalid');
    });
    var active = after.active_teaching_course_id, activeGoal = after.active_goal_id || diagnostic.reserved_goal_id || diagnostic.goal_id;
    if (active !== undefined && active !== null) requireThat(text(active) && !!maps.teaching_courses[active] && maps.teaching_courses[active].status === 'accepted' && (!activeGoal || maps.teaching_courses[active].goal_id === activeGoal), 'active_teaching_course_binding_invalid');
    // Canonical Python checks content hashes, course evidence bases, grades,
    // readiness and instruments. This publisher checks identity and preservation.
  }
  function preserveState(before, after) {
    var dynamic = ['status', 'active_goal_id', 'active_curriculum_id', 'active_forecast_id', 'active_teaching_course_id', 'next_actions', 'profile', 'baseline_at', 'revision', 'updated_at', 'event_ids', 'sync', 'diagnostic'];
    Object.keys(before).forEach(function (key) {
      requireThat(Object.prototype.hasOwnProperty.call(after, key), 'existing_checkpoint_field_lost');
      if (dynamic.indexOf(key) < 0) keepExisting(before[key], after[key]);
    });
    // Includes goal_versions, observations, assessments, sessions, learning_items,
    // event_history, restoration_history and all unknown extensions above.
    goalPointer(before, after);
    assessmentApplicabilityHistory(before, after);
    curriculumPointer(before, after);
    adaptivePointer(before, after);
    educationHistory(before, after);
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

function englishSyncFictionalVisitPause_() {
  // Exact fictional output of teaching_orchestrator.consume_system_step.
  // The cross-language regression regenerates this contract from runtime APIs.
  return {id: 'visit-pause-9e3cf54f9d16b3570c926121', type: 'teaching_orchestration', action: 'visit_pause',
    learner_id: 'fictional-office', goal_id: 'GOAL-OFFICE-01', occurred_at: '2026-12-06T11:18:02+08:00',
    evidence_ref: 'observed-session-clock:visit-pause-9e3cf54f9d16b3570c926121',
    visit_budget: {id: 'visit-pause-9e3cf54f9d16b3570c926121', visit_started_at: '2026-12-06T11:02:02+08:00', observed_at: '2026-12-06T11:18:02+08:00', limit_minutes: 15, elapsed_wallclock_minutes: 16, exhausted: true, actual_learning_minutes_inferred: false, already_recorded: false},
    breakpoint: {course_id: 'COURSE-OFFICE-01', node_id: 'OF-N01', lesson_id: 'TEACH-OFFICE-01', session_id: null, source_snapshot_id: null, position: null},
    actual_learning_minutes_created: false};
}

function testEnglishEducationCompatibility() {
  // Pure fictional memory check: no Google service, configuration or archive I/O.
  function clone(value) { return JSON.parse(JSON.stringify(value)); }
  var learner = 'FICTIONAL-EDUCATION-SMOKE', goalHash = '1'.repeat(64), planHash = '2'.repeat(64);
  var base = {learner_id: learner, active_goal_id: 'school-goal', goal_versions: [{id: 'school-goal', definition_sha256: goalHash, assessment_mode: 'goal_referenced_v1'}], goal_assessment_plans: [], teaching_courses: [], active_teaching_course_id: null};
  var plan = {schema_version: '1.0', id: 'school-plan', learner_id: learner, goal_id: 'school-goal', goal_definition_sha256: goalHash, definition_sha256: planHash, frozen_at: '2026-01-01T09:00:00Z', outcomes: [{id: 'school-notice', tasks: [{id: 'school-task'}]}]};
  var course = {schema: 'english-teaching-course/1', id: 'school-course-one', learner_id: learner, goal_id: plan.goal_id, assessment_plan_id: plan.id, assessment_plan_sha256: planHash, status: 'accepted', acceptance: {accepted_at: '2026-01-01T09:10:00Z', evidence_ref: 'fictional-acceptance'}, nodes: [{id: 'school-node', outcome_ids: ['school-notice']}]};
  var activated = clone(base); activated.goal_assessment_plans.push(plan); activated.teaching_courses.push(course); activated.active_teaching_course_id = course.id;
  EnglishSync.preserveState(base, activated);
  var revised = clone(activated), next = clone(course); next.id = 'school-course-two'; revised.teaching_courses.push(next); revised.active_teaching_course_id = next.id;
  EnglishSync.preserveState(activated, revised);
  var cleared = clone(revised); cleared.active_teaching_course_id = null;
  EnglishSync.preserveState(revised, cleared);
  function rejected(change, expected) {
    var candidate = clone(revised), code = null; change(candidate);
    try { EnglishSync.preserveState(revised, candidate); } catch (error) { code = error.code; }
    EnglishSync.requireThat(code === expected, 'education_smoke_expected_' + expected);
  }
  rejected(function (state) { state.active_teaching_course_id = 'missing-course'; }, 'active_teaching_course_binding_invalid');
  rejected(function (state) { state.teaching_courses[0].silent_addition = true; }, 'frozen_education_history_changed');
  rejected(function (state) { state.teaching_courses.push(clone(state.teaching_courses[0])); }, 'education_record_id_invalid');
  rejected(function (state) { var wrong = clone(plan); wrong.id = 'other-plan'; wrong.learner_id = 'FICTIONAL-OTHER'; state.goal_assessment_plans.push(wrong); }, 'education_learner_mismatch');
  var work = {id: 'fictional-teacher-work', type: 'teaching_orchestration', action: 'work_result', learner_id: learner, occurred_at: '2026-01-01T10:00:00Z', evidence_ref: 'fictional-lesson-production', order: {schema: 'english-teaching-work-order/1', id: 'fictional-order', learner_id: learner, kind: 'author_lesson', input_sha256: goalHash, context: {node_id: 'school-node'}}, result: {schema: 'english-teaching-work-result/1', learner_id: learner, work_order_id: 'fictional-order', work_order_sha256: planHash, occurred_at: '2026-01-01T10:00:00Z', payload: {lesson: {id: 'fictional-complete-lesson'}}}};
  var produced = clone(revised); produced.education_events = [work];
  EnglishSync.preserveState(revised, produced);
  rejected(function (state) { var bad = clone(work); bad.result.learner_id = 'FICTIONAL-OTHER'; state.education_events = [bad]; }, 'education_orchestration_binding_invalid');
  rejected(function (state) { var bad = clone(work); bad.action = 'invent_learner_consent'; state.education_events = [bad]; }, 'education_orchestration_binding_invalid');
  var checks = 10, pause = englishSyncFictionalVisitPause_();
  var pauseBase = {learner_id: pause.learner_id, goal_versions: [{id: pause.goal_id}], education_events: [], observations: [{id: 'fictional-original-score', score: 1}], sessions: [{id: 'fictional-original-session', response: 'ORIGINAL'}]};
  var paused = clone(pauseBase); paused.education_events.push(pause);
  EnglishSync.preserveState(pauseBase, paused); checks++;
  var continued = clone(paused), resumeAt = '2026-12-06T11:18:03+08:00';
  continued.education_events.push({id: 'fictional-next-visit', type: 'teaching_orchestration', action: 'learner_input', learner_id: pause.learner_id, occurred_at: resumeAt, evidence_ref: 'fictional-continue-request', input: {type: 'continue_learning', learner_id: pause.learner_id, goal_id: pause.goal_id, occurred_at: resumeAt, evidence_ref: 'fictional-continue-request', text: 'Fictional learner: I can begin another visit now.'}});
  EnglishSync.preserveState(paused, continued); checks++;
  EnglishSync.requireThat(EnglishSync.same(paused.education_events, continued.education_events.slice(0, 1)) && EnglishSync.same(pauseBase.observations, continued.observations) && EnglishSync.same(pauseBase.sessions, continued.sessions), 'education_smoke_pause_history_changed');
  [function (row) { row.actual_learning_minutes_created = true; },
    function (row) { row.visit_budget.actual_learning_minutes_inferred = true; },
    function (row) { row.visit_budget.exhausted = false; },
    function (row) { row.visit_budget.observed_at = '2026-12-06T11:16:02+08:00'; row.visit_budget.elapsed_wallclock_minutes = 14; },
    function (row) { row.occurred_at = '2026-12-06T11:17:02+08:00'; },
    function (row) { row.visit_budget.limit_minutes = 0; },
    function (row) { row.visit_budget.id = 'different-visit'; },
    function (row) { row.visit_budget = null; }].forEach(function (change) {
      var candidate = clone(pauseBase), bad = clone(pause), code = null; change(bad); candidate.education_events.push(bad);
      try { EnglishSync.preserveState(pauseBase, candidate); } catch (error) { code = error.code; }
      EnglishSync.requireThat(code === 'education_orchestration_binding_invalid', 'education_smoke_pause_expected_rejection'); checks++;
    });
  var result = {status: 'fictional_education_compatibility_verified', checks: checks, drive_writes: 0, production_configuration_changed: false, trigger_changes: 0, scope: 'publication_binding_and_history_only'};
  console.log(JSON.stringify(result)); return result;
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

function testEnglishAdaptiveCompatibility() {
  // Fictional publication binding checks only; never touch Google services.
  function clone(value) { return JSON.parse(JSON.stringify(value)); }
  var learner = 'FICTIONAL-ADAPTIVE-SMOKE', goalHash = 'a'.repeat(64), firstHash = 'b'.repeat(64);
  var first = {id: 'fictional-plan-one', learner_id: learner, schema_version: '1.0', goal_id: 'fictional-goal', goal_definition_sha256: goalHash, definition_sha256: firstHash, acceptance_ref: 'fictional-acceptance', accepted_at: '2026-01-01T09:00:00Z', frozen_at: '2026-01-01T09:01:00Z', lessons: [{id: 'fictional-lesson'}]};
  var base = {learner_id: learner, schema_version: '1.0', revision: 1, active_goal_id: first.goal_id, goal_versions: [{id: first.goal_id, definition_sha256: goalHash}], curriculum_plans: [first], active_curriculum_id: first.id, adaptation_policies: [], adaptation_events: [], planning_forecasts: [], readiness_events: [], active_forecast_id: null, observations: [{id: 'fictional-evidence', score: 1}], lesson_events: [], voice_sessions: []};
  var policy = {id: 'fictional-policy', learner_id: learner, goal_id: first.goal_id, goal_definition_sha256: goalHash, occurred_at: '2026-01-02T09:00:00Z', accepted_at: '2026-01-02T09:00:00Z', acceptance_ref: 'fictional-policy-acceptance', allowed_actions: ['scaffold', 'reschedule'], max_added_minutes: 30};
  function forecast(id, plan, revision, at) {
    return {id: id, learner_id: learner, goal_id: first.goal_id, plan_id: plan.id, plan_definition_sha256: plan.definition_sha256, occurred_at: at, base_revision: revision, base_checkpoint_sha256: 'd'.repeat(64), progress_sha256: 'e'.repeat(64), request_ref: 'fictional-time-request', constraints: {session_minutes: 15, weekly_minutes: 90}, sessions: [{id: 'fictional-session-' + id, ordinal: 1, minutes: 15, blocks: [{lesson_id: 'fictional-lesson', activity_id: 'fictional-activity', minutes: 15, part: 1, conditional: false}]}], remaining_minutes: {min_minutes: 15, likely_minutes: 15, max_minutes: 15}, nominal_weeks: {min: 1 / 6, likely: 1 / 6, max: 1 / 6}, excluded_lesson_ids: [], status: 'ready'};
  }
  var forecastOne = forecast('fictional-forecast-one', first, 1, '2026-01-02T10:00:00Z');
  var activated = clone(base); activated.revision = 2; activated.adaptation_policies.push(policy); activated.planning_forecasts.push(forecastOne); activated.active_forecast_id = forecastOne.id;
  activated.readiness_events.push({id: 'fictional-readiness-one', learner_id: learner, goal_id: first.goal_id, plan_id: first.id, lesson_id: 'fictional-lesson', occurred_at: '2026-01-02T10:01:00Z', status: 'needs_support', evidence_refs: ['fictional-evidence'], reason: 'Fictional learning check'});
  activated.adaptation_events.push({id: 'fictional-decision-one', learner_id: learner, goal_id: first.goal_id, plan_id: first.id, occurred_at: '2026-01-02T10:02:00Z', kind: 'decision', action: 'scaffold', reason: 'Fictional support decision', lesson_ids: ['fictional-lesson'], trigger: {kind: 'performance_gap', detail: 'Fictional difficulty evidence', evidence_refs: ['fictional-evidence']}, authorization: {kind: 'policy', ref: policy.acceptance_ref}, policy_id: policy.id, review_after_ref: 'fictional-next-check'});
  EnglishSync.preserveState(base, activated);
  var second = clone(first); second.id = 'fictional-plan-two'; second.definition_sha256 = 'c'.repeat(64); second.supersedes_plan_id = first.id; second.accepted_at = '2026-01-03T09:00:00Z'; second.frozen_at = '2026-01-03T09:01:00Z';
  second.change = {prior_plan_sha256: firstHash, reason: 'Fictional approved teaching time', approval_ref: 'fictional-time-approval', approved_at: second.accepted_at};
  second.teaching_budget = {schema_version: '1.0', baseline_goal_sha256: goalHash, unit_minutes: {'fictional-unit': 30}, reason: second.change.reason, authorization_ref: second.change.approval_ref, authorized_at: second.change.approved_at};
  var revised = clone(activated); revised.revision = 3; revised.curriculum_plans.push(second); revised.active_curriculum_id = second.id; revised.active_forecast_id = null;
  var revision = clone(activated.adaptation_events[0]); revision.id = 'fictional-revision'; revision.kind = 'revision'; revision.target_plan_id = second.id; revision.added_minutes = 15; revision.occurred_at = second.frozen_at; revision.authorization = {kind: 'learner_request', ref: second.change.approval_ref}; delete revision.policy_id; revised.adaptation_events.push(revision);
  EnglishSync.preserveState(activated, revised);
  var planned = clone(revised), forecastTwo = forecast('fictional-forecast-two', second, 3, '2026-01-03T10:00:00Z');
  planned.revision = 4; planned.planning_forecasts.push(forecastTwo); planned.active_forecast_id = forecastTwo.id;
  EnglishSync.preserveState(revised, planned);
  var later = clone(planned), readiness = clone(activated.readiness_events[0]); later.revision = 5; readiness.id = 'fictional-readiness-two'; readiness.plan_id = second.id; readiness.occurred_at = '2026-01-03T11:00:00Z'; readiness.status = 'ready'; later.readiness_events.push(readiness);
  EnglishSync.preserveState(planned, later);
  EnglishSync.requireThat(EnglishSync.same(base.observations, later.observations) && EnglishSync.same(base.goal_versions, later.goal_versions), 'adaptive_smoke_evidence_changed');
  var checks = 4;
  function rejected(change, expected) {
    var candidate = clone(later), code = null; change(candidate);
    try { EnglishSync.preserveState(later, candidate); } catch (e) { code = e.code; }
    EnglishSync.requireThat(code === expected, 'adaptive_smoke_check_failed'); checks++;
  }
  rejected(function (s) { s.active_forecast_id = forecastOne.id; }, 'active_forecast_latest_required');
  rejected(function (s) { s.active_forecast_id = null; }, 'active_forecast_latest_required');
  rejected(function (s) { s.adaptation_policies[0].silent_addition = true; }, 'frozen_adaptive_history_changed');
  rejected(function (s) { s.planning_forecasts.push(clone(forecastTwo)); }, 'adaptive_record_id_invalid');
  rejected(function (s) { var record = clone(forecastTwo); record.id = 'fictional-forecast-regressed'; record.base_revision = 2; s.planning_forecasts.push(record); s.active_forecast_id = record.id; }, 'adaptive_forecast_revision_regressed');
  rejected(function (s) { var record = clone(forecastTwo); record.id = 'fictional-forecast-wrong-seal'; record.plan_definition_sha256 = '0'.repeat(64); s.planning_forecasts.push(record); s.active_forecast_id = record.id; }, 'adaptive_forecast_seal_invalid');
  rejected(function (s) { var record = clone(readiness); record.id = 'fictional-readiness-other'; record.learner_id = 'FICTIONAL-OTHER'; s.readiness_events.push(record); }, 'adaptive_identity_mismatch');
  rejected(function (s) { var record = clone(readiness); record.id = 'fictional-readiness-no-evidence'; record.evidence_refs = []; s.readiness_events.push(record); }, 'adaptive_readiness_evidence_invalid');
  var result = {status: 'fictional_adaptive_compatibility_verified', checks: checks, drive_writes: 0, production_configuration_changed: false, trigger_changes: 0, scope: 'publication_binding_and_history_only', mastery_changes: 0};
  console.log(JSON.stringify(result)); return result;
}

function diagnoseEnglishSync() {
  var c = englishSyncConfig_(), store = englishSyncStore_(c); store.verifyConfiguration(c);
  var current = store.readCurrent(c), manifest = EnglishSync.parse(current.text);
  var result = {status: 'configuration_verified', enabled: c.enabled, publisher_mode: c.publisher_mode, write_transport: c.write_transport, revision: manifest.revision, content_write_tested: false, trigger_count: ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === 'runEnglishSyncOnce'; }).length};
  console.log(JSON.stringify(result)); return result;
}
function testEnglishGoalChangeCompatibility() {
  function clone(value) { return JSON.parse(JSON.stringify(value)); }
  var learner = 'FICTIONAL-GOAL-CHANGE-SMOKE', at = '2026-01-03T09:00:00Z';
  var first = {id: 'fictional-plan-before', learner_id: learner, schema_version: '1.0', goal_id: 'fictional-goal-before', goal_definition_sha256: 'a'.repeat(64), definition_sha256: 'b'.repeat(64), accepted_at: '2026-01-01T09:00:00Z', frozen_at: '2026-01-01T09:01:00Z', acceptance_ref: 'fictional-initial-acceptance'};
  var base = {learner_id: learner, schema_version: '1.0', active_goal_id: first.goal_id, goal_versions: [{id: first.goal_id, definition_sha256: first.goal_definition_sha256}], curriculum_plans: [first], active_curriculum_id: first.id, observations: [{id: 'fictional-original', value: 'retain-original'}]};
  var target = {id: 'fictional-goal-after', definition_sha256: 'c'.repeat(64)};
  var second = {id: 'fictional-plan-after', learner_id: learner, schema_version: '1.0', goal_id: target.id, goal_definition_sha256: target.definition_sha256, definition_sha256: 'd'.repeat(64), accepted_at: at, frozen_at: at, acceptance_ref: 'fictional-change-request', supersedes_plan_id: first.id, change: {prior_plan_sha256: first.definition_sha256, reason: 'Fictional revised purpose', approval_ref: 'fictional-change-request', approved_at: at, goal_revision_id: 'fictional-goal-revision'}};
  var proposal = {id: 'fictional-goal-proposal', learner_id: learner, schema_version: '1.0', status: 'proposed', occurred_at: '2026-01-02T09:00:00Z', request_ref: 'fictional-question', reason: 'Fictional revised purpose', basis_sha256: 'e'.repeat(64), from_goal_id: first.goal_id, from_goal_sha256: first.goal_definition_sha256, from_plan_id: first.id, from_plan_sha256: first.definition_sha256, proposed_goal: target, proposed_curriculum: second, impact: {scope: 'fictional publication bindings'}, mappings: [], definition_sha256: 'f'.repeat(64)};
  var pending = clone(base); pending.goal_proposals = [proposal]; pending.goal_revisions = [];
  EnglishSync.preserveState(base, pending);
  var accepted = clone(pending);
  accepted.goal_versions.push(target); accepted.curriculum_plans.push(second);
  accepted.goal_revisions.push({id: second.change.goal_revision_id, learner_id: learner, schema_version: '1.0', status: 'accepted', occurred_at: at, accepted_at: at, acceptance_ref: second.change.approval_ref, authorization_kind: 'learner_request', proposal_id: proposal.id, proposal_sha256: proposal.definition_sha256, basis_sha256: proposal.basis_sha256, from_goal_id: first.goal_id, from_goal_sha256: first.goal_definition_sha256, to_goal_id: target.id, to_goal_sha256: target.definition_sha256, from_plan_id: first.id, from_plan_sha256: first.definition_sha256, to_plan_id: second.id, to_plan_sha256: second.definition_sha256, mappings: [], impact: clone(proposal.impact)});
  accepted.active_goal_id = target.id; accepted.active_curriculum_id = second.id; accepted.active_forecast_id = null;
  EnglishSync.preserveState(pending, accepted);
  var checks = 2;
  function rejects(mutate, expected) {
    var candidate = clone(accepted), code = null; mutate(candidate);
    try { EnglishSync.preserveState(pending, candidate); } catch (error) { code = error.code; }
    EnglishSync.requireThat(code === expected, 'goal_change_smoke_check_failed'); checks++;
  }
  rejects(function (state) { state.goal_revisions[0].authorization_kind = 'proposal'; }, 'goal_revision_acceptance_invalid');
  rejects(function (state) { state.goal_revisions[0].proposal_sha256 = '0'.repeat(64); }, 'goal_revision_proposal_invalid');
  rejects(function (state) { state.goal_revisions[0].to_plan_sha256 = '0'.repeat(64); }, 'goal_revision_target_invalid');
  rejects(function (state) { state.goal_proposals[0].silent_change = true; }, 'frozen_goal_change_history_changed');
  rejects(function (state) { state.active_forecast_id = 'fictional-outdated-forecast'; }, 'goal_change_forecast_must_refresh');
  var result = {status: 'fictional_goal_change_compatibility_verified', checks: checks, drive_writes: 0, production_configuration_changed: false, trigger_changes: 0, scope: 'publication_binding_and_history_only'};
  console.log(JSON.stringify(result)); return result;
}

function testEnglishFinalApplicabilityCompatibility() {
  function clone(value) { return JSON.parse(JSON.stringify(value)); }
  var learner = 'FICTIONAL-FINAL-REFERENCE-SMOKE', at = '2026-01-03T09:00:00Z';
  var first = {id: 'fictional-plan-before', learner_id: learner, schema_version: '1.0', goal_id: 'fictional-goal-before', goal_definition_sha256: 'a'.repeat(64), definition_sha256: 'b'.repeat(64), accepted_at: '2026-01-01T09:00:00Z', frozen_at: '2026-01-01T09:01:00Z', acceptance_ref: 'fictional-initial-acceptance'};
  var source = {id: 'fictional-original-final', goal_id: first.goal_id, kind: 'final', occurred_at: '2026-01-01T10:00:00Z', original_response: 'UNCHANGED'};
  var base = {learner_id: learner, schema_version: '1.0', active_goal_id: first.goal_id, goal_versions: [{id: first.goal_id, definition_sha256: first.goal_definition_sha256}], curriculum_plans: [first], active_curriculum_id: first.id, assessments: [source], assessment_applicability_events: []};
  var target = {id: 'fictional-goal-after', definition_sha256: 'c'.repeat(64)};
  var second = {id: 'fictional-plan-after', learner_id: learner, schema_version: '1.0', goal_id: target.id, goal_definition_sha256: target.definition_sha256, definition_sha256: 'd'.repeat(64), accepted_at: at, frozen_at: at, acceptance_ref: 'fictional-structural-request', supersedes_plan_id: first.id, change: {prior_plan_sha256: first.definition_sha256, reason: 'Fictional structure revision', approval_ref: 'fictional-structural-request', approved_at: at, goal_revision_id: 'fictional-reviewed-revision'}};
  var ref = {source_goal_id: source.goal_id, assessment_id: source.id, assessment_sha256: 'e'.repeat(64), comparison_key_sha256: 'f'.repeat(64), review: {reviewer: 'Fictional reviewer', reviewed_at: '2026-01-02T08:00:00Z', evidence_ref: 'fictional-review', scope_matches: true, conditions_match: true}};
  var proposal = {id: 'fictional-proposal', learner_id: learner, schema_version: '1.0', status: 'proposed', change_kind: 'curriculum_restructure', occurred_at: '2026-01-02T09:00:00Z', request_ref: 'fictional-question', reason: 'Fictional structure revision', basis_sha256: '1'.repeat(64), from_goal_id: first.goal_id, from_goal_sha256: first.goal_definition_sha256, from_plan_id: first.id, from_plan_sha256: first.definition_sha256, proposed_goal: target, proposed_curriculum: second, impact: {}, mappings: [], definition_sha256: '2'.repeat(64), final_applicability: ref};
  var pending = clone(base); pending.goal_proposals = [proposal]; pending.goal_revisions = [];
  EnglishSync.preserveState(base, pending);
  var accepted = clone(pending);
  accepted.goal_versions.push(target); accepted.curriculum_plans.push(second);
  accepted.goal_revisions.push({id: second.change.goal_revision_id, learner_id: learner, schema_version: '1.0', status: 'accepted', occurred_at: at, accepted_at: at, acceptance_ref: second.change.approval_ref, authorization_kind: 'learner_request', proposal_id: proposal.id, proposal_sha256: proposal.definition_sha256, basis_sha256: proposal.basis_sha256, from_goal_id: first.goal_id, from_goal_sha256: first.goal_definition_sha256, to_goal_id: target.id, to_goal_sha256: target.definition_sha256, from_plan_id: first.id, from_plan_sha256: first.definition_sha256, to_plan_id: second.id, to_plan_sha256: second.definition_sha256, mappings: [], impact: {}, final_applicability: clone(ref)});
  accepted.goal_revisions[0].change_kind = proposal.change_kind;
  accepted.active_goal_id = target.id; accepted.active_curriculum_id = second.id; accepted.active_forecast_id = null;
  EnglishSync.preserveState(pending, accepted);
  var row = {schema_version: '1.0', id: 'fictional-reference-revoked', learner_id: learner, occurred_at: '2026-01-04T09:00:00Z', kind: 'revoke_reference', assessment_id: source.id, assessment_sha256: ref.assessment_sha256, revision_id: second.change.goal_revision_id, revision_sha256: '3'.repeat(64), reason: 'Fictional later evidence', reviewer: 'Fictional reviewer', evidence_ref: 'fictional-revocation-review'};
  var revoked = clone(accepted); revoked.assessment_applicability_events.push(row);
  EnglishSync.preserveState(accepted, revoked);
  var withdrawal = clone(row); withdrawal.id = 'fictional-source-withdrawn'; withdrawal.kind = 'withdraw_source'; delete withdrawal.revision_id; delete withdrawal.revision_sha256;
  var withdrawn = clone(base); withdrawn.assessment_applicability_events.push(withdrawal);
  EnglishSync.preserveState(base, withdrawn);
  EnglishSync.requireThat(EnglishSync.same(base.assessments, accepted.assessments) && EnglishSync.same(base.assessments, revoked.assessments) && EnglishSync.same(base.assessments, withdrawn.assessments), 'final_smoke_original_changed');
  var checks = 5;
  function rejects(before, after, expected) {
    var code = null; try { EnglishSync.preserveState(before, after); } catch (error) { code = error.code; }
    EnglishSync.requireThat(code === expected, 'final_applicability_smoke_check_failed'); checks++;
  }
  var changed = clone(accepted); changed.goal_revisions[0].final_applicability.review.reviewer = 'unreviewed';
  rejects(pending, changed, 'goal_revision_final_applicability_changed');
  var changedKind = clone(accepted); changedKind.goal_revisions[0].change_kind = 'goal_revision';
  rejects(pending, changedKind, 'goal_revision_kind_changed');
  var wrongSource = clone(revoked); wrongSource.assessment_applicability_events[0].assessment_id = 'missing-final';
  rejects(accepted, wrongSource, 'assessment_applicability_source_invalid');
  var historyEdit = clone(revoked); historyEdit.assessment_applicability_events[0].extra = 'silent-history-edit';
  rejects(revoked, historyEdit, 'frozen_assessment_applicability_history_changed');
  var result = {status: 'fictional_final_applicability_compatibility_verified', checks: checks, drive_writes: 0, production_configuration_changed: false, trigger_changes: 0, scope: 'publication_binding_and_history_only'};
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

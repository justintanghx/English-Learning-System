#!/usr/bin/env python3
"""Reviewable goal changes, with immutable proposals and accepted successors.

This module checks records and evidence applicability; it cannot authenticate a
learner's words or judge their educational intent. No operation writes to Drive,
rewrites an observation, or manufactures an assessment score.
"""
import argparse
import copy
import hashlib
import json
import math
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import curriculum_runtime as curriculum
import learning_engine as engine

HISTORIES = ("goal_proposals", "goal_revisions", "assessment_applicability_events")
MAPPING_STATUSES = {"retained", "partial", "needs_check", "new", "out_of_scope"}
CHANGE_KINDS = {"goal_revision", "curriculum_restructure", "rollback"}
_VOLATILE = {"goal_proposals", "revision", "updated_at", "event_ids", "sync",
             "event_history", "restoration_history"}
_GOAL_ADMIN = {"id", "definition_sha256", "frozen_at", "accepted_at", "acceptance_ref"}
_PLAN_ADMIN = {"definition_sha256", "frozen_at", "accepted_at", "acceptance_ref",
               "supersedes_plan_id", "change", "teaching_budget"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def proposal_digest(proposal):
    return digest({k: v for k, v in proposal.items() if k != "definition_sha256"})


def basis_digest(state):
    """Pending proposals and archive receipts are not changes to learning facts."""
    basis = {k: v for k, v in state.items() if k not in _VOLATILE}
    if isinstance(basis.get("education_events"), list):
        def proposal_bookkeeping(event):
            if not isinstance(event, dict) or event.get("type") != "teaching_orchestration":
                return False
            if event.get("action") == "work_result":
                return event.get("order", {}).get("kind") in {"propose_goal_change", "accept_goal_change"}
            return event.get("action") == "learner_input" and event.get("input", {}).get("type") == "goal_change_acceptance"
        # Exclude only proposal/authorization transport receipts. Original
        # responses, changed time constraints, reviews, new target definitions
        # and every other substantive record still invalidate a stale proposal.
        basis["education_events"] = [event for event in basis["education_events"] if not proposal_bookkeeping(event)]
    return digest(basis)


def atom_contract(atom):
    """Keep titles and all unknown fields: either may encode the actual task."""
    return {k: copy.deepcopy(v) for k, v in atom.items() if k not in {"id", "weight", "prerequisites"}}


def _goal_context(goal):
    administrative = _GOAL_ADMIN | {"title", "atoms", "stages", "units", "score_weights",
        "required_assessment_domains", "remediation_limit", "target_date", "deadline"}
    return {k: copy.deepcopy(v) for k, v in goal.items() if k not in administrative}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", value) is not None


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _number(value, minimum=0):
    return type(value) in (int, float) and math.isfinite(value) and value >= minimum


def _time(value):
    if not isinstance(value, str):
        raise ValueError("A timezone-aware timestamp is required")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("A timezone-aware timestamp is required")
    return parsed


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _index(rows, label):
    _require(isinstance(rows, list) and all(isinstance(r, dict) and _id(r.get("id")) for r in rows),
             label + " must contain identified objects")
    result = {r["id"]: r for r in rows}
    _require(len(result) == len(rows), label + " contains duplicate ids")
    return result


def _active(state):
    goals = _index(state.get("goal_versions", []), "goal_versions")
    plans = _index(state.get("curriculum_plans", []), "curriculum_plans")
    goal, plan = goals.get(state.get("active_goal_id")), plans.get(state.get("active_curriculum_id"))
    _require(goal is not None and plan is not None and plan.get("goal_id") == goal["id"],
             "Goal revision requires an accepted goal and curriculum; during diagnosis preserve the original answers and append the revised intent")
    return goal, plan


def _source_observations(state, goal_id, seen=None):
    """Resolve applicability links without duplicating saved evidence or time."""
    seen = set() if seen is None else set(seen)
    _require(goal_id not in seen, "Goal evidence mapping cycle")
    seen.add(goal_id)
    from goal_assessment import observation_source_valid
    result = {}
    for original in state.get("observations", []):
        if original.get("goal_id") != goal_id:
            continue
        observed = copy.deepcopy(original)
        if not observation_source_valid(state, original):
            observed["valid"] = False
            observed["source_review_required"] = True
        result[(observed["id"], observed["atom_id"])] = observed
    for revision in state.get("goal_revisions", []):
        if revision.get("status") != "accepted" or revision.get("to_goal_id") != goal_id:
            continue
        for mapping in revision.get("mappings", []):
            if mapping.get("status") != "retained":
                continue
            sources = _source_observations(state, mapping.get("from_goal_id") or revision["from_goal_id"], seen)
            for source in sources:
                if source["atom_id"] != mapping["from_atom_id"] or source["id"] not in mapping["evidence_ids"]:
                    continue
                carried = copy.deepcopy(source)
                carried.setdefault("source_goal_id", source["goal_id"])
                carried.setdefault("source_atom_id", source["atom_id"])
                carried.update(goal_id=goal_id, atom_id=mapping["to_atom_id"],
                               applicability_revision_id=revision["id"])
                result.setdefault((carried["id"], carried["atom_id"]), carried)
    return list(result.values())


def effective_observations(state, goal_id):
    """Read-only evidence view; do not persist these relabelled references."""
    errors = validate_state(state)
    _require(not errors, "; ".join(errors))
    return _source_observations(state, goal_id)


def _raw_evidence(state):
    return {o["id"]: o for o in state.get("observations", [])}


def _check_mappings(state, proposal, *, generated=False, live=False):
    from learning_engine import evidence_result
    goals = {g["id"]: g for g in state.get("goal_versions", [])}
    current_source = goals[proposal["from_goal_id"]]
    target = proposal["proposed_goal"]
    current_old = {a["id"]: a for a in current_source["atoms"]}
    new = {a["id"]: a for a in target["atoms"]}
    rows = proposal.get("mappings")
    _require(isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows),
             "Every old and new ability needs an explicit applicability mapping")
    accounted_old, accounted_new = set(), set()
    raw = _raw_evidence(state)
    for row in rows:
        status, left, right = row.get("status"), row.get("from_atom_id"), row.get("to_atom_id")
        source_id = row.get("from_goal_id", current_source["id"] if left is not None else None)
        if generated:
            row["from_goal_id"] = source_id
        source = goals.get(source_id) if left is not None else None
        old = {a["id"]: a for a in source["atoms"]} if source else {}
        _require(status in MAPPING_STATUSES and _text(row.get("reason")), "Mapping needs a known status and reason")
        if status == "new":
            _require(left is None and source_id is None and right in new, "New ability cannot claim an old source")
        elif status == "out_of_scope":
            _require(source_id == current_source["id"] and left in old and right is None,
                     "Removed scope must reference a currently active old ability only")
        else:
            _require(left in old and right in new, "Applicability mapping references an unknown ability")
        if left is not None and source_id == current_source["id"]:
            accounted_old.add(left)
        if right is not None:
            _require(right not in accounted_new, "A new ability must have exactly one applicability decision")
            accounted_new.add(right)
        evidence = row.get("evidence_ids")
        _require(isinstance(evidence, list) and all(_id(e) for e in evidence) and len(set(evidence)) == len(evidence),
                 "Mapping evidence_ids must be unique observation identifiers")
        if status != "retained":
            _require(not evidence and not row.get("evidence_bindings"),
                     "Partial, new and uncertain mappings do not confer old evidence credit")
            if right is not None:
                _require(_text(row.get("next_check")), "A gap needs a specific targeted next check")
            continue
        _require(atom_contract(old[left]) == atom_contract(new[right]) and _goal_context(source) == _goal_context(target),
                 "Retained evidence requires the same capability, modality, task standard and goal conditions; use partial or needs_check")
        available = [o for o in _source_observations(state, source_id) if o["atom_id"] == left]
        _require(evidence and set(evidence) <= {o["id"] for o in available}, "Retained mapping refers to missing source observations")
        if generated or live:
            _require(set(evidence) == {o["id"] for o in available},
                     "Retained mapping must include the full source observation history, including failures and disputes")
        applicable = [o for o in available if o["id"] in evidence]
        _require(any(evidence_result(new[right], o) is not None for o in applicable),
                 "Retained mapping needs at least one usable independent original observation")
        review = row.get("review")
        _require(isinstance(review, dict) and all(_text(review.get(k)) for k in ("reviewer", "evidence_ref"))
                 and review.get("context_matches") is True and review.get("conditions_match") is True,
                 "Retained mapping requires a recorded teacher review of context and conditions")
        _require(_time(review.get("reviewed_at")) <= _time(proposal["occurred_at"]), "Mapping review is in the future")
        _require(all(_time(o["occurred_at"]) <= _time(review["reviewed_at"]) for o in applicable),
                 "Evidence applicability must be reviewed after the original observations")
        expected = {eid: digest(raw[eid]) for eid in evidence}
        if generated:
            row["evidence_bindings"] = expected
        else:
            _require(row.get("evidence_bindings") == expected, "Original observation bytes differ from the applicability review")
    _require(accounted_old == set(current_old) and accounted_new == set(new),
             "Mappings must account for all old scope and all new abilities")


def _draft_goal(value):
    _require(isinstance(value, dict), "proposed_goal must be a complete object")
    return {k: copy.deepcopy(v) for k, v in value.items() if k not in (_GOAL_ADMIN - {"id"})}


def _draft_plan(value):
    _require(isinstance(value, dict), "proposed_curriculum must be a complete object")
    return {k: copy.deepcopy(v) for k, v in value.items() if k not in _PLAN_ADMIN}


def _materialized(proposal, at, acceptance_ref, revision_id):
    from learning_engine import goal_digest
    goal = copy.deepcopy(proposal["proposed_goal"])
    goal["frozen_at"] = at
    goal["definition_sha256"] = goal_digest(goal)
    plan = copy.deepcopy(proposal["proposed_curriculum"])
    plan.update(schema_version="1.0", learner_id=proposal["learner_id"], goal_id=goal["id"],
                goal_definition_sha256=goal["definition_sha256"], accepted_at=at, frozen_at=at,
                acceptance_ref=acceptance_ref, supersedes_plan_id=proposal["from_plan_id"])
    plan["change"] = {"prior_plan_sha256": proposal["from_plan_sha256"], "reason": proposal["reason"],
        "approved_at": at, "approval_ref": acceptance_ref, "lesson_mapping": copy.deepcopy(proposal["lesson_mapping"]),
        "goal_revision_id": revision_id}
    if proposal.get("historical_lesson_mappings"):
        plan["change"]["historical_lesson_mappings"] = copy.deepcopy(proposal["historical_lesson_mappings"])
    plan["definition_sha256"] = curriculum.plan_digest(plan)
    return goal, plan


def _lesson_contract(lesson, goal):
    return curriculum._lesson_signature(curriculum._goal_bound_lesson(lesson, goal))


def _historical_lessons(state, proposal, *, automatic=False):
    """Bind earlier work once, with the same task and evidence requirements."""
    plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
    goals = {g["id"]: g for g in state.get("goal_versions", [])}
    target_goal = proposal["proposed_goal"]
    lessons = {l["id"]: l for l in proposal["proposed_curriculum"]["lessons"]}
    rows = proposal.get("historical_lesson_mappings", [])
    _require(isinstance(rows, list) and all(isinstance(r, dict) for r in rows),
             "historical_lesson_mappings must be an array of reviewed source bindings")
    used_targets = {target for target in proposal["lesson_mapping"].values() if target is not None}
    used_sources = {(proposal["from_plan_id"], source_id)
                    for source_id, target_id in proposal["lesson_mapping"].items() if target_id is not None}
    used_lineage = set()
    for source_plan_id, source_lesson_id in used_sources:
        lineage = curriculum.lesson_source_lineage(source_plan_id, source_lesson_id, plans)
        _require(not used_lineage & lineage, "Direct lesson mappings reuse the same source lineage")
        used_lineage.update(lineage)
    for row in rows:
        _require(set(row) == {"from_plan_id", "from_plan_sha256", "from_lesson_id", "to_lesson_id"},
                 "Historical lesson mapping has unknown or missing binding fields")
        source = plans.get(row["from_plan_id"])
        source_lesson = next((l for l in source.get("lessons", []) if l["id"] == row["from_lesson_id"]), None) if source else None
        target_lesson = lessons.get(row["to_lesson_id"])
        _require(source is not None and source.get("learner_id") == proposal["learner_id"]
                 and row["from_plan_sha256"] == source.get("definition_sha256")
                 and source_lesson is not None and target_lesson is not None
                 and _time(source["frozen_at"]) < _time(proposal["occurred_at"]),
                 "Historical lesson source, seal, learner or chronology differs")
        identity = (source["id"], source_lesson["id"])
        lineage = curriculum.lesson_source_lineage(*identity, plans)
        _require(row["to_lesson_id"] not in used_targets and identity not in used_sources and not used_lineage & lineage,
                 "Historical lesson continuity requires one source per target without duplication; source lineage overlaps")
        _require(_lesson_contract(source_lesson, goals[source["goal_id"]]) == _lesson_contract(target_lesson, target_goal),
                 "Historical lesson credit requires unchanged task, ability, assessment and goal conditions")
        used_targets.add(row["to_lesson_id"])
        used_sources.add(identity)
        used_lineage.update(lineage)
    if automatic and proposal["change_kind"] == "rollback":
        candidates = [p for p in plans.values() if p["goal_id"] == proposal.get("rollback_of_goal_id")
                      and p.get("learner_id") == proposal["learner_id"]
                      and _time(p["frozen_at"]) < _time(proposal["occurred_at"])]
        if candidates:
            source = max(candidates, key=lambda p: (_time(p["frozen_at"]), p["id"]))
            source_goal = goals[source["goal_id"]]
            for target in lessons.values():
                if target["id"] in used_targets:
                    continue
                compatible = [lesson for lesson in source["lessons"]
                    if (source["id"], lesson["id"]) not in used_sources
                    and not curriculum.lesson_source_lineage(source["id"], lesson["id"], plans) & used_lineage
                    and _lesson_contract(lesson, source_goal) == _lesson_contract(target, target_goal)]
                exact = next((lesson for lesson in compatible if lesson["id"] == target["id"]), None)
                selected = exact or (compatible[0] if len(compatible) == 1 else None)
                if selected is None:
                    continue
                rows.append({"from_plan_id": source["id"], "from_plan_sha256": source["definition_sha256"],
                             "from_lesson_id": selected["id"], "to_lesson_id": target["id"]})
                used_targets.add(target["id"])
                used_sources.add((source["id"], selected["id"]))
                used_lineage.update(curriculum.lesson_source_lineage(source["id"], selected["id"], plans))
            proposal["historical_lesson_mappings"] = rows


def _draft_errors(state, proposal):
    """Validate a hypothetical target in isolation; no acceptance is persisted."""
    from learning_engine import new_state, validate
    goal, plan = _materialized(proposal, proposal["occurred_at"], "hypothetical-preview-only", "hypothetical-revision")
    plan.pop("supersedes_plan_id", None)
    plan.pop("change", None)
    plan["definition_sha256"] = curriculum.plan_digest(plan)
    candidate = new_state("Fictional structural validation", state["profile"]["timezone"])
    candidate.update(learner_id=state["learner_id"], active_goal_id=goal["id"], goal_versions=[goal],
                     curriculum_plans=[plan], active_curriculum_id=plan["id"], lesson_events=[], status="learning")
    return validate(candidate)


def _check_constraints(proposal):
    constraints = proposal.get("constraints")
    _require(isinstance(constraints, dict), "Review current time and commitment constraints")
    _require(set(constraints) <= {"session_minutes", "weekly_minutes", "target_date", "total_minutes_limit"},
             "Unknown commitment constraint")
    _require(_number(constraints.get("session_minutes"), 5) and constraints["session_minutes"] <= 240,
             "session_minutes must match the scheduler's 5 to 240 minute range")
    _require(_number(constraints.get("weekly_minutes"), constraints["session_minutes"]) and constraints["weekly_minutes"] <= 10080,
             "weekly_minutes must cover one session and cannot exceed a calendar week")
    if "target_date" in constraints and constraints["target_date"] is not None:
        _require(isinstance(constraints["target_date"], str), "target_date must use YYYY-MM-DD")
        target = date.fromisoformat(constraints["target_date"])
        _require(target >= _time(proposal["occurred_at"]).astimezone(ZoneInfo(proposal["timezone"])).date(),
                 "The proposed target date is already past in the learner's timezone")
    if "total_minutes_limit" in constraints and constraints["total_minutes_limit"] is not None:
        _require(_number(constraints["total_minutes_limit"], 0.1), "total_minutes_limit must be positive")


def _proposal_check(state, proposal, *, live=False):
    from learning_engine import required_assessment_domains
    _require(proposal.get("schema_version") == "1.0" and proposal.get("status") == "proposed"
             and _id(proposal.get("id")) and proposal.get("learner_id") == state.get("learner_id"),
             "Proposal identity, schema or learner differs")
    _require(all(_text(proposal.get(k)) for k in ("request_ref", "reason")), "Proposal needs the learner's actual request and reason")
    _require(proposal.get("change_kind") in CHANGE_KINDS and _sha(proposal.get("basis_sha256")), "Unknown change kind or missing learning basis")
    _require(proposal.get("definition_sha256") == proposal_digest(proposal), "Proposal digest mismatch")
    if live:
        # Check the entire baseline before re-evaluating individual evidence
        # rows, so newly appended failures cannot masquerade as a broken archive.
        _require(basis_digest(state) == proposal["basis_sha256"],
                 "Proposal is stale; learning facts or current commitments changed, so refresh the impact preview")
    goals = {g["id"]: g for g in state.get("goal_versions", [])}
    plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
    source, prior = goals.get(proposal.get("from_goal_id")), plans.get(proposal.get("from_plan_id"))
    _require(source is not None and prior is not None and prior.get("goal_id") == source["id"], "Proposal source goal or curriculum is absent")
    _require(source.get("definition_sha256") == proposal.get("from_goal_sha256")
             and prior.get("definition_sha256") == proposal.get("from_plan_sha256"), "Proposal source definitions changed")
    _require(_time(proposal.get("occurred_at")) > _time(prior["frozen_at"]), "Proposal must follow the active curriculum")
    target, new_plan = proposal.get("proposed_goal"), proposal.get("proposed_curriculum")
    _require(isinstance(target, dict) and isinstance(new_plan, dict) and _id(target.get("id")) and _id(new_plan.get("id")),
             "Proposal requires complete new identified goal and curriculum drafts")
    _require(_text(target.get("title")) and bool(target.get("stages")) and bool(target.get("units")),
             "A new goal needs its stated purpose, stages and complete unit budget")
    _require(target["id"] != source["id"] and new_plan["id"] != prior["id"], "Accepted versions require new immutable identifiers")
    _require(not (_GOAL_ADMIN - {"id"}) & target.keys() and not _PLAN_ADMIN & new_plan.keys(),
             "Unaccepted drafts cannot contain a frozen or accepted decision")
    before_definition = {k: v for k, v in source.items() if k not in _GOAL_ADMIN}
    after_definition = {k: v for k, v in target.items() if k not in _GOAL_ADMIN}
    _require(before_definition != after_definition, "No goal or structural change: use adaptive teaching revision or scheduling")
    lesson_mapping = proposal.get("lesson_mapping")
    old_lessons, new_lessons = {l["id"] for l in prior["lessons"]}, {l["id"] for l in new_plan.get("lessons", [])}
    _require(isinstance(lesson_mapping, dict) and set(lesson_mapping) == old_lessons
             and all(v is None or v in new_lessons for v in lesson_mapping.values()),
             "lesson_mapping must account for every old lesson without inventing new lessons")
    mapped = [v for v in lesson_mapping.values() if v is not None]
    _require(len(mapped) == len(set(mapped)), "Many-to-one lesson completion migration is forbidden")
    _historical_lessons(state, proposal)
    _check_constraints(proposal)
    _check_mappings(state, proposal, live=live)
    if proposal["change_kind"] == "curriculum_restructure":
        def abilities(goal):
            return sorted(canonical({"contract": atom_contract(a), "weight": a["weight"]}) for a in goal["atoms"])
        _require(abilities(source) == abilities(target) and source["score_weights"] == target["score_weights"]
                 and set(required_assessment_domains(source)) == set(required_assessment_domains(target))
                 and _goal_context(source) == _goal_context(target),
                 "Curriculum restructuring cannot silently change the ability standard or weighting")
    if proposal["change_kind"] == "rollback":
        previous = goals.get(proposal.get("rollback_of_goal_id"))
        _require(previous is not None and previous["id"] != source["id"] and
                 {k: v for k, v in previous.items() if k not in _GOAL_ADMIN} == after_definition,
                 "Rollback must copy a known earlier definition into a new version")
    errors = _draft_errors(state, proposal)
    _require(not errors, "; ".join(errors))
    if live:
        _require(state.get("active_goal_id") == source["id"] and state.get("active_curriculum_id") == prior["id"]
                 and basis_digest(state) == proposal["basis_sha256"] and proposal.get("timezone") == state["profile"]["timezone"],
                 "Proposal is stale; learning facts or current commitments changed, so refresh the impact preview")
    _check_final_reference(state, proposal, source, target, live=live)


def _revision(proposal, goal, plan, spec):
    return {"schema_version": "1.0", "id": spec["id"], "learner_id": proposal["learner_id"],
        "status": "accepted", "occurred_at": spec["occurred_at"], "accepted_at": spec["accepted_at"],
        "acceptance_ref": spec["acceptance_ref"], "authorization_kind": spec["authorization_kind"],
        "proposal_id": proposal["id"], "proposal_sha256": proposal["definition_sha256"],
        "basis_sha256": proposal["basis_sha256"], "change_kind": proposal["change_kind"],
        "from_goal_id": proposal["from_goal_id"], "from_goal_sha256": proposal["from_goal_sha256"],
        "to_goal_id": goal["id"], "to_goal_sha256": goal["definition_sha256"],
        "from_plan_id": proposal["from_plan_id"], "from_plan_sha256": proposal["from_plan_sha256"],
        "to_plan_id": plan["id"], "to_plan_sha256": plan["definition_sha256"],
        "mappings": copy.deepcopy(proposal["mappings"]), "impact": copy.deepcopy(proposal["impact"]),
        **({"final_applicability": copy.deepcopy(proposal["final_applicability"])}
           if "final_applicability" in proposal else {})}


def _preview(state, proposal, at):
    """Simulate acceptance for arithmetic only; the result is never serialized."""
    goal, plan = _materialized(proposal, at, "hypothetical-preview-only", "hypothetical-preview-revision")
    row = _revision(proposal, goal, plan, {"id": "hypothetical-preview-revision", "occurred_at": at,
        "accepted_at": at, "acceptance_ref": "hypothetical-preview-only", "authorization_kind": "explicit_acceptance"})
    candidate = copy.deepcopy(state)
    if not any(p["id"] == proposal["id"] for p in candidate.get("goal_proposals", [])):
        candidate.setdefault("goal_proposals", []).append(copy.deepcopy(proposal))
    candidate.setdefault("goal_revisions", []).append(row)
    candidate["goal_versions"].append(goal)
    candidate.setdefault("curriculum_plans", []).append(plan)
    candidate.update(active_goal_id=goal["id"], active_curriculum_id=plan["id"], active_forecast_id=None)
    if "active_teaching_course_id" in candidate:
        candidate["active_teaching_course_id"] = None
    return candidate


def _impact(state, proposal, at):
    from learning_engine import required_assessment_domains
    source = next(g for g in state["goal_versions"] if g["id"] == proposal["from_goal_id"])
    target, constraints = proposal["proposed_goal"], proposal["constraints"]
    old_course = curriculum.curriculum_metrics(state, proposal["from_plan_id"], at=at)
    candidate = _preview(state, proposal, at)
    new_course = curriculum.curriculum_metrics(candidate, proposal["proposed_curriculum"]["id"], at=at)
    remaining = new_course["remaining_minutes"]
    capacity = None
    local_zone = ZoneInfo(proposal["timezone"])
    if constraints.get("target_date"):
        days = (date.fromisoformat(constraints["target_date"]) - _time(at).astimezone(local_zone).date()).days
        capacity = round(max(0, days) / 7 * constraints["weekly_minutes"], 3)
    blockers = []
    if capacity is not None and remaining["likely_minutes"] > capacity:
        blockers.append("remaining_work_exceeds_deadline_capacity")
    if constraints.get("total_minutes_limit") is not None and remaining["likely_minutes"] > constraints["total_minutes_limit"]:
        blockers.append("remaining_work_exceeds_total_minutes_limit")
    earliest = {}
    for lesson in new_course["lessons"]:
        if lesson["status"] == "completed":
            earliest[lesson["id"]] = _time(lesson["completed_at"])
        else:
            release = _time(at)
            if lesson.get("not_before"):
                release = max(release, _time(lesson["not_before"]))
            for parent in lesson["prerequisite_lesson_ids"]:
                release = max(release, earliest[parent])
            if lesson.get("release_condition"):
                condition = lesson["release_condition"]
                release = max(release, earliest[condition["after_lesson_id"]] + timedelta(hours=condition["min_elapsed_hours"]))
            earliest[lesson["id"]] = release
        if lesson["status"] == "completed" and not lesson["remaining_activity_ids"]:
            continue
        if constraints.get("target_date") and earliest[lesson["id"]].astimezone(local_zone).date() > date.fromisoformat(constraints["target_date"]):
            blockers.append("required_release_after_target_date:" + lesson["id"])
        if lesson.get("assessment", {}).get("kind") != "practice" and lesson["remaining_minutes"]["likely_minutes"] > constraints["session_minutes"]:
            blockers.append("indivisible_assessment_exceeds_session:" + lesson["id"])
        elif lesson.get("assessment", {}).get("kind") == "practice":
            for activity in lesson["activities"]:
                if activity["id"] not in lesson["remaining_activity_ids"]:
                    continue
                splittable = activity.get("splittable", activity["kind"] in {"input", "practice", "review"}) is True
                if not splittable and activity["minutes"] > constraints["session_minutes"]:
                    blockers.append("indivisible_activity_exceeds_session:" + lesson["id"] + "/" + activity["id"])
    gaps = [{"atom_id": m["to_atom_id"], "status": m["status"], "next_check": m["next_check"]}
            for m in proposal["mappings"] if m["status"] in {"partial", "needs_check", "new"}]
    return {"change_kind": proposal["change_kind"], "old_goal_title": source.get("title", source["id"]),
        "new_goal_title": target.get("title", target["id"]),
        "old_ability_count": len(source["atoms"]), "new_ability_count": len(target["atoms"]),
        "old_lesson_count": old_course["total_lessons"], "new_lesson_count": new_course["total_lessons"],
        "retained_lesson_count": new_course["completed_lessons"],
        "preserved_partial_lesson_ids": [l["id"] for l in new_course["lessons"] if l["status"] in {"partial", "paused"}],
        "historical_lesson_mappings": copy.deepcopy(proposal.get("historical_lesson_mappings", [])),
        "old_remaining_minutes": old_course["remaining_minutes"], "new_remaining_minutes": remaining,
        "original_actual_minutes": old_course["actual_minutes"],
        "workload_weeks": {k: round(v / constraints["weekly_minutes"], 3) for k, v in remaining.items()},
        "deadline_capacity_minutes": capacity, "blockers": sorted(set(blockers)), "targeted_checks": gaps,
        "deadline_timezone": proposal["timezone"],
        "added_assessment_domains": sorted(set(required_assessment_domains(target)) - set(required_assessment_domains(source))),
        "removed_scope_atom_ids": [m["from_atom_id"] for m in proposal["mappings"] if m["status"] == "out_of_scope"],
        "score_transfer": "none", "graduation_date_guaranteed": False,
        "mapping_counts": {status: sum(m["status"] == status for m in proposal["mappings"]) for status in sorted(MAPPING_STATUSES)},
        "progress_note": "Current scope uses its own denominator; removed scope is not completed work."}


def _delta(state, base_sha256, record_id, at, appends, changes=None):
    from learning_engine import validate
    _require(_sha(base_sha256), "Source checkpoint raw SHA-256 is required")
    candidate = copy.deepcopy(state)
    for field, records in appends.items():
        candidate.setdefault(field, []).extend(copy.deepcopy(records))
    for field, change in (changes or {}).items():
        _require(candidate.get(field) == change["before"], "Stale current-field change")
        candidate[field] = copy.deepcopy(change["after"])
    errors = validate(candidate)
    _require(not errors, "; ".join(errors))
    return {"event_id": "goal-event-" + record_id, "learner_id": state["learner_id"],
        "protocol_version": state["protocol_version"], "kind": "checkpoint_delta", "occurred_at": at,
        "base_revision": state["revision"], "base_checkpoint_sha256": base_sha256,
        "append": copy.deepcopy(appends), "set_fields": copy.deepcopy(changes or {})}


def propose(state, spec, base_sha256):
    """Save a reviewable proposal without activating its drafts."""
    from learning_engine import validate
    errors = validate(state)
    _require(not errors, "; ".join(errors))
    source, prior = _active(state)
    _require(isinstance(spec, dict) and _id(spec.get("id")), "Proposal needs a stable id")
    _require(spec["id"] not in {p["id"] for p in state.get("goal_proposals", [])}, "Proposal id already exists")
    row = {"schema_version": "1.0", "id": spec["id"], "learner_id": state["learner_id"], "status": "proposed",
        "timezone": state["profile"]["timezone"],
        "occurred_at": spec.get("occurred_at"), "request_ref": spec.get("request_ref"), "reason": spec.get("reason"),
        "change_kind": spec.get("change_kind", "goal_revision"), "basis_sha256": basis_digest(state),
        "from_goal_id": source["id"], "from_goal_sha256": source["definition_sha256"],
        "from_plan_id": prior["id"], "from_plan_sha256": prior["definition_sha256"],
        "proposed_goal": _draft_goal(spec.get("proposed_goal")), "proposed_curriculum": _draft_plan(spec.get("proposed_curriculum")),
        "lesson_mapping": copy.deepcopy(spec.get("lesson_mapping")), "mappings": copy.deepcopy(spec.get("mappings")),
        "historical_lesson_mappings": copy.deepcopy(spec.get("historical_lesson_mappings", [])),
        "constraints": copy.deepcopy(spec.get("constraints")), "impact": {}}
    if "rollback_of_goal_id" in spec:
        row["rollback_of_goal_id"] = spec["rollback_of_goal_id"]
    if "final_applicability" in spec:
        row["final_applicability"] = copy.deepcopy(spec["final_applicability"])
    _require(row["proposed_goal"].get("id") not in {g["id"] for g in state["goal_versions"]}, "Proposed goal id already exists")
    _require(row["proposed_curriculum"].get("id") not in {p["id"] for p in state.get("curriculum_plans", [])}, "Proposed curriculum id already exists")
    _check_mappings(state, row, generated=True)
    row["definition_sha256"] = proposal_digest(row)
    _proposal_check(state, row, live=True)
    _historical_lessons(state, row, automatic=True)
    row["definition_sha256"] = proposal_digest(row)
    row["impact"] = _impact(state, row, row["occurred_at"])
    row["definition_sha256"] = proposal_digest(row)
    return _delta(state, base_sha256, row["id"], row["occurred_at"], {"goal_proposals": [row]})


def _next_actions(state, proposal, at):
    """Rebuild continuation from the accepted course, never from retired text."""
    course = curriculum.curriculum_metrics(state, at=at)
    actions = []
    lesson = course.get("next_lesson")
    if lesson:
        activity_id = lesson.get("resume_activity_id") or next(iter(lesson.get("remaining_activity_ids", [])), None)
        activity = next((a for a in lesson["activities"] if a["id"] == activity_id), None)
        action = "继续课程「" + lesson["title"] + "」（" + lesson["id"] + "）"
        if activity:
            action += "，从活动「" + activity["title"] + "」（" + activity["id"] + "）接续"
        actions.append(action + "。")
    atoms = {a["id"]: a for a in proposal["proposed_goal"]["atoms"]}
    for gap in proposal["impact"].get("targeted_checks", []):
        actions.append("针对「" + atoms[gap["atom_id"]]["title"] + "」补证：" + gap["next_check"])
        if len(actions) >= 3:
            break
    if not actions:
        if course.get("next_available_at"):
            actions.append("下一项课程最早在 " + course["next_available_at"] + " 开放，保留当前课程与断点。")
        elif course["remaining_lessons"] or any(l["remaining_activity_ids"] for l in course["lessons"]):
            waiting = next((l for l in course["lessons"]
                            if (l["status"] != "completed" or l["remaining_activity_ids"])
                            and l["availability"] == "waiting_for_prerequisite"), None)
            if waiting:
                actions.append("课程「" + waiting["title"] + "」（" + waiting["id"] +
                               "）仍有待办；先复核前置课的准备证据并安排针对性支持，再接续。")
            else:
                actions.append("核对当前课程尚缺的活动证据与课次完成复核，保存核验结果后接续。")
        else:
            actions.append("当前课程活动已完成；核对新目标的独立表现与保持证据，再安排尚缺的正式验收。")
    return actions[:3]


def accept(state, spec, base_sha256):
    """Activate exactly the reviewed proposal; explicit learner requests suffice."""
    from learning_engine import validate
    errors = validate(state)
    _require(not errors, "; ".join(errors))
    _require(isinstance(spec, dict) and _id(spec.get("id")), "Acceptance requires a new stable revision id")
    _require(spec.get("authorization_kind") in {"learner_request", "explicit_acceptance"}
             and _text(spec.get("acceptance_ref")), "Actual explicit learner acceptance or a direct change request is required")
    proposals = {p["id"]: p for p in state.get("goal_proposals", [])}
    proposal = proposals.get(spec.get("proposal_id"))
    _require(proposal is not None, "Unknown proposal")
    _proposal_check(state, proposal, live=True)
    _require(spec.get("proposal_sha256") == proposal["definition_sha256"]
             and spec.get("basis_sha256") == proposal["basis_sha256"], "Acceptance must bind the exact proposal and reviewed learning basis")
    _require(not any(r["id"] == spec["id"] or r["proposal_id"] == proposal["id"] for r in state.get("goal_revisions", [])),
             "Proposal or revision has already been accepted")
    accepted, occurred = _time(spec.get("accepted_at")), _time(spec.get("occurred_at"))
    _require(_time(proposal["occurred_at"]) <= accepted <= occurred, "Acceptance must follow proposal and precede the recorded change")
    impact = _impact(state, proposal, spec["accepted_at"])
    _require(impact == proposal["impact"], "The impact preview changed with time; refresh it before acceptance")
    _require(not impact["blockers"], "Commitment conflict requires a revised feasible proposal: " + "; ".join(impact["blockers"]))
    goal, plan = _materialized(proposal, spec["accepted_at"], spec["acceptance_ref"], spec["id"])
    row = _revision(proposal, goal, plan, spec)
    next_actions = _next_actions(_preview(state, proposal, spec["accepted_at"]), proposal, spec["accepted_at"])
    profile = copy.deepcopy(state["profile"])
    for key in ("session_minutes", "weekly_minutes"):
        profile[key] = proposal["constraints"][key]
    changes = {"active_goal_id": {"before": state["active_goal_id"], "after": goal["id"]},
        "active_curriculum_id": {"before": state["active_curriculum_id"], "after": plan["id"]},
        "active_forecast_id": {"before": state.get("active_forecast_id"), "after": None},
        "profile": {"before": state["profile"], "after": profile},
        "status": {"before": state["status"], "after": "learning"},
        "next_actions": {"before": state["next_actions"], "after": next_actions}}
    if state.get("active_teaching_course_id") is not None:
        changes["active_teaching_course_id"] = {"before": state["active_teaching_course_id"], "after": None}
    return _delta(state, base_sha256, row["id"], spec["occurred_at"],
                  {"goal_versions": [goal], "curriculum_plans": [plan], "goal_revisions": [row]}, changes)


def validate_state(state):
    """Validate optional history; deliberately never call engine.validate here."""
    if not any(key in state for key in HISTORIES):
        return []
    try:
        proposals = _index(state.get("goal_proposals", []), "goal_proposals")
        revisions = _index(state.get("goal_revisions", []), "goal_revisions")
        goals = {g["id"]: g for g in state.get("goal_versions", [])}
        plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
        _check_applicability_history(state)
        for proposal in proposals.values():
            _proposal_check(state, proposal)
        consumed, successors = set(), set()
        for row in revisions.values():
            _require(row.get("schema_version") == "1.0" and row.get("status") == "accepted"
                     and row.get("learner_id") == state.get("learner_id"), "Revision identity or status differs")
            proposal = proposals.get(row.get("proposal_id"))
            _require(proposal is not None and row.get("proposal_sha256") == proposal["definition_sha256"]
                     and row.get("basis_sha256") == proposal["basis_sha256"], "Revision is not bound to its reviewed proposal")
            _require(row.get("authorization_kind") in {"learner_request", "explicit_acceptance"}
                     and _text(row.get("acceptance_ref")), "Revision lacks actual learner acceptance")
            _require(_time(proposal["occurred_at"]) <= _time(row.get("accepted_at")) <= _time(row.get("occurred_at")),
                     "Revision chronology is invalid")
            _require(row["proposal_id"] not in consumed and row.get("from_goal_id") not in successors,
                     "Competing accepted goal revisions must be reconciled")
            consumed.add(row["proposal_id"])
            successors.add(row.get("from_goal_id"))
            goal, plan = _materialized(proposal, row["accepted_at"], row["acceptance_ref"], row["id"])
            expected = _revision(proposal, goal, plan, row)
            _require(row == expected and goals.get(goal["id"]) == goal and plans.get(plan["id"]) == plan,
                     "Accepted goal, curriculum or applicability records differ from the reviewed proposal")
            _require(not proposal["impact"].get("blockers"), "An infeasible goal proposal cannot be activated")
        if revisions:
            to_ids = {r["to_goal_id"] for r in revisions.values()}
            from_ids = {r["from_goal_id"] for r in revisions.values()}
            leaves = to_ids - from_ids
            _require(len(leaves) == 1 and state.get("active_goal_id") in leaves,
                     "Active goal cannot roll back to superseded history; append a new accepted revision")
        return []
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as error:
        return ["goal management: " + str(error)]


def validate_transition(before, after):
    """Archive-time authority check, including hand-written checkpoint deltas."""
    try:
        old_proposals = {p["id"]: p for p in before.get("goal_proposals", [])}
        old_revisions = {r["id"]: r for r in before.get("goal_revisions", [])}
        new_proposals = [p for p in after.get("goal_proposals", []) if p["id"] not in old_proposals]
        new_revisions = [r for r in after.get("goal_revisions", []) if r["id"] not in old_revisions]
        old_applicability = {r["id"] for r in before.get("assessment_applicability_events", [])}
        new_applicability = [r for r in after.get("assessment_applicability_events", []) if r["id"] not in old_applicability]
        _require(len(new_proposals) <= 1 and len(new_revisions) <= 1,
                 "Persist and review one goal decision at a time")
        _require(len(new_applicability) <= 1 and not (new_applicability and (new_proposals or new_revisions)),
                 "Persist a Final applicability revocation separately from goal decisions")
        for row in new_applicability:
            _check_applicability_event(before, row)
            changes = _revocation_changes(before, row)
            for field in ("status", "next_actions", "active_goal_id", "active_curriculum_id", "active_forecast_id", "profile", "baseline_at"):
                expected = changes[field]["after"] if field in changes else before.get(field)
                _require(after.get(field) == expected,
                         "Final revocation must preserve unrelated state and reopen the current affected graduation with an explicit next action")
            for field in ("goal_versions", "curriculum_plans", "observations", "assessments", "lesson_events", "sessions",
                          "learning_items", "adaptation_policies", "adaptation_events", "planning_forecasts", "readiness_events", "voice_sessions"):
                _require(before.get(field, []) == after.get(field, []),
                         "Persist Final revocation separately from other learning facts")
        _require(not (new_proposals and new_revisions), "Archive the concrete proposal before accepting its exact fingerprint")
        for proposal in new_proposals:
            _proposal_check(before, proposal, live=True)
            _require(proposal["impact"] == _impact(before, proposal, proposal["occurred_at"]),
                     "Proposal impact does not match the source learning facts")
            for field in ("active_goal_id", "active_curriculum_id", "active_forecast_id", "profile", "status"):
                _require(before.get(field) == after.get(field), "A proposed change cannot activate new current state")
        for revision in new_revisions:
            proposal = old_proposals.get(revision["proposal_id"])
            _require(proposal is not None, "Acceptance requires a previously archived concrete proposal")
            _proposal_check(before, proposal, live=True)
            _require(proposal["impact"] == _impact(before, proposal, revision["accepted_at"]),
                     "The reviewed impact is stale at acceptance")
            _require(not proposal["impact"]["blockers"], "Resolve the commitment conflict before acceptance")
            _require(after.get("active_goal_id") == revision["to_goal_id"] and
                     after.get("active_curriculum_id") == revision["to_plan_id"] and after.get("active_forecast_id") is None,
                     "Accepted goal, curriculum and forecast pointers must transition together")
            _require(after.get("status") == "learning", "A new goal must not inherit graduated status")
            _require(after.get("next_actions") == _next_actions(after, proposal, revision["accepted_at"]),
                     "Continuation must be recalculated from the accepted goal and curriculum")
            for key in ("weekly_minutes", "session_minutes"):
                _require(after["profile"].get(key) == proposal["constraints"][key], "Accepted time constraints differ from the preview")
        if before.get("active_goal_id") != after.get("active_goal_id") and before.get("active_goal_id") is not None:
            _require(len(new_revisions) == 1, "Changing an existing active goal requires an accepted revision")
        return validate_state(after)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as error:
        return ["goal transition: " + str(error)]


def metrics(state):
    errors = validate_state(state)
    _require(not errors, "; ".join(errors))
    accepted = {r["proposal_id"] for r in state.get("goal_revisions", [])}
    active_basis = basis_digest(state)
    proposals = [{"id": p["id"], "change_kind": p["change_kind"],
        "status": "accepted" if p["id"] in accepted else "stale" if p["basis_sha256"] != active_basis else "proposed",
        "impact": copy.deepcopy(p["impact"])} for p in state.get("goal_proposals", [])]
    return {"status": "tracked" if proposals else "unchanged", "active_goal_id": state.get("active_goal_id"),
        "proposals": proposals, "accepted_revision_count": len(accepted),
        "pending_proposal_count": sum(p["status"] == "proposed" for p in proposals),
        "score_transfer": "none", "history_rewritten": False,
        "revisions": [{**{k: copy.deepcopy(r[k]) for k in ("id", "change_kind", "accepted_at", "from_goal_id", "to_goal_id", "impact")},
                       "reason": next(p["reason"] for p in state["goal_proposals"] if p["id"] == r["proposal_id"])}
                      for r in state.get("goal_revisions", [])]}


FINAL_APPLICABILITY_STATUSES = {
    "missing", "current_goal_final", "current_final_not_eligible", "reused",
    "revoked", "withdrawn", "superseded", "later_failure", "needs_review",
    "incompatible",
}


def _final_goal_contract(goal):
    """Compare capability, weighting and assessment meaning, never course IDs."""
    atoms = [{"contract": atom_contract(atom), "weight": atom["weight"]}
             for atom in goal.get("atoms", [])]
    return engine.canonical({"atoms": sorted(atoms, key=engine.canonical),
                             "assessment_mode": goal.get("assessment_mode", "legacy_fixed"),
                             "score_weights": goal.get("score_weights"),
                             "required_assessment_domains": sorted(engine.required_assessment_domains(goal)),
                             "context": _goal_context(goal)})


def _assessment_exposure_ids(state):
    seen, exposed = set(), set()
    for record in sorted(state.get("assessments", []),
                         key=lambda a: engine.instant(a["occurred_at"])):
        form_hash = record.get("form_sha256")
        if not engine.hash_valid(form_hash):
            continue
        form_hash = form_hash.lower()
        if form_hash in seen:
            exposed.add(record["id"])
        if record.get("responses") or record.get("performances"):
            seen.add(form_hash)
    return exposed


def _final_record_eligible(state, record, goal, *, check_exposure=True):
    """Use the engine's existing Final standard; do not invent a pass percent."""
    if not record or record.get("kind") != "final":
        return False
    scores = engine.assessment_scores(
        record, previously_exposed=check_exposure and record["id"] in _assessment_exposure_ids(state))
    refs = record.get("capstone_evidence_refs", [])
    return bool(record.get("review_status") in ("reviewed", "single_rater_disclosed")
                and record.get("capstone_pass") is True
                and isinstance(refs, list) and refs
                and all(engine.nonempty_string(ref) for ref in refs)
                and all(scores.get(domain) is not None
                        for domain in engine.required_assessment_domains(goal)))


def _final_source(state, assessment_id):
    return next((a for a in state.get("assessments", []) if a.get("id") == assessment_id), None)


def _source_withdrawn(state, assessment_id):
    return any(row.get("kind") == "withdraw_source" and row.get("assessment_id") == assessment_id
               for row in state.get("assessment_applicability_events", []))


def _final_reference_status(state, reference, target_goal, revision_id=None):
    """Live eligibility can change while immutable history remains valid."""
    record = _final_source(state, reference.get("assessment_id"))
    source_goal = next((g for g in state.get("goal_versions", [])
                        if g.get("id") == reference.get("source_goal_id")), None)
    if (not record or not source_goal or record.get("goal_id") != source_goal["id"]
            or reference.get("assessment_sha256") != engine.digest(record)
            or reference.get("comparison_key_sha256") != engine.digest(record.get("comparison_key"))
            or _final_goal_contract(source_goal) != _final_goal_contract(target_goal)):
        return "incompatible"
    if revision_id and any(row.get("kind") == "revoke_reference" and row.get("revision_id") == revision_id
                           for row in state.get("assessment_applicability_events", [])):
        return "revoked"
    if _source_withdrawn(state, record["id"]):
        return "withdrawn"
    if record.get("review_status") == "disputed":
        return "needs_review"
    if not _final_record_eligible(state, record, target_goal):
        return "incompatible"
    original_at = engine.instant(record["occurred_at"])
    equal_goals = {g["id"] for g in state.get("goal_versions", [])
                   if _final_goal_contract(g) == _final_goal_contract(target_goal)}
    ordered = sorted(state.get("assessments", []), key=lambda a: engine.instant(a["occurred_at"]))
    source_index = next(i for i, assessment in enumerate(ordered) if assessment["id"] == record["id"])
    later_finals = [a for a in ordered[source_index + 1:]
                    if a.get("kind") == "final" and a.get("goal_id") in equal_goals]
    if later_finals:
        return "needs_review" if any(a.get("review_status") == "disputed" for a in later_finals) else "superseded"
    # A relevant failed observation in an intermediate expanded goal also counts.
    # Exact atom meaning and the complete task context must both agree.
    compatible_atoms = {}
    contracts = {engine.canonical(atom_contract(a)) for a in target_goal.get("atoms", [])}
    for goal in state.get("goal_versions", []):
        if engine.canonical(_goal_context(goal)) != engine.canonical(_goal_context(target_goal)):
            continue
        for atom in goal.get("atoms", []):
            if engine.canonical(atom_contract(atom)) in contracts:
                compatible_atoms[(goal["id"], atom["id"])] = atom
    relevant = [(o, compatible_atoms.get((o.get("goal_id"), o.get("atom_id"))))
                for o in state.get("observations", [])
                if engine.instant(o["occurred_at"]) >= original_at]
    if any(atom is not None and obs.get("review_status") == "disputed" for obs, atom in relevant):
        return "needs_review"
    if any(atom is not None and engine.evidence_result(atom, obs) is False for obs, atom in relevant):
        return "later_failure"
    return "reused"


def _check_final_reference(state, proposal, source_goal, target_goal, *, live=False):
    reference = proposal.get("final_applicability")
    if reference is None:
        return
    if proposal.get("change_kind") != "curriculum_restructure":
        raise ValueError("Final applicability is allowed only for curriculum_restructure")
    keys = {"source_goal_id", "assessment_id", "assessment_sha256", "comparison_key_sha256", "review"}
    if not isinstance(reference, dict) or set(reference) != keys:
        raise ValueError("Final applicability needs the exact source, assessment hashes and explicit review")
    original_goal = next((g for g in state.get("goal_versions", [])
                          if g.get("id") == reference["source_goal_id"]), None)
    if (not original_goal or _final_goal_contract(source_goal) != _final_goal_contract(target_goal)
            or _final_goal_contract(original_goal) != _final_goal_contract(target_goal)):
        raise ValueError("Final applicability requires identical capability, weights, scope and assessment conditions")
    record = _final_source(state, reference["assessment_id"])
    if (not record or record.get("goal_id") != reference["source_goal_id"]
            or reference["assessment_sha256"] != engine.digest(record)
            or not engine.comparison_key_valid(record.get("comparison_key"))
            or reference["comparison_key_sha256"] != engine.digest(record["comparison_key"])
            or not _final_record_eligible(state, record, original_goal, check_exposure=False)):
        raise ValueError("Final applicability requires an unchanged complete passing original Final and comparison key")
    review = reference["review"]
    if (not isinstance(review, dict)
            or set(review) != {"reviewer", "reviewed_at", "evidence_ref", "scope_matches", "conditions_match"}
            or not all(engine.nonempty_string(review.get(k)) for k in ("reviewer", "evidence_ref"))
            or review.get("scope_matches") is not True or review.get("conditions_match") is not True):
        raise ValueError("Final applicability requires an explicit matching-scope and conditions review")
    if not engine.instant(record["occurred_at"]) <= engine.instant(review.get("reviewed_at")) <= engine.instant(proposal["occurred_at"]):
        raise ValueError("Final applicability review must follow the original assessment and precede the proposal")
    if live:
        status = _final_reference_status(state, reference, target_goal)
        if status != "reused":
            raise ValueError("Final applicability is not currently eligible: " + status)


def _graduation_source(record, target_goal_id, revision_id=None):
    return {"assessment_id": record["id"], "source_goal_id": record["goal_id"],
            "target_goal_id": target_goal_id, "revision_id": revision_id,
            "occurred_at": record["occurred_at"], "kind": record["kind"],
            "review_status": record.get("review_status")}


def graduation_assessment(state, goal_id):
    """Select a raw Final or an accepted applicability reference, without cloning."""
    result = {"record": None, "source": None, "reused": False, "status": "missing", "eligible": False}
    goal = next((g for g in state.get("goal_versions", []) if g.get("id") == goal_id), None)
    if not goal:
        return result
    if goal.get("assessment_mode") == "goal_referenced_v1":
        from goal_assessment import final_eligibility
        return final_eligibility(state, goal_id)
    own = sorted([a for a in state.get("assessments", [])
                  if a.get("goal_id") == goal_id and a.get("kind") == "final"],
                 key=lambda a: engine.instant(a["occurred_at"]))
    if own:
        record = own[-1]
        if _source_withdrawn(state, record["id"]):
            status = "withdrawn"
        elif record.get("review_status") == "disputed":
            status = "needs_review"
        else:
            status = "current_goal_final" if _final_record_eligible(state, record, goal) else "current_final_not_eligible"
        return {**result, "record": record, "source": _graduation_source(record, goal_id),
                "status": status, "eligible": status == "current_goal_final"}
    revisions = [r for r in state.get("goal_revisions", [])
                 if r.get("status") == "accepted" and r.get("to_goal_id") == goal_id
                 and r.get("change_kind") == "curriculum_restructure" and r.get("final_applicability")]
    if len(revisions) != 1:
        return result
    revision = revisions[0]
    reference = revision["final_applicability"]
    record = _final_source(state, reference.get("assessment_id"))
    status = _final_reference_status(state, reference, goal, revision["id"])
    return {**result, "record": record,
            "source": _graduation_source(record, goal_id, revision["id"]) if record else None,
            "status": status, "reused": status == "reused", "eligible": status == "reused"}


def _check_applicability_event(state, row):
    base_keys = {"schema_version", "id", "learner_id", "occurred_at", "kind", "assessment_id",
                 "assessment_sha256", "reason", "reviewer", "evidence_ref"}
    if not isinstance(row, dict) or row.get("kind") not in {"revoke_reference", "withdraw_source"}:
        raise ValueError("Assessment applicability events support revoke_reference or withdraw_source")
    expected = base_keys | ({"revision_id", "revision_sha256"} if row["kind"] == "revoke_reference" else set())
    if (set(row) != expected or row.get("schema_version") != "1.0" or row.get("learner_id") != state.get("learner_id")
            or not _id(row.get("id"))
            or not all(engine.nonempty_string(row.get(k)) for k in ("reason", "reviewer", "evidence_ref"))):
        raise ValueError("Assessment applicability event identity, review or exact fields are invalid")
    record = _final_source(state, row.get("assessment_id"))
    if not record or record.get("kind") != "final" or row.get("assessment_sha256") != engine.digest(record):
        raise ValueError("Assessment applicability event must bind an unchanged original Final")
    earliest = engine.instant(record["occurred_at"])
    if row["kind"] == "revoke_reference":
        revision = next((r for r in state.get("goal_revisions", []) if r.get("id") == row.get("revision_id")), None)
        reference = revision.get("final_applicability") if revision else None
        if (not revision or revision.get("status") != "accepted" or not reference
                or row.get("revision_sha256") != engine.digest(revision)
                or reference.get("assessment_id") != record["id"]
                or reference.get("assessment_sha256") != row["assessment_sha256"]):
            raise ValueError("Reference revocation must bind the exact accepted revision and its source Final")
        earliest = max(earliest, engine.instant(revision["accepted_at"]))
    if engine.instant(row.get("occurred_at")) < earliest:
        raise ValueError("Assessment applicability event predates its assessment or accepted reference")


def _check_applicability_history(state):
    rows = state.get("assessment_applicability_events", [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("assessment_applicability_events must be an object array")
    ids = [row.get("id") for row in rows]
    if any(not _id(identity) for identity in ids) or len(ids) != len(set(ids)):
        raise ValueError("assessment_applicability_events require unique nonempty IDs")
    for row in rows:
        _check_applicability_event(state, row)


def _applicability_event(state, spec):
    row = {"schema_version": "1.0", "learner_id": state["learner_id"],
           **{k: copy.deepcopy(spec.get(k)) for k in
              ("id", "occurred_at", "kind", "reason", "reviewer", "evidence_ref")}}
    if row["kind"] == "revoke_reference":
        revision = next((r for r in state.get("goal_revisions", []) if r.get("id") == spec.get("revision_id")), None)
        if not revision or not revision.get("final_applicability"):
            raise ValueError("Reference revocation requires a known accepted Final applicability revision")
        row.update(revision_id=revision["id"], revision_sha256=engine.digest(revision),
                   assessment_id=revision["final_applicability"]["assessment_id"])
    else:
        row["assessment_id"] = spec.get("assessment_id")
    record = _final_source(state, row.get("assessment_id"))
    if not record:
        raise ValueError("Assessment applicability event source Final is unknown")
    row["assessment_sha256"] = engine.digest(record)
    _check_applicability_event(state, row)
    return row


def _revocation_changes(state, row):
    """Reopen teaching only when this event removes the current live basis."""
    if state.get("status") != "graduated":
        return {}
    goal_id = state.get("active_goal_id")
    before = graduation_assessment(state, goal_id)
    candidate = copy.deepcopy(state)
    candidate.setdefault("assessment_applicability_events", []).append(copy.deepcopy(row))
    after = graduation_assessment(candidate, goal_id)
    if not before["eligible"] or after["eligible"]:
        return {}
    next_actions = ["复核当前目标的正式终测依据（" + after["status"] + "）；安排必要的针对性检查与正式验收。"]
    return {"status": {"before": state["status"], "after": "learning"},
            "next_actions": {"before": copy.deepcopy(state.get("next_actions", [])), "after": next_actions}}

def revoke_final(state, spec, base_sha256):
    """Append a reviewed withdrawal, reopening only an affected live graduation."""
    errors = engine.validate(state)
    _require(not errors, "; ".join(errors))
    _require(isinstance(spec, dict) and _id(spec.get("id")), "Final revocation needs a stable event id")
    _require(spec["id"] not in {row["id"] for row in state.get("assessment_applicability_events", [])},
             "Final revocation event id already exists")
    row = _applicability_event(state, spec)
    return _delta(state, base_sha256, row["id"], row["occurred_at"],
                  {"assessment_applicability_events": [row]}, _revocation_changes(state, row))


def selftest():
    from learning_engine import new_state
    state = new_state("Fictional goal self-check", "UTC")
    unchanged = copy.deepcopy(state)
    if validate_state(state) or metrics(state)["status"] != "unchanged":
        raise ValueError("Legacy goal state failed")
    after = copy.deepcopy(state)
    after.update(revision=8, event_ids=["fictional-proposal"], goal_proposals=[], restoration_history=[{"id": "fictional"}])
    if basis_digest(state) != basis_digest(after) or state != unchanged:
        raise ValueError("Proposal-only archive changes altered the learning basis")
    return {"status": "passed", "checks": 2, "learning_credit_created": False, "cloud_write_performed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    commands = parser.add_subparsers(dest="command")
    for command in ("propose", "accept", "revoke-final", "metrics"):
        child = commands.add_parser(command)
        child.add_argument("--state", required=True)
        child.add_argument("--out", required=command != "metrics")
        if command != "metrics":
            child.add_argument("--spec", required=True)
            child.add_argument("--base-sha256", required=True)
    args = parser.parse_args()
    try:
        from learning_archive import read_object
        from learning_engine import validate, write_new_output
        if args.selftest:
            print(json.dumps(selftest()))
            return 0
        if args.command is None:
            parser.error("choose propose, accept, revoke-final, metrics or --selftest")
        state, raw = read_object(args.state)
        errors = validate(state)
        _require(not errors, "; ".join(errors))
        if args.command == "metrics":
            result = metrics(state)
        else:
            _require(hashlib.sha256(raw).hexdigest() == args.base_sha256,
                     "Checkpoint bytes changed; restore the current archive before retrying")
            spec, _ = read_object(args.spec)
            result = {"propose": propose, "accept": accept, "revoke-final": revoke_final}[args.command](state, spec, args.base_sha256)
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.out:
            write_new_output(args.out, rendered, source=args.state)
            print(json.dumps({"status": "pending_sync" if args.command != "metrics" else "rendered",
                              "cloud_write_performed": False, "learning_credit_created": False}))
        else:
            print(rendered, end="")
        return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError) as error:
        print(json.dumps({"status": "blocked", "error": str(error), "cloud_write_performed": False}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

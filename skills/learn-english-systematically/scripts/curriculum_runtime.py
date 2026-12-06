#!/usr/bin/env python3
"""Frozen course catalogues and evidence-backed lesson progress (optional schema 1.0)."""
import argparse
import copy
import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = "1.0"
EVENT_STATUSES = ("partial", "paused", "completed")
READINESS_STATUSES = ("ready", "needs_support")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def plan_digest(plan):
    return hashlib.sha256(canonical({k: v for k, v in plan.items() if k != "definition_sha256"}).encode()).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value, minimum=0):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= minimum


def _time(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else None
    except (ValueError, TypeError, AttributeError):
        return None


def _refs(value, *, empty=True):
    return (isinstance(value, list) and (empty or bool(value)) and all(_text(x) for x in value)
            and len(set(value)) == len(value))


def _rows(value, label, errors, *, empty=False):
    if not isinstance(value, list) or (not empty and not value) or any(not isinstance(v, dict) for v in value):
        errors.append(label + " must be a " + ("nonempty " if not empty else "") + "object array")
        return {}
    ids = [v.get("id") for v in value]
    if any(not _text(x) for x in ids) or len(set(ids)) != len(ids):
        errors.append(label + " requires unique stable ids")
        return {}
    return dict(zip(ids, value))


def lesson_source_lineage(plan_id, lesson_id, plans, *, _visiting=None, _memo=None):
    """Return every identified source behind a lesson's continuity mappings.

    Use mapping identities rather than titles or evidence text. Including the
    complete ancestry is deliberately conservative: changing a later contract
    cannot make the same earlier work available for credit a second time.
    """
    identity = (plan_id, lesson_id)
    visiting = set() if _visiting is None else set(_visiting)
    memo = {} if _memo is None else _memo
    if identity in visiting:
        raise ValueError("curriculum lesson source lineage contains a cycle")
    if identity in memo:
        return set(memo[identity])
    plan = plans.get(plan_id)
    if not plan or lesson_id not in {lesson.get("id") for lesson in plan.get("lessons", [])}:
        raise ValueError("curriculum lesson source lineage references an unknown plan or lesson")
    visiting.add(identity)
    result = {identity}
    change = plan.get("change", {})
    if not isinstance(change, dict):
        raise ValueError("curriculum lesson source lineage requires a structured change record")
    prior = plan.get("supersedes_plan_id")
    mapping = change.get("lesson_mapping", {})
    if not isinstance(mapping, dict):
        raise ValueError("curriculum lesson source lineage requires a structured direct mapping")
    if prior is not None:
        for source_id, target_id in mapping.items():
            if target_id == lesson_id:
                result.update(lesson_source_lineage(prior, source_id, plans, _visiting=visiting, _memo=memo))
    history = change.get("historical_lesson_mappings", [])
    if not isinstance(history, list) or any(not isinstance(row, dict) for row in history):
        raise ValueError("curriculum lesson source lineage requires structured historical mappings")
    for row in history:
        if row.get("to_lesson_id") == lesson_id:
            result.update(lesson_source_lineage(row.get("from_plan_id"), row.get("from_lesson_id"), plans,
                                                _visiting=visiting, _memo=memo))
    memo[identity] = set(result)
    return result


def _learning_spec(lesson):
    # Labels and scheduling are not evidence standards. In particular, spending
    # a different estimated duration does not erase work already demonstrated.
    # release_condition remains semantic: moving a practice attempt into a later
    # retention window must never turn early evidence into retention evidence.
    administrative = {"id", "unit_id", "order", "title", "budget", "not_before",
                      "prerequisite_lesson_ids", "prerequisite_requirements"}
    spec = {k: copy.deepcopy(v) for k, v in lesson.items() if k not in administrative}
    spec["activities"] = [{k: v for k, v in a.items() if k not in ("title", "minutes")}
                          for a in lesson.get("activities", [])]
    return spec


def _lesson_signature(lesson):
    return canonical(_learning_spec(lesson))


def _activity_signature(activity, lesson):
    # An unchanged activity can survive a future edit to another activity. Shared
    # outcomes, assessment conditions and evidence rules still bind its meaning.
    context = _learning_spec(lesson)
    for key in ("activities", "content", "media_slots"):
        context.pop(key, None)
    context["completion"] = {k: v for k, v in context.get("completion", {}).items()
                             if k != "required_activity_ids"}
    refs = set(activity.get("content_ids", []))
    return canonical({
        "context": context,
        "activity": {k: v for k, v in activity.items() if k not in ("title", "minutes")},
        "content": [c for c in lesson.get("content", []) if c.get("id") in refs],
        "media": [s for s in lesson.get("media_slots", [])
                  if s.get("activity_id") == activity.get("id") or s.get("content_id") in refs],
    })


def _budget_override(plan, goal, plans, frozen, errors):
    """An approved teaching forecast can change without rewriting the goal seal."""
    if "teaching_budget" not in plan:
        return None
    label = "curriculum " + str(plan.get("id")) + ".teaching_budget"
    budget = plan["teaching_budget"]
    previous = plans.get(plan.get("supersedes_plan_id"))
    change = plan.get("change")
    if not isinstance(budget, dict):
        errors.append(label + ": must be an object")
        return None
    if not previous or not isinstance(change, dict):
        errors.append(label + ": requires an approved curriculum revision")
        return None
    if (budget.get("schema_version") != SCHEMA_VERSION
            or budget.get("baseline_goal_sha256") != goal.get("definition_sha256")
            or previous.get("goal_definition_sha256") != goal.get("definition_sha256")):
        errors.append(label + ": baseline frozen goal binding differs")
    if (not _text(budget.get("reason")) or not _text(budget.get("authorization_ref"))
            or budget.get("authorization_ref") != change.get("approval_ref")):
        errors.append(label + ": reason and matching revision authorization required")
    authorized = _time(budget.get("authorized_at"))
    approved, previous_frozen = _time(change.get("approved_at")), _time(previous.get("frozen_at"))
    if (authorized is None or approved is None or authorized != approved
            or frozen is None or previous_frozen is None
            or not previous_frozen <= authorized <= frozen):
        errors.append(label + ": authorization time must match approval within this revision window")
    amounts = budget.get("unit_minutes")
    units = {u["id"] for u in goal.get("units", [])}
    if (not isinstance(amounts, dict) or set(amounts) != units
            or any(not _number(v, 0.1) for v in amounts.values())
            or not math.isfinite(sum(amounts.values()))):
        errors.append(label + ": exact frozen-unit coverage and finite positive minutes required")
        return None
    return amounts


def _plan_errors(plan, goals, plans, learner_id, allow_unsealed, goal_revisions=()):
    errors = []
    label = "curriculum " + str(plan.get("id"))
    if plan.get("schema_version") != SCHEMA_VERSION or plan.get("learner_id") != learner_id:
        errors.append(label + ": schema or learner identity differs")
    goal = goals.get(plan.get("goal_id"))
    if not goal or plan.get("goal_definition_sha256") != goal.get("definition_sha256"):
        errors.append(label + ": frozen goal binding differs")
        return errors
    for key in ("title", "acceptance_ref"):
        if not _text(plan.get(key)):
            errors.append(label + ": missing " + key)
    frozen, accepted = _time(plan.get("frozen_at")), _time(plan.get("accepted_at"))
    if not frozen or not accepted or accepted > frozen:
        errors.append(label + ": acceptance must be recorded no later than freezing")
    try:
        if plan.get("definition_sha256") != plan_digest(plan) and not (allow_unsealed and not plan.get("definition_sha256")):
            errors.append(label + ": frozen catalogue digest mismatch or missing")
    except (ValueError, TypeError):
        errors.append(label + ": invalid JSON values")
    stages = _rows(plan.get("stages"), label + ".stages", errors)
    units = _rows(plan.get("units"), label + ".units", errors)
    lessons = _rows(plan.get("lessons"), label + ".lessons", errors)
    goal_stages = {r["id"]: r for r in goal.get("stages", [])}
    goal_units = {r["id"]: r for r in goal.get("units", [])}
    atoms = {r["id"] for r in goal.get("atoms", [])}
    if set(stages) != set(goal_stages) or set(units) != set(goal_units):
        errors.append(label + ": catalogue must represent every frozen goal stage and unit exactly once")
    for sid, stage in stages.items():
        if not _text(stage.get("title")) or not _refs(stage.get("atom_ids"), empty=False):
            errors.append(label + ": stage needs title and atom_ids")
        elif set(stage["atom_ids"]) != set(goal_stages.get(sid, {}).get("atom_ids", [])):
            errors.append(label + ": stage atom mapping differs from frozen goal")
    for uid, unit in units.items():
        if not _text(unit.get("title")) or unit.get("stage_id") not in stages:
            errors.append(label + ": unit title/stage binding invalid: " + uid)
        if not _text(unit.get("outcome")):
            errors.append(label + ": observable unit outcome required: " + uid)
    orders = [r.get("order") for r in lessons.values()]
    if any(type(x) is not int or x < 1 for x in orders) or len(set(orders)) != len(orders):
        errors.append(label + ": lessons require unique positive integer order")
    covered = set()
    for lid, lesson in lessons.items():
        prefix = label + "/" + lid
        uid = lesson.get("unit_id")
        if uid not in units:
            errors.append(prefix + ": unknown unit_id")
        for key in ("title", "outcome"):
            if not _text(lesson.get(key)):
                errors.append(prefix + ": missing " + key)
        if not _refs(lesson.get("language_targets"), empty=False):
            errors.append(prefix + ": concrete language_targets required")
        aids = lesson.get("atom_ids")
        if not _refs(aids, empty=False) or not set(aids) <= atoms:
            errors.append(prefix + ": atom_ids must reference frozen goal abilities")
        else:
            covered.update(aids)
            stage = stages.get(units.get(uid, {}).get("stage_id"), {})
            if not set(aids) <= set(stage.get("atom_ids", [])):
                errors.append(prefix + ": lesson abilities must belong to its stage")
        deps = lesson.get("prerequisite_lesson_ids")
        if not _refs(deps) or any(d not in lessons or d == lid for d in deps):
            errors.append(prefix + ": invalid lesson prerequisites")
        elif type(lesson.get("order")) is int:
            if any(type(lessons[d].get("order")) is not int or lessons[d]["order"] >= lesson["order"] for d in deps):
                errors.append(prefix + ": prerequisites must precede the lesson; cycles are forbidden")
        requirements = lesson.get("prerequisite_requirements", {})
        if (not isinstance(requirements, dict) or not _refs(deps)
                or not set(requirements) <= set(deps)
                or any(v not in ("ready", "completed") for v in requirements.values())):
            errors.append(prefix + ": prerequisite_requirements must name prerequisites as ready or completed")
        if lesson.get("not_before") is not None and not _time(lesson["not_before"]):
            errors.append(prefix + ": not_before must include a timezone")
        if "release_condition" in lesson:
            condition = lesson["release_condition"]
            if (not isinstance(condition, dict) or not _refs(deps)
                    or condition.get("after_lesson_id") not in deps
                    or not _number(condition.get("min_elapsed_hours"), 0.1)):
                errors.append(prefix + ": release condition needs a prerequisite lesson and positive elapsed hours")
        budget = lesson.get("budget", {})
        if not isinstance(budget, dict) or any(not _number(budget.get(k), 0.1) for k in ("min_minutes", "likely_minutes", "max_minutes")):
            errors.append(prefix + ": finite positive min/likely/max budget required")
        elif not budget["min_minutes"] <= budget["likely_minutes"] <= budget["max_minutes"]:
            errors.append(prefix + ": budget must satisfy min <= likely <= max")
        content = _rows(lesson.get("content"), prefix + ".content", errors)
        for row in content.values():
            if not _text(row.get("kind")) or not _text(row.get("description")):
                errors.append(prefix + ": content needs kind and concrete description")
            if row.get("delivery_status") not in ("planned", "ready"):
                errors.append(prefix + ": content needs explicit planned/ready delivery status")
            if row.get("delivery_status") == "ready" and not _text(row.get("source_ref")):
                errors.append(prefix + ": ready content requires an actual source_ref")
        activities = _rows(lesson.get("activities"), prefix + ".activities", errors)
        for activity in activities.values():
            for key in ("title", "kind", "instructions"):
                if not _text(activity.get(key)):
                    errors.append(prefix + ": activity missing " + key)
            if type(activity.get("required")) is not bool or type(activity.get("evidence_required")) is not bool:
                errors.append(prefix + ": activity required/evidence_required must be boolean")
            if not _number(activity.get("minutes"), 0.1):
                errors.append(prefix + ": activity minutes must be positive")
            refs = activity.get("content_ids")
            if not _refs(refs, empty=False) or not set(refs) <= set(content):
                errors.append(prefix + ": activity content references invalid")
        if (isinstance(budget, dict) and _number(budget.get("likely_minutes"))
                and all(_number(a.get("minutes")) for a in activities.values())
                and abs(sum(a["minutes"] for a in activities.values()) - budget["likely_minutes"]) > 1e-6):
            errors.append(prefix + ": activity minutes must sum to likely lesson minutes")
        completion = lesson.get("completion", {})
        required = {a["id"] for a in activities.values() if a.get("required") is True}
        if (not isinstance(completion, dict) or not required
                or not _refs(completion.get("required_activity_ids"), empty=False)
                or set(completion.get("required_activity_ids", [])) != required
                or not _refs(completion.get("evidence_requirements"), empty=False)
                or not _text(completion.get("rule"))):
            errors.append(prefix + ": completion must name all required activities and evidence conditions")
        assessment = lesson.get("assessment", {})
        if (not isinstance(assessment, dict) or assessment.get("kind") not in ("practice", "stage", "final", "retention")
                or not _text(assessment.get("task")) or not _text(assessment.get("conditions"))):
            errors.append(prefix + ": assessment task and conditions required")
        media = _rows(lesson.get("media_slots", []), prefix + ".media_slots", errors, empty=True)
        for slot in media.values():
            if (slot.get("kind") not in ("video", "audio", "visual") or not _text(slot.get("objective"))
                    or slot.get("status") not in ("planned", "ready")):
                errors.append(prefix + ": media slot needs kind/objective/status")
            if slot.get("status") == "ready" and not _text(slot.get("source_ref")):
                errors.append(prefix + ": ready media needs its actual source_ref")
            if slot.get("content_id") is not None and slot["content_id"] not in content:
                errors.append(prefix + ": unknown media content_id")
            if slot.get("activity_id") is not None and slot["activity_id"] not in activities:
                errors.append(prefix + ": unknown media activity_id")
    if covered != atoms:
        errors.append(label + ": every goal ability needs a lesson/verification route")
    for key in ("min_minutes", "likely_minutes", "max_minutes"):
        if (all(isinstance(l.get("budget"), dict) and _number(l["budget"].get(key)) for l in lessons.values())
                and not math.isfinite(sum(l["budget"][key] for l in lessons.values()))):
            errors.append(label + ": total " + key + " must remain finite")
    teaching_minutes = _budget_override(plan, goal, plans, frozen, errors)
    for uid, unit in goal_units.items():
        selected = [l for l in lessons.values() if l.get("unit_id") == uid]
        if not selected:
            errors.append(label + ": unit has no lessons: " + uid)
        elif all(isinstance(l.get("budget"), dict) and _number(l["budget"].get("likely_minutes")) for l in selected):
            expected = teaching_minutes[uid] if teaching_minutes is not None else unit["planned_minutes"]
            if abs(sum(l["budget"]["likely_minutes"] for l in selected) - expected) > 1e-6:
                basis = "approved teaching_budget" if teaching_minutes is not None else "frozen unit planned_minutes"
                errors.append(label + ": lesson budgets differ from " + basis + ": " + uid)
    if any(not any(u.get("stage_id") == sid for u in units.values()) for sid in stages):
        errors.append(label + ": every stage needs a unit")
    prior_id = plan.get("supersedes_plan_id")
    if prior_id is not None:
        prior = plans.get(prior_id)
        change = plan.get("change", {})
        if not prior or prior_id == plan.get("id"):
            errors.append(label + ": unknown or self-referencing previous plan")
        elif not isinstance(change, dict):
            errors.append(label + ": explicit change record required")
        else:
            if change.get("prior_plan_sha256") != prior.get("definition_sha256"):
                errors.append(label + ": previous plan digest differs")
            if (prior.get("goal_id") != plan.get("goal_id")
                    or prior.get("goal_definition_sha256") != plan.get("goal_definition_sha256")):
                accepted = [r for r in goal_revisions if isinstance(r, dict)
                            and r.get("id") == change.get("goal_revision_id")
                            and r.get("status") == "accepted"
                            and r.get("learner_id") == learner_id
                            and r.get("from_goal_id") == prior.get("goal_id")
                            and r.get("to_goal_id") == plan.get("goal_id")
                            and r.get("from_goal_sha256") == prior.get("goal_definition_sha256")
                            and r.get("to_goal_sha256") == plan.get("goal_definition_sha256")
                            and r.get("from_plan_id") == prior_id
                            and r.get("to_plan_id") == plan.get("id")
                            and r.get("from_plan_sha256") == prior.get("definition_sha256")
                            and r.get("to_plan_sha256") == plan.get("definition_sha256")
                            and r.get("acceptance_ref") == change.get("approval_ref")
                            and _time(r.get("accepted_at")) == _time(change.get("approved_at"))]
                if len(accepted) != 1:
                    errors.append(label + ": curriculum revision must preserve its frozen goal binding or bind an accepted goal revision")
            if any(not _text(change.get(k)) for k in ("reason", "approval_ref")) or not _time(change.get("approved_at")):
                errors.append(label + ": revision needs reason and explicit learner approval")
            elif frozen and _time(change["approved_at"]) > frozen:
                errors.append(label + ": revision approval must precede freezing")
            if frozen and _time(prior.get("frozen_at")) and _time(prior["frozen_at"]) >= frozen:
                errors.append(label + ": revision must follow its previous plan")
            mapping = change.get("lesson_mapping")
            prior_lessons = {r["id"] for r in prior.get("lessons", [])}
            if (not isinstance(mapping, dict) or set(mapping) != prior_lessons
                    or any(v is not None and v not in lessons for v in mapping.values())):
                errors.append(label + ": lesson_mapping must account for every previous lesson")
            elif len([v for v in mapping.values() if v is not None]) != len({v for v in mapping.values() if v is not None}):
                errors.append(label + ": many-to-one completion migration is forbidden")
            history = change.get("historical_lesson_mappings", [])
            if not isinstance(history, list) or any(not isinstance(row, dict) for row in history):
                errors.append(label + ": historical lesson mappings must be an object array")
            elif history:
                authorized = any(isinstance(row, dict) and row.get("status") == "accepted"
                                 and row.get("id") == change.get("goal_revision_id")
                                 and row.get("to_plan_id") == plan.get("id")
                                 and row.get("to_plan_sha256") == plan.get("definition_sha256")
                                 for row in goal_revisions)
                if not authorized:
                    errors.append(label + ": historical lesson continuity requires an accepted goal revision")
                used_targets = {value for value in mapping.values() if value is not None} if isinstance(mapping, dict) else set()
                used_sources = {(prior_id, source_id) for source_id, target_id in mapping.items()
                                if target_id is not None} if isinstance(mapping, dict) else set()
                used_lineage = set()
                for source_plan_id, source_lesson_id in used_sources:
                    try:
                        lineage = lesson_source_lineage(source_plan_id, source_lesson_id, plans)
                        if used_lineage & lineage:
                            errors.append(label + ": direct lesson mappings reuse the same source lineage")
                        used_lineage.update(lineage)
                    except ValueError as error:
                        errors.append(label + ": " + str(error))
                for row in history:
                    source = plans.get(row.get("from_plan_id"))
                    source_lesson_ids = {lesson.get("id") for lesson in source.get("lessons", [])} if source else set()
                    identity = (row.get("from_plan_id"), row.get("from_lesson_id"))
                    if (not source or source.get("learner_id") != learner_id
                            or row.get("from_plan_sha256") != source.get("definition_sha256")
                            or row.get("from_lesson_id") not in source_lesson_ids
                            or row.get("to_lesson_id") not in lessons
                            or not _time(source.get("frozen_at")) or not frozen
                            or _time(source["frozen_at"]) >= frozen):
                        errors.append(label + ": historical lesson source, seal or chronology differs")
                    try:
                        lineage = lesson_source_lineage(*identity, plans)
                    except ValueError as error:
                        errors.append(label + ": " + str(error))
                        lineage = set()
                    if row.get("to_lesson_id") in used_targets or identity in used_sources or used_lineage & lineage:
                        errors.append(label + ": historical lesson continuity requires one source per target without duplication; source lineage overlaps")
                    used_targets.add(row.get("to_lesson_id"))
                    used_sources.add(identity)
                    used_lineage.update(lineage)
    elif "change" in plan:
        errors.append(label + ": change record requires previous plan")
    return errors


def _unique_events(state, errors):
    rows = state.get("lesson_events", [])
    if not isinstance(rows, list) or any(not isinstance(e, dict) for e in rows):
        errors.append("lesson_events must be an object array")
        return []
    result = {}
    for event in rows:
        eid = event.get("id")
        if not _text(eid):
            errors.append("lesson_events require stable ids")
        elif eid in result and result[eid] != event:
            errors.append("lesson event id conflicts: " + eid)
        else:
            result[eid] = event
    return list(result.values())


def _goal_bound_lesson(lesson, goal):
    """Compare actual ability contracts, including renamed atoms, across goals.

    Weight and prerequisite routing do not change the evidence standard. All
    other atom fields, including its title and criteria, remain semantic.
    """
    result = copy.deepcopy(lesson)
    if goal is not None:
        from goal_management import _goal_context
        result["goal_evidence_context"] = _goal_context(goal)
        atoms = {a["id"]: a for a in goal.get("atoms", [])}
        result["atom_ids"] = sorted(
            [{k: v for k, v in atoms[aid].items() if k not in ("id", "weight", "prerequisites")}
             for aid in lesson.get("atom_ids", [])], key=canonical)
    return result


def _progress(plan, plans, events, cache, readiness_events=(), goals=None):
    if plan["id"] in cache:
        return cache[plan["id"]]
    result = {l["id"]: {"status": "planned", "completed_activity_ids": [], "evidence_refs": [],
                         "actual_minutes": 0, "current_plan_actual_minutes": 0,
                         "resume_activity_id": None, "completion_source": None,
                         "completed_at": None, "activity_evidence": {}, "material_bindings": {},
                         "readiness_status": None, "readiness_event_id": None,
                         "readiness_evidence_refs": [], "readiness_reason": None,
                         "readiness_at": None} for l in plan["lessons"]}
    prior_id = plan.get("supersedes_plan_id")
    sources = []
    if prior_id in plans and (
            plans[prior_id].get("goal_definition_sha256") == plan.get("goal_definition_sha256")
            or (goals is not None and plan.get("change", {}).get("goal_revision_id"))):
        sources.append((plans[prior_id], plan["change"]["lesson_mapping"]))
    if goals is not None and plan.get("change", {}).get("goal_revision_id"):
        for mapping in plan["change"].get("historical_lesson_mappings", []):
            sources.append((plans[mapping["from_plan_id"]], {mapping["from_lesson_id"]: mapping["to_lesson_id"]}))
    for prior, lesson_mapping in sources:
        prior_progress = _progress(prior, plans, events, cache, readiness_events, goals)
        old_lessons = {l["id"]: l for l in prior["lessons"]}
        new_lessons = {l["id"]: l for l in plan["lessons"]}
        for old_id, new_id in lesson_mapping.items():
            if not new_id:
                continue
            old, new, previous = old_lessons[old_id], new_lessons[new_id], prior_progress[old_id]
            old_spec = _goal_bound_lesson(old, goals.get(prior["goal_id"]) if goals else None)
            new_spec = _goal_bound_lesson(new, goals.get(plan["goal_id"]) if goals else None)
            if _lesson_signature(old_spec) == _lesson_signature(new_spec):
                # Partial progress, exact cursor, readiness and verified material
                # bindings have the same continuity guarantees as completed work.
                result[new_id] = copy.deepcopy(previous)
                if previous["status"] == "completed":
                    result[new_id]["completion_source"] = "mapped:" + prior["id"] + "/" + old_id
            else:
                row = result[new_id]
                old_activities = {a["id"]: a for a in old["activities"]}
                kept = {a["id"] for a in new["activities"] if a["id"] in old_activities
                        and _activity_signature(old_activities[a["id"]], old_spec) == _activity_signature(a, new_spec)}
                row["completed_activity_ids"] = sorted(set(previous["completed_activity_ids"]) & kept)
                row["activity_evidence"] = {aid: copy.deepcopy(refs)
                                            for aid, refs in previous["activity_evidence"].items() if aid in kept}
                row["evidence_refs"] = sorted({ref for refs in row["activity_evidence"].values() for ref in refs})
                old_content = {c["id"]: c for c in old["content"]}
                equivalent_content = {c["id"] for c in new["content"] if old_content.get(c["id"]) == c}
                row["material_bindings"] = {cid: copy.deepcopy(binding)
                                            for cid, binding in previous["material_bindings"].items()
                                            if cid in equivalent_content}
                if previous["resume_activity_id"] in kept:
                    row["resume_activity_id"] = previous["resume_activity_id"]
                if row["completed_activity_ids"] or row["activity_evidence"] or row["resume_activity_id"]:
                    row["status"] = "paused" if previous["status"] == "paused" else "partial"
                # Historical time stays visible even when different standards
                # require new work; it does not confer activity completion.
                row["actual_minutes"] = previous["actual_minutes"]
            result[new_id]["current_plan_actual_minutes"] = 0
    for event in sorted((e for e in events if e["plan_id"] == plan["id"]), key=lambda e: (_time(e["occurred_at"]), e["id"])):
        row = result[event["lesson_id"]]
        row["actual_minutes"] += event["actual_minutes"]
        row["current_plan_actual_minutes"] += event["actual_minutes"]
        row["completed_activity_ids"] = sorted(set(row["completed_activity_ids"]) | set(event["completed_activity_ids"]))
        row["evidence_refs"] = sorted(set(row["evidence_refs"]) | set(event["evidence_refs"]))
        for aid, refs in event.get("activity_evidence", {}).items():
            row["activity_evidence"][aid] = sorted(set(row["activity_evidence"].get(aid, [])) | set(refs))
        for binding in event.get("material_bindings", []):
            row["material_bindings"][binding["content_id"]] = {
                **copy.deepcopy(binding), "resolved_status": "ready", "source_event_id": event["id"]}
        if row["status"] != "completed":
            row["status"] = event["status"]
            row["resume_activity_id"] = event.get("resume_activity_id")
        if event["status"] == "completed":
            row["completion_source"] = "event:" + event["id"]
            row["completed_at"] = row["completed_at"] or event["occurred_at"]
            row["resume_activity_id"] = None
    for event in sorted((e for e in readiness_events if e["plan_id"] == plan["id"]),
                        key=lambda e: (_time(e["occurred_at"]), e["id"])):
        result[event["lesson_id"]].update(
            readiness_status=event["status"], readiness_event_id=event["id"],
            readiness_evidence_refs=copy.deepcopy(event["evidence_refs"]),
            readiness_reason=event["reason"], readiness_at=event["occurred_at"])
    cache[plan["id"]] = result
    return result


def _availability(lesson, progress, at):
    requirements = lesson.get("prerequisite_requirements", {})
    for dependency in lesson["prerequisite_lesson_ids"]:
        row = progress[dependency]
        if row.get("readiness_status") == "needs_support":
            return "waiting_for_prerequisite", None
        if requirements.get(dependency, "completed") == "ready":
            if row.get("readiness_status") != "ready":
                return "waiting_for_prerequisite", None
        elif row["status"] != "completed":
            return "waiting_for_prerequisite", None
    dates = []
    if lesson.get("not_before"):
        dates.append(_time(lesson["not_before"]))
    condition = lesson.get("release_condition")
    if condition:
        completed = _time(progress[condition["after_lesson_id"]].get("completed_at"))
        if completed is None:
            return "waiting_for_prerequisite", None
        dates.append(completed + timedelta(hours=condition["min_elapsed_hours"]))
    available = max(dates) if dates else None
    return ("waiting_for_date" if available and at < available else "ready",
            available.isoformat() if available else None)


def _validate_state(state, allow_unsealed=False):
    """Validate optional extensions, preserving untouched legacy archives."""
    errors = []
    if not isinstance(state, dict):
        return ["Curriculum state must be an object"]
    if not any(k in state for k in ("curriculum_plans", "active_curriculum_id", "lesson_events", "readiness_events")):
        return []
    plans = _rows(state.get("curriculum_plans", []), "curriculum_plans", errors, empty=True)
    goals = {g["id"]: g for g in state.get("goal_versions", []) if isinstance(g, dict) and _text(g.get("id"))}
    for plan in plans.values():
        errors.extend(_plan_errors(plan, goals, plans, state.get("learner_id"), allow_unsealed,
                                   state.get("goal_revisions", [])))
    active = state.get("active_curriculum_id")
    if active is None and any(p.get("goal_id") == state.get("active_goal_id") for p in plans.values()):
        errors.append("active_curriculum_id is required for the accepted active-goal catalogue")
    if active is not None and (active not in plans or plans[active].get("goal_id") != state.get("active_goal_id")):
        errors.append("active_curriculum_id must bind the active frozen goal")
    same_goal_roots = {}
    for plan in plans.values():
        if plan.get("supersedes_plan_id") is None:
            gid = plan.get("goal_id")
            if gid in same_goal_roots:
                errors.append("additional catalogue for the same goal requires an approved revision")
            same_goal_roots[gid] = plan["id"]
    if active is not None and any(p.get("supersedes_plan_id") == active for p in plans.values()):
        errors.append("active curriculum cannot roll back to a superseded catalogue")
    parent_counts = {}
    for plan in plans.values():
        prior = plan.get("supersedes_plan_id")
        if prior is not None:
            parent_counts[prior] = parent_counts.get(prior, 0) + 1
    if any(count > 1 for count in parent_counts.values()):
        errors.append("curriculum revisions form conflicting branches; reconcile before activation")
    for pid in plans:
        seen = set()
        cursor = pid
        while cursor in plans:
            if cursor in seen:
                errors.append("curriculum revision cycle")
                break
            seen.add(cursor)
            cursor = plans[cursor].get("supersedes_plan_id")
    events = _unique_events(state, errors)
    readiness = list(_rows(state.get("readiness_events", []), "readiness_events", errors, empty=True).values())
    readiness_at = {}
    for event in readiness:
        prefix = "readiness event " + event["id"]
        plan = plans.get(event.get("plan_id"))
        lesson_ids = {l.get("id") for l in plan.get("lessons", [])} if plan else set()
        occurred = _time(event.get("occurred_at"))
        if not plan or event.get("lesson_id") not in lesson_ids:
            errors.append(prefix + ": unknown plan/lesson")
            continue
        if event.get("learner_id") != state.get("learner_id") or event.get("goal_id") != plan.get("goal_id"):
            errors.append(prefix + ": learner or goal binding differs")
        if (occurred is None or event.get("status") not in READINESS_STATUSES
                or not _refs(event.get("evidence_refs"), empty=False) or not _text(event.get("reason"))):
            errors.append(prefix + ": timestamp, ready/needs_support status, evidence and reason required")
        if occurred and _time(plan.get("frozen_at")) and occurred < _time(plan["frozen_at"]):
            errors.append(prefix + ": readiness predates frozen catalogue")
        for successor in plans.values():
            if (successor.get("supersedes_plan_id") == plan["id"] and _time(successor.get("frozen_at"))
                    and occurred and occurred > _time(successor["frozen_at"])):
                errors.append(prefix + ": readiness occurred after this catalogue was superseded")
        if occurred:
            key = (plan["id"], event.get("lesson_id"), occurred)
            if key in readiness_at and readiness_at[key] != event.get("status"):
                errors.append(prefix + ": conflicting readiness decisions at the same instant")
            readiness_at[key] = event.get("status")
    for event in events:
        prefix = "lesson event " + str(event.get("id"))
        plan = plans.get(event.get("plan_id"))
        lesson = next((l for l in plan.get("lessons", []) if l.get("id") == event.get("lesson_id")), None) if plan else None
        if not plan or not lesson:
            errors.append(prefix + ": unknown plan/lesson")
            continue
        if not _text(event.get("session_id")) or not _time(event.get("occurred_at")):
            errors.append(prefix + ": session_id and timezone-aware timestamp required")
        if event.get("status") not in EVENT_STATUSES or not _number(event.get("actual_minutes")):
            errors.append(prefix + ": invalid status or actual_minutes")
        if event.get("status") == "completed":
            review = event.get("completion_review", {})
            if (not isinstance(review, dict) or review.get("criteria_met") is not True
                    or any(not _text(review.get(k)) for k in ("reviewer", "rationale", "evidence_ref"))):
                errors.append(prefix + ": completed lesson requires an explicit criteria review")
        activities = {a["id"]: a for a in lesson.get("activities", [])}
        completed = event.get("completed_activity_ids")
        if not _refs(completed) or not set(completed) <= set(activities):
            errors.append(prefix + ": unknown or duplicate completed activity")
        if not _refs(event.get("evidence_refs")):
            errors.append(prefix + ": evidence_refs must be unique strings")
        evidence = event.get("activity_evidence", {})
        if (not isinstance(evidence, dict) or any(k not in activities or not _refs(v, empty=False) for k, v in evidence.items())):
            errors.append(prefix + ": activity_evidence references invalid")
        if event.get("resume_activity_id") is not None and event["resume_activity_id"] not in activities:
            errors.append(prefix + ": unknown resume activity")
        materials = event.get("material_bindings", [])
        content_ids = {c["id"] for c in lesson.get("content", [])}
        if not isinstance(materials, list) or any(not isinstance(b, dict) for b in materials):
            errors.append(prefix + ": material_bindings must be an object array")
        else:
            binding_ids = []
            for binding in materials:
                bid = binding.get("content_id")
                binding_ids.append(bid)
                if not _text(bid) or bid not in content_ids:
                    errors.append(prefix + ": material binding references unknown content")
                if any(not _text(binding.get(k)) for k in ("source_ref", "verification_ref", "reviewer")):
                    errors.append(prefix + ": material binding requires source, verification and reviewer")
                if not isinstance(binding.get("content_sha256"), str) or not re.fullmatch(r"[0-9a-fA-F]{64}", binding["content_sha256"]):
                    errors.append(prefix + ": material binding requires actual content SHA-256")
                if binding.get("same_spec_confirmed") is not True or not _time(binding.get("verified_at")):
                    errors.append(prefix + ": material equivalence and verification time required")
                if _time(binding.get("verified_at")) and _time(event.get("occurred_at")) and _time(binding["verified_at"]) > _time(event["occurred_at"]):
                    errors.append(prefix + ": material verification cannot follow its use event")
            if all(_text(b) for b in binding_ids) and len(set(binding_ids)) != len(binding_ids):
                errors.append(prefix + ": duplicate material content binding")
        if _time(event.get("occurred_at")) and _time(plan.get("frozen_at")) and _time(event["occurred_at"]) < _time(plan["frozen_at"]):
            errors.append(prefix + ": lesson event predates frozen catalogue")
        for successor in plans.values():
            if (successor.get("supersedes_plan_id") == plan["id"] and _time(successor.get("frozen_at"))
                    and _time(event.get("occurred_at"))
                    and _time(event["occurred_at"]) > _time(successor["frozen_at"])):
                errors.append(prefix + ": event occurred after this catalogue was superseded")
    if errors:
        return errors
    if not math.isfinite(sum(e["actual_minutes"] for e in events)):
        return ["Total recorded lesson minutes must remain finite"]
    # Replay chronologically so later evidence cannot retroactively justify an
    # earlier completion event. Repeated IDs are deduplicated before this step.
    ordered = sorted(events, key=lambda e: (_time(e["occurred_at"]), e["id"]))
    for index, event in enumerate(ordered):
        plan = plans[event["plan_id"]]
        lesson = next(l for l in plan["lessons"] if l["id"] == event["lesson_id"])
        known_readiness = [r for r in readiness if _time(r["occurred_at"]) <= _time(event["occurred_at"])]
        before = _progress(plan, plans, ordered[:index], {}, known_readiness, goals)
        # Preparing materials is allowed in advance; actual participation is not.
        # Gate partial evidence too, so an early practice attempt cannot later be
        # relabelled as a delayed-retention lesson by an empty completion event.
        material_only = (bool(event.get("material_bindings")) and event["status"] == "partial"
                         and event["actual_minutes"] == 0
                         and not event["completed_activity_ids"] and not event["evidence_refs"]
                         and not event.get("activity_evidence"))
        availability, _ = _availability(lesson, before, _time(event["occurred_at"]))
        if not material_only and availability == "waiting_for_prerequisite":
            errors.append("lesson participation precedes prerequisite completion: " + event["id"])
        if not material_only and availability == "waiting_for_date":
            errors.append("lesson participation precedes its release window: " + event["id"])
        if event["status"] != "completed":
            continue
        progress = _progress(plan, plans, ordered[:index + 1], {}, known_readiness, goals)
        row = progress[lesson["id"]]
        required = set(lesson["completion"]["required_activity_ids"])
        if not required <= set(row["completed_activity_ids"]) or not row["evidence_refs"]:
            errors.append("lesson completion lacks required activities/evidence: " + event["id"])
        for activity in lesson["activities"]:
            if activity["id"] in required and activity["evidence_required"] and not row["activity_evidence"].get(activity["id"]):
                errors.append("lesson completion lacks activity evidence: " + event["id"] + "/" + activity["id"])
    return errors


def validate_state(state, allow_unsealed=False):
    """Fail closed on malformed optional JSON while leaving legacy fields intact."""
    try:
        return _validate_state(state, allow_unsealed)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return ["Malformed curriculum extension; preserve the original and correct its structure"]


def _remaining_work(lesson, progress):
    # Required activities can complete the logical lesson while planned optional
    # activities still need work. Completion credit does not complete those tasks.
    completed = set(progress["completed_activity_ids"])
    remaining = [a for a in lesson["activities"]
                 if a["id"] not in completed
                 or (a["evidence_required"] and not progress["activity_evidence"].get(a["id"]))]
    likely = sum(a["minutes"] for a in remaining)
    # Budget equality tolerates tiny floating-point differences. Do not let that
    # tolerance inflate a full remaining budget or overflow a finite estimate.
    ratio = min(1.0, max(0.0, likely / lesson["budget"]["likely_minutes"]))
    return {"remaining_activity_ids": [a["id"] for a in remaining],
            "remaining_required_activity_ids": [a["id"] for a in remaining if a["required"]],
            "remaining_minutes": {k: round(lesson["budget"][k] * ratio, 3)
                                  for k in ("min_minutes", "likely_minutes", "max_minutes")}}


def curriculum_metrics(state, plan_id=None, at=None):
    errors = validate_state(state)
    if errors:
        raise ValueError("; ".join(errors))
    plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
    selected = plan_id or state.get("active_curriculum_id")
    if selected not in plans:
        return {"status": "not_planned", "plan_id": None, "lessons": [], "stages": [], "units": [],
                "completed_lessons": 0, "total_lessons": 0, "remaining_lessons": 0,
                "course_pct": None, "course_minutes_pct": None, "next_lesson": None,
                "actual_minutes": 0, "current_plan_actual_minutes": 0, "goal_actual_minutes": 0,
                "planned_minutes": None, "remaining_minutes": None,
                "mastery_effect": "none; use learning_engine observations"}
    plan = plans[selected]
    current = _time(at) if at is not None else datetime.now(timezone.utc)
    if current is None:
        raise ValueError("Curriculum metrics time must include a timezone")
    events = [e for e in _unique_events(state, []) if _time(e["occurred_at"]) <= current]
    readiness = [e for e in state.get("readiness_events", []) if _time(e["occurred_at"]) <= current]
    goals = {g["id"]: g for g in state.get("goal_versions", [])}
    progress = _progress(plan, plans, events, {}, readiness, goals)
    lessons = [{**copy.deepcopy(l), **progress[l["id"]]} for l in sorted(plan["lessons"], key=lambda l: l["order"])]
    for lesson in lessons:
        availability, available_at = _availability(lesson, progress, current)
        lesson.update(availability=availability, available_at=available_at)
        lesson.update(_remaining_work(lesson, progress[lesson["id"]]))
        lesson["material_bindings"] = list(lesson["material_bindings"].values())
    completed = [l for l in lessons if l["status"] == "completed"]
    remaining = [l for l in lessons if l["status"] != "completed"]
    unfinished_work = [l for l in lessons if l["remaining_activity_ids"]]
    continuations = [l for l in lessons if l["status"] != "completed" or l["remaining_activity_ids"]]
    planned = {k: round(sum(l["budget"][k] for l in lessons), 3) for k in ("min_minutes", "likely_minutes", "max_minutes")}
    remaining_m = {k: round(sum(l["remaining_minutes"][k] for l in lessons), 3) for k in planned}
    done_m = max(0, planned["likely_minutes"] - remaining_m["likely_minutes"])
    next_lesson = next((l for l in continuations if l["availability"] == "ready"), None)
    unit_rows = []
    for unit in plan["units"]:
        selected_lessons = [l for l in lessons if l["unit_id"] == unit["id"]]
        done = sum(l["status"] == "completed" for l in selected_lessons)
        unit_rows.append({**copy.deepcopy(unit), "lessons": selected_lessons, "total_lessons": len(selected_lessons),
                          "completed_lessons": done, "status": "completed" if done == len(selected_lessons) else "planned",
                          "planned_minutes": sum(l["budget"]["likely_minutes"] for l in selected_lessons),
                          "remaining_minutes": {k: round(sum(l["remaining_minutes"][k] for l in selected_lessons), 3)
                                                for k in planned}})
    stages = [{**copy.deepcopy(s), "units": [u for u in unit_rows if u["stage_id"] == s["id"]]} for s in plan["stages"]]
    total = len(lessons)
    return {"status": "completed" if not remaining else "active", "plan_id": plan["id"],
            "title": plan["title"], "goal_id": plan["goal_id"], "definition_sha256": plan["definition_sha256"],
            "frozen_at": plan["frozen_at"], "accepted_at": plan["accepted_at"],
            "stages": stages, "units": unit_rows, "lessons": lessons,
            "completed_lessons": len(completed), "total_lessons": total, "remaining_lessons": len(remaining),
            "course_pct": min(round(100 * len(completed) / total, 1), 99.9 if remaining else 100),
            "course_minutes_pct": min(round(100 * (done_m / planned["likely_minutes"]), 1), 99.9 if unfinished_work else 100),
            "planned_minutes": planned, "remaining_minutes": remaining_m,
            "remaining_estimate_note": "Estimated unfinished activities with required evidence, including optional planned activities; "
                                       "not actual-time subtraction or a graduation promise. Final review time is not separately estimated.",
            "actual_minutes": round(sum(e["actual_minutes"] for e in events), 3),
            "current_plan_actual_minutes": round(sum(e["actual_minutes"] for e in events if e["plan_id"] == selected), 3),
            "goal_actual_minutes": round(sum(e["actual_minutes"] for e in events
                                             if plans[e["plan_id"]]["goal_id"] == plan["goal_id"]), 3),
            "completed_unit_ids": [u["id"] for u in unit_rows if u["status"] == "completed"],
            "next_lesson": copy.deepcopy(next_lesson),
            "next_available_at": min((l["available_at"] for l in continuations if l["availability"] == "waiting_for_date"),
                                     key=_time, default=None),
            "mastery_effect": "none; use learning_engine observations"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "seal", "metrics"):
        sub = commands.add_parser(name)
        sub.add_argument("state")
        if name == "seal":
            sub.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        from learning_archive import read_object
        state, _ = read_object(args.state)
        errors = validate_state(state, allow_unsealed=args.command == "seal")
        if errors:
            raise ValueError("; ".join(errors))
        if args.command == "seal":
            for plan in state.get("curriculum_plans", []):
                if not plan.get("definition_sha256"):
                    plan["definition_sha256"] = plan_digest(plan)
            from learning_engine import write_new_output
            write_new_output(args.out, json.dumps(state, ensure_ascii=False, indent=2) + "\n", source=args.state)
            print(json.dumps({"sealed": True, "out": args.out, "cloud_write_performed": False}))
        else:
            print(json.dumps(curriculum_metrics(state) if args.command == "metrics" else {"valid": True}, ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()

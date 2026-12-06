#!/usr/bin/env python3
"""Bridge explicit teaching contracts to the existing course/archive runtime.

Initial enrollment preserves teacher-specified goal standards. Classroom review
records actual participation and prerequisite readiness, never target mastery.
All mutations are checkpoint deltas for the existing append-only archive.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime
import json
import math
from pathlib import Path
import sys

import curriculum_runtime
import goal_assessment
import teaching_design


class EnrollmentError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise EnrollmentError(message)


def _time(value):
    _require(isinstance(value, str), "time must be an ISO timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    _require(parsed.tzinfo is not None, "time must include timezone")
    return parsed


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _append_new(state, field, records):
    existing = {r["id"]: r for r in state.get(field, [])}
    result = []
    for row in records:
        _require(isinstance(row, dict) and _text(row.get("id")), "appended records need ids")
        if row["id"] in existing:
            _require(existing[row["id"]] == row, f"cannot replace {field}/{row['id']}; create an explicit new version")
        else:
            result.append(copy.deepcopy(row))
            existing[row["id"]] = row
    return result


def _candidate(state, appends, changes):
    value = copy.deepcopy(state)
    for key, rows in appends.items():
        value.setdefault(key, []).extend(copy.deepcopy(rows))
    for key, change in changes.items():
        _require(value.get(key) == change["before"], "stale current field")
        value[key] = copy.deepcopy(change["after"])
    return value


def _delta(state, spec, base_sha256, appends, changes):
    from learning_engine import validate
    _require(teaching_design.SHA.fullmatch(str(base_sha256)), "exact source checkpoint SHA-256 required")
    _require(_text(spec.get("id")), "operation needs an id")
    at = spec["occurred_at"]
    _require(_time(at) >= _time(state["updated_at"]), "operation cannot predate the selected checkpoint")
    candidate = _candidate(state, appends, changes)
    errors = validate(candidate)
    _require(not errors, "; ".join(errors))
    return {"event_id": "education-bridge-" + spec["id"], "learner_id": state["learner_id"],
            "protocol_version": state["protocol_version"], "kind": "checkpoint_delta",
            "occurred_at": at, "base_revision": state["revision"], "base_checkpoint_sha256": base_sha256,
            "append": copy.deepcopy(appends), "set_fields": copy.deepcopy(changes)}


def _node_order(nodes):
    """Stable topological ordering preserves the authored order where possible."""
    remaining = list(nodes)
    ordered, seen = [], set()
    while remaining:
        ready = next((n for n in remaining if set(n["prerequisites"]) <= seen), None)
        _require(ready is not None, "course contains an unsatisfied prerequisite cycle")
        ordered.append(ready)
        seen.add(ready["id"])
        remaining.remove(ready)
    return ordered


def enroll_course(state, spec, base_sha256):
    """Create the first native goal/catalogue from an accepted detailed course.

    spec supplies goal, assessment_plan, course, lessons, curriculum_id, actual
    acceptance_ref/accepted_at/frozen_at/occurred_at; assessment_attempts may be
    included if these actual records have not yet been appended. No old goal is
    overwritten. Future goal changes use goal_management instead.
    """
    from learning_engine import validate, goal_digest
    errors = validate(state)
    _require(not errors, "; ".join(errors))
    _require(not state.get("goal_versions") and state.get("active_goal_id") is None,
             "initial enrollment only; an existing goal must use goal_management")
    _require(isinstance(spec, dict), "enrollment spec must be an object")
    for key in ("goal", "assessment_plan", "course"):
        _require(isinstance(spec.get(key), dict), key + " must be provided")
    goal, plan, course = (copy.deepcopy(spec[k]) for k in ("goal", "assessment_plan", "course"))
    _require(not goal.get("definition_sha256"), "goal must be an explicit new unsealed specification")
    for key in ("id", "title", "atoms", "score_weights", "required_assessment_domains", "remediation_limit", "assessment_mode"):
        _require(key in goal, "teacher must specify goal." + key + "; do not infer standards")
    _require(goal["assessment_mode"] == "goal_referenced_v1", "new target-based enrollment must explicitly select goal_referenced_v1")
    _require(goal["id"] == plan.get("goal_id") == course.get("goal_id"), "goal, plan and course identities differ")
    _require(plan.get("learner_id") == state["learner_id"], "assessment plan belongs to another learner")
    _require(not goal_assessment.validate_plan(plan), "; ".join(goal_assessment.validate_plan(plan)))
    _require(course.get("status") == "accepted", "course must already have actual learner acceptance")
    _require(not teaching_design.validate_course(course, plan), "; ".join(teaching_design.validate_course(course, plan)))
    _require(_text(spec.get("acceptance_ref")) and _text(spec.get("curriculum_id")), "actual acceptance_ref and curriculum_id required")
    acceptance = course.get("acceptance", {})
    _require(acceptance.get("evidence_ref") == spec["acceptance_ref"] and acceptance.get("accepted_at") == spec.get("accepted_at"),
             "enrollment acceptance must match the accepted teaching course")
    _require(_time(spec["accepted_at"]) <= _time(spec["frozen_at"]) <= _time(spec["occurred_at"]), "acceptance/freezing/operation times are inconsistent")
    if "frozen_at" in goal:
        _require(goal["frozen_at"] == spec["frozen_at"], "new goal freezing time differs from the requested operation")
    _require(isinstance(goal["atoms"], list) and all(isinstance(a, dict) and _text(a.get("id")) for a in goal["atoms"]), "explicit goal atoms required")
    atoms = {a["id"]: a for a in goal["atoms"]}
    outcomes = {o["id"]: o for o in plan["outcomes"]}
    _require(set(atoms) == {o["id"] for o in plan["outcomes"] if o["domain"] != "language"}, "native goal atoms must map exactly to target skill outcomes")
    for aid, atom in atoms.items():
        _require(atom.get("skill") == outcomes[aid]["domain"], "goal atom and assessment domain differ")
        _require(isinstance(atom.get("criteria"), dict) and atom.get("weight") is not None, "teacher must supply each atom's criteria and weight")
        criteria, measured = atom["criteria"], outcomes[aid]["success_criteria"]
        checks = set(measured["required_checks"]) | {k for k, v in outcomes[aid]["target_conditions"].items() if v is True}
        _require(set(criteria.get("required_checks", [])) <= checks, "target plan omits required native goal checks")
        if criteria.get("kind") == "objective":
            _require(measured["minimum_percent"] >= criteria.get("min_percent", 80), "target plan uses a lower score standard than the accepted goal")
            tasks = outcomes[aid]["tasks"]
            _require(all(t.get("scoring_unit") == "items" and type(t.get("item_count")) is int and t["item_count"] == t["max_score"] for t in tasks),
                     "objective goals require actual item counts; rubric points are not item counts")
            _require(sum(t["item_count"] for t in tasks) >= criteria.get("min_items", 5), "target plan has fewer objective items than the goal requires")
        elif criteria.get("kind") == "performance":
            _require(set(criteria.get("required_dimensions", [])) <= set(measured.get("required_dimensions", [])) and measured.get("min_dimension_score", -1) >= criteria.get("min_dimension_score", 3),
                     "target plan must retain the goal's performance dimensions and thresholds")
        else:
            raise EnrollmentError("teacher must supply an objective or performance criterion")
    _require(all(teaching_design._number(a.get("weight")) and a["weight"] > 0 for a in atoms.values()), "explicit positive goal weights required")
    atom_total = sum(a["weight"] for a in atoms.values())
    outcome_total = sum(outcomes[aid]["weight"] for aid in atoms)
    _require(math.isfinite(atom_total) and math.isfinite(outcome_total), "goal weights must have finite totals")
    _require(all(abs(a["weight"] / atom_total - outcomes[aid]["weight"] / outcome_total) < 1e-9 for aid, a in atoms.items()), "goal and target assessment outcome weights differ")
    domain_weights = {domain: sum(o["weight"] for aid, o in outcomes.items() if aid in atoms and o["domain"] == domain) / outcome_total for domain in ("reading", "writing", "listening", "speaking")}
    _require(isinstance(goal["score_weights"], dict) and all(teaching_design._number(goal["score_weights"].get(d)) and abs(goal["score_weights"][d] - w) < 1e-9 for d, w in domain_weights.items()), "goal skill priorities and target assessment weights differ")
    # The original assessment plan may predate native goal enrollment. Preserve
    # it byte-for-byte; a later Final must bind the new goal definition explicitly.
    packets = spec.get("lessons")
    _require(isinstance(packets, list) and all(isinstance(x, dict) for x in packets), "lessons must contain actual prepared packets")
    packet_map = {}
    for lesson in packets:
        _require(not teaching_design.validate_lesson(lesson), "; ".join(teaching_design.validate_lesson(lesson)))
        _require(lesson["id"] not in packet_map, "duplicate lesson packet")
        _require(lesson["course_id"] == course["id"] and lesson["goal_id"] == goal["id"], "lesson packet belongs to another course or goal")
        node = next((n for n in course["nodes"] if n["id"] == lesson["node_id"]), None)
        _require(node is not None and node.get("lesson_id") == lesson["id"] and set(node["outcome_ids"]) == set(lesson["outcome_ids"]), "lesson packet does not match its course node")
        packet_map[lesson["id"]] = lesson
    nodes = _node_order(course["nodes"])
    first_teaching = next((n for n in nodes if n["kind"] == "teaching"), None)
    _require(first_teaching is None or first_teaching.get("lesson_id") in packet_map, "prepare the first actual teaching lesson before enrollment")
    node_atoms = {}
    for node in nodes:
        mapped = [oid for oid in node["outcome_ids"] if oid in atoms]
        extra = node.get("support_atom_ids", [])
        _require(isinstance(extra, list) and all(aid in atoms for aid in extra), "support_atom_ids must name actual target atoms")
        node_atoms[node["id"]] = list(dict.fromkeys(mapped + extra))
        _require(node_atoms[node["id"]], "support-only nodes need teacher-specified support_atom_ids")
    groups = spec.get("stage_groups") or [{"id": course["id"] + "-stage", "title": course["title"], "node_ids": [n["id"] for n in nodes]}]
    _require(isinstance(groups, list) and all(isinstance(g, dict) and _text(g.get("id")) and _text(g.get("title")) and isinstance(g.get("node_ids"), list) and g["node_ids"] for g in groups), "stage groups need id/title and node_ids")
    listed = [nid for group in groups for nid in group["node_ids"]]
    _require(len(listed) == len(set(listed)) and set(listed) == {n["id"] for n in nodes}, "stage groups must partition every node exactly once")
    stages = [{"id": group["id"], "title": group["title"], "atom_ids": list(dict.fromkeys(aid for nid in group["node_ids"] for aid in node_atoms[nid]))} for group in groups]
    stage_for = {nid: group["id"] for group in groups for nid in group["node_ids"]}
    native_ids = {n["id"]: n.get("lesson_id", n["id"]) for n in nodes}
    _require(len(set(native_ids.values())) == len(nodes), "native lesson ids would collide")
    goal.update(frozen_at=spec["frozen_at"], stages=stages,
                units=[{"id": "unit:" + n["id"], "planned_minutes": sum(n["budget"].values())} for n in nodes])
    goal["definition_sha256"] = goal_digest(goal)
    native = {"schema_version": "1.0", "id": spec["curriculum_id"], "learner_id": state["learner_id"],
              "goal_id": goal["id"], "goal_definition_sha256": goal["definition_sha256"], "title": course["title"],
              "accepted_at": spec["accepted_at"], "acceptance_ref": spec["acceptance_ref"], "frozen_at": spec["frozen_at"],
              "stages": copy.deepcopy(stages), "units": [], "lessons": []}
    activity_kinds = {"teaching": "input", "guided_practice": "guided_practice", "independent_practice": "output", "feedback": "feedback", "review": "retrieval", "assessment": "assessment"}
    course["curriculum_id"] = native["id"]
    course["learner_id"] = state["learner_id"]
    course["curriculum_node_map"] = {}
    for index, node in enumerate(nodes, 1):
        nid, lid = node["id"], native_ids[node["id"]]
        uid, cid = "unit:" + nid, nid + ":content"
        packet = packet_map.get(node.get("lesson_id"))
        source_ref = "teaching_lessons/" + packet["id"] + "#" + teaching_design.definition_digest(packet) if packet else None
        material = {"id": cid, "kind": node["materials"]["input_type"], "delivery_status": "ready" if packet else "planned", "description": node["materials"]["content_description"]}
        if source_ref:
            material["source_ref"] = source_ref
        activities = [{"id": nid + ":" + key, "title": key.replace("_", " "), "kind": activity_kinds[key], "required": True,
                       "minutes": minutes, "content_ids": [cid], "instructions": node["materials"]["learner_output"] + "；环节：" + key,
                       "evidence_required": True} for key, minutes in node["budget"].items() if minutes > 0]
        total = sum(node["budget"].values())
        assessment = node.get("assessment_spec", {})
        lesson = {"id": lid, "unit_id": uid, "order": index, "title": node["title"],
                  "outcome": "；".join(atoms[aid]["title"] for aid in node_atoms[nid]),
                  "language_targets": node["materials"]["language_focus"], "atom_ids": node_atoms[nid],
                  "prerequisite_lesson_ids": [native_ids[x] for x in node["prerequisites"]],
                  "prerequisite_requirements": {native_ids[x]: "ready" for x in node["prerequisites"]},
                  "budget": {"min_minutes": total, "likely_minutes": total, "max_minutes": total},
                  "content": [material], "activities": activities,
                  "completion": {"required_activity_ids": [a["id"] for a in activities], "evidence_requirements": ["保留实际活动证据、反馈与教师完成复核；完成活动不等于能力达标。"], "rule": "完成所列课堂活动并保留逐项证据，教师核对后单独决定后续准备程度。"},
                  "assessment": {"kind": assessment.get("kind", "stage") if node["kind"] == "assessment" else "practice", "task": assessment.get("task_description", node["materials"]["learner_output"]),
                                 "conditions": assessment.get("conditions", "教学练习；如实记录提示，不作为未见验收或稳固掌握。")}, "media_slots": []}
        if node.get("not_before"):
            lesson["not_before"] = node["not_before"]
        if node.get("release_condition"):
            condition = node["release_condition"]
            lesson["release_condition"] = {"after_lesson_id": native_ids[condition["after_node_id"]],
                                           "min_elapsed_hours": condition["min_elapsed_hours"]}
        if packet:
            for media in packet.get("media", []):
                lesson["media_slots"].append({"id": media["id"], "kind": media["kind"], "content_id": cid,
                    "activity_id": activities[0]["id"], "objective": packet["objective"], "status": "ready",
                    "source_ref": source_ref + "/media/" + media["id"]})
        native["lessons"].append(lesson)
        native["units"].append({"id": uid, "stage_id": stage_for[nid], "title": node["title"], "outcome": lesson["outcome"]})
        course["curriculum_node_map"][nid] = {"lesson_id": lid, "unit_id": uid, "activities": {key: nid + ":" + key for key, minutes in node["budget"].items() if minutes > 0}}
    native["definition_sha256"] = curriculum_runtime.plan_digest(native)
    appends = {"goal_versions": [goal], "curriculum_plans": [native]}
    for field, rows in (("goal_assessment_plans", [plan]), ("goal_assessment_attempts", spec.get("assessment_attempts", [])), ("teaching_courses", [course]), ("teaching_lessons", packets)):
        added = _append_new(state, field, rows)
        if added:
            appends[field] = added
    changes = {key: {"before": state.get(key), "after": value} for key, value in
               {"active_goal_id": goal["id"], "active_curriculum_id": native["id"], "active_teaching_course_id": course["id"],
                "status": "learning", "next_actions": ["解释目标测评成绩与差距，按已接受课程从当前课的讲解和完整示范开始。"]}.items()}
    candidate = _candidate(state, appends, changes)
    report = teaching_design.resolve_course_basis(course, candidate, require_current=True)["report"]
    errors = teaching_design.validate_course(course, plan, report)
    _require(not errors, "; ".join(errors))
    return _delta(state, spec, base_sha256, appends, changes)


def bind_existing_course(state, spec, base_sha256):
    """Compile an accepted full course into the current frozen native goal.

    The caller supplies actual pedagogical content, not native signatures or
    revision mappings. This compiler preserves started work, assigns compatible
    frozen units, seals a normal teaching-budget revision, and appends the new
    course through the existing adaptive archive contract.
    """
    import adaptive_learning
    from learning_engine import validate
    _require(not validate(state), "; ".join(validate(state)))
    goal = next((g for g in state.get("goal_versions", []) if g["id"] == state.get("active_goal_id")), None)
    previous = next((p for p in state.get("curriculum_plans", []) if p["id"] == state.get("active_curriculum_id")), None)
    _require(goal is not None and previous is not None and previous["goal_id"] == goal["id"], "existing accepted native goal and curriculum required")
    course, plan, packets = (copy.deepcopy(spec.get(k)) for k in ("course", "assessment_plan", "lessons"))
    _require(isinstance(course, dict) and isinstance(plan, dict) and isinstance(packets, list), "accepted course, target plan and full lesson packets required")
    _require(course.get("goal_id") == plan.get("goal_id") == goal["id"] and course.get("learner_id") == state["learner_id"], "new course must follow the current learner and goal")
    _require(course.get("status") == "accepted" and course.get("acceptance", {}).get("evidence_ref") == spec.get("acceptance_ref")
             and course["acceptance"].get("accepted_at") == spec.get("accepted_at") and _text(spec.get("acceptance_ref")), "actual acceptance must bind the complete course")
    _require(_time(previous["frozen_at"]) <= _time(spec["accepted_at"]) <= _time(spec["frozen_at"]) <= _time(spec["occurred_at"]), "revision acceptance and operation times are inconsistent")
    _require(not any(c["id"] == course["id"] for c in state.get("teaching_courses", [])), "detailed course revision needs a new immutable id")
    _require(_text(spec.get("curriculum_id")) and not any(p["id"] == spec["curriculum_id"] for p in state["curriculum_plans"]), "native curriculum revision needs a new immutable id")
    _require(not goal_assessment.validate_plan(plan), "; ".join(goal_assessment.validate_plan(plan)))
    _require(not teaching_design.validate_course(course, plan), "; ".join(teaching_design.validate_course(course, plan)))
    teaching_design.resolve_course_basis(course, state, require_current=True)
    atoms = {a["id"]: a for a in goal["atoms"]}
    measured = {o["id"]: o for o in plan["outcomes"] if o["domain"] != "language"}
    _require(set(measured) == set(atoms), "new detailed course cannot silently change the current goal's outcomes")
    for aid, atom in atoms.items():
        outcome, criteria = measured[aid], atom["criteria"]
        _require(outcome["domain"] == atom["skill"], "course outcome domain differs from the frozen goal")
        checks = set(outcome["success_criteria"]["required_checks"]) | {k for k, v in outcome["target_conditions"].items() if v is True}
        _require(set(criteria.get("required_checks", [])) <= checks, "new target plan omits a frozen goal condition")
        if criteria["kind"] == "objective":
            _require(outcome["success_criteria"]["minimum_percent"] >= criteria.get("min_percent", 80), "new target plan weakens the goal threshold")
            _require(all(t.get("scoring_unit") == "items" and t.get("item_count") == t["max_score"] for t in outcome["tasks"])
                     and sum(t["item_count"] for t in outcome["tasks"]) >= criteria.get("min_items", 5), "new target plan must retain actual objective item requirements")
        else:
            success = outcome["success_criteria"]
            _require(set(criteria.get("required_dimensions", [])) <= set(success.get("required_dimensions", []))
                     and success.get("min_dimension_score", -1) >= criteria.get("min_dimension_score", 3), "new target plan weakens performance criteria")
    atom_weight, outcome_weight = sum(a["weight"] for a in atoms.values()), sum(o["weight"] for o in measured.values())
    _require(all(abs(atoms[oid]["weight"] / atom_weight - measured[oid]["weight"] / outcome_weight) < 1e-9 for oid in atoms), "new target plan changes frozen priorities")
    nodes = _node_order(course["nodes"])
    packet_map = {p["id"]: p for p in packets}
    _require(len(packet_map) == len(packets), "duplicate lesson packets")
    for node in nodes:
        if node["kind"] in {"teaching", "practice", "review"}:
            packet = packet_map.get(node.get("lesson_id"))
            _require(packet is not None and not teaching_design.validate_lesson(packet), "every learning node needs its actual valid packet")
            _require(packet["course_id"] == course["id"] and packet["goal_id"] == goal["id"] and packet["node_id"] == node["id"]
                     and set(packet["outcome_ids"]) == set(node["outcome_ids"]), "packet does not match its new course node")
    old_lessons = {l["id"]: l for l in previous["lessons"]}
    progress = curriculum_runtime.curriculum_metrics(state, plan_id=previous["id"], at=spec["occurred_at"])
    started = {l["id"] for l in progress["lessons"] if l["status"] in {"in_progress", "partial", "paused", "completed"} or l.get("completed_activity_ids")}
    incomplete_started = {l["id"] for l in progress["lessons"] if l["id"] in started and l["status"] != "completed"}
    old_course = next((c for c in reversed(state.get("teaching_courses", [])) if c.get("curriculum_id") == previous["id"]), None)
    old_map = old_course.get("curriculum_node_map", {}) if old_course else {}
    import education_platform
    old_packets = {p["id"]: p for p in education_platform.current_lesson_packets(state)}
    origin_by_native, packet_native = {}, {}
    for prior_course in state.get("teaching_courses", []):
        for nid, binding in prior_course.get("curriculum_node_map", {}).items():
            source_lid = binding["lesson_id"]
            current_lid = source_lid if source_lid in old_lessons else previous.get("change", {}).get("lesson_mapping", {}).get(source_lid)
            if current_lid not in old_lessons:
                continue
            source_node = next((n for n in prior_course["nodes"] if n["id"] == nid), None)
            if source_node and source_node.get("lesson_id") in old_packets:
                packet_native[source_node["lesson_id"]] = current_lid
                origin_by_native[current_lid] = old_packets[source_node["lesson_id"]]
                old_map = {**old_map, nid: {**binding, "lesson_id": current_lid}}
    completed_native = {l["id"] for l in progress["lessons"] if l["status"] == "completed"}
    for snapshot in state.get("teaching_sessions", []):
        payload = snapshot.get("payload", {})
        lid = packet_native.get(payload.get("lesson_id"))
        if lid and payload.get("events"):
            started.add(lid)
            if lid not in completed_native:
                incomplete_started.add(lid)
    units = {u["id"]: u for u in previous["units"]}
    stages = {s["id"]: s for s in previous["stages"]}
    kept = {lid: copy.deepcopy(old_lessons[lid]) for lid in started}
    used_units = {lesson["unit_id"] for lesson in kept.values()}
    native_ids, assignments, continuations, prior_bindings = {}, {}, {}, {}
    def content_identity(packet):
        return teaching_design.teaching_content_digest(packet)
    for node in nodes:
        packet = packet_map.get(node.get("lesson_id"))
        reference = packet.get("continuation_of") if packet else None
        candidate = old_map.get(node["id"], {}).get("lesson_id") or (node.get("lesson_id") if node.get("lesson_id") in old_lessons else node["id"] if node["id"] in old_lessons else None)
        if reference:
            origin = old_packets.get(reference)
            _require(origin is not None, "continuation references a missing original packet")
            candidate = packet_native.get(reference)
            _require(candidate in old_lessons, "continuation is not compatible with the current native curriculum mapping")
        if candidate in old_lessons:
            prior_bindings[node["id"]] = next((b for b in old_map.values() if b.get("lesson_id") == candidate), {})
        aids = list(dict.fromkeys([oid for oid in node["outcome_ids"] if oid in atoms] + node.get("support_atom_ids", [])))
        _require(aids and set(aids) <= set(atoms), "node needs current native goal atoms")
        compatible = [uid for uid, unit in units.items() if set(aids) <= set(stages[unit["stage_id"]]["atom_ids"])]
        _require(compatible, "node spans incompatible frozen stages; teacher must prepare an accepted structural revision")
        if candidate in started:
            old = old_lessons[candidate]
            _require(set(aids) == set(old["atom_ids"]), "a started lesson cannot be silently assigned different capabilities")
            if packet:
                origin = old_packets.get(reference) if reference else origin_by_native.get(candidate)
                _require(origin is not None and content_identity(origin) == content_identity(packet), "started teaching requires an unchanged substantive packet and explicit continuation; preserve its existing breakpoint")
                continuations[node["id"]] = origin["id"]
            native_ids[node["id"]] = candidate
            assignments[node["id"]] = old["unit_id"]
            continue
        if candidate and old_lessons[candidate]["unit_id"] in compatible:
            uid = old_lessons[candidate]["unit_id"]
        else:
            def rank(uid):
                overlap = max((len(set(aids) & set(l["atom_ids"])) for l in old_lessons.values() if l["unit_id"] == uid), default=0)
                return (uid in used_units, -overlap, list(units).index(uid))
            uid = min(compatible, key=rank)
        native_ids[node["id"]] = candidate if candidate in old_lessons else node.get("lesson_id", node["id"])
        _require(native_ids[node["id"]] not in kept, "new lesson collides with preserved started work")
        assignments[node["id"]] = uid
        used_units.add(uid)
    _require(incomplete_started <= set(native_ids.values()), "new detailed course must explicitly continue every unfinished started lesson")
    _require(len(set(native_ids.values())) == len(nodes), "different course nodes cannot claim the same native lesson")
    _require(set(units) <= used_units, "new detailed course leaves frozen units unrepresented; include their remaining work or explicitly revise the course structure")
    activity_kinds = {"teaching": "input", "guided_practice": "guided_practice", "independent_practice": "output", "feedback": "feedback", "review": "retrieval", "assessment": "assessment"}
    mapping = {}
    for node in nodes:
        nid, lid = node["id"], native_ids[node["id"]]
        packet, uid = packet_map.get(node.get("lesson_id")), assignments[node["id"]]
        if lid not in kept:
            cid = nid + ":content"
            source = "teaching_lessons/" + packet["id"] + "#" + teaching_design.definition_digest(packet) if packet else "teaching_checkpoints/" + node.get("assessment_form_id", nid)
            prior_activity_ids = prior_bindings.get(nid, {}).get("activities", {})
            activities = [{"id": prior_activity_ids.get(key, nid + ":" + key), "title": key.replace("_", " "), "kind": activity_kinds[key], "required": True, "minutes": minutes,
                           "content_ids": [cid], "instructions": node["materials"]["learner_output"] + "；环节：" + key, "evidence_required": True}
                          for key, minutes in node["budget"].items() if minutes > 0]
            total, assessment = sum(node["budget"].values()), node.get("assessment_spec", {})
            aids = list(dict.fromkeys([oid for oid in node["outcome_ids"] if oid in atoms] + node.get("support_atom_ids", [])))
            kept[lid] = {"id": lid, "unit_id": uid, "order": 1, "title": node["title"], "outcome": "；".join(atoms[aid]["title"] for aid in aids),
                         "language_targets": node["materials"]["language_focus"], "atom_ids": aids, "prerequisite_lesson_ids": [native_ids[x] for x in node["prerequisites"]],
                         "prerequisite_requirements": {native_ids[x]: "ready" for x in node["prerequisites"]},
                         "budget": {"min_minutes": total, "likely_minutes": total, "max_minutes": total},
                         "content": [{"id": cid, "kind": node["materials"]["input_type"], "delivery_status": "ready", "source_ref": source, "description": node["materials"]["content_description"]}],
                         "activities": activities, "completion": {"required_activity_ids": [a["id"] for a in activities], "evidence_requirements": ["保留实际活动证据、反馈与教师完成复核；完成活动不等于能力达标。"], "rule": "完成所列课堂活动并保留逐项证据，教师核对后单独决定后续准备程度。"},
                         "assessment": {"kind": assessment.get("kind", "stage") if node["kind"] == "assessment" else "practice", "task": assessment.get("task_description", node["materials"]["learner_output"]), "conditions": assessment.get("conditions", "教学练习；如实记录提示，不作为未见验收或稳固掌握。")}, "media_slots": []}
            if node.get("not_before"):
                kept[lid]["not_before"] = node["not_before"]
            if node.get("release_condition"):
                condition = node["release_condition"]
                kept[lid]["release_condition"] = {"after_lesson_id": native_ids[condition["after_node_id"]], "min_elapsed_hours": condition["min_elapsed_hours"]}
            if packet:
                kept[lid]["media_slots"] = [{"id": m["id"], "kind": m["kind"], "content_id": cid, "activity_id": activities[0]["id"], "objective": packet["objective"], "status": "ready", "source_ref": source + "/media/" + m["id"]} for m in packet.get("media", [])]
        existing_mapping = old_map.get(nid, {}).get("activities") if lid in started else None
        activity_map = existing_mapping or {key: next((a["id"] for a in kept[lid]["activities"] if a["kind"] == kind), None) for key, kind in activity_kinds.items()}
        mapping[nid] = {"lesson_id": lid, "unit_id": uid, "activities": {k: v for k, v in activity_map.items() if v is not None}}
        if nid in continuations:
            mapping[nid]["continuation_of"] = continuations[nid]
    ordering = _node_order([{"id": lid, "prerequisites": lesson["prerequisite_lesson_ids"]} for lid, lesson in kept.items()])
    for index, entry in enumerate(ordering, 1):
        kept[entry["id"]]["order"] = index
    lesson_mapping = {lid: lid if lid in kept else next((native_ids[nid] for nid, old in old_map.items() if old.get("lesson_id") == lid and nid in native_ids), None) for lid in old_lessons}
    proposed = copy.deepcopy(previous)
    proposed.update(id=spec["curriculum_id"], title=course["title"], accepted_at=spec["accepted_at"], acceptance_ref=spec["acceptance_ref"], frozen_at=spec["frozen_at"],
                    supersedes_plan_id=previous["id"], lessons=list(kept.values()),
                    change={"reason": "接受的完整教学课程已备齐，保留既有目标、已学活动及原始证据。", "approved_at": spec["accepted_at"], "approval_ref": spec["acceptance_ref"], "prior_plan_sha256": previous["definition_sha256"], "lesson_mapping": lesson_mapping})
    proposed["teaching_budget"] = {"schema_version": "1.0", "baseline_goal_sha256": goal["definition_sha256"], "reason": "已接受课程的实际教学工作量，目标标准保持不变。", "authorization_ref": spec["acceptance_ref"], "authorized_at": spec["accepted_at"],
                                   "unit_minutes": {uid: sum(l["budget"]["likely_minutes"] for l in kept.values() if l["unit_id"] == uid) for uid in units}}
    proposed["definition_sha256"] = curriculum_runtime.plan_digest(proposed)
    review_spec = {"id": spec["id"], "occurred_at": spec["occurred_at"], "trigger": {"kind": "follow_up", "detail": "将已接受的完整课程材料接入当前目标。", "evidence_refs": [spec["acceptance_ref"]]},
                   "lesson_ids": list(old_lessons), "reason": proposed["change"]["reason"], "review_after_ref": "teaching_courses/" + course["id"], "authorization": {"kind": "learner_request", "ref": spec["acceptance_ref"]}, "action": "targeted_practice"}
    if spec.get("authorization") is not None:
        authorization = spec["authorization"]
        _require(isinstance(authorization, dict) and authorization.get("kind") in {"policy", "learner_request"}
                 and authorization.get("ref") == spec["acceptance_ref"], "revision authorization must match actual course authority")
        review_spec["authorization"] = copy.deepcopy(authorization)
        review_spec["action"] = spec.get("action", "targeted_practice")
        if authorization["kind"] == "policy":
            _require(_text(spec.get("policy_id")), "policy-authorized teaching needs its actual saved policy")
            review_spec["policy_id"] = spec["policy_id"]
    delta = adaptive_learning.revise(state, proposed, review_spec, base_sha256)
    course.update(curriculum_id=proposed["id"], curriculum_node_map=mapping)
    delta["append"].update(teaching_courses=[course], teaching_lessons=packets)
    delta["set_fields"]["active_teaching_course_id"] = {"before": state.get("active_teaching_course_id"), "after": course["id"]}
    _require(not validate(_candidate(state, delta["append"], delta["set_fields"])), "; ".join(validate(_candidate(state, delta["append"], delta["set_fields"]))))
    return delta


def node_review_bridge(state, spec, base_sha256):
    """Record reviewed class participation and readiness using actual evidence."""
    from learning_engine import validate
    errors = validate(state)
    _require(not errors, "; ".join(errors))
    _require(isinstance(spec, dict), "review specification must be an object")
    course = next((c for c in state.get("teaching_courses", []) if c["id"] == spec.get("course_id")), None)
    _require(course is not None and course.get("curriculum_id") == state.get("active_curriculum_id") and course.get("goal_id") == state.get("active_goal_id"), "review must bind the active teaching/native course")
    node = next((n for n in course["nodes"] if n["id"] == spec.get("node_id")), None)
    _require(node is not None, "unknown course node")
    binding = course.get("curriculum_node_map", {}).get(node["id"])
    _require(isinstance(binding, dict), "course needs its enrollment node binding")
    for key in ("id", "reviewer", "evidence_ref", "next_action", "session_id"):
        _require(_text(spec.get(key)), "review requires " + key)
    _require(spec.get("status") in {"ready", "needs_support", "deferred"}, "explicit readiness decision required")
    _require(spec.get("lesson_status") in {"partial", "paused", "completed"}, "explicit classroom activity status required")
    _require(teaching_design._number(spec.get("actual_minutes")) and spec["actual_minutes"] >= 0, "actual_minutes must be observed, not copied from the plan")
    if spec["actual_minutes"] > 0:
        _require(_text(spec.get("actual_time_ref")), "actual learning time needs a source reference")
        _require(not any(e.get("actual_time_ref") == spec["actual_time_ref"] and e.get("actual_minutes", 0) > 0 for e in state.get("education_events", [])), "this actual time interval was already counted")
    _time(spec.get("occurred_at"))
    native = next(p for p in state["curriculum_plans"] if p["id"] == course["curriculum_id"])
    native_lesson = next(l for l in native["lessons"] if l["id"] == binding["lesson_id"])
    known_activities = {a["id"] for a in native_lesson["activities"]}
    completed = spec.get("completed_activity_ids")
    _require(teaching_design._strings(completed, allow_empty=True) and len(completed) == len(set(completed)) and set(completed) <= known_activities, "review completed_activity_ids must be explicit known activity ids")
    activity_evidence = spec.get("activity_evidence")
    _require(isinstance(activity_evidence, dict) and all(a in known_activities and teaching_design._strings(refs) for a, refs in activity_evidence.items()), "per-activity original evidence required")
    _require(all(a in activity_evidence for a in completed), "each completed activity needs evidence")
    _require(teaching_design._strings(spec.get("evidence_refs")), "review needs original source evidence")
    snapshot = None
    if node["kind"] in {"teaching", "practice", "review"} and node.get("lesson_id"):
        snapshot = next((s for s in state.get("teaching_sessions", []) if s["id"] == spec.get("source_teaching_snapshot_id")), None)
        _require(snapshot is not None and snapshot.get("learner_id") == state["learner_id"], "teaching review requires an actual archived session snapshot")
        import education_platform
        packet = education_platform.resolve_session_lesson(state, snapshot["payload"])
        _require(packet["id"] == node["lesson_id"] and packet["course_id"] == course["id"] and packet["node_id"] == node["id"], "snapshot belongs to a different teaching lesson")
        _require(_time(snapshot["occurred_at"]) <= _time(spec["occurred_at"]), "review cannot precede the teaching snapshot")
        current = teaching_design.session_status(packet, snapshot["payload"])
        events = snapshot["payload"]["events"]
        responded = {e.get("activity_id") for e in events if e.get("type") in {"response", "repair"}}
        reviewed = {e.get("activity_id") for e in events if e.get("type") == "feedback"}
        activity_map = binding["activities"]
        if activity_map.get("teaching") in completed:
            _require(set(current["delivered_sections"]) == set(teaching_design.SECTIONS), "teaching delivery is incomplete")
        for category, kind in (("guided_practice", "guided"), ("independent_practice", "independent")):
            if activity_map.get(category) in completed:
                expected = {a["id"] for a in packet["activities"] if a["kind"] == kind}
                _require(expected <= responded and expected <= reviewed, category + " lacks actual responses and specific feedback")
        if spec["status"] == "ready":
            _require(current["teaching_activities_complete"], "unresolved teaching responses cannot be declared ready for dependent tasks")
    elif node["kind"] in {"assessment", "evidence_collection"}:
        assessment_id = spec.get("source_assessment_id")
        observed = [a for a in state.get("goal_assessment_attempts", []) if a.get("assessment_id") == assessment_id and a.get("goal_id") == course["goal_id"] and a.get("responses")]
        observed += [a for a in state.get("assessments", []) if a.get("id") == assessment_id and a.get("goal_id") == course["goal_id"] and (a.get("responses") or a.get("performances"))]
        _require(observed, "assessment node review needs actual submitted assessment evidence")
        _require(all(_time(native["frozen_at"]) <= _time(a["occurred_at"]) <= _time(spec["occurred_at"]) for a in observed), "assessment node must use observed work from this course period")
        if node["kind"] == "assessment":
            _require(all(a.get("kind") in {"stage", "final"} for a in observed), "a prior diagnostic cannot stand in for the module examination")
        target_attempts = [a for a in state.get("goal_assessment_attempts", []) if a.get("assessment_id") == assessment_id]
        _require(target_attempts, "a target-course checkpoint must bind an actual goal-assessment run")
        source = goal_assessment.assessment_evidence(state, assessment_id)
        plan, assessed = source["plan"], source["assessment"]
        _require(plan["goal_id"] == course["goal_id"], "checkpoint run belongs to a different goal")
        outcomes = {o["id"]: o for o in plan["outcomes"]}
        _require(set(node["outcome_ids"]) <= set(outcomes), "checkpoint plan does not cover the node outcomes")
        form_id = node.get("assessment_form_id")
        if form_id:
            _require(all(t.get("form_id") == form_id for oid in node["outcome_ids"] for t in outcomes[oid]["tasks"]), "checkpoint responses must use this node's frozen form")
        prepared = [e for e in state.get("education_events", []) if e.get("type") == "teaching_orchestration"
                    and e.get("action") == "work_result" and e.get("order", {}).get("kind") == "prepare_checkpoint_administration"
                    and e.get("order", {}).get("course_id") == course["id"] and e.get("order", {}).get("node_id") == node["id"]]
        if prepared:
            _require(any(e.get("result", {}).get("payload", {}).get("assessment_id") == assessment_id
                         and e["result"]["payload"]["assessment_plan"]["id"] == plan["id"] for e in prepared), "checkpoint review differs from the prepared node run")
        report = goal_assessment.score_attempt(plan, assessed)
        selected = [o for o in report["outcomes"] if o["id"] in node["outcome_ids"]]
        if spec["lesson_status"] == "completed" or spec["status"] == "ready":
            _require(all(not o["criterion_gap"]["unmeasured_task_ids"] for o in selected), "incomplete or unscored checkpoint evidence cannot be completed or ready")
        if spec["status"] == "ready" and node["kind"] == "assessment":
            _require(all(o["status"] == "met" for o in selected), "checkpoint target criteria are not met; record needs_support with an actual teaching action")
    if spec["lesson_status"] == "completed":
        completion = spec.get("completion_review")
        _require(isinstance(completion, dict) and completion.get("criteria_met") is True and all(_text(completion.get(k)) for k in ("reviewer", "rationale", "evidence_ref")), "completed classwork needs its explicit completion review")
    record = {key: copy.deepcopy(spec[key]) for key in ("id", "reviewer", "evidence_ref", "next_action", "status", "course_id", "node_id", "occurred_at", "actual_minutes")}
    record.update(type="node_review", learner_id=state["learner_id"], goal_id=course["goal_id"],
                  actual_time_ref=spec.get("actual_time_ref"), source_teaching_snapshot_id=spec.get("source_teaching_snapshot_id"),
                  source_assessment_id=spec.get("source_assessment_id"), bridge_kind="classroom_participation_and_readiness_only")
    lesson_event = {"id": spec["id"] + ":lesson", "session_id": spec["session_id"], "plan_id": native["id"],
                    "lesson_id": binding["lesson_id"], "occurred_at": spec["occurred_at"], "status": spec["lesson_status"],
                    "actual_minutes": spec["actual_minutes"], "completed_activity_ids": copy.deepcopy(completed),
                    "evidence_refs": copy.deepcopy(spec["evidence_refs"]), "activity_evidence": copy.deepcopy(activity_evidence),
                    "resume_activity_id": spec.get("resume_activity_id")}
    for key in ("completion_review", "material_bindings"):
        if key in spec:
            lesson_event[key] = copy.deepcopy(spec[key])
    appends = {"education_events": [record], "lesson_events": [lesson_event]}
    if spec["status"] != "deferred":
        _require(_text(spec.get("readiness_reason")), "readiness needs an explicit reason based on observed performance")
        appends["readiness_events"] = [{"id": spec["id"] + ":readiness", "learner_id": state["learner_id"],
            "goal_id": course["goal_id"], "plan_id": native["id"], "lesson_id": binding["lesson_id"],
            "occurred_at": spec["occurred_at"], "status": spec["status"], "reason": spec["readiness_reason"],
            "evidence_refs": copy.deepcopy(spec["evidence_refs"])}]
    for field, rows in appends.items():
        _require(not any(row["id"] in {r["id"] for r in state.get(field, [])} for row in rows), "review already exists; do not duplicate time or progress")
    return _delta(state, spec, base_sha256, appends, {})


def example_bundle(identity):
    """Read an explicitly fictional, fully authored enrollment specification."""
    path = Path(__file__).resolve().parents[1] / "assets/teaching-enrollment.example.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    _require(payload.get("schema") == "english-target-enrollment-examples/1", "unsupported enrollment examples")
    selected = next((e for e in payload["examples"] if e.get("id") == identity), None)
    _require(selected is not None and selected.get("fictional") is True, "unknown fictional enrollment example")
    forms = {f["id"]: f for f in selected["assessment_forms"]}
    for outcome in selected["spec"]["assessment_plan"]["outcomes"]:
        for task in outcome["tasks"]:
            _require(task["form_id"] in forms and teaching_design.definition_digest(forms[task["form_id"]]) == task["form_sha256"], "example form bytes differ from the frozen target plan")
    return copy.deepcopy(selected)


def export_example(identity, destination):
    """Create a separate fictional source/specification/forms and reviewable delta."""
    from learning_archive import raw_hash
    example = example_bundle(identity)
    state_text = json.dumps(example["state"], ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    source_hash = raw_hash(state_text.encode("utf-8"))
    delta = enroll_course(example["state"], example["spec"], source_hash)
    directory = Path(destination)
    directory.mkdir(parents=True, exist_ok=False)
    files = {"checkpoint.initial.json": state_text,
             "enrollment.spec.json": json.dumps(example["spec"], ensure_ascii=False, indent=2, allow_nan=False) + "\n",
             "assessment.forms.json": json.dumps(example["assessment_forms"], ensure_ascii=False, indent=2, allow_nan=False) + "\n",
             "enrollment.event.json": json.dumps(delta, ensure_ascii=False, indent=2, allow_nan=False) + "\n"}
    for name, content in files.items():
        with (directory / name).open("xb") as stream:
            stream.write(content.encode("utf-8"))
    return {"fictional": True, "directory": str(directory), "files": list(files), "base_checkpoint_sha256": source_hash,
            "archive_written": False, "score_created": False,
            "notice": "独立虚构演练；事件尚未提交档案。真实目标须另写标准、题面、真实作答及实际接受记录。"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("enroll", "bind-existing", "review-node"):
        p = sub.add_parser(name)
        p.add_argument("--state", required=True)
        p.add_argument("--spec", required=True)
        p.add_argument("--base-sha256", required=True)
        p.add_argument("--out", required=True)
    example = sub.add_parser("example")
    example.add_argument("identity", choices=("travel", "office", "academic"))
    example.add_argument("--out-dir", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "example":
            print(json.dumps(export_example(args.identity, args.out_dir), ensure_ascii=False))
            return 0
        from learning_archive import read_object, raw_hash
        state, raw = read_object(args.state)
        _require(raw_hash(raw) == args.base_sha256, "source bytes differ from --base-sha256")
        spec, _ = read_object(args.spec)
        operation = {"enroll": enroll_course, "bind-existing": bind_existing_course, "review-node": node_review_bridge}[args.command]
        result = operation(state, spec, args.base_sha256)
        with Path(args.out).open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        print(json.dumps({"created": args.out, "archive_written": False, "score_created": False}, ensure_ascii=False))
        return 0
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Trace goals and evidence into a course; deliver new language before practice.

This standard-library module validates AI-authored plans and substantive lesson
packets. It does not invent a syllabus from a score, grade an open response, or
write a learner archive. Session events are reviewable observations, not mastery.
"""
from __future__ import annotations

import argparse
import base64
import copy
from datetime import datetime
import hashlib
import html
import json
import math
import mimetypes
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

COURSE_SCHEMA = "english-teaching-course/1"
LESSON_SCHEMA = "english-teaching-lesson/1"
SESSION_SCHEMA = "english-teaching-session/1"
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
BUDGET_KEYS = ("teaching", "guided_practice", "independent_practice", "feedback", "review", "assessment")
SECTIONS = ("orientation", "input", "language", "explanation", "model")
DOMAINS = {"reading", "writing", "listening", "speaking", "language"}
MAX_EMBED_BYTES = 32 * 1024 * 1024
BASIS_FIELDS = ("goal_assessment_plans", "goal_assessment_attempts", "goal_assessment_reviews", "assessments", "diagnostic.blocks")


class TeachingError(ValueError):
    pass


def definition_digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _strings(value, allow_empty=False):
    return isinstance(value, list) and (allow_empty or bool(value)) and all(_text(x) for x in value)


def _id(value):
    return isinstance(value, str) and bool(ID.fullmatch(value))


def _rows(value, field, errors, nonempty=True):
    if not isinstance(value, list) or (nonempty and not value) or any(not isinstance(x, dict) for x in value):
        errors.append(f"{field} must be {'a nonempty' if nonempty else 'an'} object list")
        return []
    return value


def _unique_ids(rows, field, errors):
    seen = set()
    for row in rows:
        value = row.get("id")
        if not _id(value):
            errors.append(f"{field}: invalid id")
        elif value in seen:
            errors.append(f"{field}: duplicate id {value}")
        else:
            seen.add(value)
    return seen


def _budget(value, label, errors):
    if not isinstance(value, dict):
        errors.append(f"{label}.budget must contain six named minute budgets")
        return 0
    if set(value) != set(BUDGET_KEYS):
        errors.append(f"{label}.budget must contain exactly the six activity budgets")
    total = 0
    for key in BUDGET_KEYS:
        number = value.get(key)
        if not _number(number) or number < 0:
            errors.append(f"{label}.budget.{key} must be nonnegative minutes")
        else:
            total += number
    if total <= 0:
        errors.append(f"{label}.budget must reserve actual time")
    return total


def _material(value, label, errors):
    if not isinstance(value, dict):
        errors.append(f"{label}.materials must specify actual input requirements")
        return
    for key in ("input_type", "content_description", "source_policy", "learner_output"):
        if not _text(value.get(key)):
            errors.append(f"{label}.materials.{key} is required")
    for key in ("language_focus", "support"):
        if not _strings(value.get(key)):
            errors.append(f"{label}.materials.{key} must be a nonempty list")
    if value.get("status") not in {"planned", "ready"}:
        errors.append(f"{label}.materials.status must be planned or ready")
    lengths = [value.get("max_words"), value.get("duration_seconds")]
    if not any(_number(x) and x > 0 for x in lengths):
        errors.append(f"{label}.materials must specify text length or media duration")


def _basis_rows(state, field):
    container = state.get("diagnostic", {}) if field == "diagnostic.blocks" else state
    _field = "blocks" if field == "diagnostic.blocks" else field
    if not isinstance(container, dict):
        raise TeachingError("assessment source container must be an object")
    rows = container.get(_field, [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise TeachingError("assessment basis sources must be identified object arrays")
    ids = [r.get("event_id", r.get("id")) if field == "diagnostic.blocks" else r.get("id") for r in rows]
    if any(not _text(i) for i in ids) or len(ids) != len(set(ids)):
        raise TeachingError("assessment basis sources require unique record ids")
    return rows, ids


def make_assessment_basis(state, goal_id, captured_at):
    """Freeze actual source-array prefixes and a reproducible planning report."""
    import goal_assessment
    if not _event_time(captured_at):
        raise TeachingError("basis capture time needs a timezone")
    captured = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    prefixes = {}
    for field in BASIS_FIELDS:
        rows, ids = _basis_rows(state, field)
        for row in rows:
            at = row.get("frozen_at") if field == "goal_assessment_plans" else row.get("occurred_at")
            if not _event_time(at) or datetime.fromisoformat(at.replace("Z", "+00:00")) > captured:
                raise TeachingError("basis cannot claim future or undated evidence was available at capture")
        prefixes[field] = {"count": len(rows), "record_ids": ids, "sha256": definition_digest(rows)}
    report = goal_assessment.report_for_state(state, goal_id)
    if report.get("source") != "predeclared_goal_assessment":
        raise TeachingError("a target-course basis requires an actual target assessment plan")
    return {"schema": "english-course-assessment-basis/1", "goal_id": goal_id,
            "learner_id": state.get("learner_id"), "captured_at": captured_at,
            "assessment_id": report.get("assessment_id"), "plan_id": report.get("plan_id"),
            "source_prefixes": prefixes, "report_sha256": definition_digest(report),
            "report_snapshot": copy.deepcopy(report)}


def resolve_course_basis(course, state, *, require_current=False):
    """Recompute historical course evidence; later appended records stay later.

    Prefix binding, rather than timestamps alone, preserves what was actually
    available when the plan was designed. A later-appended old response does
    not retroactively rewrite that decision; it raises an adaptation flag.
    """
    basis = course.get("assessment_basis") if isinstance(course, dict) else None
    if not isinstance(basis, dict) or basis.get("schema") != "english-course-assessment-basis/1":
        raise TeachingError("course needs its frozen assessment basis")
    if basis.get("learner_id") != state.get("learner_id") or basis.get("goal_id") != course.get("goal_id"):
        raise TeachingError("assessment basis belongs to another learner or goal")
    prefixes = basis.get("source_prefixes")
    if not isinstance(prefixes, dict) or set(prefixes) != set(BASIS_FIELDS):
        raise TeachingError("assessment basis requires all original source prefixes")
    historical = copy.deepcopy(state)
    additions = {}
    for field in BASIS_FIELDS:
        rows, ids = _basis_rows(state, field)
        prefix = prefixes[field]
        if not isinstance(prefix, dict) or type(prefix.get("count")) is not int or not 0 <= prefix["count"] <= len(rows):
            raise TeachingError("assessment source prefix is missing or truncated")
        count = prefix["count"]
        if ids[:count] != prefix.get("record_ids") or definition_digest(rows[:count]) != prefix.get("sha256"):
            raise TeachingError("assessment source prefix differs from preserved original records")
        additions[field] = len(rows) - count
        if field == "diagnostic.blocks":
            historical.setdefault("diagnostic", {})["blocks"] = copy.deepcopy(rows[:count])
        else:
            historical[field] = copy.deepcopy(rows[:count])
    if require_current and any(additions.values()):
        raise TeachingError("new course basis must include all then-available assessment sources")
    rebuilt = make_assessment_basis(historical, course["goal_id"], basis.get("captured_at"))
    if rebuilt != basis:
        raise TeachingError("assessment report/basis cannot be reproduced from the retained source records")
    report = rebuilt["report_snapshot"]
    if report.get("plan_id") != course.get("assessment_plan_id") or report.get("plan_sha256") != course.get("assessment_plan_sha256"):
        raise TeachingError("course binds a different target plan from its assessment basis")
    return {"report": report, "new_evidence_available": any(additions.values()), "later_record_counts": additions,
            "history_preserved": True}


def validate_course(course, assessment_plan=None, assessment_report=None):
    """Return errors. An external plan/report additionally checks traceability."""
    errors = []
    if not isinstance(course, dict):
        return ["course must be an object"]
    if course.get("schema") != COURSE_SCHEMA:
        errors.append("unsupported course schema")
    for key in ("id", "goal_id", "assessment_plan_id"):
        if not _id(course.get(key)):
            errors.append(f"course.{key} must be an identifier")
    if not SHA.fullmatch(str(course.get("assessment_plan_sha256", ""))):
        errors.append("course.assessment_plan_sha256 must bind a target assessment plan")
    basis = course.get("assessment_basis")
    if not isinstance(basis, dict) or basis.get("schema") != "english-course-assessment-basis/1":
        errors.append("course.assessment_basis must preserve the actual planning report and source prefixes")
    else:
        if basis.get("goal_id") != course.get("goal_id") or basis.get("plan_id") != course.get("assessment_plan_id"):
            errors.append("course assessment basis binds a different goal or plan")
        if not _event_time(basis.get("captured_at")):
            errors.append("course assessment basis needs an actual capture time")
        elif course.get("status") == "accepted" and isinstance(course.get("acceptance"), dict) and _event_time(course["acceptance"].get("accepted_at")):
            if datetime.fromisoformat(basis["captured_at"].replace("Z", "+00:00")) > datetime.fromisoformat(course["acceptance"]["accepted_at"].replace("Z", "+00:00")):
                errors.append("course acceptance cannot predate its planning evidence")
        try:
            if not isinstance(basis.get("report_snapshot"), dict) or definition_digest(basis["report_snapshot"]) != basis.get("report_sha256"):
                errors.append("course assessment report snapshot digest mismatch")
            if assessment_report is not None and definition_digest(assessment_report) != basis.get("report_sha256"):
                errors.append("provided report differs from the course's frozen assessment basis")
        except (ValueError, TypeError):
            errors.append("course assessment report must be finite JSON")
        if assessment_report is None and isinstance(basis.get("report_snapshot"), dict):
            # Structural callers still check needs against the bound report.
            # State-level callers must resolve its original source prefixes too.
            assessment_report = basis["report_snapshot"]
    if course.get("status") not in {"draft", "accepted"}:
        errors.append("course.status must be draft or accepted")
    if course.get("status") == "accepted":
        acceptance = course.get("acceptance")
        if not isinstance(acceptance, dict) or not _text(acceptance.get("evidence_ref")) or not _event_time(acceptance.get("accepted_at")):
            errors.append("accepted course requires actual acceptance evidence and time")
    if "curriculum_id" in course and not _id(course["curriculum_id"]):
        errors.append("curriculum_id must be an existing curriculum identifier")
    for key in ("title", "goal_statement", "design_rationale"):
        if not _text(course.get(key)):
            errors.append(f"course.{key} is required")
    outcomes = _rows(course.get("outcomes"), "outcomes", errors)
    outcome_ids = _unique_ids(outcomes, "outcomes", errors)
    for outcome in outcomes:
        if outcome.get("domain") not in DOMAINS or not _text(outcome.get("title")):
            errors.append("each outcome needs a domain and observable title")
    needs = _rows(course.get("learning_needs"), "learning_needs", errors, nonempty=False)
    need_ids = _unique_ids(needs, "learning_needs", errors)
    need_map = {row["id"]: row for row in needs if _id(row.get("id"))}
    for need in needs:
        if not _id(need.get("outcome_id")) or need.get("outcome_id") not in outcome_ids:
            errors.append(f"need {need.get('id')} points to an unknown outcome")
        if need.get("status") not in {"gap", "unmeasured", "ready"}:
            errors.append(f"need {need.get('id')} has an unknown evidence status")
        if not _text(need.get("description")) or not _strings(need.get("teaching_focus")):
            errors.append(f"need {need.get('id')} needs a reason and teaching focus")
        if not _strings(need.get("evidence_refs"), allow_empty=need.get("status") == "unmeasured"):
            errors.append(f"need {need.get('id')} needs evidence; unknown is not a measured deficit")
    exemptions = _rows(course.get("exemptions", []), "exemptions", errors, nonempty=False)
    exempt_ids = set()
    for row in exemptions:
        oid = row.get("outcome_id")
        if not _id(oid) or oid not in outcome_ids or oid in exempt_ids:
            errors.append("exemption has an unknown or duplicate outcome")
        else:
            exempt_ids.add(oid)
        if not _strings(row.get("evidence_refs")) or not _text(row.get("reason")):
            errors.append("an exemption needs compatible evidence and an explicit reason")
    nodes = _rows(course.get("nodes"), "nodes", errors)
    node_ids = _unique_ids(nodes, "nodes", errors)
    graph, learned, checked, mapped_needs = {}, set(), set(), set()
    total = 0
    for node in nodes:
        label = f"node {node.get('id')}"
        kind = node.get("kind")
        if kind not in {"teaching", "practice", "review", "assessment", "evidence_collection"}:
            errors.append(f"{label} has an unknown kind")
        if not _text(node.get("title")):
            errors.append(f"{label}.title is required")
        ids = node.get("outcome_ids")
        if not _strings(ids) or any(x not in outcome_ids for x in (ids if isinstance(ids, list) else [])):
            errors.append(f"{label} must map to known outcomes")
            ids = []
        refs = node.get("need_ids")
        if not _strings(refs, allow_empty=True) or any(x not in need_ids for x in (refs if isinstance(refs, list) else [])):
            errors.append(f"{label} must map to known learning needs")
            refs = []
        mapped_needs.update(refs)
        if any(need_map[ref].get("outcome_id") not in ids for ref in refs):
            errors.append(f"{label} maps a need to an unrelated outcome")
        deps = node.get("prerequisites")
        if not _strings(deps, allow_empty=True) or any(x not in node_ids or x == node.get("id") for x in (deps if isinstance(deps, list) else [])):
            errors.append(f"{label} has an unknown or self prerequisite")
            deps = []
        if _id(node.get("id")):
            graph[node["id"]] = deps
        if node.get("not_before") is not None and not _event_time(node["not_before"]):
            errors.append(f"{label}.not_before needs a timestamp with timezone")
        condition = node.get("release_condition")
        if condition is not None and (not isinstance(condition, dict) or condition.get("after_node_id") not in deps
                or not _number(condition.get("min_elapsed_hours")) or condition["min_elapsed_hours"] <= 0):
            errors.append(f"{label}.release_condition needs a prerequisite and positive elapsed hours")
        total += _budget(node.get("budget"), label, errors)
        budget = node.get("budget") if isinstance(node.get("budget"), dict) else {}
        _material(node.get("materials"), label, errors)
        if kind == "teaching":
            learned.update(ids)
            if not all(_number(budget.get(k)) and budget[k] > 0 for k in ("teaching", "guided_practice", "feedback")):
                errors.append(f"{label} must budget teaching, guided practice, and feedback")
            if not _id(node.get("lesson_id")):
                errors.append(f"{label} must identify its lesson packet")
        if kind in {"review", "practice"}:
            learned.update(ids)
            if not _strings(node.get("prior_learning_refs")):
                errors.append(f"{label} needs prior teaching/evidence references; new content needs teaching first")
        if kind in {"assessment", "evidence_collection"}:
            checked.update(ids)
            spec = node.get("assessment_spec")
            if not isinstance(spec, dict):
                errors.append(f"{label} needs a separate assessment specification")
            else:
                if spec.get("kind", "stage") not in {"stage", "final", "retention", "diagnostic"}:
                    errors.append(f"{label}.assessment_spec.kind is invalid")
                for key in ("task_description", "conditions", "scoring_criteria", "form_policy"):
                    if not _text(spec.get(key)):
                        errors.append(f"{label}.assessment_spec.{key} is required")
                minutes = spec.get("minimum_response_minutes")
                if not _number(minutes) or minutes <= 0:
                    errors.append(f"{label} needs a positive minimum response time")
                elif not _number(budget.get("assessment")) or budget["assessment"] < minutes:
                    errors.append(f"{label} cannot fit its response time into the assessment budget")
                if not isinstance(spec.get("task_count"), int) or isinstance(spec.get("task_count"), bool) or spec["task_count"] <= 0:
                    errors.append(f"{label}.assessment_spec.task_count must be a positive integer")
    for oid in sorted(outcome_ids - learned - exempt_ids):
        errors.append(f"outcome {oid} has no teaching/review route or evidence-based exemption")
    for oid in sorted(outcome_ids - checked):
        errors.append(f"outcome {oid} has no assessment route")
    for nid in sorted(need_ids - mapped_needs):
        errors.append(f"learning need {nid} has no scheduled action")
    for need in needs:
        linked = [n for n in nodes if isinstance(n.get("need_ids"), list) and need.get("id") in n["need_ids"]]
        if need.get("status") == "gap" and not any(n.get("kind") in {"teaching", "practice", "review"} for n in linked):
            errors.append(f"measured gap {need.get('id')} needs actual teaching or supported practice, not only another test")
        if need.get("status") == "unmeasured" and not any(n.get("kind") in {"assessment", "evidence_collection"} for n in linked):
            errors.append(f"unmeasured need {need.get('id')} needs a scheduled evidence collection route")
    visited, pending = set(), set()
    def visit(node_id):
        if node_id in pending:
            return False
        if node_id in visited:
            return True
        pending.add(node_id)
        if any(not visit(dep) for dep in graph.get(node_id, [])):
            return False
        pending.remove(node_id)
        visited.add(node_id)
        return True
    if any(not visit(nid) for nid in graph):
        errors.append("course prerequisites contain a cycle")
    for node in nodes:
        if node.get("kind") != "assessment":
            continue
        ancestors, todo = set(), list(graph.get(node.get("id"), [])) if _id(node.get("id")) else []
        while todo:
            nid = todo.pop()
            if nid not in ancestors:
                ancestors.add(nid)
                todo.extend(graph.get(nid, []))
        prior_outcomes = {oid for n in nodes if _id(n.get("id")) and n.get("id") in ancestors and n.get("kind") in {"teaching", "practice", "review"}
                          for oid in (n.get("outcome_ids", []) if isinstance(n.get("outcome_ids"), list) else []) if isinstance(oid, str)}
        ids = node.get("outcome_ids", [])
        if isinstance(ids, list) and any(oid not in prior_outcomes and oid not in exempt_ids for oid in ids if isinstance(oid, str)):
            errors.append(f"assessment {node.get('id')} must follow relevant teaching; use evidence_collection for an explicit diagnostic")
    declared = course.get("planned_minutes")
    if not _number(declared) or not math.isclose(declared, total, rel_tol=0, abs_tol=1e-8):
        errors.append(f"planned_minutes must equal all teaching, practice, feedback, review and assessment: {total:g}")
    limit = course.get("accepted_budget_limit_minutes")
    if limit is not None and (not _number(limit) or limit <= 0 or total > limit):
        errors.append("course exceeds its accepted budget; provide a concrete scope/time decision")
    if assessment_plan is not None:
        if not isinstance(assessment_plan, dict):
            errors.append("assessment_plan must be an object")
        else:
            if assessment_plan.get("id") != course.get("assessment_plan_id") or assessment_plan.get("goal_id") != course.get("goal_id"):
                errors.append("course does not bind the supplied target plan/goal")
            if assessment_plan.get("definition_sha256") != course.get("assessment_plan_sha256"):
                errors.append("target assessment plan digest changed; create/review a new course version")
            try:
                if definition_digest({k: v for k, v in assessment_plan.items() if k != "definition_sha256"}) != assessment_plan.get("definition_sha256"):
                    errors.append("supplied target plan content differs from its sealed digest")
            except (ValueError, TypeError):
                errors.append("supplied target plan is not finite JSON")
            if course.get("learner_id") is not None and course.get("learner_id") != assessment_plan.get("learner_id"):
                errors.append("course and assessment plan belong to different learners")
            plan_outcomes = assessment_plan.get("outcomes", [])
            if isinstance(plan_outcomes, list):
                plan_ids = {x.get("id") for x in plan_outcomes if isinstance(x, dict)}
                if plan_ids != outcome_ids:
                    errors.append("course outcome coverage differs from the target plan")
                pd = {x.get("id"): x.get("domain") for x in plan_outcomes if isinstance(x, dict)}
                if any(pd.get(x.get("id")) != x.get("domain") for x in outcomes):
                    errors.append("course domains differ from the target plan")
    if assessment_report is not None:
        if not isinstance(assessment_report, dict):
            errors.append("assessment_report must be an object")
        else:
            if assessment_report.get("plan_id") != course.get("assessment_plan_id") or assessment_report.get("goal_id") != course.get("goal_id"):
                errors.append("baseline report belongs to a different goal/assessment plan")
            if assessment_report.get("plan_sha256") != course.get("assessment_plan_sha256"):
                errors.append("baseline report belongs to a different target plan definition")
            report_rows = assessment_report.get("outcomes", [])
            if isinstance(report_rows, list):
                for row in report_rows:
                    if not isinstance(row, dict):
                        continue
                    oid, status = row.get("id"), row.get("status")
                    matches = [n for n in needs if n.get("outcome_id") == oid]
                    if status in {"needs_teaching", "partial", "unmeasured"} and not matches:
                        errors.append(f"report outcome {oid} has no documented learning/evidence need")
                    if status == "unmeasured" and any(n.get("status") == "gap" for n in matches):
                        errors.append(f"unmeasured outcome {oid} cannot be represented as proven inability")
                    if status in {"needs_teaching", "partial"} and any(n.get("status") == "ready" for n in matches):
                        errors.append(f"outcome {oid} is not ready on the supplied evidence")
                    evidence_refs = row.get("evidence_refs", [])
                    if isinstance(evidence_refs, list):
                        for need in matches:
                            refs = need.get("evidence_refs", [])
                            if isinstance(refs, list) and any(ref not in evidence_refs for ref in refs):
                                errors.append(f"need {need.get('id')} cites evidence absent from the supplied outcome report")
                    if oid in exempt_ids and status != "met":
                        errors.append(f"outcome {oid} cannot be exempted on the supplied result")
    return errors


def course_summary(course, assessment_plan=None, assessment_report=None):
    errors = validate_course(course, assessment_plan, assessment_report)
    if errors:
        raise TeachingError("; ".join(errors))
    coverage = []
    for outcome in course["outcomes"]:
        rows = [n for n in course["nodes"] if outcome["id"] in n["outcome_ids"]]
        coverage.append({"outcome_id": outcome["id"], "title": outcome["title"],
                         "teaching_nodes": [n["id"] for n in rows if n["kind"] in {"teaching", "practice", "review"}],
                         "assessment_nodes": [n["id"] for n in rows if n["kind"] in {"assessment", "evidence_collection"}],
                         "need_ids": [n["id"] for n in course["learning_needs"] if n["outcome_id"] == outcome["id"]]})
    return {"course_id": course["id"], "goal_id": course["goal_id"],
            "definition_sha256": definition_digest(course), "planned_minutes": course["planned_minutes"],
            "budget_by_activity": {key: sum(n["budget"][key] for n in course["nodes"]) for key in BUDGET_KEYS},
            "target_binding_checked": assessment_plan is not None,
            "baseline_trace_checked": assessment_report is not None,
            "coverage": coverage, "readiness_requires_observation": True,
            "next_action": "prepare_and_deliver_first_uncompleted_teaching_section"}


def _validate_media(media, errors):
    rows = _rows(media, "media", errors, nonempty=False)
    _unique_ids(rows, "media", errors)
    for item in rows:
        label = f"media {item.get('id')}"
        if item.get("kind") not in {"audio", "video"}:
            errors.append(f"{label} must be audio or video")
        if not _number(item.get("duration_seconds")) or item["duration_seconds"] <= 0:
            errors.append(f"{label} needs a duration")
        if not _text(item.get("transcript")):
            errors.append(f"{label} needs its teaching transcript/captions")
        source = item.get("source")
        if not isinstance(source, dict):
            errors.append(f"{label} needs a source")
            continue
        if source.get("rights") not in {"original", "permission", "public_domain", "open_license", "link_only"} or not _text(source.get("attribution")):
            errors.append(f"{label} needs rights and attribution")
        if source.get("kind") == "local":
            path = source.get("path")
            if not _text(path) or Path(path).is_absolute() or ".." in Path(path).parts or "\\" in path:
                errors.append(f"{label} local path must stay within its media directory")
            if not SHA.fullmatch(str(item.get("sha256", ""))):
                errors.append(f"{label} local bytes need a SHA-256")
            if source.get("rights") == "link_only":
                errors.append(f"{label} link-only rights cannot embed local bytes")
        elif source.get("kind") == "https":
            value = source.get("url")
            try:
                parsed = urlsplit(value) if isinstance(value, str) else None
                if not parsed or parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password or any(c.isspace() for c in value):
                    raise ValueError()
            except ValueError:
                errors.append(f"{label} must use an ordinary HTTPS URL")
        else:
            errors.append(f"{label} source must be local or https")
    return rows


def validate_lesson(lesson):
    errors = []
    if not isinstance(lesson, dict):
        return ["lesson must be an object"]
    if lesson.get("schema") != LESSON_SCHEMA or lesson.get("purpose") != "teaching":
        errors.append("lesson must use the teaching schema and purpose; exams use sealed forms")
    for key in ("id", "course_id", "goal_id", "node_id"):
        if not _id(lesson.get(key)):
            errors.append(f"lesson.{key} must be an identifier")
    for key in ("title", "objective", "why_this_lesson", "explanation", "review_prompt"):
        if not _text(lesson.get(key)):
            errors.append(f"lesson.{key} must contain substantive teaching content")
    if not _strings(lesson.get("outcome_ids")):
        errors.append("lesson must identify its target outcomes")
    source = lesson.get("input")
    if not isinstance(source, dict) or not _text(source.get("content")) or not _text(source.get("source_note")):
        errors.append("lesson.input needs actual content and an accurate source note")
    points = _rows(lesson.get("language_points"), "language_points", errors)
    for row in points:
        for key in ("form", "meaning", "example", "usage_note"):
            if not _text(row.get(key)):
                errors.append(f"language point must explain {key}")
    model = lesson.get("worked_model")
    if not isinstance(model, dict) or not _text(model.get("answer")) or not _strings(model.get("reasoning_steps")):
        errors.append("worked_model needs a complete answer and a visible reasoning process")
    activities = _rows(lesson.get("activities"), "activities", errors)
    ids = _unique_ids(activities, "activities", errors)
    modes = [row.get("kind") for row in activities]
    if not modes or modes[0] != "guided" or "independent" not in modes:
        errors.append("teaching needs guided practice before an independent transfer activity")
    independent_seen = False
    for row in activities:
        if row.get("kind") not in {"guided", "independent"}:
            errors.append("activity kind must be guided or independent")
        if row.get("kind") == "independent":
            independent_seen = True
        elif independent_seen:
            errors.append("a new guided block after transfer needs a new lesson/repair packet")
        for key in ("prompt", "acceptable_answer", "rationale", "repair_prompt"):
            if not _text(row.get(key)):
                errors.append(f"activity {row.get('id')} needs {key}")
        if row.get("kind") == "guided" and not _text(row.get("support")):
            errors.append("guided practice needs concrete support")
        if row.get("kind") == "independent" and row.get("support"):
            errors.append("independent transfer cannot include an answer scaffold")
        if not _strings(row.get("success_checks")):
            errors.append("each activity needs observable success checks")
    media = _validate_media(lesson.get("media", []), errors)
    for row in media:
        refs = row.get("required_for", [])
        if not _strings(refs, allow_empty=True) or any(x not in ids for x in (refs if isinstance(refs, list) else [])):
            errors.append("media.required_for must reference activities in this lesson")
    return errors


def _checked_lesson(lesson):
    errors = validate_lesson(lesson)
    if errors:
        raise TeachingError("; ".join(errors))


def start_session(lesson, learner_id):
    _checked_lesson(lesson)
    if not _id(learner_id):
        raise TeachingError("learner_id must be an identifier")
    return {"schema": SESSION_SCHEMA, "learner_id": learner_id, "lesson_id": lesson["id"],
            "lesson_sha256": definition_digest(lesson), "events": []}


def _event_time(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except ValueError:
        return False


def _reduce(lesson, events):
    delivered, media_played, finished = set(), set(), []
    current = None
    phase = None
    feedback = None
    explanation_only = False
    response = None
    activity_map = {a["id"]: a for a in lesson["activities"]}
    for event in events:
        kind = event.get("type")
        if kind == "delivered":
            if event.get("section") not in SECTIONS:
                raise TeachingError("unknown teaching section")
            delivered.add(event["section"])
        elif kind == "media_played":
            if event.get("media_id") not in {m["id"] for m in lesson.get("media", [])}:
                raise TeachingError("unknown media id")
            if event.get("audibility_confirmed") is not True:
                raise TeachingError("media playback needs learner audibility confirmation")
            media_played.add(event["media_id"])
        elif kind == "show_practice":
            if set(SECTIONS) - delivered:
                raise TeachingError("teach_first: input, language explanation and worked model must be delivered before practice")
            if current is not None:
                raise TeachingError("feedback_and_repair_first: the current response remains unresolved")
            expected = lesson["activities"][len(finished)]["id"] if len(finished) < len(lesson["activities"]) else None
            if event.get("activity_id") != expected or expected is None:
                raise TeachingError("practice must follow the planned supported-to-independent order")
            needed_media = {m["id"] for m in lesson.get("media", []) if expected in m.get("required_for", [])}
            if needed_media - media_played:
                raise TeachingError("required audio/video is not confirmed available; do not substitute text as listening")
            current, phase, response = expected, "shown", None
        elif kind in {"response", "repair"}:
            if event.get("activity_id") != current or (kind == "response" and phase != "shown") or (kind == "repair" and phase != "needs_repair"):
                raise TeachingError("response/repair does not match the current activity phase")
            if not _text(event.get("text")) and not _text(event.get("audio_ref")) and event.get("unable_to_respond") is not True:
                raise TeachingError("preserve an actual response or explicit inability to respond")
            response = {k: event[k] for k in ("text", "audio_ref", "unable_to_respond") if k in event}
            phase = "answered" if kind == "response" else "repair_answered"
        elif kind == "feedback":
            if event.get("activity_id") != current or phase not in {"answered", "repair_answered"}:
                raise TeachingError("feedback must refer to an actual unreviewed response")
            for field in ("reviewer", "specific_observation", "acceptable_answer", "explanation", "next_action"):
                if not _text(event.get(field)):
                    raise TeachingError(f"feedback needs {field}, not only a score")
            if event.get("verdict") not in {"correct", "partial", "incorrect", "needs_review"} or not isinstance(event.get("needs_repair"), bool):
                raise TeachingError("feedback needs a verdict and a repair decision")
            if event.get("verdict") != "correct" and event.get("needs_repair") is False:
                raise TeachingError("unresolved or incorrect answers need support/repair before new practice")
            feedback = copy.deepcopy(event)
            if event["needs_repair"]:
                phase = "needs_repair"
            else:
                finished.append(current)
                current, phase = None, None
        elif kind == "explanation_only":
            if not _text(event.get("learner_request")):
                raise TeachingError("explanation-only mode needs the learner's request")
            explanation_only = True
        elif kind == "resume_practice":
            if not _text(event.get("learner_request")):
                raise TeachingError("resuming practice needs an actual learner request/availability")
            explanation_only = False
        else:
            raise TeachingError(f"unsupported teaching event: {kind}")
        if explanation_only and kind in {"show_practice", "response", "repair"}:
            raise TeachingError("respect explanation-only request; resume practice explicitly")
    if explanation_only:
        next_action = "explain_and_save_breakpoint"
    elif set(SECTIONS) - delivered:
        next_action = "deliver_" + next(s for s in SECTIONS if s not in delivered)
    elif current is not None:
        next_action = {"shown": "await_response", "answered": "give_specific_feedback",
                       "needs_repair": "explain_then_offer_repair", "repair_answered": "review_repair"}[phase]
    elif len(finished) < len(lesson["activities"]):
        next_action = "show_" + lesson["activities"][len(finished)]["id"]
    else:
        next_action = "summarize_and_schedule_later_transfer_check"
    return {"lesson_id": lesson["id"], "delivered_sections": [s for s in SECTIONS if s in delivered],
            "completed_activity_ids": finished, "current_activity_id": current, "current_phase": phase,
            "last_response": response, "last_feedback": feedback, "next_action": next_action,
            "explanation_only": explanation_only,
            "teaching_activities_complete": len(finished) == len(lesson["activities"]),
            "mastery_inferred": False, "assessment_score_created": False,
            "evidence_status": "classroom_observation_requires_archive_review"}


def session_status(lesson, session):
    _checked_lesson(lesson)
    if not isinstance(session, dict) or session.get("schema") != SESSION_SCHEMA:
        raise TeachingError("invalid teaching session")
    if session.get("lesson_id") != lesson["id"] or session.get("lesson_sha256") != definition_digest(lesson):
        raise TeachingError("lesson content changed; retain the original packet and explicitly migrate the session")
    if not _id(session.get("learner_id")) or not isinstance(session.get("events"), list):
        raise TeachingError("session needs a learner identity and append-only events")
    ids, previous_time = set(), None
    for event in session["events"]:
        if not isinstance(event, dict) or not _id(event.get("id")) or not _event_time(event.get("at")):
            raise TeachingError("each event needs an id and timezone-aware timestamp")
        if event["id"] in ids:
            raise TeachingError("duplicate event id in session")
        ids.add(event["id"])
        event_time = datetime.fromisoformat(event["at"].replace("Z", "+00:00"))
        if previous_time is not None and event_time < previous_time:
            raise TeachingError("teaching event times must follow their append order")
        previous_time = event_time
    return _reduce(lesson, session["events"])


def apply_event(lesson, session, event):
    session_status(lesson, session)
    if not isinstance(event, dict):
        raise TeachingError("event must be an object")
    for old in session["events"]:
        if old["id"] == event.get("id"):
            if old == event:
                return copy.deepcopy(session)
            raise TeachingError("conflicting duplicate event id")
    result = copy.deepcopy(session)
    result["events"].append(copy.deepcopy(event))
    session_status(lesson, result)
    return result


def teaching_content_digest(lesson):
    """Exclude identity bindings only; all actual teaching/feedback stays bound."""
    _checked_lesson(lesson)
    binding_fields = {"id", "course_id", "goal_id", "node_id", "outcome_ids", "continuation_of"}
    return definition_digest({key: value for key, value in lesson.items() if key not in binding_fields})


def carry_session(source_lesson, target_lesson, session, review):
    """Continue identical teaching under a revised goal, preserving source events.

    This copies a continuation view with explicit provenance. It never copies a
    target score, readiness decision, or formal achievement into the new goal.
    The caller must retain the source snapshot in the learner's archive.
    """
    session_status(source_lesson, session)
    _checked_lesson(target_lesson)
    source_hash = definition_digest(source_lesson)
    target_hash = definition_digest(target_lesson)
    content_hash = teaching_content_digest(source_lesson)
    if teaching_content_digest(target_lesson) != content_hash:
        raise TeachingError("teaching content changed; review activities individually instead of carrying the entire session")
    if not isinstance(review, dict) or review.get("decision") != "compatible_teaching_content":
        raise TeachingError("carry requires an explicit compatibility review")
    for key in ("id", "reviewer", "reason"):
        if not _text(review.get(key)):
            raise TeachingError(f"carry review requires {key}")
    if not _event_time(review.get("reviewed_at")) or not _strings(review.get("evidence_refs")):
        raise TeachingError("carry review requires its actual time and supporting evidence")
    reviewed_at = datetime.fromisoformat(review["reviewed_at"].replace("Z", "+00:00"))
    if any(datetime.fromisoformat(row["at"].replace("Z", "+00:00")) > reviewed_at for row in session["events"]):
        raise TeachingError("carry review cannot predate the teaching events it reviews")
    if review.get("source_lesson_sha256") != source_hash or review.get("target_lesson_sha256") != target_hash:
        raise TeachingError("carry review must bind both exact lesson definitions")
    if source_lesson["id"] == target_lesson["id"]:
        raise TeachingError("revised course continuation requires a distinct target lesson id")
    result = copy.deepcopy(session)
    result.update(lesson_id=target_lesson["id"], lesson_sha256=target_hash,
                  carry_forward={"kind": "instruction_continuation_only",
                                 "source_lesson_id": source_lesson["id"],
                                 "source_lesson_sha256": source_hash,
                                 "source_session_sha256": definition_digest(session),
                                 "teaching_content_sha256": content_hash,
                                 "review": copy.deepcopy(review),
                                 "original_event_times_preserved": True,
                                 "target_achievement_transferred": False})
    session_status(target_lesson, result)
    return result


def _embed_media(item, media_root):
    source = item["source"]
    if source["kind"] == "https":
        return source["url"]
    if media_root is None:
        raise TeachingError("local media requires --media-root")
    root = Path(media_root).resolve()
    path = (root / source["path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise TeachingError("media path is missing or escapes media-root")
    data = path.read_bytes()
    if len(data) > MAX_EMBED_BYTES or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise TeachingError("media exceeds size limit or differs from recorded bytes")
    mime = mimetypes.guess_type(path.name)[0]
    if not mime or not mime.startswith(item["kind"] + "/"):
        raise TeachingError("media file extension does not match declared audio/video kind")
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def render_lesson(lesson, media_root=None, learner_id=None):
    """Return a portable teach-first worksheet; local observations are ungraded."""
    _checked_lesson(lesson)
    if learner_id is not None and not _id(learner_id):
        raise TeachingError("learner_id must be an identifier")
    payload = copy.deepcopy(lesson)
    for item in payload.get("media", []):
        item["render_src"] = _embed_media(item, media_root)
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = _HTML.replace("__TITLE__", html.escape(lesson["title"])).replace("__DIGEST__", definition_digest(lesson))
    return template.replace("__LESSON_JSON__", data).replace("__LEARNER_JSON__", json.dumps(learner_id))


_HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title>
<style>:root{color-scheme:light;--ink:#16263a;--muted:#536779;--blue:#2057aa;--soft:#edf3fc;--border:#ccd8e8}*{box-sizing:border-box}body{margin:0;background:#f6f8fc;color:var(--ink);font:17px/1.7 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:28px 22px 70px}header{padding:24px;background:#153758;color:white;border-radius:18px}h1{font-size:1.8rem;line-height:1.25}h2{font-size:1.35rem}section{margin:24px 0;padding:23px;background:white;border:1px solid var(--border);border-radius:14px}p{white-space:pre-wrap}small,.muted{color:var(--muted)}header small{color:#d7e7fb}.badge{display:inline-block;padding:4px 10px;background:var(--soft);border-radius:10px;color:var(--blue)}.card{padding:15px;margin:12px 0;background:var(--soft);border-radius:10px}.answer{border-left:4px solid #287c60;background:#eff8f2;padding:16px}.answer[hidden],section[hidden]{display:none}button{font:inherit;cursor:pointer;padding:9px 15px;margin:7px 7px 7px 0;border-radius:9px;border:1px solid var(--blue);color:var(--blue);background:white}button.primary{background:var(--blue);color:white}button:disabled{opacity:.5;cursor:not-allowed}textarea{display:block;width:100%;min-height:110px;font:inherit;padding:10px;border:1px solid var(--border);border-radius:8px}audio,video{display:block;max-width:100%;width:100%;margin:15px 0}a{color:var(--blue)}.notice{border-left:4px solid #bc8424;padding:12px 16px;background:#fff7e8}.controls{position:sticky;bottom:0;padding:10px;background:#f6f8fcf5;border-top:1px solid var(--border)}@media print{.controls,button,textarea{display:none}section[hidden],.answer[hidden]{display:block}body{background:white}section{break-inside:avoid}}</style></head>
<body><main><header><small>学习课 · 先讲解与示范，再练习</small><h1>__TITLE__</h1><p id="objective"></p></header>
<p class="notice">这是一份教学课件。阅读讲解、看示范和自我对照都不会自动记为“已经掌握”。实名绑定课件可在本机保存草稿；匿名课件仅保留本页状态。导出后由教师核对原答与反馈，再归档。</p>
<section id="teaching"><span class="badge">第一步 · 学</span><h2>这节课解决什么</h2><p id="why"></p><h2>先理解材料</h2><p id="input"></p><small id="source"></small><div id="media"></div><h2>本课要用的词语与表达</h2><div id="language"></div><h2>教师讲解</h2><p id="explanation"></p><h2>完整示范</h2><p class="answer" id="model"></p><ol id="reasoning"></ol><button class="primary" id="begin">已阅读讲解，进入有提示练习</button><button id="explainOnly">今天只看讲解，保存到这里</button><p id="teachingStatus" role="status"></p></section>
<section id="practice" hidden><span class="badge" id="practiceKind"></span><h2 id="practiceTitle"></h2><p id="prompt"></p><p class="card" id="support"></p><label for="response">保留你的原答（不自动判分）</label><textarea id="response"></textarea><button id="saveAnswer" class="primary">保存原答并看精讲</button><button id="showOnly">暂不作答，先看完整解释</button><div class="answer" id="feedback" hidden><h3>一个可接受的完整回答</h3><p id="acceptable"></p><h3>为什么这样回答</h3><p id="rationale"></p><ul id="checks"></ul><h3>修正与再用一次</h3><p id="repairPrompt"></p><label for="repair">写下修正版；仍有疑问时选择“请求继续解释”</label><textarea id="repair"></textarea><p class="muted">示例用于自我对照。开放表达可能有其他正确答案；教师需要依据你的实际回答判断，不因文字不同直接判错。</p><button id="saveRepair">保存修正草稿</button><button id="askExplain">请求继续解释，暂停新题</button></div><button id="next" disabled>保存断点并查看下一项</button><p id="practiceStatus" role="status"></p></section>
<section id="wrap" hidden><h2>回顾与下次安排</h2><p id="review"></p><p>本次完成的是教学活动草稿。需要教师核对具体表现；以后的新情境与保持检查另行安排，不能把刚看过的示范算作独立验收。</p></section>
<div class="controls"><button id="export">导出本次学习记录</button><span id="saveStatus" class="muted" role="status"></span></div></main>
<script type="application/json" id="lessonData">__LESSON_JSON__</script><script>
'use strict';
const lesson=JSON.parse(document.getElementById('lessonData').textContent),digest='__DIGEST__',learnerId=__LEARNER_JSON__,key=learnerId?'els-teaching:'+learnerId+':'+digest:null,$=id=>document.getElementById(id);
let state={schema:'english-teaching-observations/1',learner_id:learnerId,course_id:lesson.course_id,goal_id:lesson.goal_id,lesson_id:lesson.id,lesson_sha256:digest,index:0,teaching_viewed:false,explanation_only:false,answers:{},repairs:{},media_confirmed:{},media_started:{},events:[],ungraded:true,pending_teacher_review:true};
if(key){try{const old=JSON.parse(localStorage.getItem(key)||'null');if(old&&old.schema==='english-teaching-observations/1'&&old.learner_id===learnerId&&old.course_id===lesson.course_id&&old.goal_id===lesson.goal_id&&old.lesson_sha256===digest&&Array.isArray(old.events)&&old.answers&&typeof old.answers==='object'&&old.repairs&&typeof old.repairs==='object'&&Number.isInteger(old.index)&&old.index>=0&&old.index<=lesson.activities.length)state=old}catch(e){}}
state.media_confirmed=state.media_confirmed||{};state.media_started=state.media_started||{};
function note(type,details={}){state.events.push({id:'browser-'+Date.now()+'-'+state.events.length,at:new Date().toISOString(),type,...details});save()}
function save(){if(!key){$('saveStatus').textContent='匿名草稿仅在本页；关闭前请导出';return}try{localStorage.setItem(key,JSON.stringify(state));$('saveStatus').textContent='草稿已保存在这台设备；尚未归档'}catch(e){$('saveStatus').textContent='本机保存不可用，请导出草稿'}}
function text(id,value){$(id).textContent=value}
text('objective',lesson.objective);text('why',lesson.why_this_lesson);text('input',lesson.input.content);text('source',lesson.input.source_note);text('explanation',lesson.explanation);text('model',lesson.worked_model.answer);text('review',lesson.review_prompt);
lesson.language_points.forEach(x=>{const card=document.createElement('div');card.className='card';const strong=document.createElement('strong');strong.textContent=x.form+' — '+x.meaning;card.append(strong);for(const s of[x.example,x.usage_note]){const p=document.createElement('p');p.textContent=s;card.append(p)}$('language').append(card)});
lesson.worked_model.reasoning_steps.forEach(s=>{const li=document.createElement('li');li.textContent=s;$('reasoning').append(li)});
(lesson.media||[]).forEach(x=>{const box=document.createElement('div'),label=document.createElement('p'),confirm=document.createElement('button');label.textContent=x.source.attribution;box.append(label);confirm.textContent=state.media_confirmed[x.id]?'已确认能够听到':'我已听到这段声音示范';confirm.disabled=!state.media_started[x.id]&&x.source.rights!=='link_only';if(x.source.rights==='link_only'){const link=document.createElement('a');link.href=x.render_src;link.target='_blank';link.rel='noopener noreferrer';link.textContent='打开授权来源的教学媒体';box.append(link)}else{const media=document.createElement(x.kind);media.controls=true;media.preload='metadata';media.src=x.render_src;media.addEventListener('play',()=>{state.media_started[x.id]=true;confirm.disabled=false;note('media_play_started',{media_id:x.id,not_proof_of_hearing:true})});box.append(media)}confirm.onclick=()=>{state.media_confirmed[x.id]=true;confirm.textContent='已确认能够听到';note('learner_audibility_confirmation',{media_id:x.id,not_proficiency_evidence:true});showActivity()};box.append(confirm);const details=document.createElement('details'),summary=document.createElement('summary');summary.textContent='查看教学文本 / 字幕';details.append(summary);const transcript=document.createElement('p');transcript.textContent=x.transcript;details.append(transcript);box.append(details);$('media').append(box)});
function showFeedback(){const a=lesson.activities[state.index];$('feedback').hidden=false;text('acceptable',a.acceptable_answer);text('rationale',a.rationale);text('repairPrompt',a.repair_prompt);$('checks').replaceChildren();a.success_checks.forEach(s=>{const li=document.createElement('li');li.textContent=s;$('checks').append(li)});$('repair').value=state.repairs[a.id]||'';$('next').disabled=!state.repairs[a.id]}
function showActivity(){if(!state.teaching_viewed||state.explanation_only){$('practice').hidden=true;return}if(state.index>=lesson.activities.length){$('practice').hidden=true;$('wrap').hidden=false;return}const a=lesson.activities[state.index],missing=(lesson.media||[]).filter(m=>(m.required_for||[]).includes(a.id)&&!state.media_confirmed[m.id]);if(missing.length){$('practice').hidden=true;text('teachingStatus','下一项需要声音示范。请先播放本课媒体并确认能够听到；设备不可用时保留断点，不能把文字阅读记为听力。');return}$('practice').hidden=false;$('wrap').hidden=true;text('practiceKind',a.kind==='guided'?'第二步 · 有提示地练':'第三步 · 换一个情境运用');text('practiceTitle',(state.index+1)+' / '+lesson.activities.length);text('prompt',a.prompt);text('support',a.support||'这次先独立组织表达。需要帮助时可以随时回看讲解；那将属于有支持练习。');$('response').value=state.answers[a.id]||'';$('feedback').hidden=true;$('next').disabled=true;text('practiceStatus','');if(Object.prototype.hasOwnProperty.call(state.answers,a.id))showFeedback()}
$('begin').onclick=()=>{state.teaching_viewed=true;state.explanation_only=false;note('teaching_viewed_and_practice_requested',{not_proof_of_understanding:true});showActivity();$('practice').scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})};
$('explainOnly').onclick=()=>{state.explanation_only=true;note('explanation_only_requested');$('practice').hidden=true;text('teachingStatus','已保留到讲解环节。本次不会要求你继续答题，也不会标记为已掌握。')};
$('saveAnswer').onclick=()=>{const a=lesson.activities[state.index],v=$('response').value.trim();if(!v){text('practiceStatus','可以写下回答，也可以选择先看完整解释。');return}if(!Object.prototype.hasOwnProperty.call(state.answers,a.id)){state.answers[a.id]=v;note('first_response',{activity_id:a.id,text:v,mode:a.kind})}else{note('additional_response',{activity_id:a.id,text:v,mode:'supported_after_feedback'})}showFeedback();note('authored_explanation_shown',{activity_id:a.id,not_personal_grading:true})};
$('showOnly').onclick=()=>{const a=lesson.activities[state.index];note('explanation_without_response',{activity_id:a.id});showFeedback();text('practiceStatus','已显示讲解。这项尚未独立作答，不会计为通过。')};
$('saveRepair').onclick=()=>{const a=lesson.activities[state.index],v=$('repair').value.trim();if(!v){text('practiceStatus','记录修正版后再保存；有疑问可以请求继续解释。');return}state.repairs[a.id]=v;note('repair_draft',{activity_id:a.id,text:v,needs_teacher_review:true});$('next').disabled=false;text('practiceStatus','已保存给教师核对；没有自动判为正确。')};
$('askExplain').onclick=()=>{const a=lesson.activities[state.index];state.explanation_only=true;note('clarification_requested',{activity_id:a.id,question:$('repair').value.trim()||'这一段仍未理解',needs_teacher_reply:true});$('next').disabled=true;text('practiceStatus','已保存疑问并暂停新题。请导出后让教师继续解释；这项没有标为完成。')};
$('next').onclick=()=>{const a=lesson.activities[state.index];if(!state.repairs[a.id]||state.explanation_only)return;note('selfstudy_activity_left',{activity_id:a.id,not_mastery:true});state.index++;save();showActivity()};
$('export').onclick=()=>{note('draft_exported');const blob=new Blob([JSON.stringify(state,null,2)+'\n'],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=lesson.id+'-learning-draft.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
showActivity();save();
</script></body></html>'''


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_new(path, value, as_text=False):
    text = value if as_text else json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("basis", help="freeze the actually available assessment sources for course design")
    p.add_argument("--state", required=True); p.add_argument("--goal-id", required=True); p.add_argument("--captured-at", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("example", help="extract a fictional goal-to-course scenario, never a learner record")
    p.add_argument("scenario", choices=("travel", "office", "academic"))
    p.add_argument("--kind", choices=("assessment_plan", "assessment_form", "assessment_attempt", "assessment_report", "course", "lesson"), required=True)
    p.add_argument("--out", required=True)
    for name in ("validate-course", "course-summary"):
        p = sub.add_parser(name)
        p.add_argument("course")
        p.add_argument("--plan")
        p.add_argument("--report")
    p = sub.add_parser("validate-lesson"); p.add_argument("lesson")
    p = sub.add_parser("start"); p.add_argument("lesson"); p.add_argument("--learner-id", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("advance"); p.add_argument("lesson"); p.add_argument("session"); p.add_argument("event"); p.add_argument("--out", required=True)
    p = sub.add_parser("carry"); p.add_argument("source_lesson"); p.add_argument("target_lesson"); p.add_argument("session"); p.add_argument("review"); p.add_argument("--out", required=True)
    p = sub.add_parser("status"); p.add_argument("lesson"); p.add_argument("session")
    p = sub.add_parser("render"); p.add_argument("lesson"); p.add_argument("--media-root"); p.add_argument("--learner-id"); p.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "basis":
            basis = make_assessment_basis(_load(args.state), args.goal_id, args.captured_at)
            _write_new(args.out, basis)
            result = {"created": args.out, "report_sha256": basis["report_sha256"], "archive_written": False}
        elif args.command == "example":
            examples = _load(Path(__file__).resolve().parents[1] / "assets" / "teaching-scenarios.example.json")
            example = next(row for row in examples["scenarios"] if row["id"] == args.scenario)
            _write_new(args.out, example[args.kind])
            result = {"created": args.out, "fictional": True, "kind": args.kind}
        elif args.command in {"validate-course", "course-summary"}:
            course = _load(args.course)
            plan = _load(args.plan) if args.plan else None
            report = _load(args.report) if args.report else None
            if args.command == "validate-course":
                errors = validate_course(course, plan, report)
                result = {"valid": not errors, "errors": errors, "target_binding_checked": plan is not None,
                          "baseline_trace_checked": report is not None}
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0 if not errors else 2
            result = course_summary(course, plan, report)
        elif args.command == "validate-lesson":
            errors = validate_lesson(_load(args.lesson))
            print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
            return 0 if not errors else 2
        elif args.command == "start":
            result = start_session(_load(args.lesson), args.learner_id)
            _write_new(args.out, result)
        elif args.command == "advance":
            lesson = _load(args.lesson)
            session = apply_event(lesson, _load(args.session), _load(args.event))
            _write_new(args.out, session)
            result = session_status(lesson, session)
        elif args.command == "carry":
            session = carry_session(_load(args.source_lesson), _load(args.target_lesson), _load(args.session), _load(args.review))
            _write_new(args.out, session)
            result = {"created": args.out, "kind": "instruction_continuation_only", "achievement_transferred": False}
        elif args.command == "status":
            result = session_status(_load(args.lesson), _load(args.session))
        else:
            _write_new(args.out, render_lesson(_load(args.lesson), args.media_root, args.learner_id), as_text=True)
            result = {"created": str(args.out), "graded": False, "archive_written": False}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (TeachingError, ValueError, OSError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Connect target assessment, teaching, vocabulary and the existing archive.

Teacher-authored content and reviewed observations remain necessary. This
module supplies the shared route and append-only records; it does not manufacture
grades, learner consent, understanding, media access, or cloud-sync receipts.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

import goal_assessment
import teaching_design

APPEND_FIELDS = ("goal_assessment_plans", "goal_assessment_attempts", "goal_assessment_reviews", "teaching_courses",
                 "teaching_lessons", "teaching_sessions", "vocabulary_banks", "vocabulary_sessions", "education_events")
CURRENT_FIELDS = ("active_teaching_course_id",)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _time(value):
    if not isinstance(value, str):
        raise ValueError("expected an ISO timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp needs a timezone")
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _records(state, field, errors):
    rows = state.get(field, [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        errors.append(field + " must be an object array")
        return []
    ids = [row.get("id") for row in rows]
    if any(not _text(value) for value in ids) or len({str(x) for x in ids}) != len(ids):
        errors.append(field + " needs unique record ids")
    return rows


def _snapshot_chains(rows, state, errors, label):
    chains = {}
    for row in rows:
        if row.get("learner_id") != state.get("learner_id"):
            errors.append(label + " belongs to another learner")
        if not _text(row.get("session_id")) or type(row.get("revision")) is not int or row["revision"] < 0:
            errors.append(label + " needs session_id and a nonnegative revision")
            continue
        try:
            _time(row.get("occurred_at"))
        except (ValueError, TypeError):
            errors.append(label + " needs a timestamp with timezone")
        if not isinstance(row.get("payload"), dict):
            errors.append(label + " requires its original session payload")
            continue
        try:
            captured_at = _time(row["occurred_at"])
            payload = row["payload"]
            if payload.get("started_at") and _time(payload["started_at"]) > captured_at:
                raise ValueError("session starts after its snapshot")
            for field, time_key in (("events", "at"), ("responses", "responded_at"), ("ratings", "rated_at")):
                records = payload.get(field, [])
                if isinstance(records, list):
                    for record in records:
                        if isinstance(record, dict) and record.get(time_key) and _time(record[time_key]) > captured_at:
                            raise ValueError("snapshot predates an included event or response")
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(label + " has inconsistent event chronology: " + str(exc))
        chains.setdefault(row["session_id"], []).append(row)
    for sid, chain in chains.items():
        chain.sort(key=lambda row: row["revision"])
        if [row["revision"] for row in chain] != list(range(len(chain))):
            errors.append(label + "/" + sid + " has missing or duplicate session revisions")
        for previous, current in zip(chain, chain[1:]):
            # A resumption preserves every earlier event/answer and condition.
            from learning_archive import keep_existing
            try:
                old = {k: v for k, v in previous["payload"].items()
                       if k not in ("updated_at", "status", "revision", "next_index", "completed_at")}
                keep_existing(old, current["payload"], label + "/" + sid)
                if _time(current["occurred_at"]) < _time(previous["occurred_at"]):
                    raise ValueError("session time moved backwards")
            except (ValueError, TypeError):
                errors.append(label + "/" + sid + " rewrites earlier answers/events or moves backwards")
    return chains


def lesson_versions(state, course, node):
    """Resolve immutable packets from their preserved, hash-bound sources.

    Media work already archives the exact source lesson and produced entries.
    Each such result defines one complete version, rather than modifying the
    enrollment packet or reapplying every later overlay to an old session.
    """
    import teaching_orchestrator as orchestration
    versions = []
    known = {}
    expected = {"id": node.get("lesson_id"), "course_id": course.get("id"),
                "goal_id": course.get("goal_id"), "node_id": node.get("id")}
    if course.get("learner_id", state.get("learner_id")) != state.get("learner_id"):
        raise ValueError("lesson course belongs to another learner")

    def preserve(packet):
        if not isinstance(packet, dict) or any(packet.get(k) != v for k, v in expected.items()):
            raise ValueError("lesson version must bind its exact course, node and goal")
        if set(packet.get("outcome_ids", [])) != set(node.get("outcome_ids", [])):
            raise ValueError("lesson version must retain its exact planned outcomes")
        errors = teaching_design.validate_lesson(packet)
        if errors:
            raise ValueError("invalid preserved lesson version: " + "; ".join(errors))
        value = copy.deepcopy(packet)
        known[digest(value)] = value
        versions.append(value)

    for packet in state.get("teaching_lessons", []):
        if packet.get("id") == expected["id"]:
            preserve(packet)
    for event in orchestration._result_events(state, course):
        order, result = event["order"], event["result"]
        if order.get("node_id") != node.get("id") or order.get("kind") not in {"author_lesson", "produce_media"}:
            continue
        errors = orchestration.validate_event(event, state)
        if errors:
            raise ValueError("invalid preserved lesson production: " + "; ".join(errors))
        if order.get("goal_id") != course.get("goal_id") or result.get("course_id") != course.get("id") or result.get("node_id") != node.get("id"):
            raise ValueError("lesson production must bind the same learner, course, node and goal")
        if order["kind"] == "author_lesson":
            preserve(result["payload"]["lesson"])
            continue
        source = order.get("context", {}).get("lesson")
        if not isinstance(source, dict) or digest(source) not in known:
            raise ValueError("media production source must match an exact preserved lesson version")
        produced = result["payload"]
        if produced.get("lesson_id") != expected["id"]:
            raise ValueError("media production belongs to a different lesson")
        packet = copy.deepcopy(known[digest(source)])
        packet["media"] = copy.deepcopy(produced.get("media"))
        prepared = produced.get("media_result", {}).get("packet", {})
        for key in ("media_rights", "media_attribution"):
            if key not in packet and key in prepared:
                packet[key] = copy.deepcopy(prepared[key])
        preserve(packet)
    return versions


def resolve_lesson(state, course, node, *, lesson_sha256=None):
    """Return the latest prepared packet, or the exact version a session pinned."""
    versions = lesson_versions(state, course, node)
    if lesson_sha256 is None:
        return versions[-1] if versions else None
    for packet in reversed(versions):
        if digest(packet) == lesson_sha256:
            return packet
    raise ValueError("lesson content changed; the session's exact preserved packet is unavailable")


def resolve_session_lesson(state, payload):
    if not isinstance(payload, dict) or payload.get("learner_id") != state.get("learner_id"):
        raise ValueError("teaching session must belong to this learner")
    packet = next((p for p in state.get("teaching_lessons", []) if p.get("id") == payload.get("lesson_id")), None)
    course = next((c for c in state.get("teaching_courses", []) if packet and c.get("id") == packet.get("course_id")), None)
    node = next((n for n in course.get("nodes", []) if n.get("id") == packet.get("node_id") and n.get("lesson_id") == packet.get("id")), None) if course else None
    if node is None or not _text(payload.get("lesson_sha256")):
        raise ValueError("teaching session must bind an existing course lesson and its exact digest")
    return resolve_lesson(state, course, node, lesson_sha256=payload["lesson_sha256"])


def current_lesson_packets(state):
    """Give migration/authorship the exact active packets, retaining old bytes."""
    sessions = {}
    for row in sorted(latest_sessions(state.get("teaching_sessions", [])), key=lambda r: _time(r["occurred_at"])):
        sessions[row["payload"]["lesson_id"]] = row["payload"]
    courses = {c["id"]: c for c in state.get("teaching_courses", [])}
    packets = []
    for original in state.get("teaching_lessons", []):
        if original["id"] in sessions:
            packet = resolve_session_lesson(state, sessions[original["id"]])
        else:
            course = courses[original["course_id"]]
            node = next(n for n in course["nodes"] if n["id"] == original["node_id"])
            packet = resolve_lesson(state, course, node)
        packets.append(packet)
    return packets


def validate_state(state):
    errors = []
    courses = _records(state, "teaching_courses", errors)
    lessons = _records(state, "teaching_lessons", errors)
    sessions = _records(state, "teaching_sessions", errors)
    vocabulary = _records(state, "vocabulary_sessions", errors)
    banks = _records(state, "vocabulary_banks", errors)
    events = _records(state, "education_events", errors)
    plans = {p.get("id"): p for p in _records(state, "goal_assessment_plans", errors)
             if isinstance(p, dict) and _text(p.get("id"))}
    course_map = {row.get("id"): row for row in courses if _text(row.get("id"))}
    lesson_map = {row.get("id"): row for row in lessons if _text(row.get("id"))}
    for course in courses:
        plan = plans.get(course.get("assessment_plan_id"))
        if plan is None:
            errors.append("teaching course needs its preserved target assessment plan")
        else:
            try:
                basis = teaching_design.resolve_course_basis(course, state)
                errors.extend(teaching_design.validate_course(course, assessment_plan=plan, assessment_report=basis["report"]))
            except (ValueError, KeyError, TypeError) as exc:
                errors.append("invalid teaching course assessment basis: " + str(exc))
            if plan.get("learner_id") != state.get("learner_id"):
                errors.append("course target plan belongs to another learner")
        if course.get("learner_id", state.get("learner_id")) != state.get("learner_id"):
            errors.append("course belongs to another learner")
        if course.get("curriculum_id"):
            match = next((p for p in state.get("curriculum_plans", []) if p.get("id") == course["curriculum_id"]), None)
            if not match or match.get("goal_id") != course.get("goal_id"):
                errors.append("detailed teaching course must bind a curriculum for the same goal")
    for lesson in lessons:
        errors.extend(teaching_design.validate_lesson(lesson))
        course = course_map.get(lesson.get("course_id"))
        if not course or course.get("goal_id") != lesson.get("goal_id"):
            errors.append("lesson must belong to its course and goal")
            continue
        node = next((n for n in course.get("nodes", []) if n.get("id") == lesson.get("node_id")), None)
        if not node or node.get("lesson_id") != lesson.get("id") or set(lesson.get("outcome_ids", [])) != set(node.get("outcome_ids", [])):
            errors.append("lesson must match its planned node and exact outcomes")
        else:
            try:
                lesson_versions(state, course, node)
            except (ValueError, KeyError, TypeError) as exc:
                errors.append("invalid lesson version history: " + str(exc))
    _snapshot_chains(sessions, state, errors, "teaching session")
    for row in sessions:
        payload = row.get("payload", {})
        if not isinstance(payload, dict):
            continue
        lesson = lesson_map.get(payload.get("lesson_id"))
        if not lesson or payload.get("learner_id") != state.get("learner_id"):
            errors.append("teaching session must bind this learner and an existing lesson")
            continue
        try:
            lesson = resolve_session_lesson(state, payload)
            teaching_design.session_status(lesson, payload)
            carry = payload.get("carry_forward")
            if carry:
                source = next((r.get("payload") for r in sessions if isinstance(r.get("payload"), dict)
                               and teaching_design.definition_digest(r["payload"]) == carry.get("source_session_sha256")), None)
                if source is None or source.get("lesson_id") != carry.get("source_lesson_id"):
                    raise ValueError("carried teaching session requires its preserved original lesson and snapshot")
                source_lesson = resolve_session_lesson(state, source)
                expected = teaching_design.carry_session(source_lesson, lesson, source, carry.get("review", {}))
                from learning_archive import keep_existing
                keep_existing(expected, payload, "carried teaching session")
        except (ValueError, KeyError, TypeError) as exc:
            errors.append("invalid teaching session: " + str(exc))
    _snapshot_chains(vocabulary, state, errors, "vocabulary session")
    if vocabulary or banks:
        import vocabulary_assessment
        for row in banks:
            try:
                if row.get("learner_id") != state.get("learner_id"):
                    raise ValueError("imported bank is not bound to this private archive")
                info = vocabulary_assessment.validate_bank(row.get("payload"))
                if info["bank_sha256"] != row.get("bank_sha256"):
                    raise ValueError("imported bank digest mismatch")
            except (ValueError, KeyError, TypeError) as exc:
                errors.append("invalid vocabulary bank: " + str(exc))
        for row in vocabulary:
            payload = row.get("payload", {})
            if not isinstance(payload, dict):
                continue
            if payload.get("learner_id") != state.get("learner_id"):
                errors.append("vocabulary payload belongs to another learner")
            # Bank-specific checks are supplied by the measurement module; this
            # method also enforces its pinned source and counting unit.
            try:
                bank = vocabulary_bank(state, payload)
                vocabulary_assessment.validate_session(payload, bank)
            except (ValueError, KeyError, TypeError) as exc:
                errors.append("invalid vocabulary session: " + str(exc))
    for event in events:
        if event.get("learner_id") != state.get("learner_id"):
            errors.append("education event belongs to another learner")
        try:
            _time(event.get("occurred_at"))
        except (ValueError, TypeError):
            errors.append("education event needs a timestamp with timezone")
        if not _text(event.get("evidence_ref")):
            errors.append("education event needs the actual explanation/review reference")
        if event.get("type") == "report_delivered":
            if not isinstance(event.get("report_sha256"), str) or len(event["report_sha256"]) != 64:
                errors.append("report delivery must bind the exact reported result")
            if not isinstance(event.get("explained"), dict) or not all(event["explained"].get(k) is True for k in ("scores", "coverage", "gaps", "next_teaching")):
                errors.append("report delivery must explain scores, evidence coverage, gaps and teaching actions")
        elif event.get("type") == "node_review":
            course = course_map.get(event.get("course_id"))
            if not course or event.get("node_id") not in {n.get("id") for n in course.get("nodes", [])}:
                errors.append("node review needs a known course and node")
            if event.get("status") not in ("ready", "needs_support", "deferred"):
                errors.append("node review needs ready, needs_support or deferred")
            if not _text(event.get("reviewer")) or not _text(event.get("next_action")):
                errors.append("node review needs reviewer and a concrete next action")
        elif event.get("type") == "assessment_task_status":
            plan = plans.get(event.get("plan_id"))
            tasks = {task["id"] for outcome in plan.get("outcomes", []) for task in outcome.get("tasks", [])} if plan else set()
            if not plan or event.get("task_id") not in tasks or not _text(event.get("assessment_id")):
                errors.append("assessment task status needs an existing plan, task and assessment run")
            if event.get("status") not in ("available", "blocked", "deferred") or not _text(event.get("reason")):
                errors.append("assessment task status needs an explicit availability decision and reason")
        elif event.get("type") == "course_evidence_review":
            if event.get("course_id") not in course_map or event.get("decision") not in ("retain_course", "revise_course"):
                errors.append("course evidence review needs an existing course and a concrete decision")
            if not isinstance(event.get("report_sha256"), str) or len(event["report_sha256"]) != 64:
                errors.append("course evidence review must bind the reported evidence")
            if not all(_text(event.get(k)) for k in ("reviewer", "reason", "next_action")):
                errors.append("course evidence review needs an actual reviewer, reason and next action")
        elif event.get("type") == "teaching_orchestration":
            import teaching_orchestrator
            errors.extend(teaching_orchestrator.validate_event(event, state))
        else:
            errors.append("unsupported education event type")
    active = state.get("active_teaching_course_id")
    if active is not None:
        course = course_map.get(active)
        if not course or course.get("status") != "accepted":
            errors.append("active teaching course must be accepted and preserved")
        elif state.get("active_goal_id") and course.get("goal_id") != state["active_goal_id"]:
            errors.append("active teaching course must follow the current goal; preserve the old course as history")
    return errors


def latest_sessions(rows):
    result = {}
    for row in rows:
        old = result.get(row["session_id"])
        if old is None or row["revision"] > old["revision"]:
            result[row["session_id"]] = row
    return list(result.values())


def vocabulary_bank(state, session):
    """Resolve an exact bank from the bundle or preserved private import."""
    import vocabulary_assessment
    bank = vocabulary_assessment.load_bank()
    if bank["bank_id"] == session.get("bank_id") and vocabulary_assessment.digest(bank) == session.get("bank_sha256"):
        return bank
    for row in state.get("vocabulary_banks", []):
        if row.get("bank_sha256") == session.get("bank_sha256"):
            bank = row.get("payload", {})
            if bank.get("bank_id") == session.get("bank_id"):
                vocabulary_assessment.validate_bank(bank)
                return bank
    raise ValueError("the session's exact vocabulary bank is not preserved in this archive or installed bundle")


def report_delivered(state, report):
    return any(e.get("type") == "report_delivered" and e.get("report_sha256") == digest(report)
               and e.get("learner_id") == state.get("learner_id") for e in state.get("education_events", []))


def pending_diagnostic(state):
    """Keep a real baseline cursor; a partial grade does not finish the test.

    Availability is an explicit, evidenced decision. An unavailable modality
    can be deferred while known gaps are taught, without losing its task IDs.
    Original answers, including unscored ones, are never requested again.
    """
    goal_id = state.get("active_goal_id") or state.get("diagnostic", {}).get("reserved_goal_id")
    plans = [p for p in state.get("goal_assessment_plans", []) if p.get("goal_id") == goal_id]
    if not plans:
        return None
    plan_ids = {p["id"] for p in plans}
    attempts = [a for a in state.get("goal_assessment_attempts", []) if a.get("plan_id") in plan_ids]
    latest = max(attempts, key=lambda a: _time(a["occurred_at"]), default=None)
    if latest and latest.get("kind") not in ("baseline", "diagnostic"):
        return None
    plan = next(p for p in plans if p["id"] == latest["plan_id"]) if latest else max(plans, key=lambda p: _time(p["frozen_at"]))
    run = latest["assessment_id"] if latest else None
    responses = {r["task_id"]: r for a in attempts if a.get("assessment_id") == run for r in a.get("responses", [])}
    tasks = [t["id"] for outcome in plan["outcomes"] for t in outcome["tasks"]]
    status = {}
    for event in sorted((e for e in state.get("education_events", []) if e.get("type") == "assessment_task_status"
                         and e.get("plan_id") == plan["id"] and e.get("assessment_id") == run), key=lambda e: _time(e["occurred_at"])):
        status[event["task_id"]] = event
    unanswered = [task_id for task_id in tasks if task_id not in responses]
    needs_review = []
    if latest:
        actual = goal_assessment.assessment_evidence(state, run)
        assessed = goal_assessment.score_attempt(actual["plan"], actual["assessment"])
        needs_review = [task["task_id"] for outcome in assessed["outcomes"] for task in outcome["tasks"]
                        if task["task_id"] in responses and task["status"] != "scored"]
    available = [task_id for task_id in unanswered if status.get(task_id, {}).get("status", "available") == "available"]
    reviewable = [task_id for task_id in needs_review if status.get(task_id, {}).get("status", "available") == "available"]
    deferred = [{"task_id": task_id, "status": status[task_id]["status"], "reason": status[task_id]["reason"]}
                for task_id in unanswered + needs_review if task_id not in available + reviewable]
    return {"plan_id": plan["id"], "assessment_id": run, "pending_task_ids": unanswered + needs_review,
            "available_task_ids": available, "review_task_ids": reviewable, "deferred_tasks": deferred,
            "original_response_task_ids": list(responses)}


def _next_step(state, report=None, *, at=None):
    """Give the teacher a concrete next action, without asking routine permission."""
    report = goal_assessment.report_for_state(state) if report is None else report
    if report.get("score_pct") is not None and not report_delivered(state, report):
        return {"action": "explain_assessment_report", "reason": "已有实际成绩；先解释相对目标的结果、差距及补足路径",
                "report_sha256": digest(report), "score_pct": report["score_pct"], "coverage_pct": report.get("coverage_pct")}
    active = state.get("active_teaching_course_id")
    course = next((c for c in state.get("teaching_courses", []) if c["id"] == active), None)
    pending = pending_diagnostic(state)
    if pending and pending["review_task_ids"]:
        return {"action": "review_recorded_diagnostic", "reason": "已有原始回答尚待评分或证据条件复核；先由教师处理这些记录，不重复要求学员作答",
                **pending, "task_id": pending["review_task_ids"][0]}
    if pending and pending["available_task_ids"]:
        return {"action": "administer_next_planned_diagnostic", "reason": "已有分块成绩继续保留；下一项必需诊断仍可进行，按冻结计划接续，不重问已交原答",
                **pending, "task_id": pending["available_task_ids"][0]}
    if course is None:
        if report.get("score_pct") is not None:
            return {"action": "design_goal_linked_course", "reason": "依据已测成绩与逐项目标差距设计课程；缺测能力同时保留补证安排"}
        current_goal = state.get("active_goal_id") or state.get("diagnostic", {}).get("reserved_goal_id") or state.get("diagnostic", {}).get("goal_id")
        if any(plan.get("goal_id") == current_goal for plan in state.get("goal_assessment_plans", [])):
            return {"action": "administer_next_planned_diagnostic", "reason": "按已冻结目标任务收集起点证据；说明这是诊断而非正式教学"}
        if state.get("active_goal_id") or state.get("diagnostic", {}).get("goal_intent"):
            return {"action": "prepare_target_assessment_plan", "reason": "先明确目标任务、条件、权重与评分标准，再实施目标诊断"}
        return {"action": "clarify_goal_and_constraints", "reason": "复用已有信息，补齐现实用途、成功表现、时间和音视频条件"}
    basis = teaching_design.resolve_course_basis(course, state)
    if basis["new_evidence_available"] and digest(report) != course["assessment_basis"]["report_sha256"]:
        reviews = [event for event in state.get("education_events", []) if event.get("type") == "course_evidence_review"
                   and event.get("course_id") == course["id"] and event.get("report_sha256") == digest(report)]
        review = max(reviews, key=lambda event: _time(event["occurred_at"]), default=None)
        if review is None:
            return {"action": "review_course_against_new_evidence", "course_id": course["id"], "report_sha256": digest(report),
                    "reason": "实际成绩或评分复核已更新；据新证据决定保留哪些教学、补强哪些内容，记录理由后继续"}
        if review["decision"] == "revise_course":
            return {"action": "prepare_evidence_based_course_revision", "course_id": course["id"],
                    "reason": review["next_action"], "original_history_preserved": True}
    events = [e for e in state.get("education_events", []) if e.get("type") == "node_review" and e.get("course_id") == course["id"]]
    reviewed = {}
    for event in sorted(events, key=lambda e: _time(e["occurred_at"])):
        reviewed[event["node_id"]] = event
    ready = {nid for nid, e in reviewed.items() if e["status"] == "ready"}
    # A reviewed unchanged continuation can inherit native activity completion
    # and readiness. This does not copy scores or mastery into another goal.
    if course.get("curriculum_id") and any(binding.get("continuation_of") for binding in course.get("curriculum_node_map", {}).values()):
        import curriculum_runtime
        native = curriculum_runtime.curriculum_metrics(state, plan_id=course["curriculum_id"], at=at)
        native_rows = {row["id"]: row for row in native["lessons"]}
        for nid, binding in course["curriculum_node_map"].items():
            row = native_rows.get(binding["lesson_id"], {})
            if binding.get("continuation_of") and row.get("status") == "completed" and row.get("readiness_status") == "ready":
                ready.add(nid)
    lessons = {l["id"]: l for l in state.get("teaching_lessons", []) if l.get("course_id") == course["id"]}
    sessions = sorted(latest_sessions(state.get("teaching_sessions", [])), key=lambda r: _time(r["occurred_at"]), reverse=True)
    # First resume a current partial lesson. Readiness decisions can deliberately
    # defer its blocked branch, leaving independent nodes available.
    for row in sessions:
        lesson = lessons.get(row["payload"].get("lesson_id"))
        if lesson is None or lesson["node_id"] in ready:
            continue
        lesson = resolve_session_lesson(state, row["payload"])
        review = reviewed.get(lesson["node_id"])
        if review and review["status"] == "deferred":
            continue
        position = teaching_design.session_status(lesson, row["payload"])
        if review and review["status"] == "needs_support":
            return {"action": "teach_identified_gap", "course_id": course["id"],
                    "node_id": lesson["node_id"], "lesson_id": lesson["id"],
                    "session_id": row["session_id"], "source_snapshot_id": row["id"],
                    "review_id": review["id"], "position": position,
                    "reason": review["next_action"], "requires_evidence_based_support": True}
        if position["teaching_activities_complete"]:
            return {"action": "review_classroom_node", "course_id": course["id"],
                    "node_id": lesson["node_id"], "lesson_id": lesson["id"],
                    "session_id": row["session_id"], "source_snapshot_id": row["id"],
                    "position": position,
                    "reason": "教学活动已完成；教师依据原答、订正和实际用时复核准备程度，归档后自动接续下一节点"}
        return {"action": position["next_action"], "course_id": course["id"], "lesson_id": lesson["id"],
                "node_id": lesson["node_id"], "session_id": row["session_id"],
                "source_snapshot_id": row["id"], "position": position,
                "reason": "从实际已教、原答及尚未讲清的错误处接续"}
    current = _time(at) if at is not None else datetime.now(timezone.utc)
    available, delayed = [], []
    for node in course["nodes"]:
        if node["id"] in ready or not all(p in ready for p in node["prerequisites"]) or reviewed.get(node["id"], {}).get("status") == "deferred":
            continue
        dates = [_time(node["not_before"])] if node.get("not_before") else []
        condition = node.get("release_condition")
        if condition:
            source = reviewed.get(condition["after_node_id"])
            if source is None or source.get("status") != "ready":
                continue
            dates.append(_time(source["occurred_at"]) + timedelta(hours=condition["min_elapsed_hours"]))
        opens_at = max(dates) if dates else None
        if opens_at and current < opens_at:
            delayed.append((opens_at, node))
        else:
            available.append(node)
    if not available:
        if delayed:
            opens_at, node = min(delayed, key=lambda row: row[0])
            return {"action": "wait_for_scheduled_check", "course_id": course["id"], "node_id": node["id"],
                    "available_at": opens_at.isoformat(), "reason": "保留已完成成果；该检查须满足实际间隔，届时使用新材料接续，不能提前记为保持通过"}
        return {"action": "review_course_results" if len(ready) == len(course["nodes"]) else "resolve_prerequisite_or_budget",
                "course_id": course["id"], "reason": "核对节点表现与补强安排；课程活动结束不会自动变成稳固掌握"}
    node = available[0]
    review = reviewed.get(node["id"])
    if review and review["status"] == "needs_support":
        return {"action": "teach_identified_gap", "course_id": course["id"], "node_id": node["id"],
                "reason": review["next_action"]}
    if node["kind"] in ("teaching", "practice", "review") and node.get("lesson_id"):
        lesson = lessons.get(node.get("lesson_id"))
        return {"action": "deliver_orientation" if lesson else "prepare_actual_lesson_packet",
                "course_id": course["id"], "node_id": node["id"], "lesson_id": node["lesson_id"],
                "reason": "交付可理解材料、必要词义、讲解与完整示范，然后进入有提示练习"}
    return {"action": "administer_scheduled_assessment" if node["kind"] in ("assessment", "evidence_collection") else "review_previously_taught_content",
            "course_id": course["id"], "node_id": node["id"], "reason": node["title"]}


def next_step(state, report=None, *, at=None):
    """Route actual evidence and carry the learner's current session limit.

    The plan budget is not a timer and never creates actual study minutes.
    A formal test that requires a longer uninterrupted window is reported as
    a concrete scheduling conflict, rather than silently split or shortened.
    """
    result = _next_step(state, report, at=at)
    cap = state.get("profile", {}).get("session_minutes")
    if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap <= 0:
        return result
    course = next((c for c in state.get("teaching_courses", []) if c.get("id") == result.get("course_id")), None)
    node = next((n for n in course.get("nodes", []) if n.get("id") == result.get("node_id")), None) if course else None
    minutes = sum(node["budget"].values()) if node else None
    result["session_budget"] = {"limit_minutes": cap,
        "node_planned_minutes": minutes, "requires_multiple_sessions": bool(minutes and minutes > cap),
        "stop_before_new_activity_when_budget_exhausted": True,
        "save_exact_teaching_breakpoint": True, "actual_minutes_inferred": False,
        "basis": "current learner constraint and explicit activity budgets; observed duration is recorded separately"}
    if node and node["kind"] in ("assessment", "evidence_collection"):
        minimum = node.get("assessment_spec", {}).get("minimum_response_minutes", 0)
        if isinstance(minimum, (int, float)) and minimum > cap:
            result.update(action="resolve_assessment_time_conflict", pending_action=result["action"],
                minimum_uninterrupted_minutes=minimum,
                reason="当前测评要求的连续作答时间超过单次上限；教师提供可核对的改排或等效新卷方案，不擅自拆卷仍报同一成绩")
    return result


def metrics(state, *, media_root=None):
    errors = validate_state(state)
    if errors:
        raise ValueError("; ".join(errors))
    report = goal_assessment.report_for_state(state)
    result = {"schema": "english-education-platform/1", "goal_assessment": report,
              "pending_diagnostic": pending_diagnostic(state),
              "next_step": next_step(state, report), "active_teaching_course_id": state.get("active_teaching_course_id"),
              "courses": [{"id": c["id"], "title": c["title"], "goal_id": c["goal_id"], "status": c["status"],
                           "planned_minutes": c["planned_minutes"], "nodes": len(c["nodes"])} for c in state.get("teaching_courses", [])],
              "teaching_sessions": len(latest_sessions(state.get("teaching_sessions", []))), "vocabulary": []}
    import teaching_orchestrator
    automation_next = teaching_orchestrator.next_step(state, media_root=media_root)
    readiness = teaching_orchestrator.readiness(state, media_root=media_root)
    summary_keys = ("actor", "action", "course_id", "node_id", "lesson_id", "reason", "full_course_ready", "remaining_work_orders")
    result["teacher_automation"] = {
        "next_step": {key: automation_next[key] for key in summary_keys if key in automation_next},
        "readiness": {key: readiness[key] for key in ("materials_ready", "publishable", "accepted", "archived", "coverage", "gaps", "media_policy", "quality_proven_by_structure_alone", "actual_learner_playback_claimed") if key in readiness},
        "pending_teacher_work_count": len(readiness["work_orders"]),
        "scope": "all course nodes and teacher responsibilities; actual learner input remains required",
    }
    result["course_evidence_updates"] = []
    for course in state.get("teaching_courses", []):
        basis = teaching_design.resolve_course_basis(course, state)
        if basis["new_evidence_available"]:
            result["course_evidence_updates"].append({"course_id": course["id"], "goal_id": course["goal_id"],
                "action": "review_new_evidence_for_adaptation", "historical_design_preserved": True,
                "later_record_counts": basis["later_record_counts"]})
    active = next((c for c in state.get("teaching_courses", []) if c["id"] == state.get("active_teaching_course_id")), None)
    if active:
        reviews = {}
        for event in sorted((e for e in state.get("education_events", []) if e.get("type") == "node_review" and e.get("course_id") == active["id"]),
                            key=lambda e: _time(e["occurred_at"])):
            reviews[event["node_id"]] = event
        remaining = sum(sum(n["budget"].values()) for n in active["nodes"] if reviews.get(n["id"], {}).get("status") != "ready")
        capacity = state.get("profile", {}).get("weekly_minutes")
        result["time_budget"] = {"remaining_planned_minutes": remaining,
                               "weekly_minutes": capacity, "arithmetic_weeks": round(remaining / capacity, 2) if isinstance(capacity, (float, int)) and capacity > 0 else None,
                               "basis": "remaining activity budgets; time spent on unresolved difficulties does not automatically remove remaining work",
                               "completion_date_guaranteed": False, "retention_windows_counted_separately": True}
    if state.get("vocabulary_sessions"):
        import vocabulary_assessment
        for row in latest_sessions(state["vocabulary_sessions"]):
            payload = row["payload"]
            bank = vocabulary_bank(state, payload)
            result["vocabulary"].append({"session_id": row["session_id"], "revision": row["revision"],
                                        "report": vocabulary_assessment.score_session(payload, bank)})
    return result


def snapshot(session, *, session_id, revision, occurred_at, record_id=None):
    if not _text(session_id) or type(revision) is not int or revision < 0:
        raise ValueError("a stable session_id and nonnegative revision are required")
    _time(occurred_at)
    return {"id": record_id or f"{session_id}.r{revision}", "session_id": session_id, "revision": revision,
            "learner_id": session.get("learner_id"), "occurred_at": occurred_at, "payload": copy.deepcopy(session)}


def make_delta(state, base_sha256, *, appends=None, active_course=None, event_id=None, occurred_at=None):
    """Produce a reviewable normal checkpoint_delta; never publish an archive."""
    from learning_archive import _delta_event
    from learning_engine import validate
    if not isinstance(base_sha256, str) or len(base_sha256) != 64 or any(c not in "0123456789abcdef" for c in base_sha256):
        raise ValueError("base_sha256 must bind the actual original checkpoint bytes")
    appends = appends or {}
    if not isinstance(appends, dict) or set(appends) - set(APPEND_FIELDS):
        raise ValueError("unsupported education append field")
    at = occurred_at or datetime.now(timezone.utc).isoformat()
    _time(at)
    event = {"event_id": event_id or "education-" + uuid4().hex, "kind": "checkpoint_delta",
             "learner_id": state["learner_id"], "protocol_version": state["protocol_version"],
             "base_revision": state["revision"], "base_checkpoint_sha256": base_sha256,
             "occurred_at": at, "append": copy.deepcopy(appends), "set_fields": {}}
    if active_course is not None:
        event["set_fields"]["active_teaching_course_id"] = {"before": state.get("active_teaching_course_id"), "after": active_course}
    candidate = copy.deepcopy(state)
    _delta_event(candidate, {"event": event, "event_id": event["event_id"]})
    errors = validate(candidate)
    if errors:
        raise ValueError("; ".join(errors))
    return event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("metrics", "next", "validate"):
        cmd = sub.add_parser(command)
        cmd.add_argument("--state", required=True, type=Path)
        cmd.add_argument("--media-root", type=Path, help="root containing this course's actual media files")
    cmd = sub.add_parser("event")
    cmd.add_argument("--state", required=True, type=Path)
    cmd.add_argument("--append", required=True, type=Path, help="object of append-only record arrays")
    cmd.add_argument("--active-course")
    cmd.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        from learning_archive import read_object
        from learning_engine import validate, write_new_output
        state, raw = read_object(args.state)
        errors = validate(state)
        if errors:
            raise ValueError("; ".join(errors))
        if args.command == "event":
            appends, _ = read_object(args.append)
            result = make_delta(state, hashlib.sha256(raw).hexdigest(), appends=appends, active_course=args.active_course)
            write_new_output(args.out, json.dumps(result, ensure_ascii=False, indent=2) + "\n", source=args.state)
            result = {"event_id": result["event_id"], "path": str(args.out), "status": "pending_sync"}
        elif args.command == "validate":
            result = {"valid": True, "learner_id": state["learner_id"]}
        elif args.command == "next":
            import teaching_orchestrator
            result = teaching_orchestrator.next_step(state, media_root=args.media_root)
        else:
            result = metrics(state, media_root=args.media_root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

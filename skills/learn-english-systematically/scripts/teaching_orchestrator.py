#!/usr/bin/env python3
"""Operate the complete teacher workflow using the current host AI as producer.

No model API/key is required. Work orders are bound instructions, not completed
teaching. A host must supply actual reviewed content and real delivery receipts.
Every course node is prepared before enrollment; learner answers and acceptance
enter through a separate input path. Outputs use the existing archive events.
"""
from __future__ import annotations

import argparse
import array
import copy
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import course_enrollment
import education_platform as platform
import goal_assessment
import teaching_design as teaching

ORDER_SCHEMA = "english-teaching-work-order/1"
RESULT_SCHEMA = "english-teaching-work-result/1"
CHECKPOINT_SCHEMA = "english-teaching-checkpoint/1"
EVENT_TYPE = "teaching_orchestration"
LEARNING_KINDS = {"teaching", "practice", "review"}
CHECKPOINT_KINDS = {"assessment", "evidence_collection"}
DEFAULT_MEDIA_POLICY = {"required_kinds": ["video"], "audio_required": True,
                        "reason": "Full multimodal teaching includes an actual explanation video with audible narration."}
QUALITY_CHECKS = ("alignment", "explanations", "answer_accuracy", "accessible_language")
_MEDIA_CHECKS = {}
PLACEHOLDER = re.compile(r"^\s*(?:TBD|TODO|placeholder|待生成|待补充|稍后生成|生成稍后|generate later|to be (?:generated|written))\s*[.!。！]?\s*$", re.I)


class OrchestrationError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise OrchestrationError(message)


def digest(value):
    return teaching.definition_digest(value)


def text(value):
    return isinstance(value, str) and bool(value.strip()) and not PLACEHOLDER.fullmatch(value)


def instant(value):
    require(teaching._event_time(value), "an actual timezone-aware time is required")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def checkpoint_bytes(state):
    return (json.dumps(state, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def course_digest(course):
    """Acceptance/activation changes do not change the reviewed teaching content."""
    return digest({k: v for k, v in course.items() if k not in
                   {"status", "acceptance", "curriculum_id", "curriculum_node_map"}})


def _goal_id(state):
    return state.get("active_goal_id") or state.get("diagnostic", {}).get("reserved_goal_id")


def _events(state, action=None):
    rows = [e for e in state.get("education_events", []) if e.get("type") == EVENT_TYPE]
    return rows if action is None else [e for e in rows if e.get("action") == action]


def _result_events(state, course=None, kind=None):
    rows = _events(state, "work_result")
    if course is not None:
        rows = [e for e in rows if e.get("order", {}).get("course_id") == course["id"]
                and e["order"].get("course_sha256") == course_digest(course)]
    return rows if kind is None else [e for e in rows if e["order"]["kind"] == kind]


def _course(state, course_id=None):
    wanted = course_id or state.get("active_teaching_course_id")
    existing = next((c for c in state.get("teaching_courses", []) if c["id"] == wanted), None)
    if existing is not None and course_id is not None:
        return existing
    candidates = []
    for e in _result_events(state, kind="author_full_course") + _result_events(state, kind="author_course_revision"):
        course = e["result"].get("payload", {}).get("course")
        if isinstance(course, dict) and course.get("goal_id") == _goal_id(state) and (not course_id or course.get("id") == course_id) and not any(c["id"] == course.get("id") for c in state.get("teaching_courses", [])):
            candidates.append((instant(e["occurred_at"]), course))
    return copy.deepcopy(max(candidates, key=lambda pair: pair[0])[1]) if candidates else existing


def _policy(course, override=None):
    value = copy.deepcopy(override if override is not None else course.get("media_policy", DEFAULT_MEDIA_POLICY))
    require(isinstance(value, dict) and isinstance(value.get("required_kinds"), list), "media policy needs required_kinds")
    require(set(value["required_kinds"]) <= {"audio", "video"} and type(value.get("audio_required")) is bool, "invalid media policy")
    require(text(value.get("reason")), "media policy needs an educational/availability reason")
    return value


def _binding(state, course=None):
    goal = _goal_id(state)
    if course:
        require(course.get("learner_id", state.get("learner_id")) == state.get("learner_id"), "course belongs to another learner")
        require(course.get("goal_id") == goal, "stale course belongs to another active/reserved goal")
    return {"learner_id": state["learner_id"], "goal_id": goal,
            "course_id": course.get("id") if course else None,
            "course_sha256": course_digest(course) if course else None,
            "assessment_basis_sha256": digest(course["assessment_basis"]) if course else None}


def _order(kind, state, course=None, node=None, *, context=None, requirements=None):
    context = copy.deepcopy(context or {})
    if kind in {"author_full_course", "author_course_revision"}:
        import curriculum_runtime
        native = next((p for p in state.get("curriculum_plans", []) if p["id"] == state.get("active_curriculum_id")), None)
        context["native_context"] = {"goal": next((g for g in state.get("goal_versions", []) if g["id"] == _goal_id(state)), None),
            "curriculum": native, "progress": curriculum_runtime.curriculum_metrics(state, native["id"], at=state["updated_at"]) if native else None,
            "teaching_sessions": platform.latest_sessions(state.get("teaching_sessions", [])),
            "preserved_lessons": platform.current_lesson_packets(state), "profile": state.get("profile", {})}
    value = {"schema": ORDER_SCHEMA, "kind": kind, **_binding(state, course),
             "node_id": node.get("id") if node else None,
             "requirements": requirements or [], "context": context}
    value["input_sha256"] = digest(value["context"])
    value["id"] = "teach-work-" + digest(value)[:32]
    return value


def _host(order, **fields):
    return {"actor": "host", "action": order["kind"], "work_order": order,
            "continue_automatically": True, "ask_learner_for_technical_work": False, **fields}


def _quality(result):
    review = result.get("review")
    require(isinstance(review, dict) and text(review.get("reviewer")) and text(review.get("evidence_ref")), "host content needs a real review reference")
    require(isinstance(review.get("checks"), dict) and all(review["checks"].get(k) is True for k in QUALITY_CHECKS), "content quality review is incomplete")
    require(review.get("payload_sha256") == digest(result.get("payload")), "quality review must bind the exact returned payload")


def _substantive(value):
    if isinstance(value, str):
        return not PLACEHOLDER.fullmatch(value)
    if isinstance(value, list):
        return all(_substantive(v) for v in value)
    if isinstance(value, dict):
        return all(_substantive(v) for v in value.values())
    return True


def _lesson_for(state, course, node):
    return platform.resolve_lesson(state, course, node)


def _checkpoint_for(state, course, node):
    rows = [e for e in _result_events(state, course, "author_checkpoint") if e["order"].get("node_id") == node["id"]]
    return copy.deepcopy(rows[-1]["result"]["payload"]["checkpoint"]) if rows else None


def _learner_options(options):
    """Preserve choice labels/text without nested answer or scoring metadata."""
    def choice(value):
        if isinstance(value, str):
            return value
        require(isinstance(value, dict), "assessment choices must contain text or labelled options")
        return {k: copy.deepcopy(value[k]) for k in ("id", "label", "text", "value")
                if k in value and isinstance(value[k], (str, int, float, bool))}
    if isinstance(options, list):
        return [choice(value) for value in options]
    require(isinstance(options, dict), "assessment options must be a choice list or label mapping")
    return {label: choice(value) for label, value in options.items()}


def _learner_question(question):
    result = {k: copy.deepcopy(question[k]) for k in ("id", "type", "prompt", "stimulus_id") if k in question}
    if "options" in question:
        result["options"] = _learner_options(question["options"])
    return result


def learner_checkpoint_view(packet, task_id):
    """Return only the administration view; never send keys or audio transcript."""
    task = next(t for t in packet["tasks"] if t["id"] == task_id)
    source = task["input"]
    input_view = {k: copy.deepcopy(source[k]) for k in ("source_note", "media_id", "media_ids") if k in source}
    if task["domain"] != "listening" and "content" in source:
        input_view["content"] = source["content"]
    requested_media = set(source.get("media_ids", [])) | ({source["media_id"]} if source.get("media_id") else set())
    media = [{k: copy.deepcopy(m[k]) for k in ("id", "kind", "source", "sha256", "duration_seconds") if k in m}
             for m in packet.get("media", []) if m["id"] in requested_media]
    return {"instructions": packet["instructions"], "conditions": packet["conditions"], "task_id": task_id,
            "prompt": task["prompt"], "input": input_view, "media": media,
            **{k: v for k, v in _learner_question(task).items() if k in {"type", "options"}},
            "items": [_learner_question(i) for i in task.get("items", [])]}


def _assessment_form(state, plan, task_id):
    task = next(t for o in plan["outcomes"] for t in o["tasks"] if t["id"] == task_id)
    forms = []
    for event in _result_events(state):
        if event["order"]["kind"] in {"author_assessment_plan", "recover_assessment_form"}:
            forms.extend(event["result"]["payload"].get("forms", []))
        elif event["order"]["kind"] == "author_checkpoint":
            forms.append(event["result"]["payload"]["checkpoint"])
    return next((f for f in forms if f.get("id") == task["form_id"] and digest(f) == task["form_sha256"]), None)


def _diagnostic_view(plan, form, task_id):
    outcome = next(o for o in plan["outcomes"] if any(t["id"] == task_id for t in o["tasks"]))
    packet = copy.deepcopy(form)
    packet.setdefault("instructions", "这是按已说明目标进行的起点测评；请独立作答，作答后教师会解释结果。")
    packet.setdefault("conditions", copy.deepcopy(outcome["target_conditions"]))
    if not packet.get("tasks"):
        # Compatibility view of an unchanged, already sealed older form.
        # No task, answer, score or rubric is rewritten in the source archive.
        packet["tasks"] = [{"id": task_id, "domain": outcome["domain"],
            "prompt": packet.get("prompt") or "依据原始材料回答以下各题。",
            "input": copy.deepcopy(packet.get("input", {"source_note": "Frozen original assessment form"})),
            **{k: copy.deepcopy(packet[k]) for k in ("type", "options") if k in packet},
            "items": copy.deepcopy(packet.get("items", []))}]
    actual = next(t for t in packet["tasks"] if t["id"] == task_id)
    actual.setdefault("domain", outcome["domain"])
    if isinstance(actual.get("input"), str):
        actual["input"] = {"content": actual["input"], "source_note": packet.get("source_note", "Frozen original assessment form")}
    actual.setdefault("input", {"content": "", "source_note": packet.get("source_note", "Frozen original assessment form")})
    return learner_checkpoint_view(packet, task_id)


def prepare_checkpoint_plan(state, course_id, node_id, plan_id, frozen_at, *, alignment_review=None):
    """Seal prepared content against the full target denominator, not a new goal.

    Other outcomes retain actual prepared held-out task definitions. Only this
    node's task IDs are administered now; others remain unmeasured/deferred.
    The explicit original criteria/weights are preserved rather than inferred.
    """
    course = _course(state, course_id)
    require(course is not None, "unknown course")
    node = next(n for n in course["nodes"] if n["id"] == node_id)
    packet = _checkpoint_for(state, course, node)
    require(packet is not None and not validate_checkpoint(packet, course, node), "actual prepared checkpoint required")
    original = next(p for p in state["goal_assessment_plans"] if p["id"] == course["assessment_plan_id"])
    forms = [_checkpoint_for(state, course, n) for n in course["nodes"] if n["kind"] in CHECKPOINT_KINDS]
    require(all(forms), "all later checkpoint forms must be authored before preparing administration")
    ordered_forms = [packet] + [f for f in forms if f["id"] != packet["id"]]
    outcomes = []
    for source in original["outcomes"]:
        selected = next(((f, [t for t in f["tasks"] if t["outcome_id"] == source["id"]]) for f in ordered_forms if any(t["outcome_id"] == source["id"] for t in f["tasks"])), None)
        require(selected is not None, "promised outcome has no actual held-out checkpoint tasks")
        form, items = selected
        outcome = copy.deepcopy(source)
        outcome["tasks"] = []
        for item in items:
            task = {"id": item["id"], "weight": item.get("weight", 1), "max_score": item["max_score"],
                    "criterion": source["title"], "form_id": form["id"], "form_sha256": digest(form),
                    "evidence_requirement": "Preserve actual first response, original conditions, specific rating and source evidence."}
            if item.get("scoring_unit") == "items":
                require(type(item.get("item_count")) is int and item["item_count"] == len(item.get("items", [])) and item["max_score"] == item["item_count"], "real item counts must match actual subquestions")
                task.update(scoring_unit="items", item_count=item["item_count"])
            outcome["tasks"].append(task)
        outcomes.append(outcome)
    value = {"schema_version": "1.0", "id": plan_id, "learner_id": state["learner_id"], "goal_id": course["goal_id"],
             "title": node["title"], "target_description": course["goal_statement"], "frozen_at": frozen_at,
             "outcomes": outcomes, "administration_node_id": node_id,
             "administration_task_ids": [t["id"] for t in packet["tasks"]], "assessment_scope": "full_goal_denominator_node_administration"}
    goal = next((g for g in state.get("goal_versions", []) if g["id"] == course["goal_id"]), None)
    if goal:
        value["goal_definition_sha256"] = goal["definition_sha256"]
    if packet["purpose"] == "final":
        require(isinstance(alignment_review, dict), "Final requires actual pre-test scope/conditions/criteria alignment review")
    if alignment_review is not None:
        value["alignment_review"] = copy.deepcopy(alignment_review)
    return goal_assessment.seal_plan(value)


def _check_lesson(lesson, course, node):
    errors = teaching.validate_lesson(lesson)
    require(not errors, "; ".join(errors))
    require(lesson["id"] == node.get("lesson_id") and lesson["node_id"] == node["id"] and
            lesson["course_id"] == course["id"] and lesson["goal_id"] == course["goal_id"], "lesson binding differs from its exact planned node")
    require(set(lesson["outcome_ids"]) == set(node["outcome_ids"]), "lesson omits or substitutes a target outcome")
    require(_substantive(lesson), "placeholder text is not a completed lesson")


def validate_checkpoint(packet, course, node):
    errors = []
    try:
        require(isinstance(packet, dict) and packet.get("schema") == CHECKPOINT_SCHEMA, "actual checkpoint packet required")
        for key, expected in (("learner_id", course["learner_id"]), ("course_id", course["id"]), ("goal_id", course["goal_id"]), ("node_id", node["id"])):
            require(packet.get(key) == expected, "checkpoint " + key + " binding mismatch")
        require(teaching._id(packet.get("id")) and set(packet.get("outcome_ids", [])) == set(node["outcome_ids"]), "checkpoint must cover the exact node outcomes")
        require(packet.get("purpose") in {"stage", "final", "diagnostic"}, "checkpoint needs its actual purpose")
        require(text(packet.get("instructions")) and isinstance(packet.get("conditions"), dict) and packet["conditions"], "checkpoint needs administration instructions and conditions")
        tasks = packet.get("tasks")
        require(isinstance(tasks, list) and tasks and all(isinstance(t, dict) for t in tasks), "checkpoint needs actual tasks")
        require(len({t.get("id") for t in tasks}) == len(tasks), "checkpoint task identifiers must be unique")
        domains = {o["id"]: o["domain"] for o in course["outcomes"]}
        covered = set()
        for task in tasks:
            require(teaching._id(task.get("id")) and task.get("outcome_id") in node["outcome_ids"], "checkpoint task must bind a planned outcome")
            covered.add(task["outcome_id"])
            require(task.get("domain") == domains[task["outcome_id"]], "checkpoint domain differs from its target")
            require(all(text(task.get(k)) for k in ("prompt", "model_answer", "explanation")), "checkpoint needs questions, model answers and explanations")
            source = task.get("input")
            require(isinstance(source, dict) and text(source.get("source_note")) and (text(source.get("content")) or text(source.get("media_id")) or teaching._strings(source.get("media_ids"))), "checkpoint requires actual input or a bound media item")
            require(teaching._number(task.get("max_score")) and task["max_score"] > 0, "checkpoint needs an explicit scoring scale")
            scoring = task.get("scoring")
            require(isinstance(scoring, dict) and scoring.get("kind") in {"objective", "performance"}, "checkpoint needs actual scoring criteria")
            if scoring["kind"] == "objective":
                require(bool(scoring.get("answer_key")), "objective questions need a specific answer key")
            else:
                dimensions = scoring.get("rubric", {}).get("dimensions")
                require(isinstance(dimensions, list) and dimensions, "performance tasks need rubric dimensions")
                require(all(isinstance(d, dict) and text(d.get("id")) and text(d.get("description")) and isinstance(d.get("levels"), dict) and len(d["levels"]) >= 2 and all(text(v) for v in d["levels"].values()) for d in dimensions), "rubric requires actual level descriptors")
        require(covered == set(node["outcome_ids"]), "checkpoint has unassessed promised outcomes")
        require(_substantive(packet), "placeholder text is not a checkpoint")
        teaching._validate_media(packet.get("media", []), errors)
        media_ids = {m["id"] for m in packet.get("media", [])}
        for task in tasks:
            if task["domain"] == "listening":
                refs = set(task["input"].get("media_ids", [])) | ({task["input"]["media_id"]} if task["input"].get("media_id") else set())
                require(refs and refs <= media_ids, "listening checkpoint needs actual hidden-transcript audio, not text as a substitute")
    except (ValueError, TypeError, KeyError) as exc:
        errors.append(str(exc))
    return errors


def _media_check(media, policy, media_root, *, lesson=None, checkpoint=None):
    """Inspect actual local bytes and streams; JSON receipts alone cannot pass."""
    errors = []
    teaching._validate_media(media, errors)
    if errors:
        return errors
    required = set(policy["required_kinds"])
    actual_kinds, audio = set(), False
    for row in media:
        try:
            require(row["source"]["kind"] == "local", "full-course readiness requires available local media bytes; a URL alone is not delivery")
            require(media_root is not None, "media_root is needed to inspect actual media bytes")
            root = Path(media_root).resolve()
            path = (root / row["source"]["path"]).resolve()
            require(path.is_relative_to(root) and path.is_file(), "media file missing or outside declared root")
            raw = path.read_bytes()
            require(0 < len(raw) <= teaching.MAX_EMBED_BYTES and hashlib.sha256(raw).hexdigest() == row["sha256"], "media byte fingerprint/size mismatch")
            # A portable media object verifies its companion PCM/container
            # bytes as well as the main file. Its real content must belong to
            # this packet; a valid file from another lesson cannot pass.
            portable = None
            if row.get("content_request_sha256"):
                import course_media
                if lesson is not None:
                    request = course_media.lesson_request(lesson,
                        rights=lesson.get("media_rights") or lesson.get("input", {}).get("rights") or row["source"].get("rights"),
                        attribution=lesson.get("media_attribution") or row["source"].get("attribution"))
                    require(row["content_request_sha256"] == request["request_sha256"], "media content request belongs to another lesson")
                if checkpoint is not None:
                    stimuli = list(checkpoint.get("stimulus_specs", []))
                    for task in checkpoint.get("tasks", []):
                        stimuli.extend(task.get("stimulus_specs", []))
                    spec = next((s for s in stimuli if s.get("id") == row["id"]), None)
                    require(spec is not None, "assessment audio has no matching actual stimulus")
                    request = course_media.stimulus_request(checkpoint, spec, attribution=row["source"].get("attribution"))
                    require(row["content_request_sha256"] == request["request_sha256"], "assessment media differs from the actual question stimulus")
                portable = course_media.verify_media_entry(row, root)
            verified = _MEDIA_CHECKS.get(row["sha256"])
            if verified is None:
                if not (shutil.which("ffprobe") and shutil.which("ffmpeg")) and portable is not None:
                    verified = (set(portable["streams"]), portable["audible"])
                else:
                    require(shutil.which("ffprobe") is not None, "host capability ffprobe unavailable and no verifiable portable media object was supplied")
            if verified is None:
                probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(path)], capture_output=True, text=True, timeout=20)
                require(probe.returncode == 0, "actual media cannot be decoded by ffprobe")
                streams = {s.get("codec_type") for s in json.loads(probe.stdout).get("streams", [])}
                audible = False
                if "audio" in streams:
                    require(shutil.which("ffmpeg") is not None, "host capability ffmpeg unavailable; actual audio decoding remains blocked")
                    decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-t", "300", "-f", "s16le", "-ac", "1", "-ar", "8000", "pipe:1"], capture_output=True, timeout=20)
                    require(decoded.returncode == 0 and decoded.stdout, "actual audio stream failed decoding")
                    samples = array.array("h")
                    samples.frombytes(decoded.stdout)
                    if sys.byteorder != "little":
                        samples.byteswap()
                    audible = max((abs(x) for x in samples), default=0) > 8
                    require(audible, "silent/empty audio is not a usable audible demonstration")
                verified = (streams, audible)
                _MEDIA_CHECKS[row["sha256"]] = verified
            streams, audible = verified
            require(row["kind"] in streams, "declared media kind is absent from actual streams")
            actual_kinds.update(streams)
            audio = audio or audible
        except (ValueError, OSError, subprocess.SubprocessError, KeyError) as exc:
            errors.append(str(exc))
    if required - actual_kinds:
        errors.append("required media streams are missing: " + ", ".join(sorted(required - actual_kinds)))
    if policy["audio_required"] and not audio:
        errors.append("an actual audible stream is required")
    return errors


def build(state, course_id=None, *, course=None, media_policy=None, media_root=None):
    """Create bound production orders for every unfinished node, never just L1."""
    course = copy.deepcopy(course or _course(state, course_id))
    if course is None:
        order = _order("author_full_course", state, context={"report": goal_assessment.report_for_state(state), "profile": state.get("profile", {})},
                       requirements=["Design every promised outcome and finite node from this learner's actual goal and evidence.", "Supply explicit native goal criteria and lesson_id for every teaching/practice/review node.", "Do not substitute a demonstration goal, invent learner consent, or copy another learner's answers."])
        return {"binding": _binding(state), "work_orders": [order], "coverage": [], "ready": False}
    _binding(state, course)
    plan = next((p for p in state.get("goal_assessment_plans", []) if p["id"] == course["assessment_plan_id"]), None)
    require(plan is not None, "course's original target plan is missing")
    basis = teaching.resolve_course_basis(course, state)
    require(not teaching.validate_course(course, plan, basis["report"]), "course contract is invalid")
    policy = _policy(course, media_policy)
    missing_ids = [n["id"] for n in course["nodes"] if n["kind"] in LEARNING_KINDS and not n.get("lesson_id")]
    if missing_ids:
        order = _order("author_course_revision", state, course, context={"course": course, "nodes_missing_lesson_ids": missing_ids, "media_policy": policy}, requirements=["Create a versioned full-course contract with concrete packet identifiers for every learning node; preserve immutable history."])
        return {"binding": _binding(state, course), "work_orders": [order], "coverage": [], "ready": False}
    orders, coverage = [], []
    for node in course["nodes"]:
        context = {"course": course, "node": node, "media_policy": policy, "baseline_report": basis["report"]}
        if node["kind"] in LEARNING_KINDS:
            packet = _lesson_for(state, course, node)
            issue = None
            if packet is None:
                issue = "actual lesson packet absent"
                orders.append(_order("author_lesson", state, course, node, context=context, requirements=["Provide actual input, vocabulary meanings/examples, explanation, full worked model, guided and independent activities, acceptable answers, rationale, repair and review.", "Use this goal, outcomes, observed gaps and stated course scope; no placeholders or prefilled learner answers."]))
            else:
                try:
                    _check_lesson(packet, course, node)
                except ValueError as exc:
                    issue = str(exc)
                reviewed = any(e["order"].get("node_id") == node["id"] for e in _result_events(state, course) if e["order"]["kind"] in {"author_lesson", "review_lesson"})
                if not reviewed:
                    orders.append(_order("review_lesson", state, course, node, context={**context, "lesson": packet}, requirements=list(QUALITY_CHECKS)))
                    issue = issue or "actual content quality review missing"
                media_errors = _media_check(packet.get("media", []), policy, media_root, lesson=packet)
                if media_errors:
                    orders.append(_order("produce_media", state, course, node, context={**context, "lesson": packet, "media_issues": media_errors}, requirements=["Produce/retrieve actual owned or licensed files for this lesson; preserve transcript, attribution and byte hash.", "The host's unavailable generation/verification capability is a concrete blocker, never a readiness claim."]))
                    issue = issue or "; ".join(media_errors)
            coverage.append({"node_id": node["id"], "kind": node["kind"], "ready": issue is None, "issue": issue})
        elif node["kind"] in CHECKPOINT_KINDS:
            packet = _checkpoint_for(state, course, node)
            errors = validate_checkpoint(packet, course, node) if packet else ["actual checkpoint tasks/keys/rubric absent"]
            if packet and packet.get("media"):
                errors += _media_check(packet["media"], {"required_kinds": [], "audio_required": any(t["domain"] == "listening" for t in packet["tasks"]), "reason": "Actual checkpoint input"}, media_root, checkpoint=packet)
            if errors:
                orders.append(_order("author_checkpoint", state, course, node, context=context, requirements=["Supply actual original checkpoint input/questions, all outcome mappings, conditions, scoring keys/rubric levels, model answers and explanations.", "Listening tasks require verified actual media; keep transcript hidden during independent administration."]))
            coverage.append({"node_id": node["id"], "kind": node["kind"], "ready": not errors, "issue": "; ".join(errors) if errors else None})
    return {"binding": _binding(state, course), "work_orders": orders, "coverage": coverage,
            "media_policy": policy, "ready": bool(coverage) and all(row["ready"] for row in coverage)}


def readiness(state, course_id=None, *, media_root=None, media_policy=None):
    result = build(state, course_id, media_root=media_root, media_policy=media_policy)
    course = _course(state, course_id)
    accepted = bool(course and _acceptance(state, course))
    archived = bool(course and any(c["id"] == course["id"] for c in state.get("teaching_courses", [])))
    return {**result, "materials_ready": result["ready"], "publishable": result["ready"] and accepted and archived,
            "accepted": accepted, "archived": archived, "gaps": [r for r in result["coverage"] if not r["ready"]],
            "quality_proven_by_structure_alone": False, "actual_learner_playback_claimed": False}


def inspect(state, course_id=None, *, media_root=None, media_policy=None):
    return {"learner_id": state.get("learner_id"), "active_goal_id": _goal_id(state),
            "readiness": readiness(state, course_id, media_root=media_root, media_policy=media_policy),
            "pending_work_is_completion": False, "archive_written": False}


def _acceptance(state, course):
    if course.get("status") == "accepted" and isinstance(course.get("acceptance"), dict):
        return course["acceptance"]
    candidates = [e for e in _events(state, "learner_input") if e.get("input", {}).get("type") == "course_acceptance"
                  and e["input"].get("course_id") == course["id"] and e["input"].get("course_sha256") == course_digest(course)]
    if candidates:
        raw = candidates[-1]["input"]
        return {"evidence_ref": raw["evidence_ref"], "accepted_at": raw["occurred_at"]}
    conflicts = [e for e in _result_events(state, course, "enroll_complete_course") if e.get("computed", {}).get("policy_scope_conflict")]
    if conflicts:
        return None
    authored = [e for e in _result_events(state, kind="author_course_revision") if e["result"]["payload"].get("course", {}).get("id") == course["id"]]
    if authored:
        event, payload = authored[-1], authored[-1]["result"]["payload"]
        authority = payload.get("authorization", {})
        policies = [p for p in state.get("adaptation_policies", []) if p.get("goal_id") == course["goal_id"]]
        policy = policies[-1] if policies else None
        goal = next((g for g in state.get("goal_versions", []) if g["id"] == course["goal_id"]), None)
        if authority.get("kind") == "policy" and policy and goal and policy["id"] == payload.get("policy_id") and policy.get("learner_id") == state["learner_id"] and policy.get("goal_definition_sha256") == goal["definition_sha256"] and authority.get("ref") == policy["acceptance_ref"] and payload.get("action") in policy["allowed_actions"] and instant(policy["occurred_at"]) <= instant(event["occurred_at"]):
            return {"evidence_ref": policy["acceptance_ref"], "accepted_at": event["occurred_at"],
                    "authorization_kind": "policy", "policy_id": policy["id"],
                    "original_policy_accepted_at": policy["accepted_at"],
                    "meaning": "Existing explicit adaptation authority exercised; not new learner consent. Native compilation still checks actual cumulative time and scope."}
    return None


def _session(state, lesson):
    rows = [r for r in platform.latest_sessions(state.get("teaching_sessions", [])) if r.get("payload", {}).get("lesson_id") == lesson["id"]]
    return max(rows, key=lambda r: instant(r["occurred_at"])) if rows else None


def _continuation_step(state, course):
    """Ask the teacher to review an exact preserved half-lesson, not redo it."""
    sources = platform.latest_sessions(state.get("teaching_sessions", []))
    for node in course["nodes"]:
        if node["kind"] not in LEARNING_KINDS:
            continue
        target = _lesson_for(state, course, node)
        if target is None or _session(state, target) is not None:
            continue
        candidates = []
        for row in sources:
            source = platform.resolve_session_lesson(state, row["payload"])
            if source["course_id"] == course["id"] or row["learner_id"] != state["learner_id"]:
                continue
            if target.get("continuation_of") and target["continuation_of"] != source["id"]:
                continue
            if teaching.teaching_content_digest(source) != teaching.teaching_content_digest(target):
                continue
            position = teaching.session_status(source, row["payload"])
            if position["next_action"] == "summarize_and_schedule_later_transfer_check":
                continue
            candidates.append((row, source))
        if candidates:
            row, source = max(candidates, key=lambda x: instant(x[0]["occurred_at"]))
            return _host(_order("review_continuation", state, course, node,
                context={"source_lesson": source, "target_lesson": target, "source_snapshot": row},
                requirements=["Review exact unchanged teaching content and preserved events; carry only the instructional breakpoint, never new-goal scores or duplicated study time."]))
    return None


def _delivery_content(lesson, section):
    return {"orientation": {"objective": lesson["objective"], "why_this_lesson": lesson["why_this_lesson"]},
            "input": lesson["input"], "language": lesson["language_points"], "explanation": lesson["explanation"],
            "model": lesson["worked_model"]}[section]


def _evidence_digest(state, course):
    return digest({key: [row for row in state.get(key, []) if row.get("goal_id", course["goal_id"]) == course["goal_id"]]
                   for key in ("observations", "assessments", "goal_assessment_plans", "goal_assessment_attempts", "goal_assessment_reviews", "lesson_events", "readiness_events")})


def _visit_budget(state, course, at):
    cap = state.get("profile", {}).get("session_minutes")
    if not teaching._number(cap) or cap <= 0:
        return None
    now = instant(at) if at else datetime.now().astimezone()
    starts = [instant(e["occurred_at"]) for e in _events(state, "learner_input") if e["input"].get("type") in {"resume", "continue_learning"} and e["input"].get("goal_id") == course["goal_id"]]
    start = max(starts) if starts else None
    deliveries = [instant(e["occurred_at"]) for e in _result_events(state) if e["order"].get("goal_id") == course["goal_id"] and e["order"]["kind"] in {"deliver_teaching", "deliver_practice"} and (start is None or instant(e["occurred_at"]) >= start)]
    if start is None and deliveries:
        start = min(deliveries)
    if start is None:
        return None
    elapsed = max(0, (now - start).total_seconds() / 60)
    identity = "visit-pause-" + digest([state["learner_id"], course["goal_id"], start.isoformat(), cap])[:24]
    return {"id": identity, "visit_started_at": start.isoformat(), "observed_at": now.isoformat(), "limit_minutes": cap,
            "elapsed_wallclock_minutes": round(elapsed, 3), "exhausted": elapsed >= cap,
            "actual_learning_minutes_inferred": False,
            "already_recorded": any(e["id"] == identity for e in _events(state, "visit_pause"))}


def _visit_pause_step(state, course, route, at):
    budget = _visit_budget(state, course, at) if course else None
    if not budget or not budget["exhausted"]:
        return None
    breakpoint = {k: route.get(k) for k in ("course_id", "node_id", "lesson_id", "session_id", "source_snapshot_id", "position")}
    breakpoint.update({k: route[k] for k in ("plan_id", "assessment_id", "task_id") if k in route})
    if not budget["already_recorded"]:
        return {"actor": "system", "action": "record_visit_pause", "visit_budget": budget, "breakpoint": breakpoint, "continue_automatically": True}
    return {"actor": "learner", "action": "resume_when_available", "pause_reason": "session_time_limit", "visit_budget": budget,
            "breakpoint": breakpoint, "resume_requires_actual_learner_input": True, "technical_work_required": False}


def _forecast_step(state, course):
    import adaptive_learning
    cap, weekly = (state.get("profile", {}).get(k) for k in ("session_minutes", "weekly_minutes"))
    if not teaching._number(cap) or cap <= 0 or not teaching._number(weekly) or weekly < cap:
        return {"actor": "learner", "action": "provide_study_availability", "reason": "A usable session limit and weekly budget are needed to schedule this accepted course.", "technical_work_required": False}
    native = next(p for p in state["curriculum_plans"] if p["id"] == course["curriculum_id"])
    progress = adaptive_learning.progress_digest(state, native["id"])
    current = next((f for f in state.get("planning_forecasts", []) if f["id"] == state.get("active_forecast_id")), None)
    if current and current.get("plan_definition_sha256") == native["definition_sha256"] and current.get("progress_sha256") == progress and current.get("constraints") == {"session_minutes": cap, "weekly_minutes": weekly}:
        return None
    return {"actor": "system", "action": "refresh_course_forecast", "course_id": course["id"],
            "id": "automatic-forecast-" + digest([native["definition_sha256"], progress, cap, weekly])[:24],
            "request_ref": course["acceptance"]["evidence_ref"], "session_minutes": cap, "weekly_minutes": weekly,
            "continue_automatically": True}


def consume_system_step(state, step, base_sha256, occurred_at):
    """Only deterministic teacher bookkeeping; never synthesize learner input."""
    require(step.get("actor") == "system", "not an automatic system action")
    if step.get("action") == "archive_learner_input":
        return consume_input(state, step.get("input"), base_sha256)
    if step.get("action") == "refresh_course_forecast":
        import adaptive_learning
        course = _course(state, step.get("course_id"))
        require(course is not None and step == _forecast_step(state, course), "automatic forecast must use the current preserved course, progress and learner preferences")
        spec = {key: step[key] for key in ("id", "request_ref", "session_minutes", "weekly_minutes")}
        spec["occurred_at"] = occurred_at
        return adaptive_learning.schedule(state, spec, base_sha256)
    require(step.get("action") == "record_visit_pause", "unsupported automatic bookkeeping action")
    budget = step["visit_budget"]
    require(budget == _visit_budget(state, _course(state), budget.get("observed_at")), "visit limit must derive from preserved actual delivery/continuation and current preference")
    require(budget["exhausted"] and instant(occurred_at) >= instant(budget["observed_at"]), "visit pause needs an actual elapsed clock observation")
    event = {"id": budget["id"], "type": EVENT_TYPE, "action": "visit_pause", "learner_id": state["learner_id"], "goal_id": _goal_id(state),
             "occurred_at": occurred_at, "evidence_ref": "observed-session-clock:" + budget["id"], "visit_budget": copy.deepcopy(budget),
             "breakpoint": copy.deepcopy(step["breakpoint"]), "actual_learning_minutes_created": False}
    return _append_delta(state, base_sha256, {"education_events": [event]}, event["id"], occurred_at)


def next_step(state, learner_input=None, *, media_root=None, media_policy=None, at=None):
    """Choose host work or a genuine learner boundary; never ask who authors L2."""
    if learner_input is not None:
        return {"actor": "system", "action": "archive_learner_input", "input": learner_input, "continue_automatically": True}
    course = _course(state)
    report = goal_assessment.report_for_state(state)
    change_inputs = [e for e in _events(state, "learner_input") if e["input"].get("type") == "goal_change" and e["input"].get("goal_id") == _goal_id(state)]
    for source in change_inputs:
        proposals = [e for e in _result_events(state, kind="propose_goal_change") if e["order"]["context"].get("source_input_id") == source["id"]]
        if not proposals:
            return _host(_order("propose_goal_change", state, course, context={"source_input_id": source["id"], "input": source["input"]}, requirements=["Prepare a concrete new target/course proposal, changes in investment, compatibility mappings and preserved achievements through goal_management."]))
        proposal_id = proposals[-1]["result"]["payload"]["proposal"]["id"]
        accepted = next((e for e in _events(state, "learner_input") if e["input"].get("type") == "goal_change_acceptance" and e["input"].get("proposal_id") == proposal_id), None)
        proposal = next(p for p in state.get("goal_proposals", []) if p["id"] == proposal_id)
        if accepted is None and source["input"].get("authorization") != "direct_change_request":
            return {"actor": "learner", "action": "accept_goal_change", "proposal": proposal, "technical_work_required": False}
        return _host(_order("accept_goal_change", state, course, context={"proposal": proposal, "authorization_input": (accepted or source)["input"]}, requirements=["Apply exactly the reviewed native proposal with the learner's actual authorization; retain old goals and evidence."]))
    unreviewed = [e for e in _events(state, "learner_input") if e["input"].get("type") == "assessment_response" and
                  not any(r["order"].get("context", {}).get("source_input_id") == e["id"] for r in _result_events(state, kind="review_assessment_input"))]
    if unreviewed:
        raw = unreviewed[0]
        return _host(_order("review_assessment_input", state, course, context={"source_input_id": raw["id"], "input": raw["input"]}, requirements=["Grade the preserved actual response against the frozen task; keep original text, observed conditions and source reference unchanged."]))
    if report.get("score_pct") is not None and not platform.report_delivered(state, report):
        return _host(_order("deliver_report", state, course, context={"report": report}, requirements=["Explain actual completed score, target coverage, strengths, concrete gaps and next teaching. Do not hide partial results."]))
    route = platform.next_step(state, report, at=at)
    if route["action"] == "administer_next_planned_diagnostic":
        plan = next((p for p in state.get("goal_assessment_plans", []) if p["id"] == route.get("plan_id")), None)
        require(plan is not None and route.get("task_id"), "diagnostic cursor must bind an actual frozen plan and task")
        form = _assessment_form(state, plan, route["task_id"])
        if form is None:
            return _host(_order("recover_assessment_form", state, context={"assessment_plan": plan, "task_id": route["task_id"]}, requirements=["Recover the exact frozen original form and private scoring material from its source. Its digest must match the preserved plan; do not invent a replacement or repeat a supplied response."]))
        pause = _visit_pause_step(state, course, route, at)
        if pause:
            return pause
        return {"actor": "learner", "action": "respond_to_diagnostic", **{k: v for k, v in route.items() if k != "action"},
                "assessment_id": route.get("assessment_id") or "baseline-" + digest([state["learner_id"], plan["definition_sha256"]])[:24],
                "learner_view": _diagnostic_view(plan, form, route["task_id"]), "technical_work_required": False}
    if course is None:
        if route["action"] == "clarify_goal_and_constraints":
            return {"actor": "learner", "action": "clarify_goal_and_constraints", "reason": route["reason"], "technical_work_required": False}
        if route["action"] == "prepare_target_assessment_plan":
            return _host(_order("author_assessment_plan", state, context={"goal_intent": state.get("diagnostic", {}).get("goal_intent"), "goal": next((g for g in state.get("goal_versions", []) if g["id"] == _goal_id(state)), None), "profile": state.get("profile")}, requirements=["Author actual goal-based diagnostic forms, target tasks, conditions, weights and scoring criteria before learner responses."]))
        if route["action"] == "review_recorded_diagnostic":
            return _host(_order("review_assessment", state, context=route, requirements=["Review original preserved answers, never request already supplied answers again."]))
        return _host(build(state, media_root=media_root, media_policy=media_policy)["work_orders"][0])
    produced = build(state, course["id"], media_root=media_root, media_policy=media_policy)
    if produced["work_orders"]:
        return _host(produced["work_orders"][0], full_course_ready=False, remaining_work_orders=len(produced["work_orders"]))
    if not _acceptance(state, course):
        conflicts = [e["computed"]["policy_scope_conflict"] for e in _result_events(state, course, "enroll_complete_course") if e.get("computed", {}).get("policy_scope_conflict")]
        return {"actor": "learner", "action": "accept_complete_course", "course_id": course["id"], "course_sha256": course_digest(course), "reviewable_course": course,
                "full_course_ready": True, "authorization_conflict": conflicts[-1] if conflicts else None,
                "reason": "The prepared revision exceeds the scope of the previously accepted adaptation policy; review its concrete impact before accepting or requesting a smaller change." if conflicts else "Complete materials are prepared; accept the concrete target, scope and investment, or request changes."}
    if not any(c["id"] == course["id"] for c in state.get("teaching_courses", [])):
        return _host(_order("enroll_complete_course", state, course, context={"course": course, "acceptance": _acceptance(state, course)}, requirements=["Atomically enroll the accepted complete course using preserved explicit standards; do not replace an old goal."]))
    action = route["action"]
    node = next((n for n in course["nodes"] if n["id"] == route.get("node_id")), None)
    continuation = _continuation_step(state, course)
    if continuation:
        return continuation
    forecast = _forecast_step(state, course)
    if forecast:
        return forecast
    if action.startswith("deliver_") or action.startswith("show_") or action in {"administer_scheduled_assessment", "review_previously_taught_content"}:
        pause = _visit_pause_step(state, course, route, at)
        if pause:
            return pause
    if action == "wait_for_scheduled_check":
        return {"actor": "learner", **route, "technical_work_required": False,
                "reason": "Prepared delayed check is waiting for its genuine release window; no future result has been created."}
    if action == "review_course_results":
        closures = [e for e in _result_events(state, course, "review_course_results") if e.get("computed", {}).get("evidence_sha256") == _evidence_digest(state, course)]
        if closures:
            computed = closures[-1]["computed"]
            if computed["graduation_ready"]:
                return {"actor": "learner", "action": "goal_completed", "goal_id": course["goal_id"], "course_id": course["id"],
                        "metrics": computed["metrics"], "evidence_based": True, "technical_work_required": False}
            return _host(_order("author_course_revision", state, course, context={"course": course, "route": route, "remaining_target_evidence": computed["metrics"]},
                                requirements=["Prepare a bounded follow-up for the actual unmet target/retention evidence. Preserve completed work and current time/total-investment constraints."]))
    if action in {"review_course_against_new_evidence", "prepare_evidence_based_course_revision", "teach_identified_gap", "review_classroom_node", "resolve_assessment_time_conflict", "resolve_prerequisite_or_budget", "review_course_results", "review_recorded_diagnostic"}:
        kind = {"review_classroom_node": "review_node", "teach_identified_gap": "author_course_revision", "prepare_evidence_based_course_revision": "author_course_revision", "review_recorded_diagnostic": "review_assessment", "resolve_assessment_time_conflict": "author_course_revision", "resolve_prerequisite_or_budget": "author_course_revision"}.get(action, action)
        return _host(_order(kind, state, course, node, context={"route": route, "course": course, "report": report}, requirements=["Use preserved actual evidence and current time constraints; retain compatible history and change only justified future work."]))
    if node and node["kind"] in LEARNING_KINDS:
        lesson = _lesson_for(state, course, node)
        row = _session(state, lesson)
        if row:
            lesson = platform.resolve_session_lesson(state, row["payload"])
        session = row["payload"] if row else teaching.start_session(lesson, state["learner_id"])
        position = teaching.session_status(lesson, session)
        action = position["next_action"]
        context = {"lesson": lesson, "session": session, "snapshot_id": row["id"] if row else None, "session_id": row["session_id"] if row else "class-" + digest([state["learner_id"], course["id"], lesson["id"]])[:24], "position": position, "session_budget": route.get("session_budget")}
        if action.startswith("deliver_"):
            section = action[len("deliver_"):]
            context.update(section=section, content=_delivery_content(lesson, section))
            return _host(_order("deliver_teaching", state, course, node, context=context, requirements=["Deliver this actual explanation/model to the learner; record the real delivery reference. This is not evidence of understanding."]))
        if action.startswith("show_"):
            aid = action[len("show_"):]
            missing = [m["id"] for m in lesson.get("media", []) if aid in m.get("required_for", []) and not any(e.get("type") == "media_played" and e.get("media_id") == m["id"] for e in session["events"])]
            if missing:
                return {"actor": "learner", "action": "confirm_actual_media_audibility", "lesson_id": lesson["id"], "session_id": context["session_id"], "media_ids": missing, "technical_work_required": False}
            context["activity"] = next(a for a in lesson["activities"] if a["id"] == aid)
            return _host(_order("deliver_practice", state, course, node, context=context, requirements=["Present the already taught activity with its stated supports; wait for an actual learner response."]))
        if action in {"give_specific_feedback", "review_repair"}:
            return _host(_order("review_response", state, course, node, context=context, requirements=["Identify the actual error, show a complete acceptable answer, explain why, and offer a targeted repair. Never invent the student's response."]))
        return {"actor": "learner", "action": "respond_to_repair" if action == "explain_then_offer_repair" else "resume_when_available" if action == "explain_and_save_breakpoint" else "respond_to_activity", "course_id": course["id"], "lesson_id": lesson["id"], "session_id": context["session_id"], "position": position, "session_budget": route.get("session_budget"), "technical_work_required": False}
    if node and node["kind"] in CHECKPOINT_KINDS:
        packet = _checkpoint_for(state, course, node)
        prepared = [e for e in _result_events(state, course, "prepare_checkpoint_administration") if e["order"].get("node_id") == node["id"]]
        if not prepared:
            return _host(_order("prepare_checkpoint_administration", state, course, node, context={"checkpoint": packet, "route": route}, requirements=["Bind these already prepared questions/keys/rubric to a fresh sealed assessment plan; do not use teaching examples as unseen tests."]))
        plan = prepared[-1]["result"]["payload"]["assessment_plan"]
        assessment_id = prepared[-1]["result"]["payload"]["assessment_id"]
        responses = [r for a in state.get("goal_assessment_attempts", []) if a.get("assessment_id") == assessment_id for r in a["responses"]]
        current_task_ids = {t["id"] for t in packet["tasks"]}
        tasks = [t for o in plan["outcomes"] for t in o["tasks"] if t["id"] in current_task_ids]
        unanswered = [t for t in tasks if t["id"] not in {r["task_id"] for r in responses}]
        if unanswered:
            return {"actor": "learner", "action": "respond_to_checkpoint", "course_id": course["id"], "node_id": node["id"], "plan_id": plan["id"], "assessment_id": assessment_id, "task_id": unanswered[0]["id"], "learner_view": learner_checkpoint_view(packet, unanswered[0]["id"]), "session_budget": route.get("session_budget"), "technical_work_required": False}
        return _host(_order("review_node", state, course, node, context={"route": route, "assessment_id": assessment_id}, requirements=["Record actual checkpoint completion/readiness and actual observed time; do not infer mastery."]))
    return {"actor": "host", "action": "capability_blocked", "blocker": {"capability": "lifecycle route adapter", "reason": "No supported operation is registered for the observed route: " + action, "evidence_ref": "platform-next:" + digest(route)}, "learner_permission_needed": False}


def _append_delta(state, base_sha256, appends, event_id, at, *, active_course=None):
    return platform.make_delta(state, base_sha256, appends=appends, active_course=active_course, event_id=event_id, occurred_at=at)


def _merge_event(delta, event):
    delta.setdefault("append", {}).setdefault("education_events", []).append(event)
    return delta


def _validated_delta(state, delta):
    from learning_archive import _delta_event
    from learning_engine import validate
    candidate = copy.deepcopy(state)
    _delta_event(candidate, {"event": delta, "event_id": delta["event_id"]})
    errors = validate(candidate)
    require(not errors, "; ".join(errors))
    return delta


def _record(order, result, at):
    return {"id": "work-result-" + order["id"], "type": EVENT_TYPE, "action": "work_result",
            "learner_id": order["learner_id"], "occurred_at": at,
            "evidence_ref": result["review"]["evidence_ref"], "order": copy.deepcopy(order), "result": copy.deepcopy(result)}


def _snapshot_append(state, context, payload, at):
    previous = next((r for r in state.get("teaching_sessions", []) if r["id"] == context.get("snapshot_id")), None)
    revision = previous["revision"] + 1 if previous else 0
    return platform.snapshot(payload, session_id=context["session_id"], revision=revision, occurred_at=at,
                             record_id=context["session_id"] + ":" + str(revision))


def consume_result(state, order, result, base_sha256, occurred_at=None, *, media_root=None):
    """Validate actual host output and stage/archive it; work orders never count."""
    require(isinstance(order, dict) and order.get("schema") == ORDER_SCHEMA, "invalid work order")
    require(isinstance(result, dict) and result.get("schema") == RESULT_SCHEMA, "invalid work result")
    for field in ("learner_id", "goal_id", "course_id", "node_id"):
        require(result.get(field) == order.get(field), "work result " + field + " differs from its binding")
    require(result.get("work_order_id") == order["id"] and result.get("work_order_sha256") == digest(order), "work result is not bound to the exact order")
    require(order["learner_id"] == state.get("learner_id"), "work order belongs to another learner")
    _quality(result)
    existing = next((e for e in _events(state, "work_result") if e["order"]["id"] == order["id"]), None)
    if existing:
        require(existing["result"] == result, "conflicting result for an already completed work order")
        return {"kind": "orchestration_noop", "work_order_id": order["id"], "reason": "exact result already archived"}
    require(order.get("goal_id") == _goal_id(state), "work order belongs to an old goal")
    at = occurred_at or result.get("occurred_at")
    require(instant(at) >= instant(state["updated_at"]), "result cannot predate the current checkpoint")
    require(instant(state["updated_at"]) <= instant(result.get("occurred_at")) <= instant(at), "actual host result time must follow its source checkpoint and precede archival")
    course = _course(state, order.get("course_id")) if order.get("course_id") else None
    if course:
        require(order.get("course_sha256") == course_digest(course) and order.get("assessment_basis_sha256") == digest(course["assessment_basis"]), "stale course version or assessment basis")
    require(order.get("input_sha256") == digest(order.get("context", {})), "work order context was modified")
    unsigned = {k: v for k, v in order.items() if k != "id"}
    require(order["id"] == "teach-work-" + digest(unsigned)[:32], "work order identifier is not reproducible")
    kind, payload, context = order["kind"], result.get("payload"), order["context"]
    require(isinstance(payload, dict), "work result payload must be an object")
    record = _record(order, result, at)
    appends = {"education_events": [record]}
    node = next((n for n in course["nodes"] if n["id"] == order.get("node_id")), None) if course else None
    if kind in {"author_full_course", "author_course_revision"}:
        drafted = payload.get("course")
        require(isinstance(drafted, dict) and drafted.get("learner_id") == state["learner_id"] and drafted.get("goal_id") == _goal_id(state), "host must author this learner's actual goal course")
        require(drafted.get("status") == "draft", "host authoring cannot invent accepted status")
        require(not any(c["id"] == drafted["id"] for c in state.get("teaching_courses", [])), "course revision must use a new immutable identifier")
        teaching.resolve_course_basis(drafted, state, require_current=True)
        plan = next(p for p in state["goal_assessment_plans"] if p["id"] == drafted["assessment_plan_id"])
        require(not teaching.validate_course(drafted, plan), "authored course contract failed validation")
        require(all(n.get("lesson_id") for n in drafted["nodes"] if n["kind"] in LEARNING_KINDS), "every teaching/practice/review node needs an actual packet identifier")
        require(isinstance(payload.get("native_goal"), dict) and text(payload.get("curriculum_id")), "full-course production needs explicit native goal standards and curriculum identity")
        require(_substantive(drafted), "course contract contains placeholders")
    elif kind in {"author_lesson", "review_lesson"}:
        lesson = payload.get("lesson") if kind == "author_lesson" else context["lesson"]
        _check_lesson(lesson, course, node)
        if kind == "review_lesson":
            require(payload.get("lesson_sha256") == digest(lesson), "review must bind the exact actual lesson")
            require(lesson == _lesson_for(state, course, node), "review must refer to the preserved packet, not a substitute")
        if kind == "author_lesson" and any(c["id"] == course["id"] for c in state.get("teaching_courses", [])):
            appends["teaching_lessons"] = [copy.deepcopy(lesson)]
    elif kind == "author_checkpoint":
        errors = validate_checkpoint(payload.get("checkpoint"), course, node)
        require(not errors, "; ".join(errors))
        media = payload["checkpoint"].get("media", [])
        if media:
            errors = _media_check(media, {"required_kinds": [], "audio_required": any(t["domain"] == "listening" for t in payload["checkpoint"]["tasks"]), "reason": "Checkpoint input"}, media_root, checkpoint=payload["checkpoint"])
            require(not errors, "; ".join(errors))
    elif kind == "produce_media":
        require(payload.get("lesson_id") == node["lesson_id"], "media must belong to its exact lesson")
        require(context["lesson"] == _lesson_for(state, course, node), "media was authored for a stale or substituted lesson")
        errors = _media_check(payload.get("media", []), context["media_policy"], media_root, lesson=context["lesson"])
        require(not errors, "; ".join(errors))
    elif kind == "enroll_complete_course":
        require(readiness(state, course["id"], media_root=media_root)["ready"], "all course materials must be actually ready before enrollment")
        acceptance = _acceptance(state, course)
        require(acceptance is not None, "actual learner acceptance is required")
        sources = [e for e in _result_events(state) if e["order"]["kind"] in {"author_full_course", "author_course_revision"} and e["result"]["payload"]["course"]["id"] == course["id"]]
        authored = sources[-1]["result"]["payload"]
        accepted = copy.deepcopy(course)
        accepted.update(status="accepted", acceptance=acceptance)
        packets = [_lesson_for(state, course, n) for n in course["nodes"] if n["kind"] in LEARNING_KINDS]
        spec = {"id": order["id"], "goal": authored["native_goal"], "assessment_plan": next(p for p in state["goal_assessment_plans"] if p["id"] == course["assessment_plan_id"]),
                "course": accepted, "lessons": packets, "curriculum_id": authored["curriculum_id"], "acceptance_ref": acceptance["evidence_ref"],
                "accepted_at": acceptance["accepted_at"], "frozen_at": at, "occurred_at": at}
        if authored.get("stage_groups"):
            spec["stage_groups"] = authored["stage_groups"]
        if acceptance.get("authorization_kind") == "policy":
            spec.update({key: copy.deepcopy(authored[key]) for key in ("authorization", "policy_id", "action")})
        if state.get("goal_versions"):
            try:
                delta = course_enrollment.bind_existing_course(state, spec, base_sha256)
            except ValueError as exc:
                if acceptance.get("authorization_kind") != "policy" or "policy" not in str(exc).lower() and "explicit learner acceptance" not in str(exc).lower():
                    raise
                record["computed"] = {"policy_scope_conflict": {"reason": str(exc), "policy_id": acceptance["policy_id"],
                    "course_id": course["id"], "course_sha256": course_digest(course), "planned_minutes": course["planned_minutes"],
                    "course_activated": False, "new_learner_consent_created": False}}
                return _append_delta(state, base_sha256, {"education_events": [record]}, "scope-conflict-" + order["id"], at)
        else:
            delta = course_enrollment.enroll_course(state, spec, base_sha256)
        return _validated_delta(state, _merge_event(delta, record))
    elif kind == "review_continuation":
        source, target, original = (context[k] for k in ("source_lesson", "target_lesson", "source_snapshot"))
        require(target == _lesson_for(state, course, node) and _session(state, target) is None, "continuation target is stale or already started")
        require(_session(state, source) == original, "original half-lesson changed; review its latest exact breakpoint")
        require(source == platform.resolve_session_lesson(state, original["payload"]), "continuation source must use its exact preserved session packet")
        review = payload.get("continuation_review")
        require(isinstance(review, dict) and instant(review.get("reviewed_at")) == instant(at), "continuation needs its actual compatibility review time")
        continued = teaching.carry_session(source, target, original["payload"], review)
        sid = "class-" + digest([state["learner_id"], course["id"], target["id"]])[:24]
        appends["teaching_sessions"] = [platform.snapshot(continued, session_id=sid, revision=0, occurred_at=at, record_id=sid + ":0")]
    elif kind == "deliver_report":
        require(text(payload.get("explanation")) and text(payload.get("delivery_ref")), "report needs an actually delivered explanation")
        report = context["report"]
        require(digest(goal_assessment.report_for_state(state)) == digest(report), "report changed before delivery")
        appends["education_events"].append({"id": "delivered-" + order["id"], "type": "report_delivered", "learner_id": state["learner_id"], "occurred_at": at,
                "evidence_ref": payload["delivery_ref"], "report_sha256": digest(report), "explained": {k: True for k in ("scores", "coverage", "gaps", "next_teaching")}, "explanation": payload["explanation"]})
    elif kind in {"deliver_teaching", "deliver_practice", "review_response"}:
        lesson = context["lesson"]
        current = _session(state, lesson)
        require((current["id"] if current else None) == context.get("snapshot_id"), "classroom response/delivery is stale; resume exact current snapshot")
        require(lesson == (platform.resolve_session_lesson(state, current["payload"]) if current else _lesson_for(state, course, node)), "classroom delivery must use its exact preserved lesson version")
        actual = current["payload"] if current else teaching.start_session(lesson, state["learner_id"])
        require(digest(actual) == digest(context["session"]), "source classroom events changed")
        event = {"id": "class-" + order["id"], "at": at}
        if kind == "deliver_teaching":
            require(payload.get("content_sha256") == digest(context["content"]) and text(payload.get("delivery_ref")), "teaching delivery needs exact content and actual reference")
            event.update(type="delivered", section=context["section"], delivery_ref=payload["delivery_ref"])
        elif kind == "deliver_practice":
            require(payload.get("activity_id") == context["activity"]["id"] and text(payload.get("delivery_ref")), "practice delivery needs exact activity and actual reference")
            event.update(type="show_practice", activity_id=context["activity"]["id"], delivery_ref=payload["delivery_ref"])
        else:
            feedback = payload.get("feedback")
            require(isinstance(feedback, dict) and feedback.get("activity_id") == context["position"]["current_activity_id"], "feedback must address the actual current response")
            require(payload.get("response_sha256") == digest(context["position"]["last_response"]), "feedback source response differs")
            event.update(copy.deepcopy(feedback), type="feedback", id=event["id"], at=at)
        updated = teaching.apply_event(lesson, actual, event)
        appends["teaching_sessions"] = [_snapshot_append(state, context, updated, at)]
    elif kind == "review_node":
        spec = payload.get("node_review")
        require(isinstance(spec, dict) and spec.get("course_id") == course["id"] and spec.get("node_id") == node["id"], "node review must address the source node")
        require(spec.get("occurred_at") == at, "node review time differs from its source operation")
        delta = course_enrollment.node_review_bridge(state, spec, base_sha256)
        return _validated_delta(state, _merge_event(delta, record))
    elif kind == "recover_assessment_form":
        plan = context["assessment_plan"]
        require(any(p == plan for p in state.get("goal_assessment_plans", [])), "source assessment plan changed")
        selected = copy.deepcopy(plan)
        selected["outcomes"] = [{**o, "tasks": [t for t in o["tasks"] if t["id"] == context["task_id"]]}
                                for o in plan["outcomes"] if any(t["id"] == context["task_id"] for t in o["tasks"])]
        _validate_form_binding(selected, payload.get("forms"), recovering=True)
    elif kind in {"author_assessment_plan", "prepare_checkpoint_administration"}:
        plan = payload.get("assessment_plan")
        require(not goal_assessment.validate_plan(plan) and plan.get("learner_id") == state["learner_id"] and plan.get("goal_id") == _goal_id(state), "assessment plan is invalid or belongs to another goal/learner")
        forms = payload.get("forms", [])
        if kind == "prepare_checkpoint_administration":
            forms = [_checkpoint_for(state, course, n) for n in course["nodes"] if n["kind"] in CHECKPOINT_KINDS]
            require(text(payload.get("assessment_id")), "checkpoint administration needs a new assessment run id")
            original = next(p for p in state["goal_assessment_plans"] if p["id"] == course["assessment_plan_id"])
            require({o["id"] for o in plan["outcomes"]} == {o["id"] for o in original["outcomes"]}, "checkpoint must retain the full goal denominator")
            before = {o["id"]: o for o in original["outcomes"]}
            for outcome in plan["outcomes"]:
                require(all(outcome[k] == before[outcome["id"]][k] for k in ("domain", "weight", "success_criteria", "target_conditions")), "checkpoint cannot silently change target standards or weights")
            measured = {t["id"] for t in context["checkpoint"]["tasks"]}
            planned = {t["id"] for o in plan["outcomes"] for t in o["tasks"]}
            require(measured <= planned, "checkpoint plan omits actual node tasks")
            for task_id in sorted(planned - measured):
                appends["education_events"].append({"id": "scheduled-later-" + digest([order["id"], task_id])[:24],
                    "type": "assessment_task_status", "learner_id": state["learner_id"], "occurred_at": at,
                    "evidence_ref": result["review"]["evidence_ref"], "plan_id": plan["id"], "assessment_id": payload["assessment_id"],
                    "task_id": task_id, "status": "deferred", "reason": "This node administers a declared subset; other full-goal tasks remain scheduled at their own nodes and are not scored as zero."})
        _validate_form_binding(plan, forms)
        appends["goal_assessment_plans"] = [plan]
    elif kind == "review_assessment_input":
        raw = context["input"]
        attempt = payload.get("attempt")
        plan = next((p for p in state["goal_assessment_plans"] if p["id"] == raw["plan_id"]), None)
        require(plan is not None and not goal_assessment.validate_attempt(plan, attempt), "reviewed assessment attempt does not validate")
        require(attempt["assessment_id"] == raw["assessment_id"] and len(attempt["responses"]) == 1, "grade exactly the preserved original response")
        response = attempt["responses"][0]
        require(response["task_id"] == raw["task_id"] and response.get("original_response") == raw.get("text") and response["evidence_ref"] == raw["evidence_ref"] and response["conditions"] == raw.get("conditions", {}), "teacher may grade but cannot change learner answer or observed conditions")
        require(instant(attempt["occurred_at"]) == instant(raw["occurred_at"]), "attempt must preserve the actual response time")
        appends["goal_assessment_attempts"] = [attempt]
    elif kind == "review_assessment":
        reviews = payload.get("reviews")
        require(isinstance(reviews, list) and reviews, "actual original-score reviews required")
        appends["goal_assessment_reviews"] = reviews
    elif kind == "review_course_against_new_evidence":
        review = payload.get("course_evidence_review")
        require(isinstance(review, dict) and review.get("course_id") == course["id"] and review.get("report_sha256") == digest(goal_assessment.report_for_state(state)), "course adaptation must bind current actual report")
        appends["education_events"].append(review)
    elif kind == "review_course_results":
        from learning_engine import metrics
        import curriculum_runtime
        reviews = payload.get("observation_reviews", [])
        require(isinstance(reviews, list), "closure must explicitly review actual assessment sources")
        observations = []
        known = {o["id"]: o for o in state.get("observations", [])}
        for entry in reviews:
            require(isinstance(entry, dict) and text(entry.get("assessment_id")), "closure needs a real assessment identity")
            converted = goal_assessment.observation_candidates(state, entry["assessment_id"], entry.get("review"))
            require(converted["goal_id"] == course["goal_id"], "closure evidence belongs to another goal")
            for observation in converted["observations"]:
                if observation["id"] in known:
                    require(known[observation["id"]] == observation, "closure cannot rewrite an original observation")
                else:
                    observations.append(observation)
                    known[observation["id"]] = observation
        completion = payload.get("completion_review")
        require(isinstance(completion, dict) and all(text(completion.get(k)) for k in ("reviewer", "evidence_ref", "rationale", "next_action")), "closure requires an actual attributed explanation of results and next steps")
        candidate = copy.deepcopy(state)
        candidate.setdefault("observations", []).extend(observations)
        measured = metrics(candidate, course["goal_id"])
        current_course = curriculum_runtime.curriculum_metrics(candidate, course["curriculum_id"], at=at)
        require(current_course["course_pct"] == 100, "course closure cannot skip unfinished classroom nodes")
        measured["course_pct"] = current_course["course_pct"]
        record["computed"] = {"graduation_ready": measured["graduation_ready"], "evidence_sha256": _evidence_digest(candidate, course),
            "metrics": {k: measured[k] for k in ("goal_id", "mastery_pct", "coverage_pct", "course_pct", "graduation_ready", "atoms", "remaining")},
            "future_evidence_created": False}
        all_appends = {"education_events": [record]}
        if observations:
            all_appends["observations"] = observations
        changes = {}
        if measured["graduation_ready"]:
            changes = {"status": {"before": state.get("status"), "after": "graduated"},
                       "next_actions": {"before": state.get("next_actions"), "after": ["目标已由真实独立表现、保持证据与终测支持；保存成果，按需要安排维持学习或协商新的目标。"]}}
        return course_enrollment._delta(state, {"id": order["id"], "occurred_at": at}, base_sha256, all_appends, changes)
    elif kind in {"propose_goal_change", "accept_goal_change"}:
        import goal_management
        if kind == "propose_goal_change":
            spec = payload.get("proposal")
            require(isinstance(spec, dict) and spec.get("request_ref") == context["input"]["evidence_ref"], "goal proposal must preserve the actual learner request")
            delta = goal_management.propose(state, spec, base_sha256)
        else:
            spec = payload.get("acceptance")
            actual = context["authorization_input"]
            require(isinstance(spec, dict) and spec.get("proposal_id") == context["proposal"]["id"] and spec.get("acceptance_ref") == actual["evidence_ref"], "goal acceptance must bind actual learner authorization and exact proposal")
            delta = goal_management.accept(state, spec, base_sha256)
        return _validated_delta(state, _merge_event(delta, record))
    else:
        raise OrchestrationError("host action needs a concrete supported native operation; unexecuted work cannot be called complete: " + kind)
    return _append_delta(state, base_sha256, appends, "orchestrated-" + order["id"], at)


def _validate_form_binding(plan, forms, *, recovering=False):
    require(isinstance(forms, list) and forms and all(isinstance(f, dict) for f in forms), "assessment requires actual forms, not only hashes")
    by_id = {f.get("id"): f for f in forms}
    for outcome in plan["outcomes"]:
        for task in outcome["tasks"]:
            form = by_id.get(task["form_id"])
            require(form is not None and digest(form) == task["form_sha256"], "frozen plan does not bind actual supplied form bytes")
            if recovering and not form.get("tasks"):
                require(form.get("outcome_id") == outcome["id"] and form.get("domain") == outcome["domain"], "recovered original form belongs to another target outcome")
                if form.get("items"):
                    require(text(form.get("input")) and all(text(i.get("prompt")) and text(i.get("acceptable_answer")) and teaching._number(i.get("max_score")) for i in form["items"])
                            and sum(i["max_score"] for i in form["items"]) == task["max_score"], "original item questions, answers or score scale differ")
                else:
                    rubric = form.get("rubric", {})
                    require(text(form.get("prompt")) and rubric.get("dimensions") and rubric.get("scale") and rubric.get("max_score") == task["max_score"], "original performance prompt or rubric is incomplete")
                continue
            item = next((t for t in form.get("tasks", []) if t.get("id") == task["id"]), None)
            require(item is not None and text(item.get("prompt")) and item.get("max_score") == task["max_score"], "actual frozen question/scale differs from plan")
            require(item.get("outcome_id", outcome["id"]) == outcome["id"] and item.get("domain", outcome["domain"]) == outcome["domain"], "frozen task belongs to another outcome or skill domain")
            require(bool(item.get("scoring", item.get("rubric"))) and text(item.get("model_answer", item.get("acceptable_answer"))), "actual assessment key/rubric missing")


def consume_input(state, raw, base_sha256):
    """Separate user-originated facts from host content generation."""
    require(isinstance(raw, dict) and raw.get("learner_id") == state.get("learner_id"), "learner input identity mismatch")
    require(teaching.SHA.fullmatch(str(base_sha256)), "input must bind exact source checkpoint bytes")
    old = next((e for e in _events(state, "learner_input") if e["input"].get("evidence_ref") == raw.get("evidence_ref")), None)
    if old:
        require(old["input"] == raw, "conflicting reuse of learner input evidence")
        return {"kind": "orchestration_noop", "reason": "learner input already preserved"}
    if raw.get("type") == "goal_request":
        if "goal-input-" + digest(raw)[:32] in state.get("event_ids", []):
            return {"kind": "orchestration_noop", "reason": "initial goal request already preserved"}
        require(_goal_id(state) is None and not state.get("goal_versions"), "existing goals require the versioned goal-change path")
        require(text(raw.get("goal_id")) and text(raw.get("text")) and text(raw.get("evidence_ref")), "initial goal needs the actual learner's statement and source")
        require(instant(raw.get("occurred_at")) >= instant(state["updated_at"]), "goal input predates current checkpoint")
        intent = copy.deepcopy(raw.get("goal_intent", {}))
        require(isinstance(intent, dict), "goal intent must be an object")
        intent.update(summary=raw["text"], evidence_ref=raw["evidence_ref"])
        event = {"event_id": "goal-input-" + digest(raw)[:32], "kind": "goal_intent_and_routing_completed", "learner_id": state["learner_id"],
                 "protocol_version": state["protocol_version"], "occurred_at": raw["occurred_at"], "base_revision": state["revision"],
                 "base_checkpoint_sha256": base_sha256, "reserved_goal_id": raw["goal_id"], "goal_intent": intent,
                 "routing_screen": {"status": "goal_recorded_assessment_not_yet_administered", "evidence_ref": raw["evidence_ref"]}, "next_block": "target_assessment"}
        from learning_archive import _diagnostic_event
        candidate = copy.deepcopy(state)
        _diagnostic_event(candidate, {"event": event, "event_id": event["event_id"]}, {})
        return event
    require(raw.get("goal_id") == _goal_id(state), "learner input belongs to another goal")
    require(text(raw.get("evidence_ref")) and instant(raw.get("occurred_at")) >= instant(state["updated_at"]), "input needs its actual evidence and current time")
    kind, at = raw.get("type"), raw["occurred_at"]
    require(kind in {"course_acceptance", "learner_response", "repair_response", "pause", "resume", "continue_learning", "media_confirmation", "assessment_response", "time_constraint", "goal_change", "goal_change_acceptance"}, "unsupported learner input type")
    record = {"id": "learner-input-" + digest(raw)[:32], "type": EVENT_TYPE, "action": "learner_input", "learner_id": state["learner_id"], "occurred_at": at, "evidence_ref": raw["evidence_ref"], "input": copy.deepcopy(raw)}
    appends = {"education_events": [record]}
    if kind == "course_acceptance":
        course = _course(state, raw.get("course_id"))
        require(course is not None and raw.get("course_sha256") == course_digest(course) and text(raw.get("text")), "acceptance must bind the concrete reviewed course and actual learner statement")
    elif kind == "continue_learning":
        require(text(raw.get("text")), "a new study visit needs an actual continuation request")
    elif kind in {"goal_change", "goal_change_acceptance"}:
        require(text(raw.get("text")), "goal change must preserve the learner's actual request")
        require(bool(state.get("goal_versions")), "first goal uses the initial goal request path")
        if kind == "goal_change_acceptance":
            proposal = next((p for p in state.get("goal_proposals", []) if p["id"] == raw.get("proposal_id")), None)
            require(proposal is not None and raw.get("proposal_sha256") == proposal["definition_sha256"], "acceptance must bind the concrete new-goal proposal")
    elif kind == "assessment_response":
        require(text(raw.get("text")) or text(raw.get("audio_ref")), "preserve an actual assessment response")
        plan = next((p for p in state.get("goal_assessment_plans", []) if p["id"] == raw.get("plan_id")), None)
        require(plan is not None and any(t["id"] == raw.get("task_id") for o in plan["outcomes"] for t in o["tasks"]), "assessment input does not bind a frozen task")
        require(text(raw.get("assessment_id")) and isinstance(raw.get("conditions"), dict), "actual run and observed conditions required")
    elif kind == "time_constraint":
        import adaptive_learning
        spec = {"id": record["id"], "occurred_at": at, "request_ref": raw["evidence_ref"], "session_minutes": raw.get("session_minutes", state["profile"].get("session_minutes")), "weekly_minutes": raw.get("weekly_minutes", state["profile"].get("weekly_minutes"))}
        require(teaching._number(spec["session_minutes"]) and spec["session_minutes"] > 0, "session limit must be a positive actual preference")
        require(spec["weekly_minutes"] is None or teaching._number(spec["weekly_minutes"]) and spec["weekly_minutes"] > 0, "weekly availability must be a positive actual preference when known")
        if not state.get("active_curriculum_id") or spec["weekly_minutes"] is None or spec["weekly_minutes"] < spec["session_minutes"]:
            profile = copy.deepcopy(state["profile"])
            profile.update({key: spec[key] for key in ("session_minutes", "weekly_minutes")})
            return course_enrollment._delta(state, {"id": record["id"], "occurred_at": at}, base_sha256,
                appends, {"profile": {"before": state["profile"], "after": profile}})
        delta = adaptive_learning.schedule(state, spec, base_sha256)
        return _validated_delta(state, _merge_event(delta, record))
    else:
        lesson = next((l for l in state.get("teaching_lessons", []) if l["id"] == raw.get("lesson_id") and l["goal_id"] == _goal_id(state)), None)
        require(lesson is not None, "classroom input needs this goal's actual lesson")
        row = _session(state, lesson)
        require(row is not None and raw.get("session_id") == row["session_id"], "classroom input must bind the current session")
        lesson = platform.resolve_session_lesson(state, row["payload"])
        position = teaching.session_status(lesson, row["payload"])
        event = {"id": record["id"], "at": at}
        if kind in {"learner_response", "repair_response"}:
            require(raw.get("activity_id") == position["current_activity_id"], "response belongs to a different activity")
            event.update(type="response" if kind == "learner_response" else "repair", activity_id=raw["activity_id"])
            event.update({k: raw[k] for k in ("text", "audio_ref", "unable_to_respond") if k in raw})
        elif kind in {"pause", "resume"}:
            require(text(raw.get("text")), "pause/resume must preserve actual request")
            event.update(type="explanation_only" if kind == "pause" else "resume_practice", learner_request=raw["text"])
        elif kind == "media_confirmation":
            require(raw.get("audibility_confirmed") is True, "media must actually be audible")
            event.update(type="media_played", media_id=raw.get("media_id"), audibility_confirmed=True)
        updated = teaching.apply_event(lesson, row["payload"], event)
        appends["teaching_sessions"] = [_snapshot_append(state, {"snapshot_id": row["id"], "session_id": row["session_id"]}, updated, at)]
    return _append_delta(state, base_sha256, appends, record["id"], at)


def validate_event(event, state):
    """State validation hook; no recursive calls to the platform validator."""
    errors = []
    try:
        require(event.get("type") == EVENT_TYPE and event.get("learner_id") == state.get("learner_id"), "orchestration event identity mismatch")
        instant(event.get("occurred_at"))
        require(text(event.get("evidence_ref")), "orchestration event needs original evidence")
        if event.get("action") == "visit_pause":
            budget = event.get("visit_budget")
            require(isinstance(budget, dict) and isinstance(event.get("breakpoint"), dict), "visit pause needs an object budget and breakpoint")
            require(teaching._number(budget.get("limit_minutes")) and budget["limit_minutes"] > 0, "visit pause limit must be a finite positive number")
            require(teaching._number(budget.get("elapsed_wallclock_minutes")) and budget["elapsed_wallclock_minutes"] >= 0, "visit pause elapsed clock must be a finite nonnegative number")
            require(budget.get("exhausted") is True and budget.get("actual_learning_minutes_inferred") is False and event.get("actual_learning_minutes_created") is False, "visit pause cannot fabricate actual study minutes")
            elapsed = (instant(budget.get("observed_at")) - instant(budget.get("visit_started_at"))).total_seconds() / 60
            require(elapsed >= budget["limit_minutes"], "visit pause clock does not reach the actual cap")
            require(abs(elapsed - budget["elapsed_wallclock_minutes"]) <= 0.001, "visit pause elapsed clock differs from its observed timestamps")
            require(instant(event["occurred_at"]) >= instant(budget["observed_at"]), "visit pause cannot predate its actual clock observation")
            require(text(budget.get("id")) and budget["id"] == event.get("id") and event["evidence_ref"] == "observed-session-clock:" + budget["id"], "visit pause identity and clock evidence must agree")
        elif event.get("action") == "learner_input":
            raw = event.get("input")
            require(isinstance(raw, dict) and raw.get("learner_id") == event["learner_id"] and raw.get("evidence_ref") == event["evidence_ref"], "learner input source mismatch")
        elif event.get("action") == "work_result":
            order, result = event.get("order"), event.get("result")
            require(isinstance(order, dict) and isinstance(result, dict) and order.get("schema") == ORDER_SCHEMA and result.get("schema") == RESULT_SCHEMA, "orchestration work/result schema missing")
            require(order.get("learner_id") == event["learner_id"] == result.get("learner_id"), "cross-learner work result")
            require(all(result.get(k) == order.get(k) for k in ("goal_id", "course_id", "node_id")), "work result goal, course or node binding changed")
            require(result.get("work_order_id") == order.get("id") and result.get("work_order_sha256") == digest(order), "work result order fingerprint mismatch")
            require(order.get("input_sha256") == digest(order.get("context", {})), "work input changed")
            require(order.get("id") == "teach-work-" + digest({k: v for k, v in order.items() if k != "id"})[:32], "work identifier changed")
            _quality(result)
            require(instant(result.get("occurred_at")) <= instant(event["occurred_at"]), "result postdates its archive event")
            if order["kind"] in {"author_lesson", "author_checkpoint", "produce_media"}:
                course = order["context"].get("course")
                node = order["context"].get("node")
                require(isinstance(course, dict) and course_digest(course) == order.get("course_sha256"), "staged material course binding changed")
                require(course.get("id") == order.get("course_id") and course.get("goal_id") == order.get("goal_id") and
                        course.get("learner_id", state.get("learner_id")) == state.get("learner_id"), "staged material learner, course or goal binding changed")
                require(isinstance(node, dict) and node.get("id") == order.get("node_id") and node in course.get("nodes", []), "staged material node binding changed")
                if order["kind"] == "author_lesson":
                    _check_lesson(result["payload"]["lesson"], course, node)
                elif order["kind"] == "author_checkpoint":
                    require(not validate_checkpoint(result["payload"]["checkpoint"], course, node), "staged checkpoint is incomplete")
                else:
                    _check_lesson(order["context"].get("lesson"), course, node)
                    require(result["payload"].get("lesson_id") == node.get("lesson_id"), "media result belongs to a different lesson")
                    media_errors = []
                    teaching._validate_media(result["payload"].get("media"), media_errors)
                    require(not media_errors, "; ".join(media_errors))
        else:
            raise OrchestrationError("unsupported orchestration action")
    except (ValueError, TypeError, KeyError) as exc:
        errors.append(str(exc))
    return errors


def apply_delta(state, event):
    """Materialize a candidate checkpoint; no filesystem/cloud writes occur."""
    if event.get("kind") == "orchestration_noop":
        return copy.deepcopy(state)
    from learning_archive import _delta_event, _diagnostic_event
    candidate = copy.deepcopy(state)
    if event["kind"] == "goal_intent_and_routing_completed":
        _diagnostic_event(candidate, {"event": event, "event_id": event["event_id"]}, {})
    else:
        _delta_event(candidate, {"event": event, "event_id": event["event_id"]})
    candidate["revision"] += 1
    candidate["updated_at"] = event["occurred_at"]
    candidate.setdefault("event_ids", []).append(event["event_id"])
    return candidate


def drive(state, host_callback, *, base_sha256, occurred_at, media_root=None, media_policy=None, max_steps=256):
    """Run all ready teacher work until real learner input or a concrete blocker.

    The callback is the existing host AI/tool runtime. It receives a fully bound
    order and a copy of the current state. It must return actual reviewed output
    or {blocked:{capability,reason,evidence_ref}}. Never treat missing output as
    success. Returned events/checkpoints still require the existing archive sync.
    """
    current = copy.deepcopy(state)
    source_hash = base_sha256
    events, checkpoints, orders = [], [], []
    start = instant(occurred_at)
    for index in range(max_steps):
        now = max(start, instant(current["updated_at"]))
        step = next_step(current, media_root=media_root, media_policy=media_policy, at=now.isoformat())
        if step["actor"] == "system":
            delta = consume_system_step(current, step, source_hash, now.isoformat())
            current = apply_delta(current, delta)
            source_hash = hashlib.sha256(checkpoint_bytes(current)).hexdigest()
            events.append(delta)
            checkpoints.append({"revision": current["revision"], "sha256": source_hash, "state": copy.deepcopy(current)})
            continue
        if step["actor"] != "host":
            return {"state": current, "events": events, "checkpoints": checkpoints, "work_orders": orders, "stop": step, "steps": index,
                    "archive_written": False, "archive_sync_required": bool(events)}
        if step["action"] == "capability_blocked":
            return {"state": current, "events": events, "checkpoints": checkpoints, "work_orders": orders, "stop": step, "steps": index,
                    "archive_written": False, "archive_sync_required": bool(events)}
        order = step["work_order"]
        orders.append(order)
        response = host_callback(copy.deepcopy(order), copy.deepcopy(current))
        if response is None:
            return {"state": current, "events": events, "checkpoints": checkpoints, "work_orders": orders,
                    "stop": {"actor": "host", "action": "execute_pending_work_order", "work_order": order, "learner_permission_needed": False}, "steps": index, "archive_written": False, "archive_sync_required": bool(events)}
        if isinstance(response, dict) and "blocked" in response:
            block = response["blocked"]
            require(isinstance(block, dict) and all(text(block.get(k)) for k in ("capability", "reason", "evidence_ref")), "capability blocker must be concrete and evidenced")
            return {"state": current, "events": events, "checkpoints": checkpoints, "work_orders": orders, "stop": {"actor": "host", "action": "capability_blocked", "blocker": block, "work_order": order}, "steps": index, "archive_written": False, "archive_sync_required": bool(events)}
        at = response.get("occurred_at") or now.isoformat()
        delta = consume_result(current, order, response, source_hash, at, media_root=media_root)
        require(delta.get("kind") != "orchestration_noop", "host repeated completed work without progressing; inspect the real next step")
        current = apply_delta(current, delta)
        source_hash = hashlib.sha256(checkpoint_bytes(current)).hexdigest()
        events.append(delta)
        checkpoints.append({"revision": current["revision"], "sha256": source_hash, "state": copy.deepcopy(current)})
    return {"state": current, "events": events, "checkpoints": checkpoints, "work_orders": orders,
            "stop": {"actor": "host", "action": "continue_automatic_work", "reason": "batch limit reached; resume the same lifecycle without asking the learner to author materials"}, "steps": max_steps,
            "archive_written": False, "archive_sync_required": bool(events)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "inspect", "readiness", "next"):
        command = sub.add_parser(name)
        command.add_argument("--state", required=True)
        command.add_argument("--course-id")
        command.add_argument("--media-root")
        command.add_argument("--media-policy")
        if name == "next":
            command.add_argument("--at")
    command = sub.add_parser("consume")
    for flag in ("state", "order", "result", "base-sha256", "out"):
        command.add_argument("--" + flag, required=True)
    command.add_argument("--media-root")
    command = sub.add_parser("input")
    for flag in ("state", "input", "base-sha256", "out"):
        command.add_argument("--" + flag, required=True)
    command = sub.add_parser("system")
    for flag in ("state", "step", "base-sha256", "occurred-at", "out"):
        command.add_argument("--" + flag, required=True)
    args = parser.parse_args(argv)
    try:
        raw = Path(args.state).read_bytes()
        state = json.loads(raw)
        if args.command in {"consume", "input", "system"}:
            require(hashlib.sha256(raw).hexdigest() == args.base_sha256, "state bytes differ from the expected source checkpoint")
            if args.command == "consume":
                value = consume_result(state, json.loads(Path(args.order).read_text()), json.loads(Path(args.result).read_text()), args.base_sha256, media_root=args.media_root)
            elif args.command == "input":
                value = consume_input(state, json.loads(Path(args.input).read_text()), args.base_sha256)
            else:
                value = consume_system_step(state, json.loads(Path(args.step).read_text()), args.base_sha256, args.occurred_at)
            with Path(args.out).open("x", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
            print(json.dumps({"created": args.out, "archive_written": False}, ensure_ascii=False))
        else:
            policy = json.loads(Path(args.media_policy).read_text()) if args.media_policy else None
            function = {"build": build, "inspect": inspect, "readiness": readiness, "next": next_step}[args.command]
            kwargs = {"media_root": args.media_root, "media_policy": policy}
            if args.command != "next":
                kwargs["course_id"] = args.course_id
            else:
                kwargs["at"] = args.at
            print(json.dumps(function(state, **kwargs), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print(json.dumps({"error": str(exc), "work_completed": False}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

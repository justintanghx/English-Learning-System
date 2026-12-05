#!/usr/bin/env python3
"""Bind voice activity to the same private archive used by text lessons.

This is a local bookkeeping bridge, not a microphone driver or a cloud writer.
Capability evidence comes from the current host; the bridge cannot grant tools.
"""
import argparse
import copy
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path


CONTRACT_VERSION = "1.0"
PROBE_CHECKS = ("skill_loaded", "checkpoint_read", "code_execution", "event_output",
                "context_handoff", "transcript_return", "audio_input", "audio_output")
DIRECT_CHECKS = ("skill_loaded", "checkpoint_read", "code_execution", "event_output")
BINDINGS = ("learner_id", "protocol_version", "base_revision", "base_checkpoint_sha256",
            "goal_id", "goal_definition_sha256", "plan_id", "plan_definition_sha256",
            "lesson_id", "activity_id", "diagnostic_next_block")
SESSION_BINDINGS = ("learner_id", "protocol_version", "goal_id", "goal_definition_sha256",
                    "plan_id", "plan_definition_sha256", "lesson_id", "diagnostic_next_block")
RESULT_FIELDS = {"contract_version", "session_id", "chunk_id", "capsule_sha256",
                 "learner_id", "plan_id", "lesson_id", "started_at", "ended_at",
                 "actual_minutes", "status", "turns", "resume_activity_id", "notes"}
TURN_FIELDS = {"id", "role", "occurred_at", "text", "source"}
SOURCE_FIELDS = {"kind", "evidence_ref", "audio_observed", "observer", "transcript_verbatim"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def identity(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", value) is not None


def sha256(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp must include a timezone")
    return result


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def read_object(path):
    from learning_archive import read_object as read
    return read(path)


def capsule_digest(capsule):
    return digest({k: v for k, v in capsule.items() if k != "capsule_sha256"})


def capability_mode(probe):
    """Select by observed capabilities, never by a product or plan name."""
    if not isinstance(probe, dict) or not nonempty(probe.get("host")) or not nonempty(probe.get("context_ref")):
        raise ValueError("Capability probe needs host and current context_ref")
    instant(probe.get("checked_at"))
    checks = probe.get("checks")
    if not isinstance(checks, dict) or set(checks) - set(PROBE_CHECKS):
        raise ValueError("Capability probe contains unsupported checks")
    for name, check in checks.items():
        if not isinstance(check, dict) or check.get("status") not in {"verified", "unavailable", "unknown"}:
            raise ValueError("Capability checks need verified, unavailable or unknown status")
        if check["status"] == "verified" and not nonempty(check.get("evidence_ref")):
            raise ValueError("A verified capability needs actual probe evidence: " + name)
    verified = lambda key: checks.get(key, {}).get("status") == "verified"
    if all(verified(name) for name in DIRECT_CHECKS):
        return "live_tool"
    if verified("context_handoff") and verified("transcript_return"):
        return "deferred_reconcile"
    return "blocked"


def _active_binding(state, lesson_id, activity_id, at=None):
    gid = state.get("active_goal_id")
    if gid is None:
        diagnostic = state.get("diagnostic", {})
        if state.get("status") != "diagnosing" or not nonempty(diagnostic.get("reserved_goal_id")):
            raise ValueError("Restore a saved goal intent or a frozen curriculum before voice work")
        if lesson_id is not None:
            raise ValueError("A diagnostic session cannot invent a curriculum lesson")
        block = diagnostic.get("next_block")
        if not nonempty(block):
            raise ValueError("Diagnostic resume block is missing")
        task = activity_id or block
        if not identity(task):
            raise ValueError("Use a stable diagnostic task identifier")
        return {"goal_id": diagnostic["reserved_goal_id"], "goal_definition_sha256": None,
                "plan_id": None, "plan_definition_sha256": None, "lesson_id": None,
                "activity_id": task, "diagnostic_next_block": block}, {
                    "title": "已保存的初测任务", "objective": "沿用原封存题卷及评分条件",
                    "instructions": "只呈现当前未答题的学习者提示；不把答案、评分键或训练提示放进语音交接。"}
    goals = [g for g in state.get("goal_versions", []) if isinstance(g, dict) and g.get("id") == gid]
    plans = [p for p in state.get("curriculum_plans", []) if isinstance(p, dict) and p.get("id") == state.get("active_curriculum_id")]
    if len(goals) != 1 or len(plans) != 1:
        raise ValueError("Voice lessons need the saved active goal and one frozen active curriculum")
    goal, plan = goals[0], plans[0]
    if goal.get("definition_sha256") != digest({k: v for k, v in goal.items() if k != "definition_sha256"}):
        raise ValueError("Frozen goal digest differs")
    if plan.get("definition_sha256") != digest({k: v for k, v in plan.items() if k != "definition_sha256"}):
        raise ValueError("Frozen curriculum digest differs")
    if plan.get("learner_id") != state.get("learner_id") or plan.get("goal_id") != gid or plan.get("goal_definition_sha256") != goal["definition_sha256"]:
        raise ValueError("Curriculum is not bound to this learner and goal")
    lessons = [x for x in plan.get("lessons", []) if isinstance(x, dict) and x.get("id") == lesson_id]
    if len(lessons) != 1:
        raise ValueError("Select the saved lesson_id; voice cannot create or replace the course order")
    lesson = lessons[0]
    from curriculum_runtime import curriculum_metrics
    scheduled = next(row for row in curriculum_metrics(state, at=at)["lessons"] if row["id"] == lesson_id)
    if scheduled["availability"] != "ready" and scheduled["status"] != "completed":
        raise ValueError("This lesson is waiting for its prerequisites or scheduled release")
    activities = [a for a in lesson.get("activities", []) if isinstance(a, dict) and a.get("id") == activity_id]
    if len(activities) != 1:
        raise ValueError("Select an activity_id present in this frozen lesson")
    activity = activities[0]
    return {"goal_id": gid, "goal_definition_sha256": goal["definition_sha256"],
            "plan_id": plan["id"], "plan_definition_sha256": plan["definition_sha256"],
            "lesson_id": lesson_id, "activity_id": activity_id, "diagnostic_next_block": None}, {
                "title": lesson.get("title"), "objective": lesson.get("outcome"),
                "instructions": activity.get("instructions"),
                "activity_ids": [a["id"] for a in lesson.get("activities", [])]}


def prepare(state, checkpoint_sha256, probe, *, session_id, lesson_id=None, activity_id=None, created_at=None):
    from learning_engine import validate
    errors = validate(state)
    if errors:
        raise ValueError("Invalid checkpoint: " + "; ".join(errors))
    if not sha256(checkpoint_sha256) or not identity(session_id):
        raise ValueError("Prepare needs exact checkpoint byte hash and stable session_id")
    created_at = created_at or datetime.now(timezone.utc).isoformat()
    mode = capability_mode(probe)
    if instant(probe.get("checked_at")) > instant(created_at):
        raise ValueError("Capability probe cannot come from the future")
    binding, brief = _active_binding(state, lesson_id, activity_id, created_at)
    capsule = {"contract_version": CONTRACT_VERSION, "session_id": session_id,
               "created_at": created_at, "learner_id": state["learner_id"],
               "protocol_version": state["protocol_version"], "base_revision": state["revision"],
               "base_checkpoint_sha256": checkpoint_sha256, **binding, "mode": mode,
               "capability_probe": copy.deepcopy(probe), "lesson_brief": brief,
               "save_status": "not_started", "scoring_policy": "evidence_only_no_automatic_score"}
    capsule["capsule_sha256"] = capsule_digest(capsule)
    return capsule


def _check_capsule(capsule):
    if not isinstance(capsule, dict) or capsule.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("Unsupported voice capsule version")
    if not identity(capsule.get("session_id")) or not sha256(capsule.get("base_checkpoint_sha256")):
        raise ValueError("Invalid voice capsule identity or checkpoint hash")
    if capsule.get("capsule_sha256") != capsule_digest(capsule):
        raise ValueError("Voice capsule was changed; preserve the original")
    mode = capability_mode(capsule.get("capability_probe"))
    if capsule.get("mode") != mode:
        raise ValueError("Voice capsule capability route differs")
    if mode == "blocked":
        raise ValueError("No verified live tools or transcript handoff; keep voice work pending")
    instant(capsule.get("created_at"))


def _check_result(capsule, result):
    if not isinstance(result, dict) or set(result) - RESULT_FIELDS:
        raise ValueError("Voice result has unsupported fields; scores/completions require the assessment or curriculum path")
    if result.get("contract_version") != CONTRACT_VERSION or not identity(result.get("chunk_id")):
        raise ValueError("Voice result needs supported version and stable chunk_id")
    for name in ("session_id", "capsule_sha256", "learner_id", "plan_id", "lesson_id"):
        if result.get(name) != capsule.get(name):
            raise ValueError("Voice result binding differs: " + name)
    start, end = instant(result.get("started_at")), instant(result.get("ended_at"))
    if start < instant(capsule["created_at"]) or end < start:
        raise ValueError("Voice timing must follow preparation and preserve order")
    minutes = result.get("actual_minutes")
    if not finite_number(minutes) or not 0 <= minutes <= (end - start).total_seconds() / 60 + 1e-7:
        raise ValueError("Actual minutes must be observed, nonnegative and no longer than elapsed time")
    if result.get("status") not in {"completed", "paused", "interrupted"}:
        raise ValueError("Voice status describes the call chunk, not course completion")
    turns = result.get("turns")
    if not isinstance(turns, list) or not turns:
        raise ValueError("Preserve at least one actual turn; do not invent a conversation")
    ids, previous = set(), start
    for turn in turns:
        if not isinstance(turn, dict) or set(turn) - TURN_FIELDS or not identity(turn.get("id")) or turn["id"] in ids:
            raise ValueError("Turns need unique stable IDs and supported fields")
        ids.add(turn["id"])
        at = instant(turn.get("occurred_at"))
        if not previous <= at <= end:
            raise ValueError("Turn timing falls outside the ordered session")
        previous = at
        if turn.get("role") not in {"teacher", "learner"} or not isinstance(turn.get("text"), str):
            raise ValueError("Each turn needs its actual role and text (empty text allowed for audio)")
        source = turn.get("source")
        if not isinstance(source, dict) or set(source) - SOURCE_FIELDS:
            raise ValueError("Each turn needs explicit evidence provenance")
        if source.get("kind") not in {"audio", "transcript", "typed"} or not nonempty(source.get("evidence_ref")):
            raise ValueError("Turn provenance needs kind and a recoverable evidence reference")
        if type(source.get("audio_observed")) is not bool or type(source.get("transcript_verbatim")) is not bool:
            raise ValueError("Audio access and transcript accuracy must be explicit booleans")
        if source["kind"] != "audio" and source["audio_observed"]:
            raise ValueError("Transcript or typed evidence cannot assert observed audio")
        if source["kind"] == "audio":
            check = "audio_input" if turn["role"] == "learner" else "audio_output"
            if source["audio_observed"] is not True or not nonempty(source.get("observer")):
                raise ValueError("Audio evidence requires an actual observer")
            if capsule["capability_probe"]["checks"].get(check, {}).get("status") != "verified":
                raise ValueError("Audio evidence requires a verified capability in this host")
        if source["kind"] in {"transcript", "typed"} and not turn["text"].strip():
            raise ValueError("Text evidence cannot be empty")
    cursor = result.get("resume_activity_id", capsule["activity_id"])
    choices = capsule.get("lesson_brief", {}).get("activity_ids", [capsule["activity_id"]])
    if cursor not in choices:
        raise ValueError("Resume cursor must remain in the bound lesson or diagnostic task")
    if "notes" in result and not isinstance(result["notes"], str):
        raise ValueError("Voice notes must be a string")
    return cursor


def _make_event(capsule, result, cursor):
    key = digest([capsule["session_id"], result["chunk_id"]])[:32]
    event_id = "voice-event-" + key
    record = {"id": "voice-chunk-" + key, "session_id": capsule["session_id"],
              "chunk_id": result["chunk_id"], "contract_version": CONTRACT_VERSION,
              **{k: capsule[k] for k in BINDINGS}, "mode": capsule["mode"],
              "host": capsule["capability_probe"]["host"],
              "context_ref": capsule["capability_probe"]["context_ref"],
              "capability_probe": copy.deepcopy(capsule["capability_probe"]),
              **{k: copy.deepcopy(result[k]) for k in ("started_at", "ended_at", "actual_minutes", "status", "turns")},
              "resume_activity_id": cursor, "capsule_sha256": capsule["capsule_sha256"],
              "result_sha256": digest(result), "notes": result.get("notes", ""),
              "formal_scores_created": False, "cloud_write_performed": False}
    append = {"voice_sessions": [record]}
    refs = list(dict.fromkeys(t["source"]["evidence_ref"] for t in result["turns"]))
    if capsule["plan_id"] is not None:
        # A finished call is not proof of lesson completion or independent mastery.
        append["lesson_events"] = [{"id": "voice-lesson-" + key,
            "session_id": capsule["session_id"], "plan_id": capsule["plan_id"],
            "lesson_id": capsule["lesson_id"], "occurred_at": result["ended_at"],
            "status": "paused" if result["status"] in {"paused", "interrupted"} else "partial",
            "actual_minutes": result["actual_minutes"], "completed_activity_ids": [],
            "activity_evidence": {}, "evidence_refs": refs, "resume_activity_id": cursor}]
        append["sessions"] = [{"id": "voice-session-" + key, "goal_id": capsule["goal_id"],
            "started_at": result["started_at"], "ended_at": result["ended_at"],
            "actual_minutes": result["actual_minutes"], "status": "partial", "channel": "voice",
            "completed_unit_ids": [], "observation_ids": [], "learning_item_ids": [],
            "voice_record_id": record["id"], "next_action": "接续已保存的课程活动 " + cursor}]
    return {"event_id": event_id, "learner_id": capsule["learner_id"],
            "protocol_version": capsule["protocol_version"], "kind": "checkpoint_delta",
            "base_revision": capsule["base_revision"], "base_checkpoint_sha256": capsule["base_checkpoint_sha256"],
            "occurred_at": result["ended_at"], "append": append, "set_fields": {},
            "source": {"kind": "voice_bridge", "mode": capsule["mode"],
                       "capsule_sha256": capsule["capsule_sha256"], "result_sha256": digest(result)},
            "save_status": "pending_sync", "cloud_write_performed": False}


def reconcile(state, checkpoint_sha256, capsule, result):
    """Return an immutable checkpoint_delta; never modify inputs or publish."""
    _check_capsule(capsule)
    cursor = _check_result(capsule, result)
    event = _make_event(capsule, result, cursor)
    record = event["append"]["voice_sessions"][0]
    if state.get("learner_id") != capsule["learner_id"] or state.get("protocol_version") != capsule["protocol_version"]:
        raise ValueError("Voice capsule belongs to a different learner or protocol")
    existing = [v for v in state.get("voice_sessions", []) if isinstance(v, dict) and v.get("id") == record["id"]]
    if existing:
        if len(existing) != 1 or canonical(existing[0]) != canonical(record):
            raise ValueError("The same voice session/chunk ID has different content")
        history = [h for h in state.get("event_history", []) if h.get("event_id") == event["event_id"]]
        if event["event_id"] not in state.get("event_ids", []) or len(history) != 1 or history[0].get("content_sha256") != digest(event) or history[0].get("event") != event:
            raise ValueError("Existing voice chunk lacks its matching immutable event history")
        return event, {"status": "already_recorded", "event_id": event["event_id"], "cloud_write_performed": False}
    if state.get("revision") != capsule["base_revision"] or checkpoint_sha256 != capsule["base_checkpoint_sha256"]:
        raise ValueError("Checkpoint changed during voice work; preserve the capsule/result and reconcile the branch before retrying")
    binding, _ = _active_binding(state, capsule["lesson_id"], capsule["activity_id"], capsule["created_at"])
    if any(binding[k] != capsule[k] for k in binding):
        raise ValueError("Active goal, plan, lesson or diagnostic cursor changed during voice work")
    for old in state.get("voice_sessions", []):
        if old.get("session_id") == capsule["session_id"]:
            if any(old.get(k) != capsule.get(k) for k in SESSION_BINDINGS):
                raise ValueError("Voice session bindings changed; use a new session for a different goal, plan or lesson")
            old_ids = {t["id"] for t in old.get("turns", [])}
            if any(t["id"] in old_ids for t in result["turns"]):
                raise ValueError("A new chunk repeats a saved turn; reuse the original event for replay")
            if instant(result["started_at"]) < instant(old["ended_at"]):
                raise ValueError("Voice chunks overlap; do not double-count activity minutes")
    from learning_engine import validate
    errors = validate(state)
    if errors:
        raise ValueError("Invalid checkpoint: " + "; ".join(errors))
    return event, {"status": "pending_sync", "event_id": event["event_id"],
                   "mode": capsule["mode"], "turn_count": len(result["turns"]),
                   "formal_scores_created": False, "lesson_completed": False,
                   "cloud_write_performed": False}


def validate_state(state):
    """Validate optional append-only voice records without importing the engine."""
    records = state.get("voice_sessions", [])
    if not isinstance(records, list):
        return ["voice_sessions must be an object array"]
    errors, ids, pairs, turns, sessions = [], set(), set(), set(), {}
    for row in records:
        try:
            if not isinstance(row, dict) or not identity(row.get("id")) or row["id"] in ids:
                raise ValueError("voice_sessions require unique stable IDs")
            ids.add(row["id"])
            if row.get("contract_version") != CONTRACT_VERSION or not identity(row.get("session_id")) or not identity(row.get("chunk_id")):
                raise ValueError("Unsupported voice record or unstable session/chunk ID")
            if not set(BINDINGS) <= set(row):
                raise ValueError("Voice record is missing its session/checkpoint bindings")
            pair = (row["session_id"], row["chunk_id"])
            if pair in pairs:
                raise ValueError("Duplicate voice session/chunk")
            pairs.add(pair)
            if row.get("learner_id") != state.get("learner_id") or row.get("protocol_version") != state.get("protocol_version"):
                raise ValueError("Voice record learner/protocol differs")
            if row.get("mode") != capability_mode(row.get("capability_probe")) or row.get("mode") == "blocked":
                raise ValueError("Voice record has no verified execution/handoff route")
            if any(not sha256(row.get(k)) for k in ("base_checkpoint_sha256", "capsule_sha256", "result_sha256")):
                raise ValueError("Voice record hashes are missing or malformed")
            if type(row.get("base_revision")) is not int or not 0 <= row["base_revision"] <= state.get("revision", -1):
                raise ValueError("Voice base revision is invalid")
            start, end = instant(row.get("started_at")), instant(row.get("ended_at"))
            if end < start or not finite_number(row.get("actual_minutes")) or not 0 <= row["actual_minutes"] <= (end - start).total_seconds() / 60 + 1e-7:
                raise ValueError("Voice timing is invalid")
            if instant(row["capability_probe"]["checked_at"]) > start:
                raise ValueError("Voice capability evidence postdates the recorded session")
            if row.get("status") not in {"completed", "paused", "interrupted"} or row.get("formal_scores_created") is not False:
                raise ValueError("Voice record cannot assert automatic formal scores")
            if row.get("cloud_write_performed") is not False:
                raise ValueError("Voice bridge must not claim a cloud write")
            if not isinstance(row.get("turns"), list) or not row["turns"]:
                raise ValueError("Voice record must preserve original turns")
            for turn in row["turns"]:
                if not isinstance(turn, dict) or not identity(turn.get("id")):
                    raise ValueError("Invalid voice turn ID")
                key = (row["session_id"], turn["id"])
                if key in turns:
                    raise ValueError("Voice turn is duplicated across chunks")
                turns.add(key)
                source = turn.get("source", {})
                if not isinstance(source, dict) or not nonempty(source.get("evidence_ref")) or source.get("kind") not in {"audio", "transcript", "typed"}:
                    raise ValueError("Voice turn evidence provenance is missing")
                if source.get("kind") != "audio" and source.get("audio_observed") is not False:
                    raise ValueError("Text evidence must not claim audio observation")
            choices = [row.get("activity_id")]
            if row.get("plan_id") is not None:
                plans = [p for p in state.get("curriculum_plans", []) if isinstance(p, dict) and p.get("id") == row["plan_id"]]
                if len(plans) != 1 or plans[0].get("definition_sha256") != row.get("plan_definition_sha256") or plans[0].get("goal_id") != row.get("goal_id"):
                    raise ValueError("Voice record references an unknown or altered curriculum")
                lessons = [l for l in plans[0].get("lessons", []) if l.get("id") == row.get("lesson_id")]
                if len(lessons) != 1 or row.get("resume_activity_id") not in {a["id"] for a in lessons[0].get("activities", [])}:
                    raise ValueError("Voice resume cursor is outside its frozen lesson")
                choices = [a["id"] for a in lessons[0].get("activities", [])]
                if row.get("activity_id") not in choices or plans[0].get("goal_definition_sha256") != row.get("goal_definition_sha256"):
                    raise ValueError("Voice activity/goal digest differs from the frozen curriculum")
            elif row.get("goal_definition_sha256") is not None:
                raise ValueError("Formal voice lesson has no curriculum binding")
            elif row.get("goal_id") not in {g.get("id") for g in state.get("goal_versions", [])} | {state.get("diagnostic", {}).get("reserved_goal_id")}:
                raise ValueError("Voice diagnostic record references an unknown goal intent")
            capsule = {k: row.get(k) for k in ("session_id", "capsule_sha256", "learner_id", "plan_id", "lesson_id", "activity_id", "capability_probe")}
            capsule.update(created_at=row["started_at"], lesson_brief={"activity_ids": choices})
            result = {k: row[k] for k in ("contract_version", "session_id", "chunk_id", "capsule_sha256", "learner_id", "plan_id", "lesson_id", "started_at", "ended_at", "actual_minutes", "status", "turns", "resume_activity_id", "notes")}
            _check_result(capsule, result)
            sessions.setdefault(row["session_id"], []).append((start, end, row))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
            errors.append(str(error))
    # Pending events can share a checkpoint and therefore cannot see one another
    # during reconcile(). Re-check the complete merged timeline before it is saved.
    for session_id, chunks in sessions.items():
        expected = tuple(chunks[0][2].get(k) for k in SESSION_BINDINGS)
        prior_end, prior_revision, base_hashes = None, None, {}
        for start, end, row in sorted(chunks, key=lambda x: (x[0], x[1], x[2]["id"])):
            if tuple(row.get(k) for k in SESSION_BINDINGS) != expected:
                errors.append("Voice session bindings differ across chunks: " + session_id)
            if prior_end is not None and start < prior_end:
                errors.append("Voice chunks overlap in the merged session: " + session_id)
            revision = row["base_revision"]
            if prior_revision is not None and revision < prior_revision:
                errors.append("Voice checkpoint revisions regress across the session timeline: " + session_id)
            if revision in base_hashes and base_hashes[revision] != row["base_checkpoint_sha256"]:
                errors.append("Voice chunks disagree on the same base revision hash: " + session_id)
            base_hashes[revision] = row["base_checkpoint_sha256"]
            prior_revision = max(prior_revision, revision) if prior_revision is not None else revision
            prior_end = max(prior_end, end) if prior_end is not None else end
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    probe = sub.add_parser("inspect", help="Evaluate a host capability probe without touching an archive")
    probe.add_argument("probe")
    p = sub.add_parser("prepare", help="Prepare a private, checkpoint-bound voice capsule")
    p.add_argument("checkpoint")
    p.add_argument("--probe", required=True)
    p.add_argument("--session-id", required=True)
    p.add_argument("--lesson-id")
    p.add_argument("--activity-id")
    p.add_argument("--out", required=True)
    r = sub.add_parser("reconcile", help="Create a pending checkpoint_delta from actual voice evidence")
    r.add_argument("checkpoint")
    r.add_argument("--capsule", required=True)
    r.add_argument("--result", required=True)
    r.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        if args.command == "inspect":
            value, _ = read_object(args.probe)
            print(json.dumps({"mode": capability_mode(value), "cloud_write_performed": False}))
            return 0
        state, raw = read_object(args.checkpoint)
        actual_hash = hashlib.sha256(raw).hexdigest()
        if args.command == "prepare":
            value, _ = read_object(args.probe)
            output = prepare(state, actual_hash, value, session_id=args.session_id,
                             lesson_id=args.lesson_id, activity_id=args.activity_id)
            summary = {"mode": output["mode"], "session_id": output["session_id"],
                       "save_status": output["save_status"], "cloud_write_performed": False}
        else:
            capsule, _ = read_object(args.capsule)
            result, _ = read_object(args.result)
            output, summary = reconcile(state, actual_hash, capsule, result)
        from learning_engine import write_new_output
        write_new_output(args.out, json.dumps(output, ensure_ascii=False, indent=2) + "\n", source=args.checkpoint)
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({"status": "blocked", "error": str(error), "cloud_write_performed": False}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

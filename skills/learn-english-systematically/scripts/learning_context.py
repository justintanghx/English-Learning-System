#!/usr/bin/env python3
"""Give a teacher the current route without serializing the learner's history.

The complete checkpoint is validated in Python. A context receipt is an index,
never evidence sufficient to grade a learner. ``work`` preserves the original
orchestrator packet in a file without shortening its teaching content.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

import education_platform
import learning_archive
import learning_engine
import vocabulary_assessment

SCHEMA = "english-learning-context/1"
MAX_ROUTE_BYTES = 4096


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def context(state, *, checkpoint_sha256, purpose="continue", session=None, bank=None):
    errors = learning_engine.validate(state)
    if errors:
        raise ValueError("Invalid checkpoint: " + "; ".join(errors))
    if purpose not in {"continue", "vocabulary"}:
        raise ValueError("Unknown context purpose")
    if len(checkpoint_sha256) != 64 or any(c not in "0123456789abcdef" for c in checkpoint_sha256):
        raise ValueError("Context must bind the original checkpoint bytes")
    result = {
        "schema": SCHEMA, "learner_id": state["learner_id"],
        "revision": state["revision"], "checkpoint_sha256": checkpoint_sha256,
        "timezone": state["profile"]["timezone"], "purpose": purpose,
        "active_goal_id": state.get("active_goal_id"),
        "active_course_id": state.get("active_teaching_course_id"),
        "checkpoint_sync_status": state.get("sync", {}).get("status", "unknown"),
        "last_recorded_verification": state.get("sync", {}).get("last_verified_at"),
        "save_status_scope": "checkpoint_history_not_current_cloud_readback",
        "cloud_readback_performed": False,
        "evidence_policy": "Index only. Retrieve the bound current packet and original answers before teaching or grading.",
    }
    if purpose == "vocabulary":
        if session is None:
            sessions = education_platform.latest_sessions(state.get("vocabulary_sessions", []))
            if sessions:
                # An explicit session file is required when multiple unfinished
                # measurements exist; never silently choose another test.
                def unfinished(row):
                    payload = row["payload"]
                    rated = {rating["item_id"] for rating in payload["ratings"]}
                    return (len(payload["responses"]) < len(payload["planned_item_ids"]) or
                            payload["kind"] == "ngsl_meaning_recall" and
                            any(not answer["unknown"] and answer["item_id"] not in rated for answer in payload["responses"]))
                pending = [r for r in sessions if unfinished(r)]
                if len(pending) > 1:
                    result["action"] = "select_existing_session"
                    result["session_ids"] = [r["session_id"] for r in pending]
                else:
                    chosen = pending[0] if pending else max(sessions, key=lambda r: education_platform._time(r["occurred_at"]))
                    session = chosen["payload"]
        if session is None:
            result.setdefault("action", "start_frozen_vocabulary_session")
        else:
            if session.get("learner_id") != state["learner_id"]:
                raise ValueError("Vocabulary session belongs to another learner")
            prior = [row for row in state.get("vocabulary_sessions", [])
                     if row["session_id"] == session.get("session_id")]
            if prior:
                latest = max(prior, key=lambda row: row["revision"])["payload"]
                preserved = {key: copy.deepcopy(value) for key, value in latest.items()
                             if key not in ("updated_at", "status", "revision", "next_index", "completed_at")}
                learning_archive.keep_existing(preserved, session, "current vocabulary session")
            bank = bank or education_platform.vocabulary_bank(state, session)
            vocabulary_assessment.validate_session(session, bank)
            rated_ids = {r["item_id"] for r in session["ratings"]}
            pending_reviews = (sum(not r["unknown"] and r["item_id"] not in rated_ids for r in session["responses"])
                               if bank["kind"] == "ngsl_meaning_recall" else 0)
            result["vocabulary"] = {
                **vocabulary_assessment.session_binding(session),
                "planned": len(session["planned_item_ids"]), "answered": len(session["responses"]),
                "pending_semantic_reviews": pending_reviews,
                "next_item_id": session["planned_item_ids"][len(session["responses"])] if len(session["responses"]) < len(session["planned_item_ids"]) else None,
            }
            result["action"] = ("continue_frozen_measurement" if len(session["responses"]) < len(session["planned_item_ids"])
                                else "review_actual_answers" if pending_reviews else "deliver_measured_result")
        result["reference"] = "references/efficient-execution.md#词汇测量"
    else:
        route = education_platform.next_step(state)
        result["route"] = {k: route[k] for k in ("action", "course_id", "node_id", "lesson_id", "task_id", "plan_id") if k in route}
        result["action"] = "load_current_work_packet"
        result["reference"] = "scripts/learning_context.py work --state STATE --out NEW_WORK.json"
    if len(encoded(result)) > MAX_ROUTE_BYTES:
        raise ValueError("Route exceeds context budget; select an explicit existing session instead of loading history")
    return result


def work(state, *, media_root=None):
    errors = learning_engine.validate(state)
    if errors:
        raise ValueError("Invalid checkpoint: " + "; ".join(errors))
    import teaching_orchestrator
    return teaching_orchestrator.next_step(state, media_root=media_root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    route = sub.add_parser("context")
    route.add_argument("--state", required=True)
    route.add_argument("--purpose", choices=("continue", "vocabulary"), default="continue")
    route.add_argument("--session")
    route.add_argument("--bank")
    task = sub.add_parser("work")
    task.add_argument("--state", required=True)
    task.add_argument("--media-root")
    task.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        state, raw = learning_archive.read_object(args.state)
        if args.command == "context":
            session = learning_archive.read_object(args.session)[0] if args.session else None
            bank = learning_archive.read_object(args.bank)[0] if args.bank else None
            result = context(state, checkpoint_sha256=hashlib.sha256(raw).hexdigest(), purpose=args.purpose, session=session, bank=bank)
        else:
            packet = work(state, media_root=args.media_root)
            data = encoded(packet) + b"\n"
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as stream:
                stream.write(data)
            result = {"saved": str(out), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                      "actor": packet.get("actor"), "action": packet.get("action"),
                      "instruction": "Read only the current work packet; full teaching content is preserved in this file.",
                      "cloud_readback_performed": False}
        print(encoded(result).decode("utf-8"))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc), "state_changed": False}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

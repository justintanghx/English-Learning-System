#!/usr/bin/env python3
"""Deterministic, offline English-item review scheduling (Python standard library).

This module implements references/memory-and-feedback.md.  Its interval ladder
is an explicit design default, not a calibrated model of memory or a claim of
optimal timing.  It NEVER generates a course-objective pass or a CEFR level.

API:
    update_track(track, outcome, occurred_at, evidence_ref, mode, independent,
                 unseen, audio_observed=False) -> a NEW track dictionary

``mode`` selects ONE independently stored track: ``recognition`` or
``production``.  ``track['modality']`` is ``written`` (default), ``audio``, or
``spoken``; a caller must explicitly declare audio/spoken tasks.  Those
modalities require audio_observed=True to score.  A transcript alone is not
original audio.  Keep modality-specific tracks separate as well as keeping
recognition and production separate.

``outcome`` is 0/1/2/3, or one of fail/assisted/independent/fluent,
introduced/not_assessed.  independent=False downgrades claimed grades 2/3 to 1.
``unseen`` means a previously unpractised CONTEXT, not a new lexical item.
For transfer evidence, evidence_ref must be an object containing a nonempty
``context_id`` and an ``id`` or ``uri``; a string reference is valid for ordinary
review but cannot establish distinct contexts.  Distinct response references
alone do not prove distinct contexts.

All timestamps must include a UTC offset.  learner_timezone defaults to UTC;
set it to an IANA identifier, e.g. Asia/Shanghai.  Actual gaps are elapsed hours
divided by 24.  Due times are derived from the actual event time.  Events must
arrive chronologically; an older new event is rejected for caller reconciliation.
Identical event replay is idempotent; conflicting replay raises ValueError.

CLI: pass a JSON file path or JSON on stdin.  Output is JSON on stdout only.
Input shape:
  {"track": {"modality":"written", "learner_timezone":"Asia/Shanghai"},
   "event": {"outcome":"introduced",
             "occurred_at":"2026-11-30T19:00:00+08:00",
             "evidence_ref":"lesson-1-item-1", "mode":"production",
             "independent":false, "unseen":false}}

Optional track flags: course_completed (default False), maintenance_active
(default False).  Course completion is supplied by the course engine, NEVER
inferred here.  Completed courses without selected maintenance get no new due
date.  After a successful 60-day ceiling review, further 60-day scheduling
requires maintenance_active=True.  Item mastery does not establish goal mastery.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from runtime_checks import check_timezone


INTERVAL_DAYS = (1, 3, 7, 14, 30, 60)
SCHEMA_VERSION = "1.0"
OUTCOMES = {
    "fail": 0,
    "assisted": 1,
    "independent": 2,
    "fluent": 3,
    "introduced": "introduced",
    "not_assessed": "not_assessed",
}


def _timestamp(value: str, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty ISO timestamp with offset")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def _bool(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{label} must be a JSON boolean")
    return value


def _outcome(value: Any) -> int | str:
    if type(value) is int and value in range(4):
        return value
    if isinstance(value, str) and value in OUTCOMES:
        return OUTCOMES[value]
    raise ValueError("outcome must be 0..3 or a documented outcome name")


def _evidence(value: Any) -> tuple[Any, str | None]:
    context_id = None
    if isinstance(value, str):
        if not value.strip():
            raise ValueError("evidence_ref cannot be empty")
    elif isinstance(value, dict):
        reference = value.get("id") or value.get("uri")
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError("evidence_ref object requires a nonempty id or uri")
        if "context_id" in value:
            context_id = value["context_id"]
            if not isinstance(context_id, str) or not context_id.strip():
                raise ValueError("context_id must be a nonempty string")
    else:
        raise ValueError("evidence_ref must be a string or reference object")
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("evidence_ref must contain JSON-safe data") from exc
    return copy.deepcopy(value), context_id


def _validate_history(track: dict[str, Any]) -> None:
    for name in ("events", "retention_evidence", "transfer_evidence"):
        if name not in track:
            track[name] = []
        if not isinstance(track[name], list):
            raise ValueError(f"track.{name} must be a list")
        if any(not isinstance(entry, dict) for entry in track[name]):
            raise ValueError(f"track.{name} must contain objects")


def _refresh_mastery(track: dict[str, Any]) -> None:
    """Current flags use post-repair evidence; historical evidence is retained."""
    repaired_at = track.get("last_repair_at")
    repair_time = _timestamp(repaired_at, "last_repair_at") if repaired_at else None

    def current(entry: dict[str, Any]) -> bool:
        occurred = _timestamp(entry["occurred_at"], "evidence occurred_at")
        return repair_time is None or occurred > repair_time

    track["retained"] = any(current(e) for e in track["retention_evidence"])
    contexts = {
        e["context_id"] for e in track["transfer_evidence"] if current(e)
    }
    track["transfer_confirmed"] = len(contexts) >= 2
    track["distinct_transfer_contexts"] = len(contexts)
    if track.get("needs_repair", False):
        state = "needs_repair"
    elif track["retained"] and track["transfer_confirmed"] and track.get(
        "maintenance_active", False
    ):
        state = "maintenance"
    elif track["transfer_confirmed"]:
        state = "transfer_confirmed"
    elif track["retained"]:
        state = "retained"
    elif track.get("independent_success_count", 0):
        state = "retrievable"
    elif track.get("last_direct_practice_at"):
        state = "introduced"
    else:
        state = "unseen"
    track["mastery_state"] = state


def update_track(
    track: dict[str, Any],
    outcome: int | str,
    occurred_at: str,
    evidence_ref: Any,
    mode: str,
    independent: bool,
    unseen: bool,
    audio_observed: bool = False,
) -> dict[str, Any]:
    """Return a new single-track state without mutating inputs or doing I/O."""
    if not isinstance(track, dict):
        raise ValueError("track must be a JSON object")
    if "schema_version" in track and track["schema_version"] != SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported review track schema_version {track['schema_version']!r}; "
            f"expected {SCHEMA_VERSION!r}. Preserve this track and use a compatible "
            "version or an explicit migration; no update was performed."
        )
    if mode not in {"recognition", "production"}:
        raise ValueError("mode must be recognition or production")
    if track.get("track") not in (None, mode):
        raise ValueError("Pass the matching independent track for this mode")
    independent = _bool(independent, "independent")
    unseen = _bool(unseen, "unseen")
    audio_observed = _bool(audio_observed, "audio_observed")
    requested = _outcome(outcome)
    evidence, context_id = _evidence(evidence_ref)
    now = _timestamp(occurred_at, "occurred_at")
    result = copy.deepcopy(track)
    learner_timezone = result.get("learner_timezone", "UTC")
    timezone_check = check_timezone(learner_timezone)
    if timezone_check["status"] != "ok":
        raise ValueError(
            f"learner_timezone: {timezone_check['message']} "
            f"{timezone_check.get('recommendation') or ''}".strip()
        )
    try:
        local_zone = ZoneInfo(learner_timezone)
    except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
        raise ValueError(
            "Time-zone data became unavailable after the runtime check; no track update was performed"
        ) from exc
    modality = result.get("modality", "written")
    if modality not in {"written", "audio", "spoken"}:
        raise ValueError("track.modality must be written, audio, or spoken")
    level = result.get("review_level", 0)
    if type(level) is not int or not 0 <= level < len(INTERVAL_DAYS):
        raise ValueError("review_level must be an integer from 0 through 5")
    for flag in ("course_completed", "maintenance_active"):
        if flag in result:
            _bool(result[flag], f"track.{flag}")
    _validate_history(result)
    rendered_now = now.astimezone(local_zone).isoformat()
    local_day = now.astimezone(local_zone).date().isoformat()
    event_input = {
        "outcome": requested,
        "occurred_at": now.isoformat(),
        "evidence_ref": evidence,
        "mode": mode,
        "modality": modality,
        "independent": independent,
        "unseen": unseen,
        "audio_observed": audio_observed,
    }
    identity = {k: event_input[k] for k in ("occurred_at", "evidence_ref", "mode")}
    event_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    for previous in result["events"]:
        if previous.get("event_id") == event_id:
            if previous.get("input") != event_input:
                raise ValueError("Conflicting replay of an existing event")
            return result
    if result.get("last_event_at") and now < _timestamp(
        result["last_event_at"], "last_event_at"
    ):
        raise ValueError("Out-of-order event; reconcile chronologically before updating")
    last_practice = result.get("last_direct_practice_at")
    actual_gap = None
    if last_practice:
        prior = _timestamp(last_practice, "last_direct_practice_at")
        if now < prior:
            raise ValueError("Event precedes the last direct practice")
        actual_gap = (now - prior).total_seconds() / 86400.0

    result.update({
        "schema_version": SCHEMA_VERSION,
        "track": mode,
        "modality": modality,
        "learner_timezone": learner_timezone,
        "review_level": level,
        "last_event_at": rendered_now,
    })
    event = {
        "event_id": event_id,
        "input": event_input,
        "occurred_at": rendered_now,
        "evidence_ref": evidence,
        "actual_gap_days": actual_gap,
        "required_gap_days": INTERVAL_DAYS[level],
        "review_level_before": level,
        "review_level_after": level,
        "grade": None,
        "promoted": False,
        "delayed_retention_qualified": False,
        "evidence_type": "not_assessed",
    }
    missing_audio = modality in {"audio", "spoken"} and not audio_observed
    if missing_audio or requested == "not_assessed":
        event["not_assessed_reason"] = (
            "original_audio_not_observed" if missing_audio else "assessment_unavailable"
        )
        event["next_due_at"] = result.get("next_due_at")
        result["events"].append(event)
        _refresh_mastery(result)
        return result

    if requested == "introduced":
        if last_practice is not None or result.get("independent_success_count", 0):
            raise ValueError("introduced is only valid for a previously unpractised track")
        if level != 0:
            raise ValueError("A newly introduced track must start at review_level 0")
        result["retry_pending"] = False
        result["needs_repair"] = False
        event["evidence_type"] = "introduced"
        gap_to_next = 1
    else:
        grade = requested
        if grade in (2, 3) and not independent:
            grade = 1
            event["grade_adjustment"] = "claimed_success_required_assistance"
        event["grade"] = grade
        interval_qualified = actual_gap is not None and actual_gap >= INTERVAL_DAYS[level]
        same_promotion_day = result.get("last_promotion_local_date") == local_day
        if grade in (0, 1):
            level = 0 if grade == 0 else max(0, level - 1)
            result["review_level"] = level
            result["retry_pending"] = True
            result["needs_repair"] = True
            result["last_repair_at"] = rendered_now
            result["ladder_completed"] = False
            event["evidence_type"] = "failed_attempt" if grade == 0 else "assisted_attempt"
            gap_to_next = 1
        else:
            result["independent_success_count"] = result.get("independent_success_count", 0) + 1
            result["retry_pending"] = False
            event["evidence_type"] = "independent_first_attempt"
            if interval_qualified and not same_promotion_day:
                if level == len(INTERVAL_DAYS) - 1:
                    result["ladder_completed"] = True
                else:
                    level += 1
                    event["promoted"] = True
                result["review_level"] = level
                result["last_promotion_local_date"] = local_day
                result["needs_repair"] = False
                event["evidence_type"] = "delayed_attempt"
            elif same_promotion_day:
                event["promotion_withheld_reason"] = "already_promoted_on_this_local_date"
            else:
                event["promotion_withheld_reason"] = (
                    "actual_gap_unknown" if actual_gap is None else "actual_gap_too_short"
                )
            if actual_gap is not None and actual_gap >= 7:
                event["delayed_retention_qualified"] = True
                result["retention_evidence"].append({
                    "event_id": event_id,
                    "occurred_at": rendered_now,
                    "actual_gap_days": actual_gap,
                    "evidence_ref": evidence,
                })
            if unseen and context_id is not None:
                result["transfer_evidence"].append({
                    "event_id": event_id,
                    "occurred_at": rendered_now,
                    "context_id": context_id,
                    "evidence_ref": evidence,
                })
                event["transfer_observed"] = True
            elif unseen:
                event["transfer_withheld_reason"] = "distinct_context_id_not_provided"
            gap_to_next = INTERVAL_DAYS[level]

    result["last_direct_practice_at"] = rendered_now
    no_maintenance = not result.get("maintenance_active", False)
    stop_scheduling = (
        result.get("course_completed", False) and no_maintenance
    ) or (result.get("ladder_completed", False) and no_maintenance)
    result["next_due_at"] = None if stop_scheduling else (
        now + timedelta(days=gap_to_next)
    ).astimezone(local_zone).isoformat()
    event["review_level_after"] = result["review_level"]
    event["next_due_at"] = result["next_due_at"]
    result["events"].append(event)
    _refresh_mastery(result)
    return result


def selftest() -> dict[str, Any]:
    """Exercise a fictional review sequence without reading or writing files."""
    original = {"learner_timezone": "UTC", "custom_note": {"keep": True}}
    before = copy.deepcopy(original)
    event = {
        "outcome": "introduced",
        "occurred_at": "2026-01-01T12:00:00+00:00",
        "evidence_ref": "selftest-introduction",
        "mode": "production",
        "independent": False,
        "unseen": False,
    }
    state = update_track(original, **event)
    for day, reference, context in (
        (2, "selftest-response-a", "context-a"),
        (5, "selftest-response-b", "context-b"),
        (12, "selftest-response-c", "context-c"),
    ):
        event.update(
            outcome="independent",
            occurred_at=f"2026-01-{day:02d}T12:00:00+00:00",
            evidence_ref={"id": reference, "context_id": context},
            independent=True,
            unseen=True,
        )
        state = update_track(state, **event)
    checks = {
        "actual_spaced_sequence": state["review_level"] == 3
        and state["next_due_at"] == "2026-01-26T12:00:00+00:00",
        "retention_and_transfer": state["retained"] is True
        and state["transfer_confirmed"] is True,
        "replay_is_idempotent": update_track(state, **event) == state,
        "source_and_extensions_preserved": original == before
        and state["custom_note"] == before["custom_note"],
    }
    unsupported = copy.deepcopy(state)
    unsupported["schema_version"] = "99.0"
    try:
        update_track(unsupported, **event)
    except ValueError:
        checks["unknown_schema_rejected"] = unsupported["schema_version"] == "99.0"
    else:
        checks["unknown_schema_rejected"] = False
    if not all(checks.values()):
        raise ValueError("Review scheduler selftest failed: " + ", ".join(k for k, v in checks.items() if not v))
    return {"status": "ok", "checks": checks, "test_data": "fictional", "files_written": 0}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default="-", help="JSON input file; - means stdin")
    parser.add_argument("--selftest", action="store_true", help="Run a fictional, read-only scheduler smoke check")
    args = parser.parse_args(argv)
    try:
        if args.selftest:
            if args.input != "-":
                raise ValueError("--selftest does not accept a learner input file")
            json.dump(selftest(), sys.stdout, ensure_ascii=False, indent=2, allow_nan=False)
            sys.stdout.write("\n")
            return 0
        if args.input == "-":
            payload = json.load(sys.stdin)
        else:
            with open(args.input, encoding="utf-8") as handle:
                payload = json.load(handle)
        if not isinstance(payload, dict) or set(payload) != {"track", "event"}:
            raise ValueError("Input must contain exactly track and event objects")
        event = payload["event"]
        if not isinstance(event, dict):
            raise ValueError("event must be an object")
        allowed = {
            "outcome", "occurred_at", "evidence_ref", "mode", "independent",
            "unseen", "audio_observed",
        }
        required = allowed - {"audio_observed"}
        if set(event) - allowed or required - set(event):
            raise ValueError("event has unknown fields or is missing required fields")
        updated = update_track(payload["track"], **event)
        json.dump(updated, sys.stdout, ensure_ascii=False, indent=2, allow_nan=False)
        sys.stdout.write("\n")
        return 0
    except (ValueError, TypeError, OSError, KeyError) as exc:
        print(f"review_scheduler: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

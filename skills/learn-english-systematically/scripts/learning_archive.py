#!/usr/bin/env python3
"""Verify an exported learning archive and recover compatible saved events.

Only local, explicitly selected files are read. Source files are never changed.
Publishing to a cloud provider remains a separate, single-writer operation.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path

from learning_engine import canonical, digest, instant, now, number, validate, write_new_output


APPEND_FIELDS = ("goal_versions", "observations", "assessments", "sessions", "learning_items",
                 "curriculum_plans", "lesson_events", "voice_sessions", "adaptation_policies",
                 "adaptation_events", "planning_forecasts", "readiness_events",
                 "goal_proposals", "goal_revisions", "assessment_applicability_events",
                 "goal_assessment_plans", "goal_assessment_attempts", "goal_assessment_reviews",
                 "teaching_courses", "teaching_lessons", "teaching_sessions",
                 "vocabulary_banks", "vocabulary_sessions", "education_events")
CURRENT_FIELDS = ("status", "active_goal_id", "active_curriculum_id", "active_forecast_id", "next_actions", "profile", "baseline_at", "active_teaching_course_id")
SUPPORTED_KINDS = {"goal_intent_and_routing_completed", "baseline_block_completed", "checkpoint_delta"}
NEXT_BLOCK_LABELS = {
    "baseline_language_support_24": "语言运用初测（24题）",
    "baseline_reading_20": "阅读初测（20题）",
    "baseline_listening_20": "听力初测（20题）",
    "baseline_speaking_writing_5": "口语与写作初测（3项口语、2项写作）",
    "baseline_speaking_3": "口语初测（3项）",
    "baseline_writing_2": "写作初测（2项）",
}


def raw_hash(raw):
    return hashlib.sha256(raw).hexdigest()


def read_object(path):
    raw = Path(path).read_bytes()
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs,
                       parse_constant=lambda text: (_ for _ in ()).throw(ValueError(f"Invalid JSON number: {text}")))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {Path(path).name}")
    return value, raw


def event_id(event):
    current, legacy = event.get("event_id"), event.get("id")
    if current is not None and legacy is not None and current != legacy:
        raise ValueError("event_id and legacy id disagree")
    identity = current if current is not None else legacy
    if not isinstance(identity, str) or not identity.strip():
        raise ValueError("Each event needs a nonempty event_id (legacy id is accepted)")
    return identity


def checked_index(index_path, identity_key):
    """An optional local provenance index; never execute or fetch its URLs."""
    if index_path is None:
        return {}
    index, _ = read_object(index_path)
    root = Path(index_path).resolve().parent
    result = {}
    for identity, entry in index.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("Provenance index entries need a relative path")
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Provenance paths must stay inside the selected directory")
        path = root / relative
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError("Provenance entries must be ordinary local files")
        document, raw = read_object(path)
        actual_id = event_id(document) if identity_key == "event_id" else document.get(identity_key)
        if actual_id != identity or entry.get("sha256") != raw_hash(raw):
            raise ValueError(f"Provenance identity/hash mismatch: {identity}")
        result[identity] = {"file_sha256": raw_hash(raw),
                            **{k: copy.deepcopy(entry[k]) for k in ("file_id", "url") if k in entry}}
        if identity_key == "form_id":
            result[identity]["form_metadata"] = {k: copy.deepcopy(document.get(k)) for k in
                                                  ("protocol_version", "reserved_goal_id", "domain", "status")}
    return result


def _response_index(event):
    responses = event.get("responses")
    if not isinstance(responses, list) or not responses:
        raise ValueError("nonempty original responses are required")
    result = {}
    for response in responses:
        if not isinstance(response, dict):
            raise ValueError("responses must be objects")
        identity = response.get("item_id")
        if not isinstance(identity, str) or not identity.strip() or identity in result:
            raise ValueError("response item IDs must be nonempty and unique")
        maximum = response.get("max_score")
        if not number(maximum, 0) or maximum == 0 or not number(response.get("score"), 0, maximum):
            raise ValueError("responses must retain valid recorded scores")
        result[identity] = response
    return result


def _check_partial_completion(partial, completed, state, checkpoint_hash, completed_id):
    """Verify preservation, not answer correctness or a new assessment result."""
    if partial.get("kind") != "baseline_block_partial" or completed.get("kind") != "baseline_block_completed":
        raise ValueError("only an explicit partial-to-completed diagnostic pair is supported")
    for field in ("learner_id", "protocol_version", "reserved_goal_id", "form_id", "domain"):
        value = partial.get(field)
        if not isinstance(value, str) or not value.strip() or value != completed.get(field):
            raise ValueError(f"partial/completed {field} differs or is missing")
    if partial["learner_id"] != state["learner_id"] or partial["protocol_version"] != state["protocol_version"]:
        raise ValueError("partial/completed identity or protocol differs from the checkpoint")
    conditions = partial.get("conditions")
    if not isinstance(conditions, dict) or not conditions or canonical(conditions) != canonical(completed.get("conditions")):
        raise ValueError("partial/completed conditions differ or are missing")
    for field in ("goal_id", "form_sha256"):
        if field in partial and (not isinstance(partial[field], str) or not partial[field] or
                                 partial[field] != completed.get(field)):
            raise ValueError(f"partial/completed {field} differs")
    if "goal_id" in completed and completed["goal_id"] != partial.get("goal_id"):
        raise ValueError("partial/completed goal_id differs")
    if (type(partial.get("base_revision")) is not int or type(completed.get("base_revision")) is not int or
            not 0 <= partial["base_revision"] <= completed["base_revision"]):
        raise ValueError("partial/completed base revisions are inconsistent")
    if instant(partial.get("occurred_at")) > instant(completed.get("occurred_at")):
        raise ValueError("completion predates the partial event")
    if completed_id in state["event_ids"]:
        blocks = state.get("diagnostic", {}).get("blocks", [])
        matching = [b for b in blocks if isinstance(b, dict) and b.get("event_id") == completed_id]
        expected = {"event_id": completed_id, **completed}
        if (len(matching) != 1 or
                canonical({k: v for k, v in matching[0].items() if k != "verified_form_source"}) != canonical(expected)):
            raise ValueError("applied completion does not match its checkpoint diagnostic block")
    elif (completed["base_revision"] != state["revision"] or
          completed.get("base_checkpoint_sha256") != checkpoint_hash):
        raise ValueError("pending completion is not based on this exact checkpoint")
    earlier, final = _response_index(partial), _response_index(completed)
    if len(earlier) >= len(final) or any(
            identity not in final or canonical(response) != canonical(final[identity])
            for identity, response in earlier.items()):
        raise ValueError("completion does not preserve every partial response field exactly")
    score, partial_score = completed.get("score"), partial.get("partial_score")
    if not isinstance(score, dict) or not isinstance(partial_score, dict):
        raise ValueError("partial and completed recorded score summaries are required")
    expected_scores = ((score.get("correct"), sum(r["score"] for r in final.values())),
                       (score.get("total"), sum(r["max_score"] for r in final.values())),
                       (partial_score.get("correct"), sum(r["score"] for r in earlier.values())))
    if any(not number(value, 0) or abs(value - expected) > 1e-9 for value, expected in expected_scores):
        raise ValueError("recorded score summaries disagree with preserved responses")
    if "ratio" in score and (not number(score["ratio"], 0, 1) or
                             abs(score["ratio"] - score["correct"] / score["total"]) > 1e-4):
        raise ValueError("completed score ratio disagrees with its recorded totals")
    if (type(partial_score.get("answered")) is not int or partial_score["answered"] != len(earlier) or
            type(partial_score.get("total_in_form")) is not int or partial_score["total_in_form"] != len(final)):
        raise ValueError("partial response counts disagree with the completion")
    if "next_items" in partial:
        remaining = partial["next_items"]
        if (not isinstance(remaining, list) or any(not isinstance(i, str) for i in remaining) or
                len(remaining) != len(set(remaining)) or set(remaining) != set(final) - set(earlier)):
            raise ValueError("partial resume cursor differs from the completed remainder")


def _superseded_partials(state, seen, history_by_id, checkpoint_hash):
    """Keep verified supersessions separate from applied events, with their sources."""
    preserved = {}
    restores = state.get("restoration_history", [])
    if not isinstance(restores, list) or any(not isinstance(r, dict) for r in restores):
        raise ValueError("restoration_history must be an object array")
    for restoration in restores:
        records = restoration.get("superseded_events", [])
        if not isinstance(records, list):
            raise ValueError("Stored superseded_events must be an object array")
        for record in records:
            if (not isinstance(record, dict) or not isinstance(record.get("event"), dict) or
                    record.get("content_sha256") != digest(record["event"]) or
                    record.get("event_id") != event_id(record["event"]) or
                    not isinstance(record.get("source"), dict)):
                raise ValueError("Stored superseded event identity, content hash or source is invalid")
            identity = record["event_id"]
            if identity in preserved and canonical(preserved[identity]) != canonical(record):
                raise ValueError("Conflicting stored supersessions; preserve all sources")
            preserved[identity] = record
    known = dict(preserved)
    for records in (history_by_id, seen):
        for identity, record in records.items():
            if identity in known and known[identity]["content_sha256"] != record["content_sha256"]:
                raise ValueError(f"Superseded event content changed: {identity}")
            known[identity] = record
    claims, blockers = {}, []
    for identity, record in known.items():
        event = record["event"]
        if "supersedes_partial_event_id" not in event:
            continue
        target = event["supersedes_partial_event_id"]
        if not isinstance(target, str) or not target.strip() or target == identity:
            blockers.append(f"{identity}: invalid explicit partial supersession reference")
        else:
            claims.setdefault(target, []).append(record)
    superseded = []
    for target, claimants in claims.items():
        if len(claimants) != 1:
            blockers.append(f"{target}: multiple completion events claim the same partial; reconcile all sources")
            continue
        completion = claimants[0]
        try:
            if target not in known:
                raise ValueError("the original partial event source is unavailable")
            if target in state["event_ids"]:
                raise ValueError("the partial was already applied; reconcile it without rewriting history")
            if not isinstance(known[target].get("source"), dict) or not isinstance(completion.get("source"), dict):
                raise ValueError("both original event sources are required")
            _check_partial_completion(known[target]["event"], completion["event"], state,
                                      checkpoint_hash, completion["event_id"])
            old = preserved.get(target)
            if old and (old.get("superseded_by_event_id") != completion["event_id"] or
                        old.get("superseded_by_content_sha256") != completion["content_sha256"]):
                raise ValueError("the preserved supersession claim conflicts with this completion")
        except (ValueError, TypeError, KeyError) as error:
            blockers.append(f"{target}: invalid partial supersession: {error}")
            continue
        superseded.append({**copy.deepcopy(known[target]),
                           "superseded_by_event_id": completion["event_id"],
                           "superseded_by_content_sha256": completion["content_sha256"],
                           "superseding_source": copy.deepcopy(completion["source"])})
    return superseded, blockers


def inspect_archive(manifest_path, checkpoint_path, events_dir, expected_learner,
                    *, event_index=None):
    manifest, manifest_raw = read_object(manifest_path)
    state, checkpoint_raw = read_object(checkpoint_path)
    if not isinstance(expected_learner, str) or not expected_learner.strip():
        raise ValueError("expected_learner must come from the selected learner's archive")
    if manifest.get("learner_id") != expected_learner or state.get("learner_id") != expected_learner:
        raise ValueError("Learner identity mismatch; no recovery was performed")
    for field in ("schema_version", "protocol_version", "revision"):
        if manifest.get(field) != state.get(field):
            raise ValueError(f"Manifest/checkpoint {field} mismatch")
    checkpoint_hash = raw_hash(checkpoint_raw)
    pointer = manifest.get("current_checkpoint")
    if not isinstance(pointer, dict) or pointer.get("file_sha256") != checkpoint_hash:
        raise ValueError("Checkpoint byte hash differs from manifest")
    if not isinstance(pointer.get("file_id"), str) or not pointer["file_id"].strip():
        raise ValueError("Manifest current_checkpoint requires its actual file_id")
    errors = validate(state)
    if errors:
        raise ValueError("Invalid checkpoint: " + "; ".join(errors))
    provenance = checked_index(event_index, "event_id")
    events_path = Path(events_dir)
    if not events_path.is_dir():
        raise ValueError("Select the existing directory containing all exported event pages")
    seen = {}
    duplicate_ids = []
    for path in sorted(events_path.glob("*.json")):
        event, raw = read_object(path)
        identity = event_id(event)
        content_hash = digest(event)
        if identity in seen:
            if seen[identity]["content_sha256"] != content_hash:
                raise ValueError(f"Conflicting copies of event {identity}; preserve both sources")
            duplicate_ids.append(identity)
            continue
        source = {"file_sha256": raw_hash(raw), "filename": path.name}
        if identity in provenance:
            if provenance[identity]["file_sha256"] != source["file_sha256"]:
                raise ValueError(f"Event provenance hash mismatch: {identity}")
            source.update(provenance[identity])
        seen[identity] = {"event_id": identity, "content_sha256": content_hash,
                          "source": source, "event": event}
    historical = state.get("event_history", [])
    if not isinstance(historical, list) or any(not isinstance(e, dict) for e in historical):
        raise ValueError("event_history must be an object array")
    history_by_id = {}
    for record in historical:
        identity = record.get("event_id")
        if not isinstance(identity, str) or identity in history_by_id:
            raise ValueError("Invalid or duplicate event_history identity")
        if not isinstance(record.get("event"), dict) or record.get("content_sha256") != digest(record["event"]):
            raise ValueError("Stored event_history content hash mismatch")
        if event_id(record["event"]) != identity or identity not in state["event_ids"]:
            raise ValueError("Stored event_history identity is not applied")
        history_by_id[identity] = record
    for identity, record in seen.items():
        if record["event"].get("learner_id") != expected_learner:
            raise ValueError(f"Event learner identity mismatch: {identity}")
        old = history_by_id.get(identity)
        if old and old["content_sha256"] != record["content_sha256"]:
            raise ValueError(f"Applied event content changed: {identity}")
    last = manifest.get("last_event_id")
    if last is not None and last not in state["event_ids"]:
        raise ValueError("Manifest last_event_id is not in the checkpoint")
    missing = [identity for identity in state["event_ids"] if identity not in seen and identity not in history_by_id]
    superseded, blockers = _superseded_partials(state, seen, history_by_id, checkpoint_hash)
    superseded_ids = {record["event_id"] for record in superseded}
    pending = [record for identity, record in seen.items()
               if identity not in state["event_ids"] and identity not in superseded_ids]
    for record in pending:
        e, identity = record["event"], record["event_id"]
        if e.get("protocol_version") != state["protocol_version"]:
            blockers.append(f"{identity}: unsupported event protocol")
        if type(e.get("base_revision")) is not int or e["base_revision"] != state["revision"]:
            blockers.append(f"{identity}: base revision differs; reconcile branches before applying")
        supplied_hash = e.get("base_checkpoint_sha256")
        if supplied_hash is not None and supplied_hash != checkpoint_hash:
            blockers.append(f"{identity}: base checkpoint hash differs")
        if e.get("kind") not in SUPPORTED_KINDS:
            blockers.append(f"{identity}: unsupported event kind; original event remains pending")
        try:
            instant(e.get("occurred_at"))
        except (ValueError, TypeError):
            blockers.append(f"{identity}: invalid event time")
    if not any("invalid event time" in x for x in blockers):
        pending.sort(key=lambda r: (instant(r["event"]["occurred_at"]), r["event_id"]))
    warnings = []
    if missing:
        warnings.append("Some legacy applied event sources are unavailable; the checkpoint remains intact")
    return {"archive_format": "1.0", "verified_at": now(), "learner_id": expected_learner,
            "revision": state["revision"], "manifest_sha256": raw_hash(manifest_raw),
            "checkpoint_sha256": checkpoint_hash, "checkpoint": state,
            "manifest": manifest, "pending_events": pending, "superseded_events": superseded,
            "duplicate_event_ids": duplicate_ids,
            "legacy_applied_without_sources": missing, "blockers": blockers, "warnings": warnings,
            "source_event_ids": list(seen),
            "applied_event_sources": [r for identity, r in seen.items()
                                      if identity in state["event_ids"] and identity not in history_by_id],
            "cloud_write_performed": False}


def keep_existing(before, after, path="state"):
    """Conservative preservation check for definitions, raw evidence and extensions."""
    if isinstance(before, dict) and isinstance(after, dict):
        for key, value in before.items():
            if key not in after:
                raise ValueError(f"Existing field would be lost: {path}.{key}")
            keep_existing(value, after[key], f"{path}.{key}")
    elif isinstance(before, list) and isinstance(after, list):
        if len(after) < len(before):
            raise ValueError(f"Existing records would be lost: {path}")
        for i, value in enumerate(before):
            keep_existing(value, after[i], f"{path}[{i}]")
    elif before != after:
        raise ValueError(f"Existing content would change: {path}")


def _set_initial(target, key, value, label):
    if key in target and target[key] is not None and target[key] != value:
        raise ValueError(f"Conflicting {label}.{key}; preserve both events for reconciliation")
    target[key] = copy.deepcopy(value)


def _diagnostic_event(state, record, forms):
    e = record["event"]
    reserved = e.get("reserved_goal_id")
    if not isinstance(reserved, str) or not reserved:
        raise ValueError("Diagnostic event requires reserved_goal_id")
    diagnostic = state.setdefault("diagnostic", {})
    if not isinstance(diagnostic, dict):
        raise ValueError("Existing diagnostic extension is incompatible; preserve it")
    _set_initial(diagnostic, "reserved_goal_id", reserved, "diagnostic")
    if state.get("active_goal_id") is not None or state.get("goal_versions"):
        raise ValueError("Initial diagnostic events cannot overwrite an established course")
    if e["kind"] == "goal_intent_and_routing_completed":
        if diagnostic.get("blocks"):
            raise ValueError("A repeated goal-intent event cannot rewind completed diagnostic blocks")
        for key in ("goal_intent", "routing_screen"):
            if not isinstance(e.get(key), dict):
                raise ValueError(f"Diagnostic event requires {key}")
            _set_initial(diagnostic, key, e[key], "diagnostic")
        for key in ("session_minutes", "audio_input", "audio_output", "weekly_minutes_range"):
            if key in e["goal_intent"]:
                _set_initial(state["profile"], key, e["goal_intent"][key], "profile")
    else:
        if "goal_intent" not in diagnostic:
            raise ValueError("Recover the saved goal intent before its diagnostic blocks")
        form_id = e.get("form_id")
        if not isinstance(form_id, str) or not form_id or form_id not in forms:
            raise ValueError("A completed diagnostic block requires a verified local form in --evidence-index")
        meta = forms[form_id].get("form_metadata", {})
        if any(meta.get(k) != value for k, value in
               (("protocol_version", e["protocol_version"]), ("reserved_goal_id", reserved), ("domain", e.get("domain")))):
            raise ValueError("Diagnostic form protocol, goal intent or domain differs from the event")
        if meta.get("status") not in {"frozen", "frozen_for_administration"}:
            raise ValueError("Diagnostic form is not recorded as frozen")
        if e.get("form_sha256") is not None and e["form_sha256"] != forms[form_id]["file_sha256"]:
            raise ValueError("Diagnostic form byte hash mismatch")
        if not isinstance(e.get("responses"), list) or not e["responses"] or not isinstance(e.get("score"), dict):
            raise ValueError("Completed diagnostic block must retain its responses and recorded score")
        blocks = diagnostic.setdefault("blocks", [])
        if not isinstance(blocks, list):
            raise ValueError("Existing diagnostic.blocks is incompatible")
        for old in blocks:
            if not isinstance(old, dict):
                raise ValueError("Existing diagnostic block must be an object")
            if old.get("form_id") == form_id and old.get("domain") == e.get("domain"):
                raise ValueError("Multiple completed events for the same diagnostic form/domain need reconciliation")
        blocks.append({"event_id": record["event_id"], **copy.deepcopy(e),
                       "verified_form_source": copy.deepcopy(forms[form_id])})
    next_block = e.get("next_block")
    if not isinstance(next_block, str) or not next_block.strip():
        raise ValueError("Diagnostic event must retain its next block")
    diagnostic["next_block"] = next_block
    diagnostic.setdefault("source_event_ids", []).append(record["event_id"])
    state["status"] = "diagnosing"
    label = NEXT_BLOCK_LABELS.get(next_block, "已保存的下一项诊断任务")
    state["next_actions"] = [f"继续{label}，核对已保存作答后，从下一项未答项目直接接续；仅在发现可能遗漏的回答时向学习者确认。"]


def _delta_event(state, record):
    """Append records; current-field changes require exact before-value checks."""
    before = copy.deepcopy(state)
    event = record["event"]
    appends, current = event.get("append", {}), event.get("set_fields", {})
    if not isinstance(appends, dict) or not isinstance(current, dict):
        raise ValueError("checkpoint_delta append and set_fields must be objects")
    if set(appends) - set(APPEND_FIELDS) or set(current) - set(CURRENT_FIELDS):
        raise ValueError("Unsupported delta field; preserve the original event")
    for field, records in appends.items():
        if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
            raise ValueError("Delta appended records must be object arrays")
        existing = state.setdefault(field, [])
        if not isinstance(existing, list) or any(not isinstance(r, dict) or not r.get("id") for r in existing):
            raise ValueError(f"Existing {field} extension is incompatible")
        by_id = {r["id"]: r for r in existing}
        for entry in records:
            identity = entry.get("id")
            if not isinstance(identity, str) or not identity:
                raise ValueError("Delta records need a stable id")
            if identity in by_id:
                if by_id[identity] != entry:
                    raise ValueError(f"Delta would overwrite existing {field}/{identity}")
            else:
                state[field].append(copy.deepcopy(entry))
                by_id[identity] = entry
    for field, change in current.items():
        if not isinstance(change, dict) or set(change) != {"before", "after"}:
            raise ValueError("Each set_fields entry needs exactly before and after")
        if state.get(field) != change["before"]:
            raise ValueError(f"Concurrent or stale change to {field}; no last-writer-wins")
        if field == "active_goal_id" and change["before"] is not None and change["before"] != change["after"]:
            revisions = [r for r in appends.get("goal_revisions", [])
                         if r.get("status") == "accepted"
                         and r.get("from_goal_id") == change["before"]
                         and r.get("to_goal_id") == change["after"]]
            if len(revisions) != 1:
                raise ValueError("Changing an active goal requires one accepted goal revision")
        if field == "profile":
            if not isinstance(change["after"], dict):
                raise ValueError("Profile must remain an object")
            # Current preferences may change, but extensions cannot be discarded.
            if not set(state["profile"]) <= set(change["after"]):
                raise ValueError("Profile update cannot discard existing fields")
            preferences = {"display_name", "instruction_language", "timezone", "weekly_minutes",
                           "session_minutes", "audio_input", "audio_output", "weekly_minutes_range"}
            for key, original in state["profile"].items():
                if key not in preferences:
                    keep_existing(original, change["after"][key], f"profile.{key}")
        if field == "baseline_at":
            keep_existing(state["baseline_at"], change["after"], "baseline_at")
        state[field] = copy.deepcopy(change["after"])
    from goal_management import validate_transition
    errors = validate_transition(before, state)
    if errors:
        raise ValueError("Invalid goal transition: " + "; ".join(errors))
    if appends.get("teaching_courses"):
        from teaching_design import resolve_course_basis
        previous_courses = {course["id"] for course in before.get("teaching_courses", [])}
        for course in appends["teaching_courses"]:
            if course["id"] not in previous_courses:
                resolve_course_basis(course, state, require_current=True)


def restore_archive(bundle, *, forms=None, allow_legacy_missing_hash=False):
    if bundle["blockers"]:
        raise ValueError("; ".join(bundle["blockers"]))
    before = bundle["checkpoint"]
    superseded = bundle.get("superseded_events", [])
    if not bundle["pending_events"]:
        return copy.deepcopy(before), {"changed": False, "applied_event_ids": [], "warnings": bundle["warnings"],
                                       "superseded_event_ids": [r["event_id"] for r in superseded],
                                       "cloud_write_performed": False}
    result = copy.deepcopy(before)
    warnings = list(bundle["warnings"])
    history = result.setdefault("event_history", [])
    history.extend(copy.deepcopy(bundle.get("applied_event_sources", [])))
    for record in bundle["pending_events"]:
        e, identity = record["event"], record["event_id"]
        if e.get("base_checkpoint_sha256") is None:
            is_legacy = "event_id" not in e and "id" in e and e.get("kind") != "checkpoint_delta"
            if not (allow_legacy_missing_hash and is_legacy):
                raise ValueError(f"{identity}: missing base hash; compatible legacy recovery requires an explicit option")
            warnings.append(f"{identity}: original event lacks base hash; matched learner, revision, protocol and verified sources; original fields preserved")
        if e["kind"] == "checkpoint_delta":
            _delta_event(result, record)
        else:
            _diagnostic_event(result, record, forms or {})
        result["event_ids"].append(identity)
        history.append(copy.deepcopy(record))
    for field in APPEND_FIELDS:
        if field in before or field in result:
            keep_existing(before.get(field, []), result.get(field, []), field)
    for field, old in before.items():
        if field not in {*CURRENT_FIELDS, *APPEND_FIELDS, "revision", "updated_at", "event_ids", "event_history", "sync", "diagnostic"}:
            keep_existing(old, result.get(field), field)
    if "diagnostic" in before:
        # Only the resume cursor may advance; original intent, blocks and extensions remain.
        old = {k: v for k, v in before["diagnostic"].items() if k != "next_block"}
        keep_existing(old, result["diagnostic"], "diagnostic")
    result["revision"] = before["revision"] + 1
    result["updated_at"] = now()
    result["sync"]["status"] = "pending_sync"
    restoration = {"base_revision": before["revision"], "base_checkpoint_sha256": bundle["checkpoint_sha256"],
                   "source_manifest_sha256": bundle["manifest_sha256"], "created_at": result["updated_at"],
                   "applied_event_ids": [r["event_id"] for r in bundle["pending_events"]],
                   "warnings": warnings, "previous_sync": copy.deepcopy(before["sync"])}
    previously_preserved = {r["event_id"] for entry in before.get("restoration_history", [])
                            for r in entry.get("superseded_events", [])}
    new_superseded = [r for r in superseded if r["event_id"] not in previously_preserved]
    if new_superseded:
        restoration["superseded_events"] = copy.deepcopy(new_superseded)
    restores = result.setdefault("restoration_history", [])
    if not isinstance(restores, list):
        raise ValueError("Existing restoration_history extension is incompatible")
    restores.append(restoration)
    errors = validate(result)
    if errors:
        raise ValueError("Recovered candidate is invalid: " + "; ".join(errors))
    summary = {"changed": True, **restoration, "cloud_write_performed": False,
               "superseded_event_ids": [r["event_id"] for r in superseded]}
    # The checkpoint retains the evidence; the CLI summary must not print answers.
    summary.pop("superseded_events", None)
    return result, summary


def publish_manifest(previous, checkpoint_path, *, file_id, url=None, observed_manifest_sha256):
    """Prepare a pointer after the caller has uploaded/read back the checkpoint.

    The caller must compare a fresh provider read with observed_manifest_sha256
    immediately before writing, then read back again. This is not a cloud lock.
    """
    state, raw = read_object(checkpoint_path)
    if state.get("learner_id") != previous.get("learner_id") or state.get("revision") != previous.get("revision", -1) + 1:
        raise ValueError("New checkpoint must belong to the learner and advance exactly one revision")
    recovery = state.get("restoration_history", [])
    if not recovery or recovery[-1].get("source_manifest_sha256") != observed_manifest_sha256:
        raise ValueError("Publication baseline does not match the inspected manifest")
    if not isinstance(file_id, str) or not file_id.strip():
        raise ValueError("Use the actual uploaded checkpoint file_id")
    result = copy.deepcopy(previous)
    result["previous_checkpoint"] = {**copy.deepcopy(previous["current_checkpoint"]), "revision": previous["revision"]}
    result["current_checkpoint"] = {"file_id": file_id, "file_sha256": raw_hash(raw)}
    if url:
        result["current_checkpoint"]["url"] = url
    result.update(revision=state["revision"], written_at=now(), status=state["status"],
                  last_event_id=state["event_ids"][-1] if state["event_ids"] else None)
    if "derived_views" in result:
        if not isinstance(result["derived_views"], dict):
            raise ValueError("Existing derived_views must be an object")
        result["derived_views"]["status"] = "pending_refresh"
        result["derived_views"]["target_checkpoint_revision"] = state["revision"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "restore"):
        command = sub.add_parser(name)
        command.add_argument("--manifest", required=True, type=Path)
        command.add_argument("--checkpoint", required=True, type=Path)
        command.add_argument("--events", required=True, type=Path)
        command.add_argument("--expected-learner", required=True)
        command.add_argument("--event-index", type=Path)
        command.add_argument("--out", required=True, type=Path)
        if name == "restore":
            command.add_argument("--evidence-index", type=Path)
            command.add_argument("--allow-legacy-missing-hash", action="store_true")
    args = parser.parse_args()
    bundle = inspect_archive(args.manifest, args.checkpoint, args.events, args.expected_learner,
                             event_index=args.event_index)
    if args.command == "inspect":
        output = bundle
        summary = {"pending_events": len(bundle["pending_events"]),
                   "superseded_events": len(bundle["superseded_events"]), "blockers": bundle["blockers"],
                   "revision": bundle["revision"], "cloud_write_performed": False}
    else:
        output, summary = restore_archive(bundle, forms=checked_index(args.evidence_index, "form_id"),
                                          allow_legacy_missing_hash=args.allow_legacy_missing_hash)
    write_new_output(args.out, json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                     source=args.checkpoint)
    print(json.dumps({"output": str(args.out), **summary}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(json.dumps({"error": str(error), "cloud_write_performed": False}, ensure_ascii=False))

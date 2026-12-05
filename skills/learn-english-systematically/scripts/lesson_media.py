#!/usr/bin/env python3
"""Validate and render a portable teaching-video player; never grade or publish.

The HTML emits a reviewable draft. A teacher must bind it to the current archive,
review original responses, and use the normal append/checkpoint/sync workflow.
Only the optional repository demo builder needs ffmpeg; this tool uses stdlib.
"""
from __future__ import annotations

import argparse
import base64
import copy
from datetime import datetime
import hashlib
import html
import ipaddress
import json
import math
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import unquote, urlsplit

SCHEMA = "english-video-lesson/1"
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
HASH = re.compile(r"^[0-9a-f]{64}$")
MAX_MEDIA_BYTES = 32 * 1024 * 1024
RIGHTS = {"original", "permission", "public_domain", "open_license", "link_only"}


def spec_digest(spec):
    """Bind original teaching prompts/captions as well as the video reference."""
    value = {k: v for k, v in spec.items() if k not in {"lesson_spec_sha256", "render_verification", "vtt"}}
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _https(value):
    if not isinstance(value, str) or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value):
        return False
    try:
        u = urlsplit(value)
        if u.scheme != "https" or not u.hostname or u.username or u.password or u.port not in (None, 443):
            return False
        if u.hostname.lower() in {"localhost", "localhost.localdomain"} or u.hostname.lower().endswith((".localhost", ".local")):
            return False
        try:
            if not ipaddress.ip_address(u.hostname).is_global:
                return False
        except ValueError:
            pass
        return True
    except ValueError:
        return False


def _relative(value):
    if not isinstance(value, str) or not value or "\\" in value or ":" in value or "?" in value or "#" in value:
        return False
    decoded = unquote(value)
    return (decoded == value and not any(ord(c) < 32 for c in value)
            and not PurePosixPath(value).is_absolute()
            and all(part not in {"", ".", ".."} for part in value.split("/")))


def validate(spec):
    """Return structural errors; do not fetch a source or infer learner ability."""
    errors = []
    if not isinstance(spec, dict):
        return ["lesson must be an object"]
    if spec.get("schema") != SCHEMA:
        errors.append("unsupported schema")
    for key in ("plan_id", "lesson_id", "media_id", "activity_id"):
        if not isinstance(spec.get(key), str) or not ID.fullmatch(spec[key]):
            errors.append(f"{key} must be a stable identifier")
    if "plan_definition_sha256" in spec and not HASH.fullmatch(str(spec["plan_definition_sha256"])):
        errors.append("plan_definition_sha256 must be SHA-256")
    for key in ("title", "objective"):
        if not isinstance(spec.get(key), str) or not spec[key].strip():
            errors.append(f"{key} is required")
    if spec.get("purpose") != "teaching":
        errors.append("purpose must be teaching; do not expose frozen assessment material")
    duration = spec.get("duration_seconds")
    if not _number(duration) or not 0 < duration <= 7200:
        errors.append("duration_seconds must be between 0 and 7200")
        duration = 0
    source = spec.get("source", {})
    if not isinstance(source, dict):
        errors.append("source must be an object")
        source = {}
    kind = source.get("kind")
    if kind not in ("local", "https"):
        errors.append("source.kind must be local or https")
    if source.get("media_type") not in ("video/mp4", "video/webm"):
        errors.append("source.media_type must be video/mp4 or video/webm")
    if kind == "https" and not _https(source.get("location")):
        errors.append("source.location must be a public HTTPS URL without credentials")
    if kind == "local" and not _relative(source.get("location")):
        errors.append("local source.location must be a safe relative file path")
    digest = source.get("sha256")
    if (kind == "local" or digest is not None) and not HASH.fullmatch(str(digest)):
        errors.append("source.sha256 is required for local media and must be SHA-256")
    if not isinstance(source.get("has_audio"), bool):
        errors.append("source.has_audio must be explicitly true or false")
    if not isinstance(source.get("narration"), str) or not source["narration"].strip():
        errors.append("source.narration must describe human, synthetic, or no audio")
    rights = source.get("rights", {})
    if not isinstance(rights, dict):
        rights = {}
    if not isinstance(rights.get("basis"), str) or rights["basis"] not in RIGHTS or not isinstance(rights.get("attribution"), str) or not rights["attribution"].strip():
        errors.append("source.rights requires a recognized basis and attribution")
    if kind == "local" and rights.get("basis") == "link_only":
        errors.append("link_only rights do not authorize embedding local media")
    if rights.get("license_url") and not _https(rights["license_url"]):
        errors.append("license_url must be public HTTPS")
    access = source.get("access", {})
    if not isinstance(access, dict) or access.get("status") not in ("available", "unverified", "unavailable"):
        errors.append("source.access.status must be available, unverified, or unavailable")
    elif access["status"] == "available" and not access.get("checked_at"):
        errors.append("available source requires checked_at; this does not replace byte verification")
    questions = spec.get("questions", [])
    if not isinstance(questions, list) or not 1 <= len(questions) <= 30:
        errors.append("questions must contain 1 to 30 retrieval tasks")
        questions = []
    question_ids = []
    for q in questions:
        if not isinstance(q, dict) or not ID.fullmatch(str(q.get("id", ""))) or not isinstance(q.get("prompt"), str) or not q["prompt"].strip():
            errors.append("each question needs a stable id and prompt")
            continue
        question_ids.append(q["id"])
        if any(key in q for key in ("answer", "answer_key", "accepted_answers", "score")):
            errors.append("keep answer keys and scoring outside the learner video")
    if len(question_ids) != len(set(question_ids)):
        errors.append("duplicate question id")
    segments = spec.get("segments", [])
    if not isinstance(segments, list) or not 1 <= len(segments) <= 30:
        errors.append("segments must contain 1 to 30 teaching segments")
        segments = []
    last_end = 0
    segment_ids, used_questions = set(), set()
    for seg in segments:
        if not isinstance(seg, dict):
            errors.append("segment must be an object")
            continue
        sid, start, end = seg.get("id"), seg.get("start"), seg.get("end")
        if not isinstance(sid, str) or not ID.fullmatch(sid) or sid in segment_ids:
            errors.append("segment IDs must be stable and unique")
        else:
            segment_ids.add(sid)
        if not (_number(start) and _number(end) and last_end <= start < end <= duration):
            errors.append("segments must be ordered, nonoverlapping and within duration")
        else:
            last_end = end
        if not isinstance(seg.get("title"), str) or not seg["title"].strip():
            errors.append("segment title is required")
        qid = seg.get("question_id")
        if not isinstance(qid, str) or qid not in question_ids or qid in used_questions:
            errors.append("each segment must use a distinct defined question")
        else:
            used_questions.add(qid)
    if set(question_ids) != used_questions:
        errors.append("every retrieval question must be assigned to a segment")
    captions = spec.get("captions", [])
    if not isinstance(captions, list) or len(captions) > 500:
        errors.append("captions must be a list with at most 500 cues")
        captions = []
    previous = 0
    for cue in captions:
        if not isinstance(cue, dict):
            errors.append("caption must be an object")
            continue
        start, end = cue.get("start"), cue.get("end")
        if not (_number(start) and _number(end) and previous <= start < end <= duration):
            errors.append("caption cues must be ordered and within duration")
        else:
            previous = end
        if not isinstance(cue.get("text"), str) or not cue["text"].strip() or "-->" in cue["text"]:
            errors.append("caption text is required and cannot contain cue separators")
    fallback = spec.get("fallback", {})
    if not isinstance(fallback, dict) or not ID.fullmatch(str(fallback.get("content_id", ""))) or not all(isinstance(fallback.get(k), str) and fallback[k].strip() for k in ("title", "instructions")):
        errors.append("fallback requires content_id, title and instructions")
    return errors


def _stamp(seconds):
    value = round(seconds * 1000)
    hours, value = divmod(value, 3600000)
    minutes, value = divmod(value, 60000)
    secs, millis = divmod(value, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02}.{millis:03}"


def captions_vtt(spec):
    lines = ["WEBVTT", ""]
    for i, cue in enumerate(spec.get("captions", []), 1):
        # VTT treats angle brackets as markup; escape literal text.
        lines.extend([str(i), f"{_stamp(cue['start'])} --> {_stamp(cue['end'])}", html.escape(cue["text"]), ""])
    return "\n".join(lines)


def render(spec, media_root=None):
    errors = validate(spec)
    if errors:
        raise ValueError("; ".join(errors))
    source = spec["source"]
    verified = False
    if source["kind"] == "local":
        if media_root is None:
            raise ValueError("media_root is required for local media")
        root = Path(media_root).resolve(strict=True)
        path = (root / source["location"]).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("local media escapes media_root or is not a file")
        if path.stat().st_size > MAX_MEDIA_BYTES:
            raise ValueError("local media exceeds the 32 MiB portable-player limit")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError("local media SHA-256 mismatch")
        if source["media_type"] == "video/mp4" and (len(raw) < 12 or raw[4:8] != b"ftyp"):
            raise ValueError("source bytes are not an MP4 container")
        if source["media_type"] == "video/webm" and not raw.startswith(b"\x1aE\xdf\xa3"):
            raise ValueError("source bytes are not a WebM container")
        location = f"data:{source['media_type']};base64,{base64.b64encode(raw).decode('ascii')}"
        verified = True
    else:
        location = source["location"]
    payload = dict(spec)
    payload["lesson_spec_sha256"] = spec_digest(spec)
    payload["render_verification"] = {"local_bytes_sha256_verified": verified, "remote_source_fetched": False}
    payload["vtt"] = captions_vtt(spec)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    template = PLAYER_HTML
    replacements = {"@@TITLE@@": html.escape(spec["title"]), "@@OBJECTIVE@@": html.escape(spec["objective"]),
                    "@@LOCATION@@": html.escape(location, quote=True), "@@TYPE@@": source["media_type"],
                    "@@DATA@@": data}
    return re.sub(r"@@(?:TITLE|OBJECTIVE|LOCATION|TYPE|DATA)@@", lambda match: replacements[match[0]], template)


def _aware(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else None
    except (ValueError, TypeError, AttributeError):
        return None


def validate_reviews(state):
    """Validate merged media snapshots, including concurrent same-base events.

    Called by the main engine after ordinary curriculum validation. Checking only
    a single converter output is insufficient when two candidates share a base.
    """
    import curriculum_runtime as curriculum
    errors, unique = [], {}
    try:
        for event in state.get("lesson_events", []):
            if not event.get("media_review"):
                continue
            if event["id"] in unique:
                if unique[event["id"]] != event:
                    errors.append("conflicting media lesson event id")
                continue
            unique[event["id"]] = event
        groups = {}
        for event in unique.values():
            review = event["media_review"]
            if not isinstance(review, dict):
                raise ValueError("media_review must be an object")
            revision = review.get("export_revision")
            if type(revision) is not int or revision < 1:
                raise ValueError("media export revision must be positive")
            cumulative = review.get("cumulative_actual_minutes")
            if not _number(cumulative) or cumulative < 0 or not _number(event.get("actual_minutes")):
                raise ValueError("media cumulative and incremental minutes must be nonnegative")
            start, end, reviewed = (_aware(review.get(key)) for key in ("started_at", "occurred_at", "reviewed_at"))
            if not start or not end or not reviewed or not start <= end <= reviewed or _aware(event.get("occurred_at")) != end:
                raise ValueError("media event must retain its actual learning interval and separate review date")
            if cumulative > (end - start).total_seconds() / 60 + 0.1:
                raise ValueError("media active minutes exceed the recorded session interval")
            if event.get("status") not in ("partial", "paused"):
                raise ValueError("media event cannot complete the whole lesson")
            if any(not HASH.fullmatch(str(event.get(k, ""))) for k in ("source_draft_sha256", "review_sha256")):
                raise ValueError("media event requires original draft and review hashes")
            if not HASH.fullmatch(str(review.get("lesson_spec_sha256", ""))):
                raise ValueError("media event requires its original teaching specification hash")
            original = review.get("initial_response_sha256")
            if not isinstance(original, dict) or any(not isinstance(k, str) or not HASH.fullmatch(str(v)) for k, v in original.items()):
                raise ValueError("media original response hashes are required")
            if type(review.get("answer_attempt_count")) is not int or review["answer_attempt_count"] < 0 or not HASH.fullmatch(str(review.get("answer_attempts_sha256", ""))):
                raise ValueError("media attempt history metadata is invalid")
            plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
            plan = plans.get(event.get("plan_id"))
            if not plan or review.get("plan_definition_sha256") != plan["definition_sha256"] or start < _aware(plan["frozen_at"]):
                raise ValueError("media session must bind its frozen plan and begin after freeze")
            prior_state = copy.deepcopy(state)
            prior_state["lesson_events"] = [e for e in state.get("lesson_events", []) if _aware(e.get("occurred_at")) and _aware(e["occurred_at"]) <= start and e.get("id") != event["id"]]
            progress = curriculum.curriculum_metrics(prior_state, plan_id=plan["id"], at=start.isoformat())
            lesson = next((l for l in progress["lessons"] if l["id"] == event.get("lesson_id")), None)
            if not lesson or lesson["availability"] != "ready":
                raise ValueError("media activity occurred before its lesson became available")
            groups.setdefault(event["session_id"], []).append(event)
        for events in groups.values():
            events.sort(key=lambda e: e["media_review"]["export_revision"])
            previous, seen_drafts = None, set()
            for event in events:
                review = event["media_review"]
                if event.get("source_draft_id") in seen_drafts:
                    raise ValueError("media draft nonce reused across different events")
                seen_drafts.add(event.get("source_draft_id"))
                expected = review["cumulative_actual_minutes"] - (previous["media_review"]["cumulative_actual_minutes"] if previous else 0)
                if expected < 0 or not math.isclose(event["actual_minutes"], expected, rel_tol=1e-9, abs_tol=1e-7):
                    raise ValueError("media snapshot minutes conflict after merge; rebase against the latest checkpoint")
                if previous:
                    old = previous["media_review"]
                    if (review["export_revision"] <= old["export_revision"] or event["plan_id"] != previous["plan_id"]
                            or event["lesson_id"] != previous["lesson_id"] or review["media_id"] != old["media_id"]
                            or review["lesson_spec_sha256"] != old["lesson_spec_sha256"]
                            or review["started_at"] != old["started_at"] or _aware(event["occurred_at"]) < _aware(previous["occurred_at"])):
                        raise ValueError("media session snapshot order or binding conflicts")
                    if any(review["initial_response_sha256"].get(q) != digest for q, digest in old["initial_response_sha256"].items()):
                        raise ValueError("media continuation changed a first response")
                    if review.get("prior_attempt_count") != old["answer_attempt_count"] or review.get("prior_attempts_sha256") != old["answer_attempts_sha256"]:
                        raise ValueError("media attempt chain conflicts after merge")
                previous = event
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        errors.append(str(exc))
    return errors


def review_draft(checkpoint_bytes, spec, draft_bytes, review):
    """Convert an explicitly reviewed media draft to the ordinary archive delta.

    Exact original bytes bind the current checkpoint and downloaded draft. The
    output is a candidate event, never a cloud write or an automatic score.
    The whole lesson remains partial/paused even when this activity is complete.
    """
    import curriculum_runtime as curriculum
    import learning_engine as engine

    if not isinstance(checkpoint_bytes, bytes) or not isinstance(draft_bytes, bytes):
        raise ValueError("supply original checkpoint and draft bytes")
    state, draft = json.loads(checkpoint_bytes), json.loads(draft_bytes)
    if not isinstance(state, dict) or not isinstance(draft, dict) or not isinstance(review, dict):
        raise ValueError("checkpoint, draft and review must be objects")
    errors = validate(spec) + engine.validate(state)
    if errors:
        raise ValueError("; ".join(errors))
    if draft.get("schema") != "english-media-learning-draft/1" or draft.get("kind") != "media_learning_draft" or draft.get("review_status") != "pending_teacher_review":
        raise ValueError("expected an ungraded media learning draft")
    if draft.get("lesson_spec_sha256") != spec_digest(spec):
        raise ValueError("original teaching specification changed; retain its exact questions and captions")
    if any(not isinstance(draft.get(k), str) or not ID.fullmatch(draft[k]) for k in ("id", "session_id")):
        raise ValueError("draft needs stable id and session_id")
    plan = next((p for p in state.get("curriculum_plans", []) if p.get("id") == state.get("active_curriculum_id")), None)
    if not plan or any(draft.get(k) != spec.get(k) for k in ("plan_id", "lesson_id", "activity_id", "media_id")) or spec["plan_id"] != plan["id"]:
        raise ValueError("draft and material must bind the active plan, lesson and activity")
    if not spec.get("plan_definition_sha256") or spec["plan_definition_sha256"] != plan["definition_sha256"] or draft.get("plan_definition_sha256") != plan["definition_sha256"]:
        raise ValueError("frozen plan hash differs or is missing; do not attach a generic demo to a learner")
    if review.get("learner_id") != state.get("learner_id"):
        raise ValueError("review learner differs from checkpoint")
    lesson = next((l for l in plan["lessons"] if l["id"] == spec["lesson_id"]), None)
    activity = next((a for a in lesson["activities"] if a["id"] == spec["activity_id"]), None) if lesson else None
    if not lesson or not activity:
        raise ValueError("unknown lesson or activity")
    if not any(c["id"] == spec["media_id"] for c in lesson["content"]):
        raise ValueError("media_id must reference the frozen lesson content")
    if spec["media_id"] not in activity["content_ids"] or not any(slot.get("kind") == "video" and slot.get("content_id") == spec["media_id"] and slot.get("activity_id") == spec["activity_id"] for slot in lesson.get("media_slots", [])):
        raise ValueError("media must match the activity content and its frozen video slot")
    source = draft.get("source", {})
    if not isinstance(source, dict) or any(source.get(k) != spec["source"].get(k) for k in ("kind", "location", "sha256")):
        raise ValueError("draft source differs from teaching material")
    digest = hashlib.sha256(draft_bytes).hexdigest()
    if review.get("draft_sha256") != digest:
        raise ValueError("review must bind the original downloaded draft SHA-256")
    if review.get("decision") != "accepted" or not all(isinstance(review.get(k), str) and review[k].strip() for k in ("reviewer", "rationale", "evidence_ref", "draft_evidence_ref")):
        raise ValueError("explicit teacher acceptance, rationale and evidence references are required")
    if not _aware(review.get("reviewed_at")) or not _aware(draft.get("started_at")) or not _aware(draft.get("occurred_at")) or not _aware(draft["started_at"]) <= _aware(draft["occurred_at"]) <= _aware(review["reviewed_at"]):
        raise ValueError("review requires a timezone-aware timestamp after the draft")
    if review.get("status") not in ("partial", "paused"):
        raise ValueError("media review may only record partial or paused lesson status")
    if not _number(review.get("cumulative_actual_minutes")) or not 0 <= review["cumulative_actual_minutes"] <= 480:
        raise ValueError("teacher must confirm cumulative actual active minutes; do not use playback as learning time")
    if not isinstance(review.get("activity_completed"), bool):
        raise ValueError("teacher must explicitly decide activity_completed")
    refs = review.get("evidence_refs")
    if not isinstance(refs, list) or not refs or any(not isinstance(x, str) or not x.strip() for x in refs) or len(set(refs)) != len(refs):
        raise ValueError("review requires unique original evidence references")
    activities = {a["id"] for a in lesson["activities"]}
    if not isinstance(review.get("resume_activity_id"), str) or review["resume_activity_id"] not in activities:
        raise ValueError("review must retain a valid next activity")
    responses = draft.get("responses")
    known_questions = {q["id"] for q in spec["questions"]}
    if not isinstance(responses, list) or any(not isinstance(r, dict) or not isinstance(r.get("question_id"), str) or r["question_id"] not in known_questions or not isinstance(r.get("response"), str) for r in responses):
        raise ValueError("draft responses must match the teaching questions")
    qids = [r["question_id"] for r in responses]
    if len(qids) != len(set(qids)):
        raise ValueError("draft has conflicting duplicate responses")
    if review["activity_completed"] and (set(qids) != known_questions or any(not r["response"].strip() for r in responses)):
        raise ValueError("cannot complete this activity while retrieval responses remain missing")
    if type(draft.get("export_revision")) is not int or draft["export_revision"] < 1:
        raise ValueError("draft must retain its positive export_revision")
    attempts = draft.get("answer_attempts", [])
    if not isinstance(attempts, list) or any(not isinstance(r, dict) or not isinstance(r.get("question_id"), str) or r["question_id"] not in known_questions or not isinstance(r.get("response"), str) for r in attempts):
        raise ValueError("answer_attempts must be an append-only list of original attempts")
    for response in responses:
        if next((attempt for attempt in attempts if attempt["question_id"] == response["question_id"]), None) != response:
            raise ValueError("responses must preserve the first attempt for each question")
    digest_json = lambda value: hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    initial_hashes = {r["question_id"]: digest_json(r) for r in responses}
    review_hash = hashlib.sha256(json.dumps(review, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    identity = "media-review-" + hashlib.sha256(draft["id"].encode()).hexdigest()[:24]
    prior = [e for e in state.get("lesson_events", []) if e.get("source_draft_id") == draft["id"] or e.get("id") == identity]
    if prior:
        if any(e.get("source_draft_sha256") != digest or e.get("review_sha256") != review_hash for e in prior):
            raise ValueError("conflicting replay of media draft nonce; preserve the first record")
        return {"status": "already_recorded", "event": None, "lesson_event_id": identity, "cloud_write_performed": False}
    session_events = [e for e in state.get("lesson_events", []) if e.get("session_id") == draft["session_id"] and e.get("media_review")]
    delta_minutes = review["cumulative_actual_minutes"]
    prior_attempt_count, prior_attempts_sha256 = 0, digest_json([])
    if session_events:
        latest = max(session_events, key=lambda e: e["media_review"].get("export_revision", 0))
        if any(e["plan_id"] != plan["id"] or e["lesson_id"] != lesson["id"] or e["media_review"].get("media_id") != spec["media_id"] for e in session_events):
            raise ValueError("media session cannot switch plan, lesson or content")
        previous = latest["media_review"]
        if draft["export_revision"] <= previous["export_revision"]:
            raise ValueError("out-of-order media export; restore the latest snapshot")
        if _aware(review["reviewed_at"]) < _aware(latest["occurred_at"]):
            raise ValueError("continuation review predates its previous record")
        delta_minutes -= previous["cumulative_actual_minutes"]
        if delta_minutes < 0:
            raise ValueError("cumulative actual minutes cannot decrease")
        if any(initial_hashes.get(qid) != digest for qid, digest in previous["initial_response_sha256"].items()):
            raise ValueError("continuation cannot overwrite an original first response")
        count = previous["answer_attempt_count"]
        if len(attempts) < count or digest_json(attempts[:count]) != previous["answer_attempts_sha256"]:
            raise ValueError("continuation cannot remove or overwrite prior answer attempts")
        prior_attempt_count, prior_attempts_sha256 = count, digest_json(attempts[:count])
    binding = review.get("material_binding")
    if binding is not None:
        if not isinstance(binding, dict) or binding.get("content_id") != spec["media_id"] or binding.get("content_sha256") != spec["source"].get("sha256") or not HASH.fullmatch(str(binding.get("content_sha256", ""))):
            raise ValueError("material binding must identify the same verified media bytes")
        if binding.get("same_spec_confirmed") is not True or binding.get("reviewer") != review["reviewer"]:
            raise ValueError("teacher must confirm material still satisfies the frozen lesson specification")
    all_refs = list(dict.fromkeys(refs + [review["evidence_ref"], review["draft_evidence_ref"]]))
    lesson_event = {"id": identity, "session_id": draft["session_id"], "plan_id": plan["id"], "lesson_id": lesson["id"],
                    "occurred_at": draft["occurred_at"], "status": review["status"], "actual_minutes": delta_minutes,
                    "completed_activity_ids": [spec["activity_id"]] if review["activity_completed"] else [],
                    "evidence_refs": all_refs, "activity_evidence": {spec["activity_id"]: refs},
                    "resume_activity_id": review["resume_activity_id"], "source_draft_id": draft["id"],
                    "source_draft_sha256": digest, "review_sha256": review_hash,
                    "media_review": {"reviewer": review["reviewer"], "rationale": review["rationale"], "evidence_ref": review["evidence_ref"],
                                     "original_draft_ref": review["draft_evidence_ref"], "media_id": spec["media_id"], "score_created": False,
                                     "export_revision": draft["export_revision"], "cumulative_actual_minutes": review["cumulative_actual_minutes"],
                                     "initial_response_sha256": initial_hashes, "answer_attempt_count": len(attempts),
                                     "answer_attempts_sha256": digest_json(attempts), "prior_attempt_count": prior_attempt_count,
                                     "prior_attempts_sha256": prior_attempts_sha256, "started_at": draft["started_at"],
                                     "occurred_at": draft["occurred_at"], "reviewed_at": review["reviewed_at"],
                                     "plan_definition_sha256": plan["definition_sha256"], "lesson_spec_sha256": draft["lesson_spec_sha256"]}}
    if binding is not None:
        lesson_event["material_bindings"] = [copy.deepcopy(binding)]
    candidate = copy.deepcopy(state)
    candidate.setdefault("lesson_events", []).append(lesson_event)
    errors = engine.validate(candidate) + validate_reviews(candidate)
    if errors:
        raise ValueError("reviewed event violates the curriculum: " + "; ".join(errors))
    event = {"event_id": "event-" + identity, "learner_id": state["learner_id"], "protocol_version": state["protocol_version"],
             "kind": "checkpoint_delta", "occurred_at": draft["occurred_at"], "base_revision": state["revision"],
             "base_checkpoint_sha256": hashlib.sha256(checkpoint_bytes).hexdigest(), "actor": review["reviewer"],
             "append": {"lesson_events": [lesson_event]}, "set_fields": {}}
    return {"status": "ready_for_archive_validation", "event": event, "cloud_write_performed": False}


PLAYER_HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src data: blob: https:; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>@@TITLE@@ · English Learning Studio</title>
<style>
:root{font-family:Inter,ui-sans-serif,system-ui,'Microsoft YaHei',sans-serif;color:#e7eef9;background:#080e1c;line-height:1.65;color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 10% 0%,#123b4a80,transparent 45%),radial-gradient(ellipse at 90% 30%,#32226066,transparent 48%);min-height:100vh}main{width:min(1180px,94%);margin:0 auto;padding:40px 0 50px}.eyebrow{color:#66eadb;font-size:.75rem;letter-spacing:.23em;text-transform:uppercase}h1{font-size:clamp(1.65rem,4vw,2.8rem);line-height:1.2;letter-spacing:-.03em;margin:12px 0}p{margin:.5em 0}.muted{color:#a0b1c9;font-size:.9rem}.layout{display:grid;grid-template-columns:minmax(0,2fr) minmax(270px,1fr);gap:20px;margin-top:26px}.panel{background:linear-gradient(135deg,#142237cc,#111b2ccc);border:1px solid #2b3c56;border-radius:20px;padding:20px;box-shadow:0 16px 48px #0002}video{width:100%;aspect-ratio:16/9;display:block;border-radius:13px;background:#030711}.row{display:flex;flex-wrap:wrap;gap:9px;margin:14px 0}button,a.button{font:inherit;font-size:.85rem;cursor:pointer;border:1px solid #38516d;border-radius:10px;padding:9px 13px;background:#1c2e47;color:#e9f2ff}button:hover{border-color:#6de9db}button.primary{background:#76e9d7;color:#10251f;border-color:#76e9d7;font-weight:700}button:focus-visible,textarea:focus-visible,summary:focus-visible{outline:3px solid #8eb8ff;outline-offset:3px}button:disabled{opacity:.5;cursor:default}h2{font-size:1.05rem;margin:0 0 12px}h3{font-size:.95rem;margin:14px 0 7px}.badge{font-size:.75rem;border-radius:20px;border:1px solid #3b506b;padding:4px 9px;color:#aac3e4}.cue{padding:13px 0;border-bottom:1px solid #2b3c56}.cue:last-child{border-bottom:0}.cue p{font-size:.85rem;color:#a9bdd7}.cue button{width:100%;text-align:left;background:transparent}textarea{width:100%;min-height:110px;resize:vertical;font:inherit;font-size:.95rem;padding:12px;border-radius:10px;border:1px solid #40617d;background:#080f20;color:#f1f7ff}#question{margin-top:18px;border-color:#64e5ce66}#question[hidden]{display:none}.notice{font-size:.83rem;color:#bccbe0;padding:12px;border-radius:10px;background:#081425;margin-top:16px}details{padding:11px 0;border-bottom:1px solid #2b3c56}summary{cursor:pointer}#transcript p{padding:7px 0;border-bottom:1px solid #26374e;font-size:.87rem}progress{width:100%;height:7px;accent-color:#76e9d7}footer{margin-top:25px;font-size:.8rem;color:#8b9eb9}#error{color:#ffcf91}#status{min-height:1.5em;color:#80e4d4}.meter{display:flex;align-items:baseline;gap:7px}.meter strong{font-size:2rem}.meter span{font-size:.8rem;color:#aabbd2}@media(max-width:800px){.layout{grid-template-columns:1fr}main{padding-top:26px}.panel{padding:15px}}@media(prefers-reduced-motion:no-preference){.panel{animation:enter .55s ease both}@keyframes enter{from{opacity:.3;transform:translateY(8px)}to{opacity:1;transform:none}}}@media print{body{background:#fff;color:#111}.panel{background:#fff;box-shadow:none;color:#111}video,button{display:none}.layout{display:block}details{display:block}}
</style></head><body><main>
<header><div class="eyebrow">English Learning Studio / Video lesson</div><h1>@@TITLE@@</h1><p>@@OBJECTIVE@@</p><div class="row"><span class="badge" id="binding"></span><span class="badge" id="audio-state"></span><span class="badge">教学练习 · 不属于正式测评</span></div></header>
<div class="layout"><section><div class="panel"><video id="player" controls playsinline preload="metadata"><source src="@@LOCATION@@" type="@@TYPE@@">当前环境不能播放视频，请使用下方替代材料。</video>
<div class="row"><button id="caption-toggle">开启英文字幕</button><button id="restart">从头播放</button><button id="download-video">下载视频</button></div><p id="error" role="alert" hidden></p><p class="muted" id="narration"></p><p class="muted">每段结束后暂停回忆；需要时重播。字幕和文字稿属于学习支架，记录会保留使用情况。</p>
<div id="question" class="panel" hidden><h2 id="question-title"></h2><p id="prompt"></p><label for="answer" class="muted">先用自己的话回答；不会的内容可以写“不确定”。</label><textarea id="answer"></textarea><div class="row"><button class="primary" id="save-answer">保留回答并继续</button><button id="skip-answer">暂不回答</button></div></div>
<details id="transcript-detail"><summary>查看英文文字稿（会记录为已使用支架）</summary><div id="transcript"></div></details><details><summary>来源、许可与可用性</summary><p class="muted" id="source-info"></p><p class="muted" id="integrity"></p></details>
<details id="fallback-detail"><summary id="fallback-title">替代材料</summary><p id="fallback-text"></p><p class="muted">替代活动保持同一课程与课节编号；无声音的活动不计为听力证据。</p></details></div></section>
<aside><div class="panel"><h2>本课视频路径</h2><div id="segments"></div><div class="notice">播放过、答过题与掌握能力分别记录。播放器不能确认你是否专注观看，也不会自动更新学习档案。</div></div><div class="panel" style="margin-top:18px"><h2>待教师复核的学习记录</h2><div class="meter"><strong id="answered">0</strong><span id="question-total"></span></div><progress id="response-progress" value="0" max="1"></progress><p class="muted" id="playback">累计播放：0 秒</p><div class="row"><button class="primary" id="export">下载本次学习记录</button></div><p id="status" role="status" aria-live="polite"></p><p class="muted">下载后交回原学习窗口。教师核对答案、音频条件和当前课程，再写入同一份档案。当前页面没有云盘写入权限。</p></div></aside></div>
<footer>局部材料可更新，课程目录与课节编号保持固定。关闭页面前下载记录；本页不自动持久保存个人回答。</footer>
<script id="lesson-data" type="application/json">@@DATA@@</script>
<script>
'use strict';
const lesson=JSON.parse(document.getElementById('lesson-data').textContent), $=id=>document.getElementById(id), video=$('player');
const makeId=()=>globalThis.crypto&&crypto.randomUUID?crypto.randomUUID():Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
const sessionId='media-session-'+makeId(), startedAt=new Date().toISOString();
const answers={},answerAttempts=[],skipped=new Set(),triggered=new Set(),playbackLog=[];let active=null,captionUsed=false,transcriptUsed=false,watched=0,lastMedia=0,lastWall=0,ended=false,sourceError=false,lastExport=null,lastExportSignature='',exportRevision=0;
const shortTime=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');
$('binding').textContent=lesson.plan_id+' / '+lesson.lesson_id;
$('audio-state').textContent=lesson.source.has_audio?'有音轨 · '+lesson.source.narration:'无音轨 · 仅视觉教学';
$('narration').textContent=lesson.source.narration;
$('question-total').textContent='/ '+lesson.questions.length+' 项已填写';
$('source-info').textContent=lesson.source.rights.attribution+' · 使用依据：'+lesson.source.rights.basis+' · 来源检查：'+lesson.source.access.status+(lesson.source.access.checked_at?' / '+lesson.source.access.checked_at:'');
$('integrity').textContent=lesson.render_verification.local_bytes_sha256_verified?'本地视频字节已核验 SHA-256：'+lesson.source.sha256:'外部视频由浏览器加载；本工具未抓取或核验外部内容字节。';
$('fallback-title').textContent='替代材料：'+lesson.fallback.title;
$('fallback-text').textContent=lesson.fallback.instructions;
const track=document.createElement('track');track.kind='subtitles';track.label='English';track.srclang='en';track.src=URL.createObjectURL(new Blob([lesson.vtt],{type:'text/vtt'}));video.append(track);
video.textTracks.addEventListener('change',()=>{if(Array.from(video.textTracks).some(t=>t.mode==='showing'))captionUsed=true;});
for(const cue of lesson.captions){const p=document.createElement('p');p.textContent=shortTime(cue.start)+'  '+cue.text;$('transcript').append(p);}
function showQuestion(segment){video.pause();active=segment;triggered.add(segment.id);$('question-title').textContent=segment.title+' · 回忆检查';$('prompt').textContent=lesson.questions.find(q=>q.id===segment.question_id).prompt;$('answer').value=answers[segment.question_id]?.response||'';$('question').hidden=false;$('answer').focus();}
for(const segment of lesson.segments){const div=document.createElement('div');div.className='cue';const b=document.createElement('button');b.textContent=shortTime(segment.start)+' — '+shortTime(segment.end)+'  '+segment.title;b.addEventListener('click',()=>{active=null;$('question').hidden=true;triggered.delete(segment.id);video.currentTime=segment.start;video.play().catch(()=>{});});div.append(b);const p=document.createElement('p');p.textContent=lesson.questions.find(q=>q.id===segment.question_id).prompt;div.append(p);$('segments').append(div);}
function update(){const n=Object.keys(answers).length;$('answered').textContent=n;$('response-progress').max=lesson.questions.length;$('response-progress').value=n;$('playback').textContent='累计播放：'+Math.round(watched)+' 秒（播放器观测，不等于有效学习时长）';}
function resume(){active=null;$('question').hidden=true;if(video.currentTime<video.duration-.1)video.play().catch(()=>{});}
$('save-answer').addEventListener('click',()=>{if(!active||!$('answer').value.trim()){$('status').textContent='请先填写回答，或选择暂不回答。';return;}const response={question_id:active.question_id,response:$('answer').value,recorded_at:new Date().toISOString()};answerAttempts.push({...response});if(!answers[active.question_id])answers[active.question_id]={...response};skipped.delete(active.question_id);update();resume();});
$('skip-answer').addEventListener('click',()=>{if(active)skipped.add(active.question_id);resume();});
video.addEventListener('play',()=>{lastMedia=video.currentTime;lastWall=performance.now();playbackLog.push({kind:'play',at:new Date().toISOString(),position_seconds:video.currentTime});});
video.addEventListener('pause',()=>playbackLog.push({kind:'pause',at:new Date().toISOString(),position_seconds:video.currentTime}));
video.addEventListener('seeking',()=>{lastMedia=video.currentTime;lastWall=performance.now();playbackLog.push({kind:'seek',at:new Date().toISOString(),position_seconds:video.currentTime});});
video.addEventListener('timeupdate',()=>{const now=performance.now(),delta=video.currentTime-lastMedia,wall=(now-lastWall)/1000;if(!video.paused&&!video.seeking&&delta>0&&delta<=Math.max(1,wall*video.playbackRate+0.3)){watched+=Math.min(wall,delta/Math.max(video.playbackRate,.25));}lastMedia=video.currentTime;lastWall=now;update();if(!active){const cue=lesson.segments.find(s=>video.currentTime>=s.end-.12&&!triggered.has(s.id));if(cue)showQuestion(cue);}});
video.addEventListener('ended',()=>{ended=true;playbackLog.push({kind:'ended',at:new Date().toISOString()});const cue=lesson.segments.find(s=>!triggered.has(s.id));if(cue)showQuestion(cue);});
video.addEventListener('error',()=>{sourceError=true;$('error').hidden=false;$('error').textContent='视频暂不可用。请使用替代材料并将此情况交给教师；课程不会自动变成已完成。';$('fallback-detail').open=true;});
video.querySelector('source').addEventListener('error',()=>video.dispatchEvent(new Event('error')));
$('caption-toggle').addEventListener('click',()=>{if(!video.textTracks.length)return;const t=video.textTracks[0];t.mode=t.mode==='showing'?'hidden':'showing';if(t.mode==='showing')captionUsed=true;$('caption-toggle').textContent=t.mode==='showing'?'关闭英文字幕':'开启英文字幕';});
$('transcript-detail').addEventListener('toggle',()=>{if($('transcript-detail').open)transcriptUsed=true;});
$('restart').addEventListener('click',()=>{active=null;triggered.clear();$('question').hidden=true;video.currentTime=0;video.play().catch(()=>{});});
function download(blob,name){const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$('download-video').addEventListener('click',()=>{const a=document.createElement('a');a.href=video.querySelector('source').src;a.download=lesson.media_id+(lesson.source.media_type==='video/webm'?'.webm':'.mp4');a.rel='noopener';a.target='_blank';a.click();});
$('export').addEventListener('click',()=>{video.pause();const draft={schema:'english-media-learning-draft/1',session_id:sessionId,kind:'media_learning_draft',plan_id:lesson.plan_id,lesson_id:lesson.lesson_id,activity_id:lesson.activity_id,media_id:lesson.media_id,lesson_spec_sha256:lesson.lesson_spec_sha256,started_at:startedAt,status:'partial',review_status:'pending_teacher_review',cloud_sync_status:'not_attempted',source:{sha256:lesson.source.sha256||null,kind:lesson.source.kind,location:lesson.source.location,local_bytes_sha256_verified:lesson.render_verification.local_bytes_sha256_verified,has_audio_declared:lesson.source.has_audio,playback_error:sourceError},observations:{playback_seconds:Math.round(watched*10)/10,playback_ended:ended,caption_used:captionUsed,transcript_used:transcriptUsed,position_seconds:video.currentTime,playback_log:playbackLog.slice(-200)},responses:Object.values(answers),answer_attempts:answerAttempts,pending_response:active&&$('answer').value.trim()?{question_id:active.question_id,response:$('answer').value}:null,skipped_question_ids:Array.from(skipped),unanswered_question_ids:lesson.questions.filter(q=>!answers[q.id]).map(q=>q.id),completed_activity_ids:[],evidence_refs:[],resume_activity_id:lesson.activity_id,assessment_score:null,mastery_update:null};if(lesson.plan_definition_sha256)draft.plan_definition_sha256=lesson.plan_definition_sha256;const signature=JSON.stringify(draft);if(signature!==lastExportSignature){exportRevision++;lastExport={...draft,id:sessionId+'-r'+exportRevision,export_revision:exportRevision,previous_draft_id:lastExport?.id||null,occurred_at:new Date().toISOString()};lastExportSignature=signature;}download(new Blob([JSON.stringify(lastExport,null,2)+'\n'],{type:'application/json'}),lastExport.id+'.json');$('status').textContent='已生成第 '+exportRevision+' 版待复核记录。下载成功后交回原学习窗口；尚未写入云盘。';});
</script></main></body></html>'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "render"):
        p = sub.add_parser(name)
        p.add_argument("--lesson", required=True, type=Path)
        if name == "render":
            p.add_argument("--media-root", type=Path)
            p.add_argument("--out", required=True, type=Path)
    review_parser = sub.add_parser("review-draft")
    for name in ("checkpoint", "lesson", "draft", "review", "out"):
        review_parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.lesson.read_text(encoding="utf-8"))
        errors = validate(spec)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False))
            return 2
        if args.command == "review-draft":
            result = review_draft(args.checkpoint.read_bytes(), spec, args.draft.read_bytes(), json.loads(args.review.read_text(encoding="utf-8")))
            if result["event"] is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                with args.out.open("x", encoding="utf-8", newline="\n") as handle:
                    json.dump(result["event"], handle, ensure_ascii=False, indent=2)
                    handle.write("\n")
            print(json.dumps({k: v for k, v in result.items() if k != "event"}, ensure_ascii=False))
        elif args.command == "validate":
            print(json.dumps({"valid": True, "schema": SCHEMA, "source_bytes_checked": False}))
        else:
            output = render(spec, args.media_root or args.lesson.parent)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(output)
            print(json.dumps({"created": str(args.out), "media_id": spec["media_id"], "cloud_sync": "not_attempted"}))
        return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

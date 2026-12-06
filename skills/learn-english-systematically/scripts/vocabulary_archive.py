#!/usr/bin/env python3
"""Prepare a vocabulary archive update from the original local input files.

Snapshot envelopes, revision numbers, byte hashes and archive recovery are
handled by the existing engines. No cloud service is contacted or modified.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
from uuid import NAMESPACE_URL, uuid5

import education_platform
import learning_archive
import learning_engine
import vocabulary_assessment


SCHEMA = "vocabulary-archive-receipt/1"
OUTPUT_NAMES = {"event.json", "checkpoint.json", "score.json"}
QUEUE_SCHEMA = "vocabulary-queue-plan/1"
QUEUE_OUTPUT_NAMES = {"candidate_manifest.json", "sync_request.json"}


def current_time():
    return datetime.now(timezone.utc).isoformat()


def _encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _file_info(path):
    raw = Path(path).read_bytes()
    return {"sha256": learning_archive.raw_hash(raw), "bytes": len(raw)}


def _write_staged_bytes(destination, content):
    """Create exact bytes inside the private, not-yet-published result directory.

    The shared text writer uses the host newline convention on Windows. These
    files are byte-hash-bound before publication, so no text translation is
    permitted. Exclusive creation and no-follow parent checks still protect
    existing files; the enclosing directory is published only after validation.
    """
    if not isinstance(content, bytes):
        raise TypeError("Staged archive content must be bytes")
    if os.name == "nt":
        path = Path(destination).absolute()
        for part in (*path.parents, path):
            if part.exists() or part.is_symlink():
                if part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError("Output path contains a Windows reparse point")
        handle = path.open("xb")
    else:
        parent, name = learning_engine.output_parent(destination)
        try:
            descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                 0o600, dir_fd=parent)
        finally:
            os.close(parent)
        handle = os.fdopen(descriptor, "wb")
    with handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def session_append(state, session, bank, *, captured_at):
    """Return the next immutable snapshot, or no update for an identical one.

    ``captured_at`` is supplied by the clock at the CLI boundary; tests may use
    an explicit test clock. It is never inferred from planned learning minutes.
    All input objects are left unchanged.
    """
    errors = learning_engine.validate(state)
    if errors:
        raise ValueError("Invalid checkpoint: " + "; ".join(errors))
    if session.get("learner_id") != state.get("learner_id"):
        raise ValueError("Vocabulary session belongs to another learner")
    vocabulary_assessment.validate_session(session, bank)
    education_platform._time(captured_at)
    session_id = session["session_id"]
    chains = state.get("vocabulary_sessions", [])
    for record in chains:
        if record.get("payload", {}).get("session_id") == session_id and record.get("session_id") != session_id:
            raise ValueError("Existing vocabulary snapshot uses a different session identity")
    chain = sorted((r for r in chains if r["session_id"] == session_id), key=lambda r: r["revision"])
    if chain and chain[-1]["payload"] == session:
        return {}, chain[-1]["revision"]
    revision = len(chain)
    row = education_platform.snapshot(session, session_id=session_id, revision=revision, occurred_at=captured_at)
    appends = {"vocabulary_sessions": [row]}
    # The installed NGSL bank is already available by its pinned content hash.
    # Other instruments must remain recoverable from the private archive.
    bank_hash = vocabulary_assessment.digest(bank)
    bundled_hash = vocabulary_assessment.digest(vocabulary_assessment.load_bank())
    preserved = [r for r in state.get("vocabulary_banks", []) if r.get("bank_sha256") == bank_hash]
    if bank_hash != bundled_hash and not preserved:
        appends["vocabulary_banks"] = [{
            "id": "vocabulary-bank-" + bank_hash,
            "learner_id": state["learner_id"],
            "bank_sha256": bank_hash,
            "occurred_at": captured_at,
            "payload": copy.deepcopy(bank),
        }]
    return appends, revision


def _reuse_existing(output, sources, *, schema=SCHEMA, allowed_names=OUTPUT_NAMES):
    if output.is_symlink() or not output.is_dir():
        raise ValueError("Output must be a new directory or an unchanged prior result")
    receipt, _ = learning_archive.read_object(output / "receipt.json")
    if receipt.get("schema") != schema or receipt.get("sources") != sources:
        raise ValueError("Output belongs to different inputs; choose a new directory")
    files = receipt.get("files")
    if not isinstance(files, dict) or set(files) - allowed_names:
        raise ValueError("Existing result has an invalid file inventory")
    expected = {"receipt.json", *files}
    if {p.name for p in output.iterdir()} != expected:
        raise ValueError("Existing result directory has changed; preserve it and choose a new one")
    for name, metadata in files.items():
        path = output / name
        if path.is_symlink() or not path.is_file() or _file_info(path) != metadata:
            raise ValueError("Existing result failed byte verification: " + name)
    return {**receipt, "output_directory": str(output), "reused": True}


def prepare_archive(manifest_path, state_path, session_path, output_directory, *, bank_path=None, report=False):
    """Validate originals and atomically create one ready-to-upload directory.

    The manifest is required so the new checkpoint retains the real publication
    baseline. A receipt here verifies local preparation only. The configured
    publisher and actual provider readback still control cloud publication.
    """
    manifest_path, state_path, session_path = map(Path, (manifest_path, state_path, session_path))
    output = Path(output_directory).absolute()
    state, state_raw = learning_archive.read_object(state_path)
    session, session_raw = learning_archive.read_object(session_path)
    manifest, manifest_raw = learning_archive.read_object(manifest_path)
    if bank_path is None:
        bank = vocabulary_assessment.load_bank_for_session(session, state.get("vocabulary_banks", []))
    else:
        bank, _ = learning_archive.read_object(bank_path)
    # Validate inputs before allowing a cached result to satisfy this command.
    vocabulary_assessment.validate_session(session, bank)
    if not state.get("learner_id") or state["learner_id"] != session.get("learner_id"):
        raise ValueError("Vocabulary session belongs to another learner")
    sources = {
        "manifest_sha256": learning_archive.raw_hash(manifest_raw),
        "checkpoint_sha256": learning_archive.raw_hash(state_raw),
        "session_sha256": learning_archive.raw_hash(session_raw),
        "bank_sha256": vocabulary_assessment.digest(bank),
        "report_requested": bool(report),
    }
    if output.exists() or output.is_symlink():
        return _reuse_existing(output, sources)
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".vocabulary-archive-", dir=output.parent))
    try:
        events_dir = staging / "events"
        events_dir.mkdir()
        baseline = learning_archive.inspect_archive(manifest_path, state_path, events_dir, state["learner_id"])
        # inspect_archive checks the exact manifest/checkpoint byte binding and
        # all existing snapshot chains, including an unchanged-session request.
        if baseline["blockers"]:
            raise ValueError("; ".join(baseline["blockers"]))
        appends, snapshot_revision = session_append(state, session, bank, captured_at=current_time())
        files = {}
        changed = bool(appends)
        event_identity = None
        if changed:
            occurred_at = appends["vocabulary_sessions"][0]["occurred_at"]
            event = education_platform.make_delta(
                state, sources["checkpoint_sha256"], appends=appends, occurred_at=occurred_at)
            event_identity = event["event_id"]
            _write_staged_bytes(events_dir / "event.json", _encoded(event))
            bundle = learning_archive.inspect_archive(manifest_path, state_path, events_dir, state["learner_id"])
            checkpoint, recovery = learning_archive.restore_archive(bundle)
            if not recovery["changed"] or recovery["applied_event_ids"] != [event_identity]:
                raise ValueError("Archive recovery did not apply exactly the prepared event")
            # Move the already verified event bytes; never reserialize a source.
            os.rename(events_dir / "event.json", staging / "event.json")
            _write_staged_bytes(staging / "checkpoint.json", _encoded(checkpoint))
            files = {name: _file_info(staging / name) for name in ("event.json", "checkpoint.json")}
        else:
            checkpoint = state
        events_dir.rmdir()
        if report:
            score = vocabulary_assessment.score_session(session, bank)
            _write_staged_bytes(staging / "score.json", _encoded(score))
            files["score.json"] = _file_info(staging / "score.json")
        receipt = {
            "schema": SCHEMA,
            "changed": changed,
            "status": "pending_cloud_upload" if changed else "already_in_checkpoint",
            "cloud_write_performed": False,
            "learner_id": state["learner_id"],
            "session_id": session["session_id"],
            "snapshot_revision": snapshot_revision,
            "base_revision": state["revision"],
            "checkpoint_revision": checkpoint["revision"],
            "event_id": event_identity,
            "planned": len(session["planned_item_ids"]),
            "responded": len(session["responses"]),
            "sources": sources,
            "files": files,
        }
        _write_staged_bytes(staging / "receipt.json", _encoded(receipt))
        if output.exists() or output.is_symlink():
            raise ValueError("Output appeared during preparation; choose a new directory")
        os.rename(staging, output)
        return {**receipt, "output_directory": str(output), "reused": False}
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def _uploaded(observations, role, *, expected_hash, parent_id):
    value = observations.get(role)
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"file_id", "parent_id", "readback_sha256"}:
        raise ValueError(role + " upload observation needs file_id, parent_id and readback_sha256")
    if not isinstance(value["file_id"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{3,200}", value["file_id"]):
        raise ValueError(role + " requires an actual uploaded file ID")
    if value["parent_id"] != parent_id:
        raise ValueError(role + " upload observation points outside its configured folder")
    if value["readback_sha256"] != expected_hash:
        raise ValueError(role + " supplied readback hash differs from the prepared original bytes")
    return value


def queue_plan(prepared_directory, manifest_path, config_path, observations_path, output_directory, *, candidate_path=None):
    """Prepare the existing publisher's candidate, then its request.

    Upload observations are supplied by the host after actual upload/readback.
    This function only checks their consistency with local bytes; it does not
    authenticate provider observations or claim a successful cloud operation.
    A second invocation supplies the original candidate file and its upload
    observation, so the candidate's timestamp and bytes never drift.
    """
    prepared = Path(prepared_directory).absolute()
    output = Path(output_directory).absolute()
    original, original_raw = learning_archive.read_object(prepared / "receipt.json")
    _reuse_existing(prepared, original.get("sources"))
    manifest, manifest_raw = learning_archive.read_object(manifest_path)
    config, config_raw = learning_archive.read_object(config_path)
    uploaded, uploaded_raw = learning_archive.read_object(observations_path)
    if uploaded.get("schema") != "vocabulary-upload-observations/1" or set(uploaded) != {"schema", "files"}:
        raise ValueError("Upload observations need schema vocabulary-upload-observations/1 and files")
    observations = uploaded["files"]
    if not isinstance(observations, dict) or set(observations) - {"event", "checkpoint", "candidate_manifest"}:
        raise ValueError("Unsupported upload observation role")
    manifest_hash = learning_archive.raw_hash(manifest_raw)
    if manifest_hash != original["sources"]["manifest_sha256"]:
        raise ValueError("Manifest has advanced or changed; reconcile against its current checkpoint")
    if (config.get("learner_id") != original.get("learner_id") or
            manifest.get("learner_id") != original.get("learner_id")):
        raise ValueError("Queue configuration belongs to another learner")
    for field in ("protocol_version", "schema_version"):
        if config.get(field) != manifest.get(field):
            raise ValueError("Queue configuration " + field + " differs from the original manifest")
    if config.get("config_version") != "1":
        raise ValueError("Unsupported sync configuration version")
    if config.get("write_transport") != "driveapp_single_writer":
        raise ValueError("Unsupported configured publisher transport")
    if config.get("publisher_mode") not in {"apps_script", "direct_api"}:
        raise ValueError("Unsupported configured publisher mode")
    configuration_ids = []
    for field in ("hub_folder_id", "manifest_file_id", "checkpoints_folder_id", "events_folder_id",
                  "inbox_folder_id", "receipts_folder_id", "journal_folder_id"):
        if not isinstance(config.get(field), str) or not re.fullmatch(r"[A-Za-z0-9_-]{3,200}", config[field]):
            raise ValueError("Sync configuration needs " + field)
        configuration_ids.append(config[field])
    if len(set(configuration_ids)) != len(configuration_ids):
        raise ValueError("Configured publisher file and folder IDs must be distinct")
    for field, key in (("hub_folder_id", "hub"), ("checkpoints_folder_id", "checkpoints"), ("events_folder_id", "events")):
        if manifest.get("folders", {}).get(key) != config[field]:
            raise ValueError("Sync configuration does not match manifest folder " + key)
    if type(config.get("enabled")) is not bool:
        raise ValueError("Sync configuration enabled must be Boolean")
    candidate = None
    candidate_raw = None
    if candidate_path is not None:
        candidate, candidate_raw = learning_archive.read_object(candidate_path)
    sources = {
        "prepared_receipt_sha256": learning_archive.raw_hash(original_raw),
        "manifest_sha256": manifest_hash,
        "config_sha256": learning_archive.raw_hash(config_raw),
        "upload_observations_sha256": learning_archive.raw_hash(uploaded_raw),
        "candidate_sha256": learning_archive.raw_hash(candidate_raw) if candidate_raw is not None else None,
    }
    if output.exists() or output.is_symlink():
        return _reuse_existing(output, sources, schema=QUEUE_SCHEMA, allowed_names=QUEUE_OUTPUT_NAMES)
    receipt = {"schema": QUEUE_SCHEMA, "cloud_write_performed": False, "provider_readback_performed": False,
               "observations_source": "caller_supplied", "learner_id": original["learner_id"],
               "base_revision": original["base_revision"], "sources": sources, "files": {}, "uploads": {}}
    payloads = {}
    if not config["enabled"]:
        receipt.update(status="pending_sync", reason="configured_publisher_disabled")
    elif config.get("publisher_mode") != "apps_script":
        receipt.update(status="pending_sync", reason="queue_requires_configured_apps_script_publisher")
    elif not original.get("changed"):
        receipt.update(status="already_in_checkpoint", reason="no_new_event_to_publish")
    else:
        event, event_raw = learning_archive.read_object(prepared / "event.json")
        checkpoint, _ = learning_archive.read_object(prepared / "checkpoint.json")
        if any(metadata["bytes"] > 1000000 for name, metadata in original["files"].items()
               if name in {"event.json", "checkpoint.json"}):
            raise ValueError("Prepared archive exceeds the existing publisher's 1,000,000-byte file limit; preserve all evidence")
        if (event.get("event_id") != original.get("event_id") or event.get("base_revision") != manifest.get("revision") or
                event.get("base_checkpoint_sha256") != original["sources"]["checkpoint_sha256"]):
            raise ValueError("Prepared event no longer matches its baseline receipt")
        errors = learning_engine.validate(checkpoint)
        if errors:
            raise ValueError("Invalid prepared checkpoint: " + "; ".join(errors))
        history = [row for row in checkpoint.get("event_history", []) if row.get("event_id") == event["event_id"]]
        if len(history) != 1 or history[0].get("event") != event:
            raise ValueError("Prepared event differs from its preserved checkpoint history")
        event_upload = _uploaded(observations, "event", expected_hash=learning_archive.raw_hash(event_raw),
                                 parent_id=config["events_folder_id"])
        checkpoint_upload = _uploaded(observations, "checkpoint", expected_hash=original["files"]["checkpoint.json"]["sha256"],
                                      parent_id=config["checkpoints_folder_id"])
        missing = [role for role, value in (("event", event_upload), ("checkpoint", checkpoint_upload)) if value is None]
        if missing:
            if candidate is not None or "candidate_manifest" in observations:
                raise ValueError("Candidate requires both immutable event and checkpoint upload observations first")
            receipt.update(status="awaiting_uploaded_files", awaiting=missing)
        else:
            used_ids = [event_upload["file_id"], checkpoint_upload["file_id"]]
            forbidden = {config["manifest_file_id"], manifest["current_checkpoint"]["file_id"]}
            if len(set(used_ids)) != len(used_ids) or set(used_ids) & forbidden:
                raise ValueError("New immutable event and checkpoint require separate new file IDs")
            expected = learning_archive.publish_manifest(manifest, prepared / "checkpoint.json",
                file_id=checkpoint_upload["file_id"], observed_manifest_sha256=manifest_hash)
            if candidate is None:
                if "candidate_manifest" in observations:
                    raise ValueError("Supply the original candidate file used for that upload observation")
                candidate = expected
                candidate_raw = _encoded(candidate)
            else:
                education_platform._time(candidate.get("written_at"))
                expected["written_at"] = candidate.get("written_at")
                if candidate != expected:
                    raise ValueError("Candidate file does not preserve the prepared publication plan")
            candidate_hash = learning_archive.raw_hash(candidate_raw)
            request_id = str(uuid5(NAMESPACE_URL, "english-vocabulary:" + manifest_hash + ":" + event["event_id"] +
                                  ":" + event_upload["file_id"] + ":" + checkpoint_upload["file_id"] + ":" + candidate_hash))
            receipt["request_id"] = request_id
            candidate_upload = _uploaded(observations, "candidate_manifest", expected_hash=candidate_hash,
                                         parent_id=config["inbox_folder_id"])
            if candidate_upload is None:
                payloads["candidate_manifest.json"] = candidate_raw
                receipt.update(status="awaiting_candidate_upload", awaiting=["candidate_manifest"])
                receipt["uploads"]["candidate_manifest"] = {"source_file": "candidate_manifest.json",
                    "target_name": "manifest-candidate-" + request_id + ".json", "parent_id": config["inbox_folder_id"]}
            else:
                if candidate_upload["file_id"] in forbidden | set(used_ids):
                    raise ValueError("Candidate manifest requires its own new inbox file ID")
                request = {"request_schema": "english-sync-request/1", "request_id": request_id,
                    "learner_id": original["learner_id"], "manifest_file_id": config["manifest_file_id"],
                    "base_revision": manifest["revision"], "expected_manifest_sha256": manifest_hash,
                    "base_checkpoint": {"file_id": manifest["current_checkpoint"]["file_id"],
                                        "file_sha256": manifest["current_checkpoint"]["file_sha256"]},
                    "candidate_manifest": {"file_id": candidate_upload["file_id"], "file_sha256": candidate_hash},
                    "events": [{"event_id": event["event_id"], "file_id": event_upload["file_id"],
                                "file_sha256": learning_archive.raw_hash(event_raw)}]}
                payloads["sync_request.json"] = _encoded(request)
                receipt.update(status="pending_request_upload", awaiting=["sync_request", "matching_publisher_receipt"])
                receipt["uploads"]["sync_request"] = {"source_file": "sync_request.json",
                    "target_name": "sync-request-" + request_id + ".json", "parent_id": config["inbox_folder_id"]}
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".vocabulary-queue-", dir=output.parent))
    try:
        for name, raw in payloads.items():
            _write_staged_bytes(staging / name, raw)
            receipt["files"][name] = _file_info(staging / name)
        _write_staged_bytes(staging / "receipt.json", _encoded(receipt))
        if output.exists() or output.is_symlink():
            raise ValueError("Output appeared during preparation; choose a new directory")
        os.rename(staging, output)
        return {**receipt, "output_directory": str(output), "reused": False}
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("prepare", help="create an immutable local event and checkpoint")
    command.add_argument("--manifest", type=Path, required=True, help="original current manifest bytes")
    command.add_argument("--state", type=Path, required=True, help="checkpoint referenced by that manifest")
    command.add_argument("--session", type=Path, required=True, help="original vocabulary session, not a hand-built snapshot")
    command.add_argument("--bank", type=Path, help="exact frozen bank when not bundled or already archived")
    command.add_argument("--out-dir", type=Path, required=True, help="new result directory; identical retries reuse verified files")
    command.add_argument("--report", action="store_true", help="also save the full existing score report to score.json")
    command = sub.add_parser("queue-plan", help="prepare a candidate, then a request, from caller-supplied upload observations")
    command.add_argument("--prepared", type=Path, required=True, help="directory returned by prepare")
    command.add_argument("--manifest", type=Path, required=True, help="same original manifest; reject an advanced baseline")
    command.add_argument("--config", type=Path, required=True, help="current private sync-config.json")
    command.add_argument("--uploads", type=Path, required=True, help="vocabulary-upload-observations/1 JSON")
    command.add_argument("--candidate", type=Path, help="original candidate file from the first queue-plan call")
    command.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            result = prepare_archive(args.manifest, args.state, args.session, args.out_dir,
                                     bank_path=args.bank, report=args.report)
        else:
            result = queue_plan(args.prepared, args.manifest, args.config, args.uploads, args.out_dir,
                                candidate_path=args.candidate)
        # Never print the checkpoint, original answers, bank or private report.
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Small, token-in-memory client for Google's official Drive MCP; not a server.

Queue mode never updates an existing archive file. The sole content-update
operation exposed by the CLI is a probe on a fictional file it just created.
No live request is made by importing this module or running its offline tests.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import urllib.error
import urllib.request
import uuid

ENDPOINT = "https://drivemcp.googleapis.com/mcp/v1"
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_FILE = 1_000_000
MAX_RESPONSE = 8_000_000
ID = re.compile(r"[A-Za-z0-9_-]{3,200}\Z")
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,100}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
BLOB_MIMES = {"application/json", "text/plain", "application/octet-stream"}
REQUIRED_TOOLS = {
    "search_files": {"query", "pageToken", "pageSize", "excludeContentSnippets"},
    "get_file_metadata": {"fileId"},
    "download_file_content": {"fileId"},
    "create_file": {"title", "parentId", "textContent", "contentMimeType", "disableConversionToGoogleType"},
    "upload_file_revision": {"fileId", "textContent", "contentMimeType", "etag"},
}


class AdapterError(Exception):
    """Only fixed, non-sensitive error codes cross the CLI boundary."""


def require(test, code):
    if not test:
        raise AdapterError(code)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "duplicate_json_key")
            result[key] = value
        return result

    def nonfinite(_):
        raise AdapterError("nonfinite_json_number")

    def finite_float(text):
        value = float(text)
        require(math.isfinite(value), "nonfinite_json_number")
        return value

    try:
        text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        return json.loads(text, object_pairs_hook=pairs, parse_constant=nonfinite, parse_float=finite_float)
    except (ValueError, UnicodeError, RecursionError):
        raise AdapterError("invalid_utf8_json") from None


def json_bytes(value):
    try:
        return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")
    except (ValueError, UnicodeError, RecursionError):
        raise AdapterError("invalid_json_value") from None


def object_file(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_FILE + 1)
    require(0 < len(raw) <= MAX_FILE, "file_size_limit")
    value = strict_json(raw)
    require(isinstance(value, dict), "json_object_required")
    return value, raw


def write_new(path, raw):
    # Private local copies; never overwrite a checkpoint or a previous result.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)


def file_id(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid_file_id")
    return value


def pointer(value):
    require(isinstance(value, dict), "pointer_required")
    file_id(value.get("file_id"))
    require(isinstance(value.get("file_sha256"), str) and SHA.fullmatch(value["file_sha256"]), "invalid_sha256")
    return {"file_id": value["file_id"], "file_sha256": value["file_sha256"]}


def revision(value):
    require(type(value) is int and 0 <= value <= 2**53 - 1, "invalid_revision")
    return value


def config_file(path):
    value, _ = object_file(path)
    require(value.get("config_version") == "1", "unsupported_config")
    require(value.get("publisher_mode") == "apps_script", "queue_publisher_required")
    require(type(value.get("enabled")) is bool, "enabled_boolean_required")
    require(value.get("protocol_version") == "1.0.1" and value.get("schema_version") == "1.0", "unsupported_archive_protocol")
    require(isinstance(value.get("learner_id"), str) and 0 < len(value["learner_id"]) <= 200, "learner_required")
    fields = ("hub_folder_id", "manifest_file_id", "checkpoints_folder_id", "events_folder_id",
              "inbox_folder_id", "receipts_folder_id", "journal_folder_id")
    ids = [file_id(value.get(key)) for key in fields]
    require(len(set(ids)) == len(ids), "config_ids_must_be_distinct")
    return value


def identity(value, config):
    require(isinstance(value, dict), "json_object_required")
    require(value.get("learner_id") == config["learner_id"] and
            value.get("protocol_version") == config["protocol_version"], "archive_identity_mismatch")


def request_valid(value, config):
    require(isinstance(value, dict), "json_object_required")
    require(value.get("request_schema") == "english-sync-request/1", "unsupported_request_schema")
    require(isinstance(value.get("request_id"), str) and REQUEST_ID.fullmatch(value["request_id"]), "invalid_request_id")
    require(value.get("learner_id") == config["learner_id"] and
            value.get("manifest_file_id") == config["manifest_file_id"], "request_archive_mismatch")
    revision(value.get("base_revision"))
    require(isinstance(value.get("expected_manifest_sha256"), str) and SHA.fullmatch(value["expected_manifest_sha256"]), "invalid_sha256")
    pointer(value.get("base_checkpoint"))
    pointer(value.get("candidate_manifest"))
    require(value["candidate_manifest"]["file_id"] != config["manifest_file_id"], "candidate_must_be_separate")
    events = value.get("events")
    require(isinstance(events, list) and 0 < len(events) <= 64, "new_events_required")
    for event in events:
        pointer(event)
        require(isinstance(event.get("event_id"), str) and 0 < len(event["event_id"]) <= 300, "invalid_event_id")
    require(len({e["event_id"] for e in events}) == len(events) and
            len({e["file_id"] for e in events}) == len(events), "duplicate_request_events")
    return value


def error_code(value):
    # Never echo a provider message: it can contain content, names or credentials.
    text = json.dumps(value, ensure_ascii=True, default=lambda _: "")
    for status, code in (("FAILED_PRECONDITION", "failed_precondition"),
                         ("UNAUTHENTICATED", "authentication_required"),
                         ("PERMISSION_DENIED", "permission_denied"),
                         ("RESOURCE_EXHAUSTED", "quota_exhausted")):
        if re.search(r"\b" + status + r"\b", text):
            return code
    return "mcp_tool_failed"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AdapterError("redirect_refused")


class HttpTransport:
    """Fixed official origin, no redirects, retries, token files or token logging."""
    def __init__(self, token=None):
        require(token is None or (isinstance(token, str) and token and "\n" not in token and "\r" not in token), "invalid_access_token")
        self._token = token
        self.session = None
        self.protocol = None
        self._opener = urllib.request.build_opener(NoRedirect())

    @staticmethod
    def decode_response(response, expected_id):
        mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if mime == "application/json":
            raw = response.read(MAX_RESPONSE + 1)
            require(len(raw) <= MAX_RESPONSE, "response_size_limit")
            value = strict_json(raw)
            require(isinstance(value, dict), "invalid_rpc_response")
            require(not ("method" in value and "id" in value), "host_interaction_required")
            return value
        require(mime == "text/event-stream", "unsupported_response_type")
        data, size = [], 0
        while True:
            line = response.readline(MAX_RESPONSE + 1)
            if not line:
                raise AdapterError("stream_outcome_unknown_reconcile_before_retry")
            size += len(line)
            require(size <= MAX_RESPONSE, "response_size_limit")
            line = line.rstrip(b"\r\n")
            if not line:
                if not data or not any(data):
                    data = []
                    continue
                message = strict_json(b"\n".join(data))
                data = []
                require(isinstance(message, dict), "invalid_rpc_response")
                if "method" in message and "id" in message:
                    # A real MCP host handles human approval. Never auto-approve.
                    raise AdapterError("host_interaction_required")
                if message.get("id") == expected_id and ("result" in message or "error" in message):
                    return message
            elif line.startswith(b"data:"):
                data.append(line[5:].lstrip(b" "))

    def request(self, payload, notification=False):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self._token:
            headers["Authorization"] = "Bearer " + self._token
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.protocol:
            headers["MCP-Protocol-Version"] = self.protocol
        req = urllib.request.Request(ENDPOINT, data=json_bytes(payload), headers=headers, method="POST")
        try:
            with self._opener.open(req, timeout=30) as response:
                session = response.headers.get("Mcp-Session-Id")
                if session is not None:
                    require(0 < len(session) <= 1024 and all(32 <= ord(c) <= 126 for c in session), "invalid_session_header")
                    self.session = session
                if notification:
                    require(response.status == 202, "notification_not_accepted")
                    return None
                return self.decode_response(response, payload["id"])
        except urllib.error.HTTPError as error:
            code = {401: "authentication_required", 403: "permission_denied", 412: "failed_precondition",
                    429: "quota_exhausted"}.get(error.code, "http_error_outcome_unknown")
            error.close()
            raise AdapterError(code) from None
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError):
            raise AdapterError("transport_outcome_unknown_reconcile_before_retry") from None


class McpClient:
    def __init__(self, transport):
        self.transport = transport
        self._counter = 0

    def rpc(self, method, params=None):
        self._counter += 1
        payload = {"jsonrpc": "2.0", "id": self._counter, "method": method}
        if params is not None:
            payload["params"] = params
        value = self.transport.request(payload)
        require(isinstance(value, dict) and value.get("jsonrpc") == "2.0" and value.get("id") == self._counter, "invalid_rpc_response")
        if "error" in value:
            raise AdapterError(error_code(value["error"]))
        require(isinstance(value.get("result"), dict), "rpc_result_required")
        return value["result"]

    def start(self):
        result = self.rpc("initialize", {"protocolVersion": VERSIONS[0], "capabilities": {},
                                         "clientInfo": {"name": "english-drive-capability-client", "version": "1.0.0"}})
        require(result.get("protocolVersion") in VERSIONS, "unsupported_mcp_version")
        self.transport.protocol = result["protocolVersion"]
        self.transport.request({"jsonrpc": "2.0", "method": "notifications/initialized"}, notification=True)

    def discover(self):
        tools, seen, cursor = {}, set(), None
        for _ in range(50):
            page = self.rpc("tools/list", {"cursor": cursor} if cursor else {})
            require(isinstance(page.get("tools"), list), "invalid_tools_list")
            for tool in page["tools"]:
                require(isinstance(tool, dict) and isinstance(tool.get("name"), str), "invalid_tool_schema")
                require(tool["name"] not in tools, "duplicate_tool_name")
                tools[tool["name"]] = tool
            cursor = page.get("nextCursor")
            if not cursor:
                return {name: {"present": name in tools,
                               "required_parameters_visible": sorted(fields & set(tools.get(name, {}).get("inputSchema", {}).get("properties", {}))),
                               "schema_matches": fields <= set(tools.get(name, {}).get("inputSchema", {}).get("properties", {}))}
                        for name, fields in REQUIRED_TOOLS.items()}
            require(isinstance(cursor, str) and cursor not in seen, "invalid_pagination_cursor")
            seen.add(cursor)
        raise AdapterError("tool_pagination_limit")

    def call(self, name, arguments):
        # Deliberately not exposed as an arbitrary CLI tool-call command.
        result = self.rpc("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise AdapterError(error_code(result))
        if isinstance(result.get("structuredContent"), dict):
            return result["structuredContent"]
        texts = [part.get("text") for part in result.get("content", [])
                 if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)]
        require(len(texts) == 1, "structured_tool_result_required")
        value = strict_json(texts[0])
        require(isinstance(value, dict), "structured_tool_result_required")
        return value

    def metadata(self, target):
        target = file_id(target)
        result = self.call("get_file_metadata", {"fileId": target, "excludeContentSnippets": True})
        require(result.get("id") == target and result.get("trashed") is not True, "file_binding_mismatch")
        return result

    def download(self, target):
        result = self.call("download_file_content", {"fileId": file_id(target)})
        require(result.get("id") == target and isinstance(result.get("content"), str), "download_binding_mismatch")
        require(result.get("mimeType") in BLOB_MIMES, "raw_blob_required")
        try:
            raw = base64.b64decode(result["content"], validate=True)
        except (ValueError, binascii.Error):
            raise AdapterError("invalid_base64_content") from None
        require(0 < len(raw) <= MAX_FILE, "file_size_limit")
        return raw

    def snapshot(self, target, folder=None, expected_sha=None):
        before = self.metadata(target)
        require(before.get("mimeType") in BLOB_MIMES, "raw_blob_required")
        require(isinstance(before.get("etag"), str) and before["etag"], "provider_etag_required")
        if folder:
            require(before.get("parentId") == folder, "file_outside_allowed_folder")
        raw = self.download(target)
        after = self.metadata(target)
        require(before["etag"] == after.get("etag") and before.get("parentId") == after.get("parentId"), "file_changed_during_read")
        if expected_sha:
            require(sha256(raw) == expected_sha, "file_sha256_mismatch")
        return {"file_id": target, "file_sha256": sha256(raw), "etag": after["etag"], "raw": raw, "metadata": after}

    def find_exact(self, folder, title):
        """Complete exact-name search; deduplicate repeated IDs across pages."""
        file_id(folder)
        require(isinstance(title, str) and 0 < len(title) <= 300, "invalid_file_title")
        escaped = title.replace("\\", "\\\\").replace("'", "\\'")
        query = "parentId = '%s' and title = '%s' and trashed = false" % (folder, escaped)
        found, seen_tokens, token = {}, set(), None
        for _ in range(50):
            args = {"query": query, "pageSize": 100, "excludeContentSnippets": True}
            if token:
                args["pageToken"] = token
            page = self.call("search_files", args)
            files = page.get("files", [])
            require(isinstance(files, list), "invalid_search_result")
            for entry in files:
                require(isinstance(entry, dict) and entry.get("title") == title and
                        entry.get("parentId") == folder and entry.get("trashed") is not True, "search_result_binding_mismatch")
                found[file_id(entry.get("id"))] = entry
            token = page.get("nextPageToken")
            if not token:
                return list(found.values())
            require(isinstance(token, str) and token not in seen_tokens, "invalid_pagination_cursor")
            seen_tokens.add(token)
        raise AdapterError("search_pagination_limit")

    def matching_json(self, folders, title, raw):
        matches = []
        for folder in folders:
            for entry in self.find_exact(folder, title):
                snapshot = self.snapshot(entry["id"], folder)
                require(snapshot["metadata"].get("title") == title, "file_title_changed")
                require(snapshot["raw"] == raw, "existing_name_content_conflict")
                matches.append(snapshot)
        if matches:
            chosen = min(matches, key=lambda value: value["file_id"])
            return {"file_id": chosen["file_id"], "file_sha256": chosen["file_sha256"], "reused_existing": True}
        return None

    def create_json(self, folder, title, raw, also_folders=()):
        file_id(folder)
        require(0 < len(raw) <= MAX_FILE and isinstance(strict_json(raw), dict), "json_object_required")
        existing = self.matching_json((folder, *also_folders), title, raw)
        if existing:
            return existing
        # Query/create is not atomic; the publisher must tolerate identical
        # duplicate requests. No blind retry is attempted on uncertain outcomes.
        result = self.call("create_file", {"title": title, "parentId": folder,
                                          "textContent": raw.decode("utf-8"), "contentMimeType": "application/json",
                                          "disableConversionToGoogleType": True})
        target = file_id(result.get("id"))
        found = self.snapshot(target, folder, sha256(raw))
        require(found["raw"] == raw and found["metadata"].get("title") == title, "created_file_readback_mismatch")
        return {"file_id": target, "file_sha256": found["file_sha256"], "reused_existing": False}


def capability_probe(client, folder):
    """Only fictional data; retain the test file and report its ID for review."""
    folder_meta = client.metadata(file_id(folder))
    require(folder_meta.get("mimeType") == "application/vnd.google-apps.folder", "test_folder_required")
    discovery = client.discover()
    require(all(v["schema_matches"] for v in discovery.values()), "required_tool_or_parameter_missing")
    run = uuid.uuid4().hex
    first = json_bytes({"fixture": "fictional-drive-capability-probe", "run": run, "revision": 1, "text": "虚构学习记录"})
    second = json_bytes({"fixture": "fictional-drive-capability-probe", "run": run, "revision": 2, "text": "Verified byte content"})
    forbidden = json_bytes({"fixture": "fictional-drive-capability-probe", "run": run, "revision": 999})
    created = client.create_json(folder, "english-sync-probe-" + run + ".json", first)
    target = created["file_id"]
    baseline = client.snapshot(target, folder, sha256(first))
    client.call("upload_file_revision", {"fileId": target, "textContent": second.decode("utf-8"),
                                         "contentMimeType": "application/json", "etag": baseline["etag"]})
    changed = client.snapshot(target, folder, sha256(second))
    require(changed["raw"] == second and changed["etag"] != baseline["etag"], "revision_update_not_verified")
    stale_rejected = False
    try:
        client.call("upload_file_revision", {"fileId": target, "textContent": forbidden.decode("utf-8"),
                                             "contentMimeType": "application/json", "etag": baseline["etag"]})
    except AdapterError as error:
        require(str(error) == "failed_precondition", "stale_test_inconclusive")
        stale_rejected = True
    require(stale_rejected, "stale_etag_not_rejected")
    final = client.snapshot(target, folder, sha256(second))
    require(final["raw"] == second, "stale_write_changed_content")
    return {"status": "probe_verified", "fictional_data_only": True, "file_id": target,
            "same_file_id": True, "raw_sha256": sha256(second), "stale_etag_rejected": True,
            "archive_publication_tested": False, "file_retained_for_review": True}


def candidate_valid(before, before_raw, candidate, config):
    identity(before, config)
    identity(candidate, config)
    require(before.get("schema_version") == config["schema_version"] == candidate.get("schema_version"), "schema_mismatch")
    require(revision(candidate.get("revision")) == revision(before.get("revision")) + 1, "revision_must_advance_once")
    base = pointer(before.get("current_checkpoint"))
    previous = candidate.get("previous_checkpoint")
    require(pointer(previous) == base and previous.get("revision") == before["revision"], "previous_checkpoint_mismatch")
    require(pointer(candidate.get("current_checkpoint"))["file_id"] != base["file_id"], "checkpoint_must_be_new")
    allowed = {"current_checkpoint", "previous_checkpoint", "revision", "written_at", "status", "last_event_id", "derived_views"}
    require(all(before.get(k) == candidate.get(k) for k in (before.keys() | candidate.keys()) - allowed), "manifest_configuration_changed")
    if "derived_views" in before:
        require(isinstance(before["derived_views"], dict), "invalid_derived_views")
        expected = {**before["derived_views"], "status": "pending_refresh", "target_checkpoint_revision": candidate["revision"]}
        require(candidate.get("derived_views") == expected, "derived_views_must_remain_stale")
    else:
        require("derived_views" not in candidate, "unexpected_derived_views")
    return base


def prepare_request(config, before, before_raw, candidate, candidate_raw, candidate_id, events, request_id):
    require(config.get("publisher_mode") == "apps_script", "queue_publisher_required")
    base = candidate_valid(before, before_raw, candidate, config)
    value = {"request_schema": "english-sync-request/1", "request_id": request_id,
             "learner_id": config["learner_id"], "manifest_file_id": config["manifest_file_id"],
             "base_revision": before["revision"], "expected_manifest_sha256": sha256(before_raw),
             "base_checkpoint": base, "candidate_manifest": {"file_id": candidate_id, "file_sha256": sha256(candidate_raw)},
             "events": events}
    return request_valid(value, config)


def upload_json(client, config, role, raw, request_id):
    require(config.get("publisher_mode") == "apps_script", "queue_publisher_required")
    require(REQUEST_ID.fullmatch(request_id), "invalid_request_id")
    value = strict_json(raw)
    require(isinstance(value, dict), "json_object_required")
    identity(value, config)
    if role == "event":
        require(isinstance(value.get("event_id"), str) and REQUEST_ID.fullmatch(value["event_id"]), "invalid_event_id")
        folder, title = config["events_folder_id"], value["event_id"] + ".json"
    elif role == "checkpoint":
        require(value.get("schema_version") == config["schema_version"] and isinstance(value.get("event_ids"), list), "invalid_checkpoint")
        folder, title = config["checkpoints_folder_id"], "state-r%04d-%s.json" % (revision(value.get("revision")), request_id)
    elif role == "candidate":
        require(value.get("schema_version") == config["schema_version"], "invalid_candidate")
        pointer(value.get("current_checkpoint"))
        folder, title = config["inbox_folder_id"], "manifest-candidate-" + request_id + ".json"
    else:
        raise AdapterError("unsupported_upload_role")
    result = client.create_json(folder, title, raw, (config["journal_folder_id"],) if role == "candidate" else ())
    if role == "event":
        result["event_id"] = value["event_id"]
    return {"status": "content_archived_pointer_pending", "role": role, **result}


def submit_request(client, config, request, raw):
    require(config.get("publisher_mode") == "apps_script", "queue_publisher_required")
    require(config.get("enabled") is True, "publisher_not_enabled")
    request_valid(request, config)
    title = "sync-request-" + request["request_id"] + ".json"
    existing = client.matching_json((config["inbox_folder_id"], config["journal_folder_id"]), title, raw)
    if existing:
        return {"status": "request_exists_verify_receipt", "request_id": request["request_id"], **existing,
                "manifest_updated_by_this_client": False}
    base_record = client.snapshot(config["manifest_file_id"], config["hub_folder_id"], request["expected_manifest_sha256"])
    before = strict_json(base_record["raw"])
    candidate_record = client.snapshot(request["candidate_manifest"]["file_id"], config["inbox_folder_id"], request["candidate_manifest"]["file_sha256"])
    candidate = strict_json(candidate_record["raw"])
    base = candidate_valid(before, base_record["raw"], candidate, config)
    require(before["revision"] == request["base_revision"] and base == pointer(request["base_checkpoint"]), "request_baseline_mismatch")
    old = strict_json(client.snapshot(base["file_id"], config["checkpoints_folder_id"], base["file_sha256"])["raw"])
    new_pointer = pointer(candidate["current_checkpoint"])
    new = strict_json(client.snapshot(new_pointer["file_id"], config["checkpoints_folder_id"], new_pointer["file_sha256"])["raw"])
    for state, manifest in ((old, before), (new, candidate)):
        identity(state, config)
        require(state.get("schema_version") == config["schema_version"] and state.get("revision") == manifest["revision"], "checkpoint_version_mismatch")
        require(isinstance(state.get("event_ids"), list) and len(set(state["event_ids"])) == len(state["event_ids"]), "invalid_checkpoint_events")
        require((state["event_ids"][-1] if state["event_ids"] else None) == manifest.get("last_event_id"), "last_event_mismatch")
    added = [e["event_id"] for e in request["events"]]
    require(new["event_ids"] == old["event_ids"] + added, "new_event_ids_mismatch")
    history = new.get("restoration_history")
    require(isinstance(history, list) and history and isinstance(history[-1], dict), "restoration_provenance_required")
    expected = {"base_revision": request["base_revision"], "base_checkpoint_sha256": base["file_sha256"],
                "source_manifest_sha256": request["expected_manifest_sha256"], "applied_event_ids": added}
    require(all(history[-1].get(k) == v for k, v in expected.items()), "restoration_provenance_mismatch")
    for event in request["events"]:
        data = strict_json(client.snapshot(event["file_id"], config["events_folder_id"], event["file_sha256"])["raw"])
        identity(data, config)
        require(data.get("event_id") == event["event_id"] and data.get("base_revision") == request["base_revision"] and
                data.get("base_checkpoint_sha256") == base["file_sha256"], "event_origin_mismatch")
    # No replacement here: the Script revalidates the baseline under its lock.
    result = client.create_json(config["inbox_folder_id"], title, raw, (config["journal_folder_id"],))
    return {"status": "queued_pending_sync", "request_id": request["request_id"], **result,
            "manifest_updated_by_this_client": False}


def verify_receipt(client, config, request, raw, receipt_id):
    request_valid(request, config)
    source = client.snapshot(file_id(receipt_id), config["receipts_folder_id"])
    receipt = strict_json(source["raw"])
    require(isinstance(receipt, dict), "json_object_required")
    expected = {"scope": "archive_pointer", "status": "verified", "provider": "google_drive",
                "request_id": request["request_id"], "request_sha256": sha256(raw), "learner_id": config["learner_id"],
                "manifest_file_id": config["manifest_file_id"], "revision": request["base_revision"] + 1,
                "manifest_snapshot_sha256": request["candidate_manifest"]["file_sha256"]}
    require(all(receipt.get(k) == v for k, v in expected.items()), "receipt_binding_mismatch")
    require(source["metadata"].get("title") == "verification-" + request["request_id"] + ".json", "receipt_name_mismatch")
    current = client.snapshot(config["manifest_file_id"], config["hub_folder_id"], expected["manifest_snapshot_sha256"])
    manifest = strict_json(current["raw"])
    identity(manifest, config)
    require(manifest.get("revision") == expected["revision"], "receipt_revision_mismatch")
    target = pointer(manifest.get("current_checkpoint"))
    require(receipt.get("checkpoint_file_id") == target["file_id"] and receipt.get("checkpoint_sha256") == target["file_sha256"] and
            receipt.get("last_event_id") == manifest.get("last_event_id"), "receipt_checkpoint_mismatch")
    client.snapshot(target["file_id"], config["checkpoints_folder_id"], target["file_sha256"])
    return {"status": "archive_pointer_verified", "revision": manifest["revision"],
            "request_id": request["request_id"], "manifest_sha256": current["file_sha256"],
            "derived_views": "not_verified_by_this_check"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-env", default="ENGLISH_DRIVE_ACCESS_TOKEN", help="Name of externally populated environment variable; never pass the token as an argument")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discover", help="Read-only tool discovery; does not prove authentication or file permissions")
    probe = sub.add_parser("probe", help="Live fictional-file test; opt-in writes required")
    probe.add_argument("--test-folder-id", required=True)
    probe.add_argument("--allow-test-writes", action="store_true", required=True)
    for command in ("upload-json", "prepare-request", "submit-request", "verify-receipt"):
        p = sub.add_parser(command)
        p.add_argument("--config", required=True, type=Path)
        if command == "upload-json":
            p.add_argument("--role", required=True, choices=("event", "checkpoint", "candidate"))
            p.add_argument("--file", required=True, type=Path)
            p.add_argument("--request-id", required=True)
        elif command == "prepare-request":
            p.add_argument("--base-manifest", required=True, type=Path)
            p.add_argument("--candidate-manifest", required=True, type=Path)
            p.add_argument("--candidate-file-id", required=True)
            p.add_argument("--events-index", required=True, type=Path, help='JSON object {"events":[{"event_id":...,"file_id":...,"file_sha256":...}]}')
            p.add_argument("--request-id", required=True)
            p.add_argument("--out", required=True, type=Path)
        else:
            p.add_argument("--request", required=True, type=Path)
            if command == "verify-receipt":
                p.add_argument("--receipt-file-id", required=True)
    args = parser.parse_args(argv)
    config = config_file(args.config) if hasattr(args, "config") else None
    if args.command == "prepare-request":
        before, before_raw = object_file(args.base_manifest)
        candidate, candidate_raw = object_file(args.candidate_manifest)
        index, _ = object_file(args.events_index)
        request = prepare_request(config, before, before_raw, candidate, candidate_raw,
                                  args.candidate_file_id, index.get("events"), args.request_id)
        require(args.out.name == "sync-request-" + args.request_id + ".json", "request_name_mismatch")
        raw = json_bytes(request)
        write_new(args.out, raw)
        result = {"status": "prepared_pending_sync", "request_sha256": sha256(raw), "cloud_write_performed": False}
    else:
        require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", args.token_env), "invalid_token_variable_name")
        token = os.environ.get(args.token_env)
        require(args.command == "discover" or bool(token), "external_access_token_required")
        client = McpClient(HttpTransport(token))
        client.start()
        if args.command == "discover":
            result = {"status": "tool_discovery_only", "endpoint": ENDPOINT, "capabilities": client.discover(),
                      "authenticated_file_access_verified": False, "cloud_write_performed": False}
        elif args.command == "probe":
            result = capability_probe(client, args.test_folder_id)
        elif args.command == "upload-json":
            _, raw = object_file(args.file)
            result = upload_json(client, config, args.role, raw, args.request_id)
        else:
            request, raw = object_file(args.request)
            result = submit_request(client, config, request, raw) if args.command == "submit-request" else verify_receipt(client, config, request, raw, args.receipt_file_id)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except AdapterError as error:
        print(json.dumps({"error": str(error), "sync_complete": False}), file=sys.stderr)
        raise SystemExit(2)
    except (OSError, TypeError, KeyError, ValueError, RecursionError):
        # No traceback or arbitrary exception text: local paths and contents may
        # be private, and transport exceptions can include request internals.
        print(json.dumps({"error": "local_input_or_io_error", "sync_complete": False}), file=sys.stderr)
        raise SystemExit(2)

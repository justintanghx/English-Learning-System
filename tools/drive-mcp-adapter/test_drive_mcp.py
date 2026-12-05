"""Offline contract tests: fictional records only; no network and no token."""
import base64
import copy
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import drive_mcp as m


class FakeTransport:
    def __init__(self, *, ignore_etag=False):
        self.files = {}
        self.calls = []
        self.protocol = None
        self.ignore_etag = ignore_etag
        self.sequence = 0

    def add(self, file_id, raw, parent, title="fixture.json", mime="application/json"):
        self.sequence += 1
        self.files[file_id] = {"raw": raw, "metadata": {"id": file_id, "title": title, "parentId": parent,
                              "mimeType": mime, "etag": "opaque-etag-%d" % self.sequence, "trashed": False}}

    def request(self, payload, notification=False):
        self.calls.append(copy.deepcopy(payload))
        if notification:
            return None
        method, params = payload["method"], payload.get("params", {})
        if method == "initialize":
            result = {"protocolVersion": m.VERSIONS[0], "capabilities": {"tools": {}}}
        elif method == "tools/list":
            result = {"tools": [{"name": name, "inputSchema": {"type": "object", "properties": {key: {} for key in keys}}}
                                for name, keys in m.REQUIRED_TOOLS.items()]}
        else:
            name, args = params["name"], params["arguments"]
            if name == "search_files":
                match = re.fullmatch(r"parentId = '([^']+)' and title = '([^']+)' and trashed = false", args["query"])
                if not match:
                    raise AssertionError("Unexpected query")
                folder, title = match.groups()
                value = {"files": [copy.deepcopy(record["metadata"]) for record in self.files.values()
                                   if record["metadata"]["parentId"] == folder and record["metadata"]["title"] == title]}
            elif name == "create_file":
                target = "fictional-created-%d" % (self.sequence + 1)
                self.add(target, args["textContent"].encode("utf-8"), args["parentId"], args["title"])
                value = copy.deepcopy(self.files[target]["metadata"])
            else:
                target = args["fileId"]
                record = self.files[target]
                if name == "get_file_metadata":
                    value = copy.deepcopy(record["metadata"])
                elif name == "download_file_content":
                    value = {"id": target, "title": record["metadata"]["title"], "mimeType": record["metadata"]["mimeType"],
                             "content": base64.b64encode(record["raw"]).decode("ascii")}
                elif name == "upload_file_revision":
                    if not self.ignore_etag and args["etag"] != record["metadata"]["etag"]:
                        return {"jsonrpc": "2.0", "id": payload["id"], "result": {"isError": True,
                                "content": [{"type": "text", "text": '{"error":{"status":"FAILED_PRECONDITION"}}'}]}}
                    self.add(target, args["textContent"].encode("utf-8"), record["metadata"]["parentId"], record["metadata"]["title"])
                    value = {"id": "fictional-revision", "fileEtag": self.files[target]["metadata"]["etag"]}
                else:
                    raise AssertionError("Unexpected tool: " + name)
            result = {"structuredContent": value, "isError": False}
        return {"jsonrpc": "2.0", "id": payload["id"], "result": result}


def fixture():
    config = {"config_version": "1", "enabled": True, "publisher_mode": "apps_script",
              "write_transport": "driveapp_single_writer", "learner_id": "FICTIONAL-LEARNER",
              "protocol_version": "1.0.1", "schema_version": "1.0",
              "hub_folder_id": "fictional-hub", "manifest_file_id": "fictional-manifest",
              "checkpoints_folder_id": "fictional-checkpoints", "events_folder_id": "fictional-events",
              "inbox_folder_id": "fictional-inbox", "receipts_folder_id": "fictional-receipts", "journal_folder_id": "fictional-journal"}
    common = {"learner_id": config["learner_id"], "protocol_version": config["protocol_version"], "schema_version": "1.0"}
    old = {**common, "revision": 3, "event_ids": ["event-fictional-old"], "status": "diagnosing"}
    old_raw = m.json_bytes(old)
    base_pointer = {"file_id": "fictional-checkpoint-old", "file_sha256": m.sha256(old_raw)}
    before = {**common, "revision": 3, "status": "diagnosing", "current_checkpoint": base_pointer,
              "last_event_id": "event-fictional-old", "derived_views": {"status": "verified", "checkpoint_revision": 3},
              "folders": {"hub": config["hub_folder_id"]}, "extension": {"preserve": "虚构扩展"}}
    before_raw = m.json_bytes(before)
    event = {"learner_id": common["learner_id"], "protocol_version": "1.0.1", "event_id": "event-fictional-new",
             "base_revision": 3, "base_checkpoint_sha256": base_pointer["file_sha256"],
             "kind": "checkpoint_delta", "occurred_at": "2026-12-05T00:00:00Z"}
    event_raw = m.json_bytes(event)
    event_sources = [{"event_id": event["event_id"], "file_id": "fictional-event-new", "file_sha256": m.sha256(event_raw)}]
    new = {**common, "revision": 4, "status": "diagnosing", "event_ids": old["event_ids"] + [event["event_id"]],
           "restoration_history": [{"base_revision": 3, "base_checkpoint_sha256": base_pointer["file_sha256"],
                                    "source_manifest_sha256": m.sha256(before_raw), "applied_event_ids": [event["event_id"]]}]}
    new_raw = m.json_bytes(new)
    candidate = {**copy.deepcopy(before), "revision": 4, "written_at": "2026-12-05T00:00:00Z",
                 "current_checkpoint": {"file_id": "fictional-checkpoint-new", "file_sha256": m.sha256(new_raw)},
                 "previous_checkpoint": {**base_pointer, "revision": 3}, "last_event_id": event["event_id"],
                 "derived_views": {"status": "pending_refresh", "checkpoint_revision": 3, "target_checkpoint_revision": 4}}
    candidate_raw = m.json_bytes(candidate)
    request = m.prepare_request(config, before, before_raw, candidate, candidate_raw,
                                "fictional-candidate", event_sources, "fictional-request-0001")
    transport = FakeTransport()
    transport.add(config["manifest_file_id"], before_raw, config["hub_folder_id"], "manifest.json")
    transport.add(base_pointer["file_id"], old_raw, config["checkpoints_folder_id"])
    transport.add("fictional-checkpoint-new", new_raw, config["checkpoints_folder_id"])
    transport.add("fictional-event-new", event_raw, config["events_folder_id"])
    transport.add("fictional-candidate", candidate_raw, config["inbox_folder_id"])
    return config, before, before_raw, candidate, candidate_raw, request, transport


class ClientTests(unittest.TestCase):
    def test_lifecycle_and_discovery_do_not_write(self):
        transport = FakeTransport()
        client = m.McpClient(transport)
        client.start()
        result = client.discover()
        self.assertTrue(all(value["schema_matches"] for value in result.values()))
        self.assertEqual([c["method"] for c in transport.calls], ["initialize", "notifications/initialized", "tools/list"])
        self.assertFalse(transport.files)

    def test_probe_verifies_same_id_exact_bytes_and_stale_rejection(self):
        transport = FakeTransport()
        transport.add("fictional-tests", b"", "fictional-parent", mime="application/vnd.google-apps.folder")
        result = m.capability_probe(m.McpClient(transport), "fictional-tests")
        self.assertEqual(result["status"], "probe_verified")
        self.assertTrue(result["same_file_id"] and result["stale_etag_rejected"])
        self.assertEqual(m.strict_json(transport.files[result["file_id"]]["raw"])["revision"], 2)
        writes = [c["params"] for c in transport.calls if c.get("method") == "tools/call" and c["params"]["name"] == "upload_file_revision"]
        self.assertEqual(len(writes), 2)
        self.assertEqual(writes[0]["arguments"]["fileId"], writes[1]["arguments"]["fileId"])
        self.assertEqual(writes[0]["arguments"]["etag"], writes[1]["arguments"]["etag"])

    def test_probe_does_not_pass_if_server_ignores_etag(self):
        transport = FakeTransport(ignore_etag=True)
        transport.add("fictional-tests", b"", "fictional-parent", mime="application/vnd.google-apps.folder")
        with self.assertRaisesRegex(m.AdapterError, "stale_etag_not_rejected"):
            m.capability_probe(m.McpClient(transport), "fictional-tests")

    def test_raw_unicode_whitespace_bytes_are_preserved(self):
        transport = FakeTransport()
        raw = '{  "fictional": "中文",\r\n "value": 3 }\r\n'.encode("utf-8")
        created = m.McpClient(transport).create_json("fictional-parent", "fictional.json", raw)
        self.assertEqual(transport.files[created["file_id"]]["raw"], raw)
        self.assertEqual(created["file_sha256"], m.sha256(raw))
        call = next(c["params"]["arguments"] for c in transport.calls if c.get("params", {}).get("name") == "create_file")
        self.assertTrue(call["disableConversionToGoogleType"])

    def test_changed_read_is_rejected(self):
        transport = FakeTransport()
        transport.add("fictional-file", b'{"x":1}', "fictional-parent")
        original = transport.request
        count = 0
        def changed(payload, notification=False):
            nonlocal count
            result = original(payload, notification)
            if payload.get("params", {}).get("name") == "get_file_metadata":
                count += 1
                if count == 2:
                    result["result"]["structuredContent"]["etag"] = "a-different-opaque-etag"
            return result
        transport.request = changed
        with self.assertRaisesRegex(m.AdapterError, "file_changed_during_read"):
            m.McpClient(transport).snapshot("fictional-file")

    def test_unexpected_download_id_or_parent_is_rejected(self):
        transport = FakeTransport()
        transport.add("fictional-file", b'{"x":1}', "fictional-parent")
        with self.assertRaisesRegex(m.AdapterError, "file_outside_allowed_folder"):
            m.McpClient(transport).snapshot("fictional-file", "different-parent")
        client = m.McpClient(transport)
        with patch.object(client, "call", return_value={"id": "different-file", "content": "e30=", "mimeType": "application/json"}):
            with self.assertRaisesRegex(m.AdapterError, "download_binding_mismatch"):
                client.download("fictional-file")

    def test_missing_etag_is_not_replaced_with_a_hash(self):
        transport = FakeTransport()
        transport.add("fictional-file", b'{"x":1}', "fictional-parent")
        del transport.files["fictional-file"]["metadata"]["etag"]
        with self.assertRaisesRegex(m.AdapterError, "provider_etag_required"):
            m.McpClient(transport).snapshot("fictional-file")

    def test_provider_error_content_is_not_echoed(self):
        transport = FakeTransport()
        transport.request = lambda payload, **kw: {"jsonrpc": "2.0", "id": payload["id"], "error": {"message": "PRIVATE-TOKEN-OR-CONTENT"}}
        with self.assertRaises(m.AdapterError) as error:
            m.McpClient(transport).rpc("tools/list")
        self.assertEqual(str(error.exception), "mcp_tool_failed")

    def test_sse_response_and_interaction_fail_closed(self):
        response = io.BytesIO(b': keepalive\n\ndata:\n\ndata: {"jsonrpc":"2.0","id":3,"result":{}}\n\n')
        response.headers = {"Content-Type": "text/event-stream"}
        self.assertEqual(m.HttpTransport.decode_response(response, 3)["result"], {})
        approval = io.BytesIO(b'data: {"jsonrpc":"2.0","id":9,"method":"elicitation/create","params":{}}\n\n')
        approval.headers = {"Content-Type": "text/event-stream"}
        with self.assertRaisesRegex(m.AdapterError, "host_interaction_required"):
            m.HttpTransport.decode_response(approval, 3)

    def test_redirects_are_not_followed(self):
        with self.assertRaisesRegex(m.AdapterError, "redirect_refused"):
            m.NoRedirect().redirect_request(None, None, 302, "", {}, "https://untrusted.invalid/")

    def test_matching_upload_is_reused_and_mismatch_is_refused(self):
        transport = FakeTransport()
        client = m.McpClient(transport)
        raw = b'{"fictional":1}'
        first = client.create_json("fictional-parent", "fixture.json", raw)
        second = client.create_json("fictional-parent", "fixture.json", raw)
        self.assertEqual(first["file_id"], second["file_id"])
        self.assertTrue(second["reused_existing"])
        with self.assertRaisesRegex(m.AdapterError, "existing_name_content_conflict"):
            client.create_json("fictional-parent", "fixture.json", b'{"fictional":2}')
        self.assertEqual(sum(c.get("params", {}).get("name") == "create_file" for c in transport.calls), 1)

    def test_exact_search_checks_all_pages_and_duplicate_boundaries(self):
        transport = FakeTransport()
        client = m.McpClient(transport)
        one = {"id": "fictional-one", "title": "fixture.json", "parentId": "fictional-parent"}
        two = {"id": "fictional-two", "title": "fixture.json", "parentId": "fictional-parent"}
        with patch.object(client, "call", side_effect=[{"files": [one], "nextPageToken": "page-2"}, {"files": [one, two]}]) as call:
            self.assertEqual(len(client.find_exact("fictional-parent", "fixture.json")), 2)
            self.assertEqual(call.call_args_list[1].args[1]["pageToken"], "page-2")
        with patch.object(client, "call", return_value={"files": [], "nextPageToken": "stuck"}):
            with self.assertRaisesRegex(m.AdapterError, "invalid_pagination_cursor"):
                client.find_exact("fictional-parent", "fixture.json")


class QueueTests(unittest.TestCase):
    def test_request_schema_and_queue_never_update_manifest(self):
        config, _, before_raw, _, _, request, transport = fixture()
        raw = m.json_bytes(request)
        result = m.submit_request(m.McpClient(transport), config, request, raw)
        self.assertEqual(result["status"], "queued_pending_sync")
        self.assertFalse(result["manifest_updated_by_this_client"])
        self.assertEqual(transport.files[config["manifest_file_id"]]["raw"], before_raw)
        calls = [c["params"] for c in transport.calls if c.get("method") == "tools/call"]
        self.assertFalse(any(c["name"] == "upload_file_revision" for c in calls))
        created = [c for c in calls if c["name"] == "create_file"]
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["arguments"]["title"], "sync-request-fictional-request-0001.json")
        self.assertEqual(created[0]["arguments"]["parentId"], config["inbox_folder_id"])
        self.assertEqual(transport.files[result["file_id"]]["raw"], raw)

    def test_changed_baseline_blocks_before_request_upload(self):
        config, _, _, _, _, request, transport = fixture()
        transport.files[config["manifest_file_id"]]["raw"] = b'{"revision":99}'
        with self.assertRaisesRegex(m.AdapterError, "file_sha256_mismatch"):
            m.submit_request(m.McpClient(transport), config, request, m.json_bytes(request))
        self.assertFalse(any(c.get("params", {}).get("name") == "create_file" for c in transport.calls))

    def test_resubmission_reuses_inbox_or_journal_even_after_publication(self):
        config, _, _, _, candidate_raw, request, transport = fixture()
        client = m.McpClient(transport)
        raw = m.json_bytes(request)
        first = m.submit_request(client, config, request, raw)
        second = m.submit_request(client, config, request, raw)
        self.assertEqual(second["status"], "request_exists_verify_receipt")
        self.assertEqual(first["file_id"], second["file_id"])
        transport.files[first["file_id"]]["metadata"]["parentId"] = config["journal_folder_id"]
        transport.add(config["manifest_file_id"], candidate_raw, config["hub_folder_id"], "manifest.json")
        third = m.submit_request(client, config, request, raw)
        self.assertEqual(third["status"], "request_exists_verify_receipt")
        self.assertEqual(first["file_id"], third["file_id"])
        self.assertEqual(sum(c.get("params", {}).get("name") == "create_file" for c in transport.calls), 1)

    def test_corrupt_event_blocks_before_request_upload(self):
        config, _, _, _, _, request, transport = fixture()
        transport.files["fictional-event-new"]["raw"] = b'{"tampered":true}'
        with self.assertRaisesRegex(m.AdapterError, "file_sha256_mismatch"):
            m.submit_request(m.McpClient(transport), config, request, m.json_bytes(request))
        self.assertFalse(any(c.get("params", {}).get("name") == "create_file" for c in transport.calls))

    def test_other_publisher_or_disabled_script_blocks(self):
        config, _, _, _, _, request, transport = fixture()
        for change, expected in (({"publisher_mode": "direct_api"}, "queue_publisher_required"),
                                 ({"enabled": False}, "publisher_not_enabled")):
            with self.assertRaisesRegex(m.AdapterError, expected):
                m.submit_request(m.McpClient(transport), {**config, **change}, request, m.json_bytes(request))
        self.assertFalse(transport.calls)

    def test_candidate_cannot_change_configuration_or_learner(self):
        config, before, before_raw, candidate, _, request, _ = fixture()
        for changed in ({**candidate, "extension": {}}, {**candidate, "learner_id": "OTHER-LEARNER"}):
            with self.assertRaises(m.AdapterError):
                m.prepare_request(config, before, before_raw, changed, m.json_bytes(changed), "fictional-candidate", request["events"], request["request_id"])

    def test_duplicate_events_and_manifest_as_candidate_are_rejected(self):
        config, _, _, _, _, request, _ = fixture()
        duplicate = {**request, "events": request["events"] * 2}
        with self.assertRaisesRegex(m.AdapterError, "duplicate_request_events"):
            m.request_valid(duplicate, config)
        invalid = copy.deepcopy(request)
        invalid["candidate_manifest"]["file_id"] = config["manifest_file_id"]
        with self.assertRaisesRegex(m.AdapterError, "candidate_must_be_separate"):
            m.request_valid(invalid, config)

    def test_receipt_requires_request_hash_and_actual_manifest(self):
        config, _, _, candidate, candidate_raw, request, transport = fixture()
        raw = m.json_bytes(request)
        receipt = {"scope": "archive_pointer", "status": "verified", "provider": "google_drive",
                   "request_id": request["request_id"], "request_sha256": m.sha256(raw),
                   "learner_id": config["learner_id"], "manifest_file_id": config["manifest_file_id"],
                   "revision": 4, "manifest_snapshot_sha256": m.sha256(candidate_raw),
                   "checkpoint_file_id": candidate["current_checkpoint"]["file_id"],
                   "checkpoint_sha256": candidate["current_checkpoint"]["file_sha256"],
                   "last_event_id": candidate["last_event_id"]}
        title = "verification-" + request["request_id"] + ".json"
        transport.add("fictional-receipt", m.json_bytes(receipt), config["receipts_folder_id"], title)
        with self.assertRaisesRegex(m.AdapterError, "file_sha256_mismatch"):
            m.verify_receipt(m.McpClient(transport), config, request, raw, "fictional-receipt")
        transport.add(config["manifest_file_id"], candidate_raw, config["hub_folder_id"], "manifest.json")
        self.assertEqual(m.verify_receipt(m.McpClient(transport), config, request, raw, "fictional-receipt")["status"], "archive_pointer_verified")
        receipt["request_sha256"] = "0" * 64
        transport.add("fictional-receipt", m.json_bytes(receipt), config["receipts_folder_id"], title)
        with self.assertRaisesRegex(m.AdapterError, "receipt_binding_mismatch"):
            m.verify_receipt(m.McpClient(transport), config, request, raw, "fictional-receipt")

    def test_nonfinite_and_duplicate_json_are_rejected(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"nested":[1e999]}'):
            with self.assertRaises(m.AdapterError):
                m.strict_json(raw)

    def test_remote_wrong_shapes_fail_with_fixed_errors(self):
        config, _, _, _, _, _, _ = fixture()
        for bad in (None, [], 123, "text"):
            with self.assertRaisesRegex(m.AdapterError, "json_object_required"):
                m.identity(bad, config)
            with self.assertRaisesRegex(m.AdapterError, "json_object_required"):
                m.request_valid(bad, config)

    def test_local_output_is_exclusive(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            m.write_new(path, b'{"fictional":true}')
            with self.assertRaises(FileExistsError):
                m.write_new(path, b'{"fictional":false}')
            self.assertEqual(path.read_bytes(), b'{"fictional":true}')


if __name__ == "__main__":
    unittest.main()

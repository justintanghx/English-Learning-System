"""Archive preparation tests use newly invented learners and vocabulary only."""
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/learn-english-systematically/scripts"))
import education_platform
import learning_archive
import learning_engine
import vocabulary_archive as archive
import vocabulary_assessment as vocabulary


def invented_bank():
    return {"schema": "vocabulary-bank-1.0", "bank_id": "archive-fictional-bank", "version": "test-1",
            "kind": "ngsl_meaning_recall", "construct": "fictional meaning recall", "unit": "fictional_words",
            "population": 30, "attribution": "Newly invented test material",
            "sources": [{"url": "https://example.invalid/invented", "sha256": "0" * 64}],
            "bands": [{"id": str(b), "label": "fictional band " + str(b), "population": 10} for b in range(3)],
            "items": [{"id": f"f{b}-{n}", "band": str(b), "word": f"invented{b}{n}",
                       "reference_definition": f"private fictional meaning {b}{n}"} for b in range(3) for n in range(10)]}


def write_json(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())
    return path


class VocabularyArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.bank = invented_bank()
        self.state = learning_engine.new_state("Fictional archive learner", "UTC")
        self.state["learner_id"] = "fictional-archive-learner"
        self.session = vocabulary.start_session(
            self.bank, self.state["learner_id"], seed=7, sample_per_band=5,
            session_id="fictional-vocabulary-session", started_at="2026-12-01T10:00:00Z")
        first = self.session["planned_item_ids"][0]
        self.session = vocabulary.record_response(
            self.session, self.bank, first, answer="a private learner answer",
            responded_at="2026-12-01T10:01:00Z")
        self.state_path = write_json(self.directory / "state.json", self.state)
        self.session_path = write_json(self.directory / "session.json", self.session)
        self.bank_path = write_json(self.directory / "bank.json", self.bank)
        self.manifest = {"schema_version": self.state["schema_version"],
                         "protocol_version": self.state["protocol_version"],
                         "learner_id": self.state["learner_id"], "revision": self.state["revision"],
                         "last_event_id": None,
                         "folders": {"hub": "fictional-hub", "events": "fictional-events", "checkpoints": "fictional-checkpoints"},
                         "current_checkpoint": {"file_id": "fictional-original-provider-id",
                         "file_sha256": hashlib.sha256(self.state_path.read_bytes()).hexdigest()}}
        self.manifest_path = write_json(self.directory / "manifest.json", self.manifest)
        self.output = self.directory / "prepared"
        self.before = {p: p.read_bytes() for p in (self.state_path, self.session_path, self.bank_path, self.manifest_path)}

    def prepare(self, **kwargs):
        with patch.object(archive, "current_time", return_value="2026-12-06T10:00:00Z"):
            return archive.prepare_archive(self.manifest_path, self.state_path, self.session_path,
                                           self.output, bank_path=self.bank_path, **kwargs)

    def assert_sources_unchanged(self):
        self.assertEqual({p: p.read_bytes() for p in self.before}, self.before)

    def use_crlf_source_files(self):
        for path in (self.state_path, self.session_path, self.bank_path):
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.manifest["current_checkpoint"]["file_sha256"] = hashlib.sha256(self.state_path.read_bytes()).hexdigest()
        write_json(self.manifest_path, self.manifest)
        self.manifest_path.write_bytes(self.manifest_path.read_bytes().replace(b"\n", b"\r\n"))
        self.before = {p: p.read_bytes() for p in self.before}

    def next_baseline(self, receipt):
        self.state_path = self.output / "checkpoint.json"
        self.state = json.loads(self.state_path.read_text())
        self.manifest = learning_archive.publish_manifest(
            self.manifest, self.state_path, file_id="fictional-new-provider-id",
            observed_manifest_sha256=receipt["sources"]["manifest_sha256"])
        self.manifest_path = write_json(self.directory / "next-manifest.json", self.manifest)
        self.output = self.directory / "prepared-next"

    def test_one_command_preserves_originals_and_existing_archive_contract(self):
        result = self.prepare()
        self.assertTrue(result["changed"])
        self.assertFalse(result["cloud_write_performed"])
        self.assertEqual(result["status"], "pending_cloud_upload")
        self.assertEqual(result["snapshot_revision"], 0)
        checkpoint = json.loads((self.output / "checkpoint.json").read_text())
        self.assertEqual(learning_engine.validate(checkpoint), [])
        self.assertEqual(checkpoint["revision"], self.state["revision"] + 1)
        self.assertEqual(checkpoint["vocabulary_sessions"][0]["payload"], self.session)
        self.assertEqual(checkpoint["vocabulary_banks"][0]["payload"], self.bank)
        self.assertEqual(set(result["files"]), {"event.json", "checkpoint.json"})
        self.assert_sources_unchanged()

    def test_report_is_opt_in_and_reuses_original_scoring(self):
        result = self.prepare(report=True)
        score = json.loads((self.output / "score.json").read_text())
        self.assertEqual(score, vocabulary.score_session(self.session, self.bank))
        self.assertIn("score.json", result["files"])
        self.assertEqual(score["completion"]["pending_ratings"], 1)
        self.assertNotIn("private learner answer", json.dumps(result))

    def test_identical_retry_reuses_exact_prepared_bytes(self):
        first = self.prepare()
        originals = {p.name: p.read_bytes() for p in self.output.iterdir()}
        with patch.object(archive, "current_time", side_effect=AssertionError("must reuse receipt")):
            again = archive.prepare_archive(self.manifest_path, self.state_path, self.session_path,
                                             self.output, bank_path=self.bank_path)
        self.assertTrue(again["reused"])
        self.assertEqual(first["event_id"], again["event_id"])
        self.assertEqual(originals, {p.name: p.read_bytes() for p in self.output.iterdir()})
        self.assert_sources_unchanged()

    def test_existing_identical_snapshot_does_not_advance_archive(self):
        first = self.prepare()
        self.next_baseline(first)
        same = self.prepare()
        self.assertFalse(same["changed"])
        self.assertEqual(same["status"], "already_in_checkpoint")
        self.assertEqual(same["checkpoint_revision"], first["checkpoint_revision"])
        self.assertEqual(same["snapshot_revision"], 0)
        self.assertEqual(same["files"], {})

    def test_resumed_session_gets_next_snapshot_revision_and_preserves_history(self):
        first = self.prepare()
        self.next_baseline(first)
        self.session = vocabulary.record_response(
            self.session, self.bank, self.session["planned_item_ids"][1], unknown=True,
            responded_at="2026-12-06T09:59:00Z")
        write_json(self.session_path, self.session)
        resumed = self.prepare()
        self.assertEqual(resumed["snapshot_revision"], 1)
        candidate = json.loads((self.output / "checkpoint.json").read_text())
        self.assertEqual(candidate["vocabulary_sessions"][:1], self.state["vocabulary_sessions"])
        self.assertEqual(candidate["vocabulary_sessions"][-1]["payload"], self.session)
        self.assertEqual(len(candidate["vocabulary_banks"]), 1)
        self.assertEqual(learning_engine.validate(candidate), [])

    def test_hash_mismatch_fails_without_outputs_or_source_changes(self):
        self.manifest["current_checkpoint"]["file_sha256"] = "0" * 64
        write_json(self.manifest_path, self.manifest)
        with self.assertRaisesRegex(ValueError, "byte hash"):
            self.prepare()
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.directory.glob(".vocabulary-archive-*")))
        self.assertEqual(self.state_path.read_bytes(), self.before[self.state_path])

    def test_wrong_learner_is_rejected(self):
        wrong = vocabulary.start_session(self.bank, "another-learner", seed=7, sample_per_band=5,
                                         started_at="2026-12-01T10:00:00Z")
        write_json(self.session_path, wrong)
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_wrong_manifest_identity_is_rejected(self):
        self.manifest["learner_id"] = "another-learner"
        write_json(self.manifest_path, self.manifest)
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_future_response_is_rejected_instead_of_faking_capture_time(self):
        self.session = vocabulary.record_response(
            self.session, self.bank, self.session["planned_item_ids"][1], unknown=True,
            responded_at="2036-01-01T00:00:00Z")
        write_json(self.session_path, self.session)
        with self.assertRaisesRegex(ValueError, "chronology"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_prior_first_answer_cannot_be_rewritten(self):
        first = self.prepare()
        self.next_baseline(first)
        self.session["responses"][0]["answer"] = "a changed private answer"
        response = self.session["responses"][0]
        response["response_sha256"] = vocabulary.digest({k: v for k, v in response.items() if k != "response_sha256"})
        write_json(self.session_path, self.session)
        with self.assertRaisesRegex(ValueError, "rewrites earlier"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_tampered_prepared_file_is_not_reused(self):
        self.prepare()
        path = self.output / "event.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "byte verification"):
            self.prepare()
        self.assert_sources_unchanged()

    def test_changed_input_cannot_overwrite_prior_result(self):
        self.prepare()
        old = (self.output / "receipt.json").read_bytes()
        self.session_path.write_bytes(self.session_path.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "different inputs"):
            self.prepare()
        self.assertEqual((self.output / "receipt.json").read_bytes(), old)

    def test_cli_prints_small_receipt_without_answers(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = archive.main(["prepare", "--manifest", str(self.manifest_path), "--state", str(self.state_path),
                                 "--session", str(self.session_path), "--bank", str(self.bank_path),
                                 "--out-dir", str(self.output)])
        self.assertEqual(code, 0)
        self.assertLess(len(output.getvalue().encode()), 2500)
        self.assertNotIn("private learner answer", output.getvalue())
        self.assertNotIn("private fictional meaning", output.getvalue())
        self.assert_sources_unchanged()

    def test_pure_snapshot_construction_does_not_mutate_inputs(self):
        originals = copy.deepcopy((self.state, self.session, self.bank))
        appends, revision = archive.session_append(
            self.state, self.session, self.bank, captured_at="2026-12-06T10:00:00Z")
        self.assertEqual(revision, 0)
        self.assertEqual(appends["vocabulary_sessions"][0]["session_id"], self.session["session_id"])
        self.assertEqual((self.state, self.session, self.bank), originals)

    def queue_inputs(self):
        prepared = self.prepare()
        self.config = {"config_version": "1", "enabled": True, "publisher_mode": "apps_script",
                       "write_transport": "driveapp_single_writer", "trigger_interval_minutes": 15,
                       "learner_id": self.state["learner_id"], "protocol_version": self.state["protocol_version"],
                       "schema_version": self.state["schema_version"], "hub_folder_id": "fictional-hub",
                       "manifest_file_id": "fictional-manifest", "events_folder_id": "fictional-events",
                       "checkpoints_folder_id": "fictional-checkpoints", "inbox_folder_id": "fictional-inbox",
                       "receipts_folder_id": "fictional-receipts", "journal_folder_id": "fictional-journal"}
        self.config_path = write_json(self.directory / "config.json", self.config)
        self.uploads = {"schema": "vocabulary-upload-observations/1", "files": {
            "event": {"file_id": "fictional-uploaded-event", "parent_id": "fictional-events",
                      "readback_sha256": prepared["files"]["event.json"]["sha256"]},
            "checkpoint": {"file_id": "fictional-uploaded-checkpoint", "parent_id": "fictional-checkpoints",
                           "readback_sha256": prepared["files"]["checkpoint.json"]["sha256"]}}}
        self.uploads_path = write_json(self.directory / "uploads.json", self.uploads)
        self.candidate_directory = self.directory / "candidate"
        self.request_directory = self.directory / "request"
        return prepared

    def candidate_plan(self):
        return archive.queue_plan(self.output, self.manifest_path, self.config_path, self.uploads_path, self.candidate_directory)

    def request_plan(self):
        first = self.candidate_plan()
        self.uploads["files"]["candidate_manifest"] = {
            "file_id": "fictional-uploaded-candidate", "parent_id": "fictional-inbox",
            "readback_sha256": first["files"]["candidate_manifest.json"]["sha256"]}
        self.uploads_path = write_json(self.directory / "uploads-with-candidate.json", self.uploads)
        return archive.queue_plan(self.output, self.manifest_path, self.config_path, self.uploads_path,
                                  self.request_directory, candidate_path=self.candidate_directory / "candidate_manifest.json")

    def test_queue_missing_file_ids_returns_waiting_without_guessing(self):
        self.queue_inputs()
        self.uploads["files"] = {}
        write_json(self.uploads_path, self.uploads)
        result = self.candidate_plan()
        self.assertEqual(result["status"], "awaiting_uploaded_files")
        self.assertEqual(result["awaiting"], ["event", "checkpoint"])
        self.assertEqual(result["files"], {})
        self.assertNotIn("request_id", result)
        self.assertFalse(result["provider_readback_performed"])

    def test_queue_prepares_candidate_then_original_request_without_network_claim(self):
        self.queue_inputs()
        result = self.request_plan()
        first = json.loads((self.candidate_directory / "receipt.json").read_text())
        candidate = json.loads((self.candidate_directory / "candidate_manifest.json").read_text())
        request = json.loads((self.request_directory / "sync_request.json").read_text())
        self.assertEqual(first["status"], "awaiting_candidate_upload")
        self.assertEqual(result["status"], "pending_request_upload")
        self.assertEqual(first["request_id"], request["request_id"])
        self.assertEqual(request["request_schema"], "english-sync-request/1")
        self.assertEqual(request["base_revision"], self.manifest["revision"])
        self.assertEqual(request["manifest_file_id"], self.config["manifest_file_id"])
        self.assertEqual(candidate["current_checkpoint"]["file_id"], "fictional-uploaded-checkpoint")
        self.assertEqual(request["candidate_manifest"]["file_sha256"], first["files"]["candidate_manifest.json"]["sha256"])
        self.assertFalse(result["cloud_write_performed"])
        self.assertFalse(result["provider_readback_performed"])
        self.assertEqual(result["observations_source"], "caller_supplied")
        self.assert_sources_unchanged()

    def test_queue_retry_reuses_original_candidate_timestamp_and_bytes(self):
        self.queue_inputs()
        first = self.candidate_plan()
        raw = (self.candidate_directory / "candidate_manifest.json").read_bytes()
        again = self.candidate_plan()
        self.assertTrue(again["reused"])
        self.assertEqual(first["request_id"], again["request_id"])
        self.assertEqual(raw, (self.candidate_directory / "candidate_manifest.json").read_bytes())

    def test_queue_identity_does_not_depend_on_host_text_newline_translation(self):
        # Exercise the Windows text-writer behavior even on a Linux test host.
        # A byte-bound archive must not pass its payload through that writer.
        def windows_text_output(destination, content, **kwargs):
            Path(destination).write_bytes(content.replace("\n", "\r\n").encode("utf-8"))
        with patch.object(learning_engine, "write_new_output", side_effect=windows_text_output):
            self.queue_inputs()
            result = self.request_plan()
        first = json.loads((self.candidate_directory / "receipt.json").read_bytes())
        request = json.loads((self.request_directory / "sync_request.json").read_bytes())
        raw = (self.candidate_directory / "candidate_manifest.json").read_bytes()
        self.assertEqual(first["request_id"], result["request_id"])
        self.assertEqual(first["request_id"], request["request_id"])
        self.assertEqual(request["candidate_manifest"]["file_sha256"], hashlib.sha256(raw).hexdigest())
        self.assert_sources_unchanged()

    def test_crlf_originals_and_supplied_candidate_keep_exact_utf8_bytes(self):
        self.use_crlf_source_files()
        self.queue_inputs()
        self.candidate_plan()
        raw = (self.candidate_directory / "candidate_manifest.json").read_bytes().replace(b"\n", b"\r\n")
        supplied = self.directory / "original-candidate-crlf.json"
        supplied.write_bytes(raw)
        staged = self.directory / "candidate-crlf"
        first = archive.queue_plan(self.output, self.manifest_path, self.config_path, self.uploads_path,
                                   staged, candidate_path=supplied)
        self.assertIn(b"\r\n", raw)
        self.assertEqual((staged / "candidate_manifest.json").read_bytes(), raw)
        self.observations_hash = hashlib.sha256(raw).hexdigest()
        self.uploads["files"]["candidate_manifest"] = {
            "file_id": "fictional-uploaded-crlf-candidate", "parent_id": "fictional-inbox",
            "readback_sha256": self.observations_hash}
        write_json(self.uploads_path, self.uploads)
        result = archive.queue_plan(self.output, self.manifest_path, self.config_path, self.uploads_path,
                                    self.request_directory, candidate_path=staged / "candidate_manifest.json")
        request = json.loads((self.request_directory / "sync_request.json").read_bytes())
        self.assertEqual(first["request_id"], result["request_id"])
        self.assertEqual(request["candidate_manifest"]["file_sha256"], self.observations_hash)
        self.assertEqual(request["expected_manifest_sha256"], hashlib.sha256(self.manifest_path.read_bytes()).hexdigest())
        self.assertEqual(supplied.read_bytes(), raw)
        self.assert_sources_unchanged()

    def test_staged_binary_output_keeps_utf8_crlf_and_cannot_overwrite(self):
        path = self.directory / "new-staged.json"
        raw = '{\r\n  "learner": "虚构学习者",\r\n  "note": "unchanged"\r\n}\r\n'.encode("utf-8")
        archive._write_staged_bytes(path, raw)
        self.assertEqual(path.read_bytes(), raw)
        with self.assertRaises(FileExistsError):
            archive._write_staged_bytes(path, b"replacement")
        self.assertEqual(path.read_bytes(), raw)

    def test_staged_binary_output_rejects_linked_parent(self):
        target = self.directory / "real-directory"
        target.mkdir()
        link = self.directory / "linked-directory"
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Host does not permit symlinks")
        with self.assertRaises((OSError, ValueError)):
            archive._write_staged_bytes(link / "output.json", b"{}\n")
        self.assertEqual(list(target.iterdir()), [])

    def test_queue_rejects_wrong_folder_or_mismatched_readback(self):
        self.queue_inputs()
        for field, wrong in (("parent_id", "unrelated-folder"), ("readback_sha256", "0" * 64)):
            bad = copy.deepcopy(self.uploads)
            bad["files"]["event"][field] = wrong
            write_json(self.uploads_path, bad)
            with self.assertRaises(ValueError):
                self.candidate_plan()
            self.assertFalse(self.candidate_directory.exists())

    def test_queue_disabled_or_other_publisher_stays_pending(self):
        self.queue_inputs()
        for name, change in (("disabled", {"enabled": False}), ("direct", {"publisher_mode": "direct_api"})):
            config = {**self.config, **change}
            write_json(self.config_path, config)
            result = archive.queue_plan(self.output, self.manifest_path, self.config_path, self.uploads_path, self.directory / name)
            self.assertEqual(result["status"], "pending_sync")
            self.assertEqual(result["files"], {})
            self.assertFalse(result["cloud_write_performed"])

    def test_queue_rejects_advanced_manifest_and_reused_source_id(self):
        self.queue_inputs()
        original_manifest = self.manifest_path.read_bytes()
        self.manifest_path.write_bytes(original_manifest + b" ")
        with self.assertRaisesRegex(ValueError, "advanced or changed"):
            self.candidate_plan()
        self.manifest_path.write_bytes(original_manifest)
        self.uploads["files"]["checkpoint"]["file_id"] = self.manifest["current_checkpoint"]["file_id"]
        write_json(self.uploads_path, self.uploads)
        with self.assertRaisesRegex(ValueError, "separate new file IDs"):
            self.candidate_plan()

    def test_queue_does_not_accept_a_rewritten_candidate(self):
        self.queue_inputs()
        first = self.candidate_plan()
        candidate_path = self.candidate_directory / "candidate_manifest.json"
        candidate = json.loads(candidate_path.read_text())
        candidate["files"] = {"invented": "wrong"}
        changed = write_json(self.directory / "altered-candidate.json", candidate)
        self.uploads["files"]["candidate_manifest"] = {
            "file_id": "fictional-uploaded-candidate", "parent_id": "fictional-inbox",
            "readback_sha256": hashlib.sha256(changed.read_bytes()).hexdigest()}
        write_json(self.uploads_path, self.uploads)
        with self.assertRaisesRegex(ValueError, "preserve the prepared"):
            archive.queue_plan(self.output, self.manifest_path, self.config_path, self.uploads_path,
                               self.request_directory, candidate_path=changed)
        self.assertFalse(self.request_directory.exists())
        self.assertIn("candidate_manifest.json", first["files"])

    def publisher_outcome(self, result):
        first = json.loads((self.candidate_directory / "receipt.json").read_text())
        files = []
        for identity, name, parent, path in (
            (self.config["manifest_file_id"], "manifest.json", self.config["hub_folder_id"], self.manifest_path),
            (self.manifest["current_checkpoint"]["file_id"], "original.json", self.config["checkpoints_folder_id"], self.state_path),
            ("fictional-uploaded-event", "event.json", self.config["events_folder_id"], self.output / "event.json"),
            ("fictional-uploaded-checkpoint", "checkpoint.json", self.config["checkpoints_folder_id"], self.output / "checkpoint.json"),
            ("fictional-uploaded-candidate", first["uploads"]["candidate_manifest"]["target_name"], self.config["inbox_folder_id"], self.candidate_directory / "candidate_manifest.json"),
            ("fictional-uploaded-request", result["uploads"]["sync_request"]["target_name"], self.config["inbox_folder_id"], self.request_directory / "sync_request.json"),
        ):
            # The provider hashes the stored UTF-8 bytes; universal-newline
            # decoding would silently turn a genuine CRLF source into LF.
            files.append({"id": identity, "name": name, "parent": parent,
                          "text": path.read_bytes().decode("utf-8")})
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
const context=vm.createContext({console});vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
const core=context.EnglishSync, input=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=t=>crypto.createHash('sha256').update(t,'utf8').digest('hex');
const records=new Map();let writes=0,created=0;
function put(id,name,parent,text){const r={id,name,parents:[parent],text,sha256:hash(text),byte_length:Buffer.byteLength(text),mime_type:'application/json',trashed:false};records.set(id,r);return {...r};}
for(const r of input.files)put(r.id,r.name,r.parent,r.text);
const store={
 read:id=>({...records.get(id)}),hashText:hash,
 fromText:(id,name,parent,text)=>({id,name,parents:[parent],text,sha256:hash(text),byte_length:Buffer.byteLength(text),mime_type:'application/json',trashed:false}),
 findOne:(parent,name)=>{const r=[...records.values()].find(r=>r.parents[0]===parent&&r.name===name);return r?{...r}:null;},
 verifyConfiguration:c=>{const m=core.record(store.read(c.manifest_file_id),[c.hub_folder_id]);core.manifest(m,c);core.checkpoint(core.record(store.read(m.current_checkpoint.file_id),[c.checkpoints_folder_id],m.current_checkpoint.file_sha256),m,c);},
 listRequests:parent=>[...records.values()].filter(r=>r.parents[0]===parent&&r.name.startsWith('sync-request-')).map(r=>({id:r.id})),
 readCurrent:c=>store.read(c.manifest_file_id),
 writeManifest:(c,text)=>{put(c.manifest_file_id,'manifest.json',c.hub_folder_id,text);writes++;},
 createVerified:(parent,name,text)=>{const old=store.findOne(parent,name);if(old){if(old.sha256!==hash(text))throw Error('collision');return old;}return put('created-'+(++created),name,parent,text);},
 archiveInputs:(c,...ids)=>{for(const id of ids)records.get(id).parents=[c.journal_folder_id];}
};
const outcome=core.process(input.config,store,()=>Date.parse('2026-12-07T00:00:00Z'));
process.stdout.write(JSON.stringify({outcome,writes}));
'''
        run = subprocess.run([shutil.which("node"), "-e", script, str(ROOT / "tools/apps-script-sync/Code.gs")],
                             input=json.dumps({"config": self.config, "files": files}), capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    @unittest.skipUnless(shutil.which("node"), "Publisher interoperability requires Node.js")
    def test_generated_request_passes_existing_apps_script_publisher(self):
        self.queue_inputs()
        outcome = self.publisher_outcome(self.request_plan())
        self.assertEqual(outcome["outcome"]["status"], "verified", outcome)
        self.assertEqual(outcome["writes"], 1)

    @unittest.skipUnless(shutil.which("node"), "Publisher interoperability requires Node.js")
    def test_crlf_originals_pass_existing_apps_script_publisher(self):
        self.use_crlf_source_files()
        self.queue_inputs()
        outcome = self.publisher_outcome(self.request_plan())
        self.assertEqual(outcome["outcome"]["status"], "verified", outcome)
        self.assertEqual(outcome["writes"], 1)
        self.assert_sources_unchanged()


if __name__ == "__main__":
    unittest.main()

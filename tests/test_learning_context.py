"""The compact route is an index; necessary teaching remains in the work file."""
import copy
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_curriculum_runtime import engine, SKILL_ROOT

SPEC = importlib.util.spec_from_file_location("learning_context_under_test", SKILL_ROOT / "scripts/learning_context.py")
context = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(context)


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.state = engine.new_state("Fictional context test")
        self.bank = context.vocabulary_assessment.load_bank()
        self.session = context.vocabulary_assessment.start_session(self.bank, self.state["learner_id"], seed=42)

    def test_context_retains_frozen_cursor_without_answers_history_or_definitions(self):
        state_before, session_before = copy.deepcopy(self.state), copy.deepcopy(self.session)
        packet = context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=self.session, bank=self.bank)
        self.assertEqual(packet["vocabulary"]["planned"], 60)
        self.assertEqual(packet["vocabulary"]["next_item_id"], self.session["planned_item_ids"][0])
        self.assertEqual(packet["vocabulary"]["base_session_sha256"], context.vocabulary_assessment.digest(self.session))
        for name in ("responses", "ratings", "definition", "answer_key", "event_history", "assessments"):
            self.assertNotIn('"' + name + '"', context.encoded(packet).decode())
        self.assertLess(len(context.encoded(packet)), context.MAX_ROUTE_BYTES)
        self.assertFalse(packet["cloud_readback_performed"])
        self.assertEqual(self.state, state_before)
        self.assertEqual(self.session, session_before)

    def test_a_complete_unreviewed_session_still_requires_semantic_review(self):
        session = self.session
        for item in session["planned_item_ids"]:
            session = context.vocabulary_assessment.record_response(session, self.bank, item, "fictional response")
        packet = context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=session, bank=self.bank)
        self.assertEqual(packet["action"], "review_actual_answers")
        self.assertEqual(packet["vocabulary"]["pending_semantic_reviews"], 60)

    def test_other_learner_is_rejected(self):
        self.session["learner_id"] = "another-fictional-learner"
        with self.assertRaisesRegex(ValueError, "another learner"):
            context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=self.session, bank=self.bank)

    def test_work_preserves_native_orchestrator_packet(self):
        import teaching_orchestrator
        self.assertEqual(context.work(self.state), teaching_orchestrator.next_step(self.state))

    def test_complete_unknowns_and_multiple_pending_sessions_are_not_confused(self):
        unknown = self.session
        for item in unknown["planned_item_ids"]:
            unknown = context.vocabulary_assessment.record_response(unknown, self.bank, item, unknown=True)
        packet = context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=unknown, bank=self.bank)
        self.assertEqual(packet["action"], "deliver_measured_result")
        self.assertEqual(packet["vocabulary"]["pending_semantic_reviews"], 0)
        second = context.vocabulary_assessment.start_session(self.bank, self.state["learner_id"], seed=43)
        self.state["vocabulary_sessions"] = [context.education_platform.snapshot(s, session_id=s["session_id"], revision=0,
                    occurred_at=engine.now()) for s in (self.session, second)]
        ambiguous = context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary")
        self.assertEqual(ambiguous["action"], "select_existing_session")
        self.assertEqual(set(ambiguous["session_ids"]), {self.session["session_id"], second["session_id"]})

    def test_historical_saved_state_is_not_a_live_cloud_claim(self):
        self.state["sync"].update(status="verified", last_verified_at="2026-01-01T00:00:00Z")
        packet = context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary")
        self.assertEqual(packet["checkpoint_sync_status"], "verified")
        self.assertEqual(packet["save_status_scope"], "checkpoint_history_not_current_cloud_readback")
        self.assertFalse(packet["cloud_readback_performed"])

    def test_progressive_entry_and_preserved_contract_links_resolve(self):
        for relative in ("SKILL.md", "references/efficient-execution.md", "references/teaching-contract.md"):
            path = SKILL_ROOT / relative
            for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if target.startswith(("https://", "http://", "#")):
                    continue
                with self.subTest(file=relative, target=target):
                    self.assertTrue((path.parent / target.split("#", 1)[0]).exists())

    def test_explicit_old_session_cannot_repeat_archived_answers(self):
        session = context.vocabulary_assessment.record_response(self.session, self.bank,
                    self.session["planned_item_ids"][0], "fictional original answer")
        row = context.education_platform.snapshot(session, session_id=session["session_id"], revision=0,
                    occurred_at=engine.now())
        self.state["vocabulary_sessions"] = [row]
        with self.assertRaises(ValueError):
            context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=self.session, bank=self.bank)
        extended = context.vocabulary_assessment.record_response(session, self.bank,
                    session["planned_item_ids"][1], "fictional second answer")
        packet = context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=extended, bank=self.bank)
        self.assertEqual(packet["vocabulary"]["answered"], 2)
        altered = copy.deepcopy(extended)
        altered["responses"][0]["answer"] = "rewritten first answer"
        with self.assertRaises(ValueError):
            context.context(self.state, checkpoint_sha256="a" * 64, purpose="vocabulary", session=altered, bank=self.bank)

    def test_cli_keeps_checkpoint_bytes_and_writes_exact_work(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state.json"
            raw = json.dumps(self.state, ensure_ascii=False, indent=2).encode()
            state.write_bytes(raw)
            output = root / "work.json"
            command = [sys.executable, "-B", str(SKILL_ROOT / "scripts/learning_context.py"), "work", "--state", str(state), "--out", str(output)]
            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), context.work(self.state))
            self.assertLess(len(result.stdout.encode()), 1024)
            self.assertEqual(state.read_bytes(), raw)
            repeat = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(repeat.returncode, 2)


if __name__ == "__main__":
    unittest.main()

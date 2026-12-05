"""A past readback receipt must bind to the exact selected learner checkpoint."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
sys.dont_write_bytecode = True
import learning_engine as engine


class VerificationReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.state = engine.new_state("Fictional learner", "UTC")
        self.state["revision"] = 4
        self.state["sync"]["status"] = "pending_sync"
        self.state["sync"]["manifest_file_id"] = "fictional-manifest"
        self.raw = (json.dumps(self.state, ensure_ascii=False, indent=2) + "\n").encode()
        self.checkpoint = self.directory / "checkpoint.json"
        self.checkpoint.write_bytes(self.raw)
        self.receipt_path = self.directory / "receipt.json"
        self.receipt = {
            "scope": "archive_pointer", "status": "verified", "provider": "fictional-cloud",
            "learner_id": self.state["learner_id"], "revision": 4,
            "manifest_file_id": "fictional-manifest", "checkpoint_file_id": "fictional-checkpoint",
            "checkpoint_sha256": hashlib.sha256(self.raw).hexdigest(),
            "last_event_id": self.state["event_ids"][-1] if self.state["event_ids"] else None,
            "verified_at": "2026-01-10T10:00:00+00:00", "derived_views": "stale",
        }

    def context(self, receipt=None):
        self.receipt_path.write_text(json.dumps(receipt or self.receipt), encoding="utf-8")
        return engine.verification_context(self.receipt_path, self.state, self.checkpoint)

    def test_pending_checkpoint_can_use_bound_readback_without_modification(self):
        before = copy.deepcopy(self.state)
        context = self.context()
        self.assertTrue(context["verified"])
        self.assertEqual(context["manifest_revision"], 4)
        self.assertEqual(context["derived_views"], "stale")
        self.assertEqual(self.state, before)
        self.assertEqual(self.checkpoint.read_bytes(), self.raw)

    def test_wrong_identity_scope_time_or_source_cannot_show_verified(self):
        cases = {
            "learner_id": "another-learner", "revision": 5,
            "manifest_file_id": "another-manifest", "checkpoint_file_id": "",
            "checkpoint_sha256": "0" * 64, "last_event_id": "unapplied-event",
            "scope": "runtime_self_check", "status": "pending_sync",
            "verified_at": "2026-01-10T10:00:00", "provider": None,
        }
        for key, value in cases.items():
            with self.subTest(key=key):
                receipt = {**self.receipt, key: value}
                with self.assertRaises(ValueError):
                    self.context(receipt)

    def test_reformatted_checkpoint_requires_new_raw_byte_receipt(self):
        self.checkpoint.write_text(json.dumps(self.state), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "byte hash differs"):
            self.context()

    def test_loaded_state_must_match_source_file(self):
        self.state["profile"]["display_name"] = "Changed name"
        with self.assertRaisesRegex(ValueError, "changed after"):
            self.context()

    def test_duplicate_receipt_keys_are_rejected(self):
        text = json.dumps(self.receipt)
        self.receipt_path.write_text(text[:-1] + ', "revision": 4}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate verification"):
            engine.verification_context(self.receipt_path, self.state, self.checkpoint)

    def test_receipt_needs_original_bytes_even_for_direct_render(self):
        with self.assertRaisesRegex(ValueError, "original checkpoint"):
            engine.verification_context(self.receipt_path, self.state, None)


if __name__ == "__main__":
    unittest.main()

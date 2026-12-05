"""Partial diagnostic recovery and view freshness, using fictional records only."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
import learning_archive as archive
import learning_engine as engine


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return archive.raw_hash(path.read_bytes())


class PartialSupersessionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.events = self.root / "events"
        self.events.mkdir()
        self.checkpoint = self.root / "checkpoint.json"
        self.manifest_path = self.root / "manifest.json"
        self.partial_path = self.events / "partial.json"
        self.completed_path = self.events / "completed.json"
        self.state = engine.new_state("Fictional learner", "Asia/Shanghai")
        self.state.update(learner_id="fictional-learner", revision=3, status="diagnosing",
                          diagnostic={"reserved_goal_id": "fictional-goal",
                                      "goal_intent": {"summary": "Read fictional travel notices"},
                                      "routing_screen": {}, "blocks": [], "source_event_ids": [],
                                      "next_block": "baseline_reading_20"})
        self.state_hash = write_json(self.checkpoint, self.state)
        self.manifest = {"learner_id": self.state["learner_id"], "schema_version": "1.0",
                         "protocol_version": "1.0.1", "revision": 3, "last_event_id": None,
                         "current_checkpoint": {"file_id": "fictional-r3", "file_sha256": self.state_hash},
                         "derived_views": {"status": "verified", "checkpoint_revision": 3,
                                           "verified_at": "2026-01-01T08:00:00Z",
                                           "receipt_file_id": "fictional-receipt",
                                           "extension": {"keep": True}}}
        write_json(self.manifest_path, self.manifest)
        form = {"form_id": "fictional-reading-form", "protocol_version": "1.0.1",
                "reserved_goal_id": "fictional-goal", "domain": "reading",
                "status": "frozen_for_administration", "items": []}
        form_hash = write_json(self.root / "form.json", form)
        self.index_path = self.root / "evidence-index.json"
        write_json(self.index_path, {form["form_id"]: {"path": "form.json", "sha256": form_hash,
                                                       "file_id": "fictional-form-file"}})
        common = {"learner_id": self.state["learner_id"], "protocol_version": "1.0.1",
                  "reserved_goal_id": "fictional-goal", "form_id": form["form_id"], "domain": "reading",
                  "conditions": {"independent": True, "unseen": True, "dictionary": False}}
        responses = [{"item_id": f"fictional-q-{i}", "response": f"fictional answer {i}",
                      "score": int(i != 2), "max_score": 1, "valid": True} for i in range(1, 5)]
        responses[0]["note"] = "Fictional uncertainty"
        responses[0]["extension"] = {"keep": [True, 1, "one"]}
        self.partial = {**copy.deepcopy(common), "id": "fictional-partial", "kind": "baseline_block_partial",
                        "base_revision": 2, "occurred_at": "2026-01-01T09:00:00Z",
                        "responses": copy.deepcopy(responses[:2]),
                        "partial_score": {"correct": 1, "answered": 2, "total_in_form": 4},
                        "next_items": ["fictional-q-3", "fictional-q-4"]}
        self.completed = {**copy.deepcopy(common), "event_id": "fictional-completed",
                          "kind": "baseline_block_completed", "base_revision": 3,
                          "base_checkpoint_sha256": self.state_hash, "occurred_at": "2026-01-01T10:00:00Z",
                          "form_sha256": form_hash, "responses": responses,
                          "score": {"correct": 3, "total": 4, "ratio": 0.75},
                          "supersedes_partial_event_id": self.partial["id"],
                          "next_block": "baseline_listening_20"}
        write_json(self.partial_path, self.partial)
        write_json(self.completed_path, self.completed)

    def inspect(self):
        return archive.inspect_archive(self.manifest_path, self.checkpoint, self.events, self.state["learner_id"])

    def restore(self, bundle=None):
        return archive.restore_archive(bundle or self.inspect(),
                                       forms=archive.checked_index(self.index_path, "form_id"))

    def advance_to_applied(self, preserve_superseded=True):
        bundle = self.inspect()
        state, _ = self.restore(bundle)
        if not preserve_superseded:
            for entry in state["restoration_history"]:
                entry.pop("superseded_events", None)
        write_json(self.checkpoint, state)
        manifest = archive.publish_manifest(self.manifest, self.checkpoint, file_id="fictional-r4",
                                            observed_manifest_sha256=bundle["manifest_sha256"])
        write_json(self.manifest_path, manifest)
        return state, manifest

    def assert_blocked(self, partial=None, completed=None):
        write_json(self.partial_path, self.partial if partial is None else partial)
        write_json(self.completed_path, self.completed if completed is None else completed)
        original = {p: p.read_bytes() for p in self.root.rglob("*.json")}
        try:
            bundle = self.inspect()
        except ValueError:
            pass
        else:
            self.assertTrue(bundle["blockers"])
            self.assertEqual(bundle["superseded_events"], [])
            with self.assertRaises(ValueError):
                self.restore(bundle)
        self.assertEqual(original, {p: p.read_bytes() for p in original})

    def test_pending_completion_at_r3_preserves_original_partial_without_applying_it(self):
        original = {p: p.read_bytes() for p in self.root.rglob("*.json")}
        bundle = self.inspect()
        self.assertEqual(bundle["blockers"], [])
        self.assertEqual([r["event_id"] for r in bundle["pending_events"]], [self.completed["event_id"]])
        kept = bundle["superseded_events"][0]
        self.assertEqual(kept["event"], self.partial)
        self.assertEqual(kept["source"]["file_sha256"], archive.raw_hash(self.partial_path.read_bytes()))
        self.assertEqual(kept["superseded_by_event_id"], self.completed["event_id"])
        self.assertIn(self.partial["id"], bundle["source_event_ids"])
        restored, report = self.restore(bundle)
        self.assertEqual(restored["revision"], 4)
        self.assertEqual(restored["event_ids"], [self.completed["event_id"]])
        self.assertEqual([r["event_id"] for r in restored["event_history"]], [self.completed["event_id"]])
        self.assertEqual(restored["diagnostic"]["next_block"], "baseline_listening_20")
        self.assertEqual(restored["restoration_history"][-1]["superseded_events"], bundle["superseded_events"])
        self.assertFalse(report["cloud_write_performed"])
        self.assertEqual(report["superseded_event_ids"], [self.partial["id"]])
        self.assertNotIn("fictional answer", json.dumps(report))
        self.assertEqual(engine.validate(restored), [])
        self.assertEqual(original, {p: p.read_bytes() for p in original})

    def test_already_applied_completion_at_r4_does_not_change_checkpoint(self):
        state, _ = self.advance_to_applied(preserve_superseded=False)
        before = self.checkpoint.read_bytes()
        bundle = self.inspect()
        self.assertEqual(bundle["pending_events"], [])
        self.assertEqual(bundle["blockers"], [])
        self.assertEqual(len(bundle["superseded_events"]), 1)
        restored, report = self.restore(bundle)
        self.assertEqual(restored, state)
        self.assertFalse(report["changed"])
        self.assertEqual(report["superseded_event_ids"], [self.partial["id"]])
        self.assertNotIn(self.partial["id"], restored["event_ids"])
        self.assertEqual(self.checkpoint.read_bytes(), before)

    def test_preserved_sources_support_checkpoint_only_reinspection(self):
        state, _ = self.advance_to_applied()
        self.partial_path.unlink()
        self.completed_path.unlink()
        bundle = self.inspect()
        self.assertEqual(bundle["blockers"], [])
        self.assertEqual(bundle["superseded_events"][0]["event"], self.partial)
        self.assertEqual(bundle["superseded_events"][0]["source"]["filename"], "partial.json")
        self.assertEqual(self.restore(bundle)[0], state)

    def test_same_event_file_copies_do_not_become_multiple_claimants(self):
        write_json(self.events / "completed-copy.json", self.completed)
        write_json(self.events / "partial-copy.json", self.partial)
        bundle = self.inspect()
        self.assertEqual(bundle["blockers"], [])
        self.assertCountEqual(bundle["duplicate_event_ids"], [self.completed["event_id"], self.partial["id"]])
        self.assertEqual(len(bundle["superseded_events"]), 1)

    def test_original_provider_sources_are_retained_in_supersession_evidence(self):
        index = self.root / "event-index.json"
        write_json(index, {
            self.partial["id"]: {"path": "events/partial.json",
                                 "sha256": archive.raw_hash(self.partial_path.read_bytes()),
                                 "file_id": "fictional-partial-file", "url": "https://example.invalid/partial"},
            self.completed["event_id"]: {"path": "events/completed.json",
                                         "sha256": archive.raw_hash(self.completed_path.read_bytes()),
                                         "file_id": "fictional-completed-file"}})
        bundle = archive.inspect_archive(self.manifest_path, self.checkpoint, self.events,
                                         self.state["learner_id"], event_index=index)
        kept = bundle["superseded_events"][0]
        self.assertEqual(kept["source"]["file_id"], "fictional-partial-file")
        self.assertEqual(kept["source"]["url"], "https://example.invalid/partial")
        self.assertEqual(kept["superseding_source"]["file_id"], "fictional-completed-file")

    def test_identity_protocol_goal_form_domain_and_conditions_must_match(self):
        for field in ("learner_id", "protocol_version", "reserved_goal_id", "form_id", "domain", "conditions"):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.partial)
                changed[field] = {"independent": False} if field == "conditions" else "mismatched-fictional-value"
                self.assert_blocked(partial=changed)
        for field in ("reserved_goal_id", "form_id", "conditions"):
            with self.subTest(missing=field):
                changed = copy.deepcopy(self.partial)
                changed.pop(field)
                self.assert_blocked(partial=changed)

    def test_typed_conditions_and_every_original_response_field_are_preserved(self):
        changed = copy.deepcopy(self.completed)
        changed["conditions"]["independent"] = 1
        self.assert_blocked(completed=changed)
        for field, value in (("response", "changed"), ("score", 0), ("valid", 1),
                             ("note", "changed"), ("extension", {"keep": [1, 1, "one"]})):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.completed)
                changed["responses"][0][field] = value
                self.assert_blocked(completed=changed)
        changed = copy.deepcopy(self.completed)
        changed["responses"][0].pop("note")
        self.assert_blocked(completed=changed)

    def test_missing_duplicated_or_empty_responses_remain_blocked(self):
        for variant in ([], self.completed["responses"][1:],
                        self.completed["responses"] + [self.completed["responses"][0]]):
            with self.subTest(count=len(variant)):
                changed = copy.deepcopy(self.completed)
                changed["responses"] = copy.deepcopy(variant)
                self.assert_blocked(completed=changed)
        changed = copy.deepcopy(self.partial)
        changed["responses"].append(copy.deepcopy(changed["responses"][0]))
        self.assert_blocked(partial=changed)

    def test_score_summaries_counts_and_resume_cursor_must_agree(self):
        for field, value in (("correct", 0), ("answered", 3), ("answered", True), ("total_in_form", 99)):
            with self.subTest(field=field, value=value):
                changed = copy.deepcopy(self.partial)
                changed["partial_score"][field] = value
                self.assert_blocked(partial=changed)
        changed = copy.deepcopy(self.partial)
        changed["next_items"] = ["fictional-q-3", "fictional-q-3"]
        self.assert_blocked(partial=changed)
        for field, value in (("correct", 4), ("total", 5), ("ratio", 0.1)):
            changed = copy.deepcopy(self.completed)
            changed["score"][field] = value
            self.assert_blocked(completed=changed)

    def test_completion_without_explicit_reference_cannot_hide_a_partial(self):
        changed = copy.deepcopy(self.completed)
        changed.pop("supersedes_partial_event_id")
        self.assert_blocked(completed=changed)

    def test_missing_original_partial_source_blocks_an_unverified_claim(self):
        self.partial_path.unlink()
        bundle = self.inspect()
        self.assertEqual(bundle["superseded_events"], [])
        self.assertTrue(any("source is unavailable" in b for b in bundle["blockers"]))
        with self.assertRaises(ValueError):
            self.restore(bundle)

    def test_invalid_reference_kind_checkpoint_or_chronology_is_blocked(self):
        variants = (("supersedes_partial_event_id", None), ("supersedes_partial_event_id", "fictional-completed"),
                    ("kind", "checkpoint_delta"), ("base_revision", 2),
                    ("base_checkpoint_sha256", "0" * 64), ("occurred_at", "2026-01-01T08:00:00Z"),
                    ("occurred_at", "invalid-time"))
        for field, value in variants:
            with self.subTest(field=field, value=value):
                changed = copy.deepcopy(self.completed)
                changed[field] = value
                self.assert_blocked(completed=changed)

    def test_two_pending_completion_ids_cannot_claim_the_same_partial(self):
        other = copy.deepcopy(self.completed)
        other["event_id"] = "fictional-second-completion"
        write_json(self.events / "second.json", other)
        bundle = self.inspect()
        self.assertEqual(bundle["superseded_events"], [])
        self.assertTrue(any("multiple completion events" in b for b in bundle["blockers"]))
        with self.assertRaises(ValueError):
            self.restore(bundle)

    def test_new_claim_cannot_override_an_already_applied_completion(self):
        self.advance_to_applied()
        other = copy.deepcopy(self.completed)
        other.update(event_id="fictional-new-claim", base_revision=4,
                     base_checkpoint_sha256=archive.raw_hash(self.checkpoint.read_bytes()))
        write_json(self.events / "second.json", other)
        bundle = self.inspect()
        self.assertEqual(bundle["superseded_events"], [])
        self.assertTrue(any("multiple completion events" in b for b in bundle["blockers"]))
        with self.assertRaises(ValueError):
            self.restore(bundle)

    def test_applied_completion_must_match_the_checkpoint_block(self):
        state, manifest = self.advance_to_applied()
        state["diagnostic"]["blocks"][0]["responses"][0]["response"] = "conflicting answer"
        manifest["current_checkpoint"]["file_sha256"] = write_json(self.checkpoint, state)
        write_json(self.manifest_path, manifest)
        bundle = self.inspect()
        self.assertEqual(bundle["superseded_events"], [])
        self.assertTrue(any("checkpoint diagnostic block" in b for b in bundle["blockers"]))
        with self.assertRaises(ValueError):
            self.restore(bundle)

    def test_preserved_partial_hash_or_changed_original_is_not_trusted(self):
        state, manifest = self.advance_to_applied()
        pristine = copy.deepcopy(state)
        for rehash in (False, True):
            with self.subTest(rehash=rehash):
                changed = copy.deepcopy(pristine)
                record = changed["restoration_history"][-1]["superseded_events"][0]
                record["event"]["responses"][0]["response"] = "tampered answer"
                if rehash:
                    record["content_sha256"] = engine.digest(record["event"])
                manifest["current_checkpoint"]["file_sha256"] = write_json(self.checkpoint, changed)
                write_json(self.manifest_path, manifest)
                with self.assertRaises(ValueError):
                    self.inspect()

    def test_publication_marks_views_stale_and_preserves_old_verification(self):
        before = copy.deepcopy(self.manifest)
        _, published = self.advance_to_applied()
        self.assertEqual(published["derived_views"]["status"], "pending_refresh")
        self.assertEqual(published["derived_views"]["target_checkpoint_revision"], 4)
        for field, value in before["derived_views"].items():
            if field != "status":
                self.assertEqual(published["derived_views"][field], value)
        self.assertEqual(self.manifest, before)
        self.assertEqual(published["previous_checkpoint"]["file_id"], "fictional-r3")


if __name__ == "__main__":
    unittest.main()

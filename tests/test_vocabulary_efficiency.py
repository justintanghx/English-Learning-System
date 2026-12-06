"""Batch transport must preserve the original measurement and evidence rules."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_vocabulary_assessment import TOOL, import_synthetic_vst, started, vocab


ANSWER_TIME = "2026-12-06T01:00:00Z"
RATING_TIME = "2026-12-06T01:10:00Z"


def answer_bundle(session, rows):
    return {"schema": "vocabulary-response-batch-1.0", **vocab.session_binding(session),
            "responses": rows}


def rating_bundle(session, rows):
    return {"schema": "vocabulary-rating-batch-1.0", **vocab.session_binding(session),
            "rater": "fictional-teacher-for-transport-regression", "ratings": rows}


def answer_rows(session):
    return [{"item_id": item_id, "answer": "fictional response " + item_id,
             "unknown": False, "assistance": "none", "responded_at": ANSWER_TIME}
            for item_id in session["planned_item_ids"]]


def rating_rows(session):
    return [{"item_id": row["item_id"], "correct": index % 3 != 0,
             "rationale": "Fictional judgment for " + row["item_id"] + "; no real learner is assessed.",
             "rated_at": RATING_TIME}
            for index, row in enumerate(session["responses"]) if not row["unknown"]]


class VocabularyBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = vocab.load_bank()

    def setUp(self):
        # The reported real task was 30 items; these are independent fictional
        # data, drawn from the complete unchanged bank using the original API.
        self.session = started(self.bank, sample=10)

    def test_batches_equal_sequential_answers_ratings_and_complete_report(self):
        rows = answer_rows(self.session)
        rows[2].update(answer="", unknown=True, assistance="dictionary")
        original = copy.deepcopy(self.session)
        sequential = self.session
        for row in rows:
            sequential = vocab.record_response(sequential, self.bank, **row)
        batched = vocab.record_responses(self.session, self.bank, answer_bundle(self.session, rows))
        self.assertEqual(sequential, batched)
        self.assertEqual(original, self.session)
        ratings = rating_rows(batched)
        ratings[1]["alternate_sense_source"] = "https://example.invalid/fictional-sense"
        bundle = rating_bundle(batched, ratings)
        for row in ratings:
            sequential = vocab.rate_response(sequential, self.bank, rater=bundle["rater"], **row)
        rated = vocab.rate_responses(batched, self.bank, bundle)
        self.assertEqual(sequential, rated)
        self.assertEqual(vocab.score_session(sequential, self.bank), vocab.score_session(rated, self.bank))
        self.assertEqual(original["planned_item_ids"], rated["planned_item_ids"])
        self.assertEqual(original["plan_sha256"], rated["plan_sha256"])

    def test_bad_middle_answer_cannot_commit_part_of_a_batch(self):
        rows = answer_rows(self.session)[:5]
        rows[3]["item_id"] = rows[4]["item_id"]
        original = copy.deepcopy(self.session)
        with self.assertRaises(vocab.VocabularyError):
            vocab.record_responses(self.session, self.bank, answer_bundle(self.session, rows))
        self.assertEqual(original, self.session)

    def test_response_batch_rejects_stale_or_foreign_bindings(self):
        bundle = answer_bundle(self.session, answer_rows(self.session)[:5])
        for key in vocab.session_binding(self.session):
            wrong = copy.deepcopy(bundle)
            wrong[key] = "wrong-binding"
            with self.subTest(key=key), self.assertRaises(vocab.VocabularyError):
                vocab.record_responses(self.session, self.bank, wrong)
        changed = vocab.record_response(self.session, self.bank, **bundle["responses"][0])
        with self.assertRaises(vocab.VocabularyError):
            vocab.record_responses(changed, self.bank, bundle)

    def test_missing_or_malformed_rows_cannot_be_guessed(self):
        for rows in (None, [], [None], ["known"], [{"item_id": self.session["planned_item_ids"][0]}]):
            with self.subTest(rows=rows), self.assertRaises(vocab.VocabularyError):
                vocab.record_responses(self.session, self.bank, answer_bundle(self.session, rows))

    def test_batch_rating_requires_actual_boolean_reason_and_named_rater(self):
        answered = vocab.record_responses(self.session, self.bank, answer_bundle(self.session, answer_rows(self.session)[:5]))
        good = rating_bundle(answered, rating_rows(answered))
        variants = []
        for field, bad in (("correct", 1), ("correct", None), ("rationale", ""), ("rationale", None)):
            invalid = copy.deepcopy(good)
            invalid["ratings"][-1][field] = bad
            variants.append(invalid)
        invalid = copy.deepcopy(good)
        invalid["rater"] = ""
        variants.append(invalid)
        invalid = copy.deepcopy(good)
        invalid["ratings"].append(copy.deepcopy(invalid["ratings"][0]))
        variants.append(invalid)
        invalid = copy.deepcopy(good)
        invalid["base_session_sha256"] = "0" * 64
        variants.append(invalid)
        frozen = copy.deepcopy(answered)
        for invalid in variants:
            with self.subTest(invalid=invalid), self.assertRaises(vocab.VocabularyError):
                vocab.rate_responses(answered, self.bank, invalid)
            self.assertEqual(frozen, answered)

    def test_unknown_is_scored_by_existing_rule_and_never_semantically_rated(self):
        rows = answer_rows(self.session)[:5]
        rows[0].update(answer="", unknown=True)
        answered = vocab.record_responses(self.session, self.bank, answer_bundle(self.session, rows))
        self.assertEqual(1, vocab.score_session(answered, self.bank)["completion"]["scored"])
        bad_rating = {"item_id": rows[0]["item_id"], "correct": True, "rationale": "Cannot override explicit unknown"}
        with self.assertRaises(vocab.VocabularyError):
            vocab.rate_responses(answered, self.bank, rating_bundle(answered, [bad_rating]))

    def test_compact_pages_preserve_all_semantic_evidence_and_pending_answers(self):
        answered = vocab.record_responses(self.session, self.bank, answer_bundle(self.session, answer_rows(self.session)))
        full = vocab.teacher_review_packet(answered, self.bank)
        compact = vocab.teacher_review_packet(answered, self.bank, compact=True)
        self.assertEqual(30, compact["pending_total"])
        self.assertEqual(20, compact["included"])
        self.assertEqual(10, compact["pending_after_packet"])
        self.assertEqual(full["rubric"], compact["rubric"])
        self.assertEqual(vocab.digest(answered), compact["base_session_sha256"])
        for actual, expected in zip(compact["pending"], full["pending"]):
            self.assertEqual(actual, [expected[key] for key in compact["columns"]])
        rated = vocab.rate_responses(answered, self.bank, rating_bundle(answered, rating_rows(answered)[:20]))
        next_page = vocab.teacher_review_packet(rated, self.bank, compact=True)
        self.assertEqual(10, next_page["included"])
        self.assertEqual([row["item_id"] for row in full["pending"][20:]], [row[0] for row in next_page["pending"]])
        report = vocab.score_session(rated, self.bank)
        self.assertEqual(20, report["completion"]["scored"])
        self.assertIsNone(report["quantity_estimate"])

    def test_explicit_review_limit_cannot_change_frozen_sample(self):
        answered = vocab.record_responses(self.session, self.bank, answer_bundle(self.session, answer_rows(self.session)))
        frozen = copy.deepcopy(answered)
        for compact in (False, True):
            packet = vocab.teacher_review_packet(answered, self.bank, limit=5, compact=compact)
            self.assertEqual(5, len(packet["pending"]))
            self.assertEqual(25, packet["pending_after_packet"])
            self.assertEqual(frozen, answered)
        for limit in (0, -1, True, 1.5):
            with self.subTest(limit=limit), self.assertRaises(vocab.VocabularyError):
                vocab.teacher_review_packet(answered, self.bank, limit=limit)

    def test_full_vst_batch_preserves_all_140_answers_and_frozen_key(self):
        bank = import_synthetic_vst()
        session = started(bank)
        rows = [{"item_id": row["id"], "answer": row["answer"], "unknown": False,
                 "assistance": "none", "responded_at": ANSWER_TIME} for row in bank["items"]]
        batched = vocab.record_responses(session, bank, answer_bundle(session, rows))
        sequential = session
        for row in rows:
            sequential = vocab.record_response(sequential, bank, **row)
        self.assertEqual(sequential, batched)
        self.assertEqual(vocab.score_session(sequential, bank), vocab.score_session(batched, bank))
        self.assertEqual(140, len(batched["responses"]))
        with self.assertRaises(vocab.VocabularyError):
            vocab.rate_responses(batched, bank, rating_bundle(batched, rating_rows(batched)))


class VocabularyBatchCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.bank = vocab.load_bank()
        self.session = started(self.bank, sample=10)
        self.state_path = self.write("state.json", self.session)

    def write(self, name, value):
        path = self.directory / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(TOOL), *map(str, args)], capture_output=True, text=True, encoding="utf-8")

    def test_failed_batch_creates_no_partial_output_and_leaves_input_intact(self):
        rows = answer_rows(self.session)[:5]
        rows[-1]["item_id"] = "unplanned"
        bundle_path = self.write("invalid.json", answer_bundle(self.session, rows))
        destination = self.directory / "must-not-exist.json"
        before = self.state_path.read_bytes()
        result = self.run_cli("respond-batch", "--session", self.state_path, "--responses", bundle_path, "--out", destination)
        self.assertEqual(2, result.returncode, result.stdout)
        self.assertFalse(destination.exists())
        self.assertEqual(before, self.state_path.read_bytes())

    def test_cli_batches_produce_short_receipts_and_bound_original_ratings(self):
        rows = answer_rows(self.session)[:5]
        answers_path = self.write("answers.json", answer_bundle(self.session, rows))
        answered_path = self.directory / "answered.json"
        result = self.run_cli("respond-batch", "--session", self.state_path, "--responses", answers_path, "--out", answered_path)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("fictional response", result.stdout)
        receipt = json.loads(result.stdout)
        answered = json.loads(answered_path.read_text(encoding="utf-8"))
        self.assertEqual(vocab.digest(answered), receipt["base_session_sha256"])
        self.assertFalse(receipt["archive_written"])
        ratings_path = self.write("ratings.json", rating_bundle(answered, rating_rows(answered)))
        rated_path = self.directory / "rated.json"
        result = self.run_cli("rate-batch", "--session", answered_path, "--ratings", ratings_path, "--out", rated_path)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("Fictional judgment", result.stdout)
        rated = json.loads(rated_path.read_text(encoding="utf-8"))
        response_hashes = {row["item_id"]: row["response_sha256"] for row in answered["responses"]}
        self.assertEqual(5, len(rated["ratings"]))
        for row in rated["ratings"]:
            self.assertEqual(response_hashes[row["item_id"]], row["response_sha256"])
            self.assertTrue(row["rationale"])

    def test_long_reports_can_stay_in_files_and_existing_outputs_are_immutable(self):
        answered = vocab.record_responses(self.session, self.bank, answer_bundle(self.session, answer_rows(self.session)))
        self.state_path = self.write("answered.json", answered)
        for command, flags in (("teacher-review", ["--compact", "--limit", "5"]), ("score", []), ("next", [])):
            output = self.directory / (command + ".json")
            result = self.run_cli(command, "--session", self.state_path, *flags, "--out", output)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual({"saved": str(output)}, json.loads(result.stdout))
            original_bytes = output.read_bytes()
            repeated = self.run_cli(command, "--session", self.state_path, *flags, "--out", output)
            self.assertEqual(2, repeated.returncode)
            self.assertEqual(original_bytes, output.read_bytes())
        compact = json.loads((self.directory / "teacher-review.json").read_text(encoding="utf-8"))
        self.assertEqual(5, compact["included"])
        self.assertEqual(25, compact["pending_after_packet"])


if __name__ == "__main__":
    unittest.main()

"""Vocabulary measurement contract tests; all sessions and answers are fictional."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skills/learn-english-systematically/scripts/vocabulary_assessment.py"
SPEC = importlib.util.spec_from_file_location("vocabulary_assessment", TOOL)
vocab = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vocab)


def synthetic_recall_bank():
    bands = [{"id": f"b{i}", "label": f"fictional stratum {i}", "population": 10} for i in range(3)]
    return {"schema": "vocabulary-bank-1.0", "bank_id": "fictional-complete-population",
            "version": "test-1", "kind": "ngsl_meaning_recall", "construct": "fictional meaning recall",
            "unit": "fictional_headwords", "population": 30, "attribution": "Test fixture newly written for regression testing",
            "sources": [{"url": "https://example.invalid/fictional-list", "sha256": "0" * 64}],
            "bands": bands,
            "items": [{"id": f"b{b}-w{w}", "band": f"b{b}", "word": f"fictionalword{b}{w}",
                       "reference_definition": f"private anchor {b}{w}"} for b in range(3) for w in range(10)]}


def synthetic_vst_html():
    # No original research test text is redistributed in the test suite.
    body, keys = [], []
    for band in range(1, 15):
        for number in range(1, 11):
            body.append(f"<tr><td>{number}. FICTIONAL: This is newly invented test material.</td></tr>")
            for option in "abcd":
                body.append(f"<tr><td><b>{option}.</b><input type=radio name=Lk{band:02d}_Q{number} value={option}>invented option {option}</td></tr>")
        prefix = "if" if band == 1 else "else if"
        keys.append(f"{prefix} (i=={band - 1}){{var arr=['d','a','b','c','d','a','b','c','d','a','b'];}}")
    return ("<html><table>" + "".join(body) + "</table><script>" + "".join(keys) + "</script></html>").encode()


def import_synthetic_vst(raw=None):
    expected_items = [{"id": f"VST14-{band:02d}-{number:02d}", "band": f"{band:02d}k", "word": "FICTIONAL",
                       "stem": "This is newly invented test material.", "options": {o: f"invented option {o}" for o in "abcd"},
                       "answer": "abcdabcdab"[number - 1]} for band in range(1, 15) for number in range(1, 11)]
    return vocab.import_vst_html(raw or synthetic_vst_html(), expected_itemset_sha256=vocab.digest(expected_items))


def started(bank, sample=5):
    return vocab.start_session(bank, "fictional-learner", seed=42, sample_per_band=sample,
                               session_id="fictional-session", started_at="2026-12-06T00:00:00+00:00",
                               conditions={"independence": "learner_confirmed", "mode": "diagnostic"})


class VocabularyBankTests(unittest.TestCase):
    def test_bundled_population_and_definition_provenance_are_complete(self):
        bank = vocab.load_bank()
        self.assertEqual(2809, vocab.validate_bank(bank)["population"])
        self.assertEqual([1000, 1000, 809], [b["population"] for b in bank["bands"]])
        self.assertEqual(set(range(1, 2810)), {i["rank"] for i in bank["items"]})
        self.assertEqual("CC-BY-SA-4.0", bank["license"]["id"])
        self.assertEqual(2, len(bank["sources"]))
        self.assertTrue(next(i for i in bank["items"] if i["word"] == "email")["reference_definition"])

    def test_portable_chat_forms_reproduce_frozen_random_draw_and_exact_lookup(self):
        bank = vocab.load_bank()
        asset = json.loads((TOOL.parents[1] / "assets/vocabulary-ngsl-chat-forms.json").read_text())
        lookup = {i["id"]: i for i in bank["items"]}
        self.assertEqual(vocab.digest(bank), asset["bank_sha256"])
        self.assertTrue(asset["not_a_learner_record"])
        for form in asset["forms"]:
            expected = vocab.start_session(bank, "fictional-chat-user", seed=form["seed"], sample_per_band=20)
            self.assertEqual(expected["planned_item_ids"], form["planned_item_ids"])
            self.assertEqual([lookup[i] for i in form["planned_item_ids"]], form["teacher_key_items"])
            self.assertEqual(form["form_sha256"], vocab.digest({k: v for k, v in form.items() if k != "form_sha256"}))
        for population, rows in asset["interval_lookup"].items():
            for correct, interval in rows.items():
                self.assertEqual(interval, vocab.finite_population_interval(int(population), 20, int(correct), .05 / 3))

    def test_private_bank_resolution_is_offline_and_exact_version_bound(self):
        bank = import_synthetic_vst()
        session = started(bank)
        restored = vocab.load_bank_for_session(session, [{"id": "fictional-bank-record", "payload": bank}])
        self.assertEqual(bank, restored)
        restored["version"] = "mutated copy"
        self.assertNotEqual(bank["version"], restored["version"])
        with self.assertRaises(vocab.VocabularyError):
            vocab.load_bank_for_session(session, [])

    def test_convenience_bank_cannot_claim_full_sampling_population(self):
        bank = synthetic_recall_bank()
        bank["items"].pop()
        with self.assertRaises(vocab.VocabularyError):
            vocab.validate_bank(bank)

    def test_full_vst_import_is_static_and_source_bound(self):
        raw = synthetic_vst_html()
        bank = import_synthetic_vst(raw)
        self.assertEqual(140, len(bank["items"]))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), bank["sources"][0]["sha256"])
        self.assertEqual(["a", "b", "c", "d", "a", "b", "c", "d", "a", "b"], [i["answer"] for i in bank["items"][:10]])
        self.assertEqual("invented option c", bank["items"][0]["options"]["c"])

    def test_truncated_or_changed_vst_refuses_partial_import(self):
        for raw in (synthetic_vst_html().replace(b"i==13", b"i==99"),
                    synthetic_vst_html().replace(b"name=Lk14_Q10", b"name=missing")):
            with self.subTest(raw_length=len(raw)), self.assertRaises(vocab.VocabularyError):
                import_synthetic_vst(raw)


class VocabularySessionTests(unittest.TestCase):
    def setUp(self):
        self.bank = synthetic_recall_bank()
        self.session = started(self.bank)

    def test_sampling_is_frozen_reproducible_and_stratified(self):
        again = started(self.bank)
        self.assertEqual(self.session, again)
        selected = self.session["planned_item_ids"]
        self.assertEqual(15, len(set(selected)))
        self.assertEqual(["b0", "b1", "b2"], [i.split("-")[0] for i in selected[:3]])
        self.assertEqual([5, 5, 5], [sum(i.startswith(f"b{b}-") for i in selected) for b in range(3)])

    def test_first_answer_is_immutable_and_cannot_skip_to_easier_words(self):
        first, second = self.session["planned_item_ids"][:2]
        with self.assertRaises(vocab.VocabularyError):
            vocab.record_response(self.session, self.bank, second, "an answer")
        changed = vocab.record_response(self.session, self.bank, first, "the original answer")
        self.assertEqual([], self.session["responses"])
        with self.assertRaises(vocab.VocabularyError):
            vocab.record_response(changed, self.bank, first, "a revised answer")
        corrupted = copy.deepcopy(changed)
        corrupted["responses"][0]["answer"] = "silently revised"
        with self.assertRaises(vocab.VocabularyError):
            vocab.score_session(corrupted, self.bank)

    def test_bank_or_sample_change_is_detected(self):
        changed = copy.deepcopy(self.bank)
        changed["items"][0]["reference_definition"] = "a changed anchor"
        with self.assertRaises(vocab.VocabularyError):
            vocab.score_session(self.session, changed)
        changed = copy.deepcopy(self.session)
        changed["planned_item_ids"].reverse()
        with self.assertRaises(vocab.VocabularyError):
            vocab.score_session(changed, self.bank)

    def test_unanswered_and_ungraded_are_distinct_from_unknown(self):
        first, second = self.session["planned_item_ids"][:2]
        state = vocab.record_response(self.session, self.bank, first, unknown=True)
        state = vocab.record_response(state, self.bank, second, "needs semantic review")
        report = vocab.score_session(state, self.bank)
        self.assertEqual({"planned": 15, "responded": 2, "scored": 1, "pending_ratings": 1, "complete": False}, report["completion"])
        self.assertEqual(1, report["score"]["out_of_scored"])
        self.assertIsNone(report["quantity_estimate"])
        self.assertEqual(0, report["score"]["percent_on_scored"])

    def test_ratings_bind_original_answer_and_frozen_rubric(self):
        first = self.session["planned_item_ids"][0]
        state = vocab.record_response(self.session, self.bank, first, "a valid explanation in Chinese")
        state = vocab.rate_response(state, self.bank, first, True, rater="fictional teacher", rationale="Matches ordinary meaning in the frozen reference.")
        self.assertEqual(100, vocab.score_session(state, self.bank)["score"]["percent_on_scored"])
        with self.assertRaises(vocab.VocabularyError):
            vocab.rate_response(state, self.bank, first, False, rater="second teacher", rationale="revision")
        changed = copy.deepcopy(state)
        changed["ratings"][0]["response_sha256"] = "0" * 64
        with self.assertRaises(vocab.VocabularyError):
            vocab.score_session(changed, self.bank)

    def test_known_assistance_retains_scores_without_independent_size_claim(self):
        state = self.session
        for item in state["planned_item_ids"]:
            state = vocab.record_response(state, self.bank, item, unknown=True, assistance="dictionary")
        report = vocab.score_session(state, self.bank)
        self.assertTrue(report["completion"]["complete"])
        self.assertEqual(15, report["score"]["out_of_scored"])
        self.assertIsNone(report["quantity_estimate"])
        self.assertIn("assistance", report["quantity_pending_reason"])

    def test_ngsl_quantity_all_unknown_has_nonzero_upper_uncertainty(self):
        state = self.session
        for item in state["planned_item_ids"]:
            state = vocab.record_response(state, self.bank, item, unknown=True)
        report = vocab.score_session(state, self.bank)
        quantity = report["quantity_estimate"]
        self.assertEqual(0, quantity["value"])
        self.assertEqual(0, quantity["sampling_interval_95"][0])
        self.assertGreater(quantity["sampling_interval_95"][1], 0)
        self.assertIsNone(report["cefr_level"])

    def test_completed_census_has_exact_count_even_at_extremes(self):
        state = started(self.bank, sample=10)
        for position, item in enumerate(state["planned_item_ids"]):
            state = vocab.record_response(state, self.bank, item, "an accurate fictional sense")
            state = vocab.rate_response(state, self.bank, item, position < 17,
                                        rater="fictional rater", rationale="Fixture rubric applied to an independently supplied answer.")
        quantity = vocab.score_session(state, self.bank)["quantity_estimate"]
        self.assertEqual(17, quantity["value"])
        self.assertEqual([17, 17], quantity["sampling_interval_95"])

    def test_learner_packets_and_html_contain_no_answer_anchors(self):
        packet = vocab.next_items(self.session, self.bank)
        page = vocab.render_test(self.session, self.bank)
        for material in (json.dumps(packet), page):
            self.assertNotIn("private anchor", material)
            self.assertNotIn("reference_definition", material)
        self.assertNotIn("<script src=", page)
        self.assertNotIn("fetch(", page)

    def test_bundled_browser_export_is_bound_and_replay_is_idempotent(self):
        first = self.session["planned_item_ids"][0]
        bundle = {"session_id": self.session["session_id"], "bank_sha256": self.session["bank_sha256"],
                  "plan_sha256": self.session["plan_sha256"], "responses": [{"item_id": first,
                  "answer": "", "unknown": True, "assistance": "none", "responded_at": "2026-12-06T01:00:00Z"}]}
        state = vocab.import_response_bundle(self.session, self.bank, bundle)
        self.assertEqual(state, vocab.import_response_bundle(state, self.bank, bundle))
        wrong = copy.deepcopy(bundle)
        wrong["session_id"] = "another learner's session"
        with self.assertRaises(vocab.VocabularyError):
            vocab.import_response_bundle(self.session, self.bank, wrong)
        wrong = copy.deepcopy(bundle)
        wrong["responses"][0].update({"unknown": False, "answer": "rewritten"})
        with self.assertRaises(vocab.VocabularyError):
            vocab.import_response_bundle(state, self.bank, wrong)

    def test_html_payload_escapes_untrusted_item_text(self):
        bank = synthetic_recall_bank()
        bank["items"][0]["word"] = "</script><img src=x onerror=alert(1)>"
        page = vocab.render_test(started(bank, sample=10), bank)
        self.assertNotIn("</script><img", page)
        self.assertIn("\\u003c", page)


class VocabularyEstimationTests(unittest.TestCase):
    def test_hypergeometric_exact_interval_has_at_least_nominal_small_population_coverage(self):
        # Exhaust every possible sample count for every population success count.
        N, n, alpha = 12, 5, .05
        for K in range(N + 1):
            coverage = 0.0
            for observed in range(n + 1):
                low, high = vocab.finite_population_interval(N, n, observed, alpha)
                probability = vocab._hypergeom_tail(N, K, n, observed, True) - vocab._hypergeom_tail(N, K, n, observed + 1, True)
                if low <= K <= high:
                    coverage += probability
            self.assertGreaterEqual(coverage + 1e-9, 1 - alpha, (K, coverage))

    def test_full_vst_score_uses_all_140_and_published_multiplier(self):
        bank = import_synthetic_vst()
        state = started(bank)
        for index, item in enumerate(bank["items"]):
            state = vocab.record_response(state, bank, item["id"], item["answer"] if index < 71 else "", unknown=index >= 71)
        report = vocab.score_session(state, bank)
        self.assertEqual(71, report["score"]["correct"])
        self.assertEqual(7100, report["quantity_estimate"]["value"])
        self.assertEqual("word_families", report["quantity_estimate"]["unit"])
        self.assertIsNone(report["quantity_estimate"]["sampling_interval_95"])
        self.assertNotIn('"answer":', json.dumps(vocab.next_items(started(bank), bank)))

    def test_low_vst_still_reports_the_real_score_and_number_with_suitability(self):
        bank = import_synthetic_vst()
        state = started(bank)
        for index, item in enumerate(bank["items"]):
            state = vocab.record_response(state, bank, item["id"], item["answer"] if index < 20 else "", unknown=index >= 20)
        report = vocab.score_session(state, bank)
        self.assertEqual(20, report["score"]["correct"])
        self.assertEqual(2000, report["quantity_estimate"]["value"])
        self.assertEqual("below_recommended_range_use_lower_level_route", report["quantity_estimate"]["suitability"])

    def test_cli_never_overwrites_session_or_neighbouring_files(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "session.json"
            neighbor = Path(folder) / "untouched.json"
            neighbor.write_text('{"fictional": true}', encoding="utf-8")
            command = [sys.executable, str(TOOL), "start", "--learner", "fictional-learner", "--seed", "12", "--per-band", "5", "--out", str(target)]
            one = subprocess.run(command, text=True, capture_output=True, timeout=20)
            self.assertEqual(0, one.returncode, one.stderr)
            before = target.read_bytes()
            two = subprocess.run(command, text=True, capture_output=True, timeout=20)
            self.assertEqual(2, two.returncode)
            self.assertEqual(before, target.read_bytes())
            self.assertEqual('{"fictional": true}', neighbor.read_text())


if __name__ == "__main__":
    unittest.main()

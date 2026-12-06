"""Optional material audit boundaries; every passage here is newly fictional."""
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


TOOL = Path(__file__).resolve().parents[1] / "tools" / "material_lexical_audit.py"
SPEC = importlib.util.spec_from_file_location("material_lexical_audit", TOOL)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class MaterialLexicalAuditTests(unittest.TestCase):
    def test_help_does_not_require_optional_site_packages(self):
        run = subprocess.run([sys.executable, "-S", str(TOOL), "--help"],
                             text=True, capture_output=True, timeout=20)
        self.assertEqual(0, run.returncode, run.stderr)
        self.assertIn("NOT a personal vocabulary-size or CEFR test", run.stdout)

    def test_no_fake_results_when_engine_is_missing(self):
        run = subprocess.run([sys.executable, "-S", str(TOOL), "--input", "-"],
                             input="Please confirm the meeting time.", text=True,
                             capture_output=True, timeout=20)
        self.assertEqual(2, run.returncode)
        self.assertEqual("", run.stdout)
        self.assertEqual("engine_missing", json.loads(run.stderr)["error"])

    def test_empty_and_non_latin_input_fail_before_engine_load(self):
        with mock.patch.object(audit, "load_engine") as loader:
            for text, code in [("  ", "no_word_tokens"), ("123 !", "no_word_tokens"),
                               ("你好，世界。", "unsupported_script"),
                               ("Please 确认。", "unsupported_script"),
                               ("Привет", "unsupported_script")]:
                with self.subTest(text=text), self.assertRaises(audit.AuditError) as error:
                    audit.audit_text(text)
                self.assertEqual(code, error.exception.code)
            loader.assert_not_called()

    def test_wrong_version_does_not_import_or_report_as_pinned_version(self):
        with mock.patch.object(audit.importlib.metadata, "version", return_value="9.9.9"), \
                mock.patch.object(audit.importlib, "import_module") as importer:
            with self.assertRaises(audit.AuditError) as error:
                audit.audit_text("Please confirm the meeting.")
            self.assertEqual("engine_version_mismatch", error.exception.code)
            importer.assert_not_called()

    def test_limit_is_checked_without_engine(self):
        with mock.patch.object(audit, "load_engine") as loader:
            with self.assertRaises(audit.AuditError) as error:
                audit.audit_text("Please confirm the meeting.", limit=0)
            self.assertEqual("invalid_limit", error.exception.code)
            loader.assert_not_called()

    def test_out_of_wordlist_is_not_reported_as_learner_unknown(self):
        with mock.patch.object(audit, "load_engine", return_value=(
            "3.1.1", lambda text, lang: ["inventedofficeword"], lambda *a, **k: 0.0
        )):
            result = audit.audit_text("inventedofficeword")
        self.assertEqual("absent_or_below_wordlist_cutoff",
                         result["teacher_review_candidates"][0]["frequency_status"])
        self.assertTrue(result["not_a_learner_assessment"])
        self.assertFalse(result["learner_proficiency_inferred"])
        self.assertNotIn("known_words", result)
        self.assertNotIn("vocabulary_size", result)
        self.assertNotIn("cefr_level", result)
        self.assertIn("not lemmas or word families", " ".join(result["limitations"]))


def has_pinned_engine():
    try:
        return importlib.metadata.version("wordfreq") == "3.1.1"
    except importlib.metadata.PackageNotFoundError:
        return False


@unittest.skipUnless(has_pinned_engine(), "optional real wordfreq==3.1.1 is not installed")
class RealWordfreqAuditTests(unittest.TestCase):
    def test_repetition_punctuation_and_contractions_use_real_tokenizer(self):
        result = audit.audit_text("Hello, HELLO! Can't—we can't.", limit=2)
        self.assertEqual({"word_tokens": 5, "distinct_word_forms": 3,
                          "excluded_nonword_tokens": 0}, result["counts"])
        counts = {row["word_form"]: row["occurrences"] for row in result["word_forms_by_frequency"]}
        self.assertEqual({"hello": 2, "can't": 2, "we": 1}, counts)
        self.assertEqual(2, len(result["teacher_review_candidates"]))
        self.assertEqual("3.1.1", result["engine"]["version"])

    def test_numbers_are_excluded_explicitly(self):
        result = audit.audit_text("Please send 3 memos by 7:30.")
        self.assertEqual(4, result["counts"]["word_tokens"])
        self.assertEqual(3, result["counts"]["excluded_nonword_tokens"])

    def test_cli_keeps_input_and_neighbor_files_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / "fictional-office.txt"
            neighbor = folder / "untouched.json"
            content = "Please send the revised schedule. Please confirm the meeting time.\n"
            path.write_text(content, encoding="utf-8")
            neighbor.write_text('{"fictional": true}', encoding="utf-8")
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            run = subprocess.run([sys.executable, str(TOOL), "--input", str(path), "--limit", "3"],
                                 text=True, capture_output=True, timeout=20)
            self.assertEqual(0, run.returncode, run.stderr)
            report = json.loads(run.stdout)
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})
            self.assertEqual(hashlib.sha256(content.encode("utf-8")).hexdigest(), report["input_sha256"])
            self.assertEqual(10, report["counts"]["word_tokens"])
            self.assertEqual(8, report["counts"]["distinct_word_forms"])
            self.assertEqual(["revised", "confirm", "schedule"],
                             [r["word_form"] for r in report["teacher_review_candidates"]])
            self.assertFalse(report["learner_proficiency_inferred"])


if __name__ == "__main__":
    unittest.main()

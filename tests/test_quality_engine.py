"""Exercise the public render CLI with bound reviews and immutable originals."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_assessment_quality import language_form, response_record, review_record, encoded
from test_dashboard_presentation import engine

SCRIPT = Path(engine.__file__)


class QualityEngineTests(unittest.TestCase):
    def inputs(self, root):
        form = language_form()
        block = response_record(form)
        block.update(event_id="fictional-complete", kind="baseline_block_completed", domain="language")
        state = engine.new_state("Fictional review integration", "UTC")
        state.update(revision=2, status="diagnosing", updated_at=block["occurred_at"])
        state["diagnostic"] = {"blocks": [block], "next_block": "baseline_reading_20"}
        record = review_record(form)
        record.update(review_type="retrospective", reviewed_at="2026-01-02T10:00:00+00:00")
        record["conditions_review"] = {"status": "unverified", "basis": "Historic conditions were not observed."}
        record["checkpoint"] = {"learner_id": state["learner_id"], "revision": 2,
                                "file_sha256": hashlib.sha256(encoded(state)).hexdigest()}
        paths = []
        for name, value in (("form.json", form), ("state.json", state), ("review.json", record)):
            path = root / name
            path.write_bytes(encoded(value))
            paths.append(path)
        return paths

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", timeout=30)

    def test_render_preserves_originals_and_displays_bound_pending_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            form, state, review = self.inputs(root)
            before = {p: p.read_bytes() for p in (form, state, review)}
            out = root / "report.html"
            result = self.cli("render", state, "--out", out,
                              "--quality-form", form, "--quality-review", review)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            html = out.read_text(encoding="utf-8")
            self.assertIn("绑定学习档案 #2", html)
            self.assertIn("有待核项目", html)
            self.assertIn("12 / 24", html)
            self.assertIn("暂停动效", html)
            self.assertNotIn("private assessor material", html)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_wrong_checkpoint_hash_creates_no_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            form, state, review = self.inputs(root)
            record = json.loads(review.read_text(encoding="utf-8"))
            record["checkpoint"]["file_sha256"] = "0" * 64
            review.write_bytes(encoded(record))
            out = root / "report.html"
            result = self.cli("render", state, "--out", out,
                              "--quality-form", form, "--quality-review", review)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(out.exists())

    def test_missing_pair_is_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            form, state, review = self.inputs(root)
            out = root / "report.html"
            result = self.cli("render", state, "--out", out, "--quality-review", review)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()

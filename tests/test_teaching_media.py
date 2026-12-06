"""Verify portable real media, hashes and safe delivery without synthesis tools."""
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
import teaching_media


class TeachingMediaTests(unittest.TestCase):
    def test_all_bundled_examples_have_real_audio_video_and_extract_offline(self):
        rows = teaching_media.bundled_examples()
        self.assertEqual(set(rows), {"travel", "office", "academic"})
        with tempfile.TemporaryDirectory() as td:
            for key, row in rows.items():
                # The mp4 container signature and exact generation receipt are
                # inspected here; actual codec playback is a host check.
                self.assertEqual(row["raw"][4:8], b"ftyp")
                self.assertIn(b"soun", row["raw"])
                self.assertIn(b"vide", row["raw"])
                out = Path(td) / key
                result = teaching_media.extract_example(key, out)
                self.assertFalse(result["network_used"])
                self.assertEqual((out / "lesson.mp4").read_bytes(), row["raw"])
                self.assertIn('data:video/mp4;base64,', (out / "index.html").read_text(encoding="utf-8"))
                self.assertIn("WEBVTT", (out / "captions-en.vtt").read_text())
                with self.assertRaises(ValueError):
                    teaching_media.extract_example(key, out)

    def test_corrupt_bundled_media_is_not_presented_as_verified(self):
        bundle = json.loads(teaching_media.BUNDLE.read_text(encoding="utf-8"))
        bundle["examples"][0]["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "corrupt.json"
            path.write_text(json.dumps(bundle), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                teaching_media.bundled_examples(path)

    def test_non_english_voice_is_not_silently_sent_to_an_english_only_engine(self):
        row = next(iter(teaching_media.bundled_examples().values()))
        spec = copy.deepcopy(row["specification"])
        spec["scenes"][0]["narration"] = "这是中文讲解。"
        self.assertTrue(any("narration must be English" in e for e in teaching_media.validate(spec)))


if __name__ == "__main__":
    unittest.main()

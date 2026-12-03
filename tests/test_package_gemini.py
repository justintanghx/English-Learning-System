"""Exercise generated Gemini packages and their source/output boundaries."""

import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("package_gemini", ROOT / "tools" / "package_gemini.py")
PACKAGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGER)
SOURCE = ROOT / "skills" / "learn-english-systematically"


def files_at(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class GeminiPackageTests(unittest.TestCase):
    def test_roundtrip_preserves_teaching_and_is_repeatable(self):
        original = files_at(SOURCE)
        with tempfile.TemporaryDirectory() as tmp:
            first = PACKAGER.build_packages(SOURCE, Path(tmp) / "first")
            second = PACKAGER.build_packages(SOURCE, Path(tmp) / "second")
            self.assertEqual(len(first), 2)
            for left, right in zip(first, second):
                self.assertEqual(Path(left["path"]).read_bytes(), Path(right["path"]).read_bytes())
            with zipfile.ZipFile(first[0]["path"]) as archive:
                chat = {name: archive.read(name) for name in archive.namelist()}
            with zipfile.ZipFile(first[1]["path"]) as archive:
                full = {name: archive.read(name) for name in archive.namelist()}
            self.assertEqual(len(chat), 10)
            self.assertEqual(len(full), 19)
            self.assertTrue(all(Path(name).suffix in {".md", ".json"} for name in chat))
            self.assertFalse(any(name.startswith("scripts/") for name in chat))
            self.assertIn(b"name: learn-english-systematically\n", chat["SKILL.md"])
            self.assertIn(b"name: learn-english-systematically-full\n", full["SKILL.md"])
            for name in PACKAGER.TEACHING_FILES:
                self.assertEqual(chat[name], original[name])
                self.assertEqual(full[name], original[name])
            self.assertEqual(chat["references/release-entry.md"], original["SKILL.md"])
            self.assertEqual(full["references/release-entry.md"], original["SKILL.md"])
            restored = {name: content for name, content in full.items() if name != "references/release-entry.md"}
            restored["SKILL.md"] = full["references/release-entry.md"]
            self.assertEqual(restored, original)
        self.assertEqual(files_at(SOURCE), original)

    def test_missing_or_unrelated_source_files_are_rejected(self):
        for mode in ("missing", "extra"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "source"
                shutil.copytree(SOURCE, source)
                if mode == "missing":
                    (source / "references" / "pedagogy.md").unlink()
                else:
                    (source / "unrelated-session.json").write_text('{"fictional": true}', encoding="utf-8")
                output = Path(tmp) / "packages"
                with self.assertRaisesRegex(ValueError, "Unexpected source layout"):
                    PACKAGER.build_packages(source, output)
                self.assertFalse(output.exists())

    def test_existing_packages_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "packages"
            PACKAGER.build_packages(SOURCE, output)
            before = files_at(output)
            with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
                PACKAGER.build_packages(SOURCE, output)
            self.assertEqual(files_at(output), before)

    def test_known_python_caches_are_ignored_without_hiding_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            shutil.copytree(SOURCE, source)
            clean = PACKAGER.build_packages(source, Path(tmp) / "clean")
            cache = source / "scripts" / "__pycache__"
            cache.mkdir()
            (cache / "learning_engine.cpython-312.pyc").write_bytes(b"fictional compiled cache")
            (cache / "learning_dashboard.cpython-312.opt-1.pyc").write_bytes(b"fictional optimized cache")
            cached = PACKAGER.build_packages(source, Path(tmp) / "cached")
            for left, right in zip(clean, cached):
                self.assertEqual(Path(left["path"]).read_bytes(), Path(right["path"]).read_bytes())
            for filename in ("unrelated-session.json", "private.cpython-312.pyc"):
                with self.subTest(filename=filename):
                    extra = cache / filename
                    extra.write_bytes(b"fictional unrelated data")
                    try:
                        with self.assertRaisesRegex(ValueError, "Unexpected source layout"):
                            PACKAGER.build_packages(source, Path(tmp) / "refused")
                    finally:
                        extra.unlink()

    def test_source_or_ancestor_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            shutil.copytree(SOURCE, source)
            before = files_at(source)
            for output in (source, source / "packages", source.parent):
                with self.subTest(output=output), self.assertRaisesRegex(ValueError, "Output must be separate"):
                    PACKAGER.build_packages(source, output)
            self.assertEqual(files_at(source), before)


if __name__ == "__main__":
    unittest.main()

"""Exercise generated Gemini packages and their source/output boundaries."""

import importlib.util
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile
import zlib


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("package_gemini", ROOT / "tools" / "package_gemini.py")
PACKAGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGER)
SOURCE = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills" / "learn-english-systematically"))


def files_at(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class GeminiPackageTests(unittest.TestCase):
    def test_current_inventory_matches_runtime_handoff_and_registered_tools(self):
        def load(name, path):
            spec = importlib.util.spec_from_file_location(name, path)
            result = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(result)
            return result
        runtime = load("runtime_inventory_test", ROOT / "tools/gemini_runtime.py")
        handoff = load("handoff_inventory_test", SOURCE / "scripts/export_handoff.py")
        originals = PACKAGER.read_canonical_source(SOURCE)
        self.assertEqual(set(originals), set(runtime.CANONICAL_FILES))
        self.assertEqual(set(originals), set(handoff.PACK_FILES))
        self.assertEqual((len(originals), len(PACKAGER.TEACHING_FILES), len(runtime.PACKAGE_FILES), len(handoff.build_pack())), (56, 30, 62, 59))
        self.assertEqual(len(runtime.TOOLS), 21)
        self.assertTrue(all("scripts/" + tool + ".py" in originals for tool in runtime.TOOLS))
        self.assertEqual(len(runtime.TEACHING_CHECKS), 8)
        catalog = json.loads((ROOT / "catalog.json").read_text())
        self.assertEqual(len(catalog["skills"][PACKAGER.NAME]["checks"]), 24)
        self.assertTrue({"scripts/teaching_orchestrator.py", "scripts/course_media.py"} <=
                        {row[0] for row in catalog["skills"][PACKAGER.NAME]["checks"]})

    def test_roundtrip_preserves_teaching_and_is_repeatable(self):
        source_before = files_at(SOURCE)
        original = {name: source_before[name] for name in PACKAGER.SOURCE_FILES}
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
            self.assertEqual(len(original), 56)
            self.assertEqual(len(chat), 34)
            self.assertEqual(len(full), 62)
            self.assertIn("references/goal-management.md", chat)
            self.assertIn("scripts/goal_management.py", full)
            for stem in ("goal_assessment", "teaching_design", "teaching_media", "vocabulary_assessment",
                         "education_platform", "course_enrollment"):
                self.assertIn("scripts/" + stem + ".py", full)
            for stem in ("goal-assessment", "teaching-design", "vocabulary-assessment"):
                self.assertIn("references/" + stem + ".md", chat)
            for stem in ("teaching-scenarios.example", "teaching-enrollment.example", "teaching-media-bundle", "vocabulary-ngsl-1.2",
                         "vocabulary-ngsl-chat-forms", "vocabulary-instruments"):
                self.assertIn("assets/" + stem + ".json", chat)
            bank = json.loads(chat["assets/vocabulary-ngsl-1.2.json"])
            self.assertEqual(bank["population"], 2809)
            self.assertEqual(len(bank["items"]), 2809)
            media = json.loads(chat["assets/teaching-media-bundle.json"])
            self.assertEqual({item["id"] for item in media["examples"]}, {"travel", "office", "academic"})
            for item in media["examples"]:
                raw = base64.b64decode(item["video_base64"], validate=True)
                self.assertEqual(hashlib.sha256(raw).hexdigest(), item["sha256"])
                self.assertGreater(len(raw), 10000)
            self.assertTrue(all(Path(name).suffix in {".md", ".json"} for name in chat))
            self.assertFalse(any(name.startswith("scripts/") for name in chat))
            self.assertIn(b"name: learn-english-systematically\n", chat["SKILL.md"])
            self.assertIn(b"name: learn-english-systematically-full\n", full["SKILL.md"])
            for name in PACKAGER.TEACHING_FILES:
                self.assertEqual(chat[name], original[name])
                self.assertEqual(full[name], original[name])
            self.assertEqual(chat["references/release-entry.md"], original["SKILL.md"])
            self.assertEqual(full["references/release-entry.md"], original["SKILL.md"])
            restored = {name: full[name] for name in PACKAGER.SOURCE_FILES}
            restored["SKILL.md"] = full["references/release-entry.md"]
            self.assertEqual(restored, original)
            manifest = json.loads(full["assets/runtime-integrity.json"])
            self.assertEqual(manifest["canonical_sha256"], PACKAGER.tree_digest(restored))
            self.assertEqual(manifest["deployment_release"], PACKAGER.DEPLOYMENT_RELEASE)
            self.assertEqual(manifest["teaching_version"], "1.4.1")
            self.assertEqual(manifest["canonical_file_count"], 56)
            self.assertEqual(manifest["package_file_count"], 62)
            self.assertEqual(set(manifest["files"]), set(full) - {"assets/runtime-integrity.json"})
            for name, digest in manifest["files"].items():
                self.assertEqual(hashlib.sha256(full[name]).hexdigest(), digest, name)
            for name, digest in manifest["canonical_files"].items():
                self.assertEqual(hashlib.sha256(restored[name]).hexdigest(), digest, name)
            for package in (chat, full):
                self.assertIn(PACKAGER.DEPLOYMENT_RELEASE.encode(), package["SKILL.md"])
                self.assertIn("runtime-recovery.md", package["SKILL.md"].decode())
                self.assertIn("references/drive-sync.md", package)
                self.assertIn("references/drive-sync.md", package["SKILL.md"].decode())
            self.assertNotIn("assets/timezone-data.json", chat)
            compressed = json.loads(full["assets/timezone-data.json"])
            timezone_raw = zlib.decompress(base64.b64decode(compressed["data_base64"], validate=True))
            self.assertEqual(timezone_raw, (ROOT / "tools/gemini_assets/timezone-data.json").read_bytes())
            self.assertEqual(compressed["encoding"], "zlib+base64")
            self.assertEqual(compressed["uncompressed_bytes"], len(timezone_raw))
            self.assertEqual(compressed["uncompressed_sha256"], hashlib.sha256(timezone_raw).hexdigest())
            self.assertEqual(compressed["licenses"], json.loads(timezone_raw)["licenses"])
            self.assertLess(len(full["assets/timezone-data.json"]), len(timezone_raw))
            self.assertIn("gemini_runtime.py run", full["SKILL.md"].decode())
            self.assertTrue(all(PACKAGER.DEPLOYMENT_RELEASE in Path(item["path"]).name for item in first))
        self.assertEqual(files_at(SOURCE), source_before)

    def test_candidate_inspection_does_not_approve_or_write_source(self):
        before = files_at(SOURCE)
        pin_before = PACKAGER.CANONICAL_SHA256
        source_digest = PACKAGER.tree_digest({name: before[name] for name in PACKAGER.SOURCE_FILES})
        metadata = PACKAGER.source_metadata(SOURCE)
        self.assertEqual(metadata, {"teaching_version": "1.4.1", "deployment_release": "2026.12.06.4",
                                   "canonical_sha256": source_digest,
                                   "canonical_files": 56, "teaching_files": 30,
                                   "chat_files": 34, "full_files": 62})
        self.assertEqual(PACKAGER.CANONICAL_SHA256, pin_before)
        self.assertEqual(files_at(SOURCE), before)

    def test_handoff_export_preserves_the_complete_canonical_source(self):
        spec = importlib.util.spec_from_file_location("export_handoff_package_test", SOURCE / "scripts/export_handoff.py")
        exporter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(exporter)
        self.assertEqual(set(exporter.PACK_FILES), set(PACKAGER.SOURCE_FILES))
        before = files_at(SOURCE)
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "handoff"
            exporter.export(destination)
            exported = files_at(destination)
            self.assertEqual(len(exported), 59)
            for name in PACKAGER.SOURCE_FILES:
                self.assertEqual(exported[name], before[name], name)
            index = json.loads(exported["protocol-files.json"])
            self.assertEqual(index["teaching_version"], "1.4.1")
            self.assertEqual(index["protocol_version"], "1.0.1")
            self.assertEqual(index["canonical_file_count"], 56)
            self.assertEqual(index["canonical_sha256"], PACKAGER.tree_digest({name: before[name] for name in PACKAGER.SOURCE_FILES}))
            self.assertEqual(set(index["files"]), set(exported) - {"protocol-files.json"})
            for name, item in index["files"].items():
                self.assertEqual(item, {"file_sha256": hashlib.sha256(exported[name]).hexdigest(),
                                        "bytes": len(exported[name])})
        self.assertEqual(files_at(SOURCE), before)

    def test_modified_teaching_bytes_cannot_be_packaged_as_the_verified_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            shutil.copytree(SOURCE, source)
            target = source / "references/pedagogy.md"
            target.write_bytes(target.read_bytes() + b"\nchanged\n")
            with self.assertRaisesRegex(ValueError, "Canonical source fingerprint"):
                PACKAGER.build_packages(source, Path(tmp) / "out")
            self.assertFalse((Path(tmp) / "out").exists())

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
            cache.mkdir(exist_ok=True)
            (cache / "learning_engine.cpython-312.pyc").write_bytes(b"fictional compiled cache")
            (cache / "learning_dashboard.cpython-312.opt-1.pyc").write_bytes(b"fictional optimized cache")
            for stem in ("goal_assessment", "teaching_design", "teaching_media", "vocabulary_assessment",
                         "education_platform", "course_enrollment"):
                (cache / (stem + ".cpython-312.pyc")).write_bytes(b"fictional compiled cache")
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

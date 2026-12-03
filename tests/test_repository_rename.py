"""A repository rename keeps existing installations owned by the same repository."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rename_hub", ROOT / "tools/skillhub.py")
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)

OLD = "justintanghx/Personal-Skills"
PREVIOUS = "justintanghx/English-Learning-Hub"
NEW = "justintanghx/English-Learning-System"
REPOSITORY_ID = "1478894447"


class RepositoryRenameTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "skills/demo"
        self.source.mkdir(parents=True)
        self.document = self.source / "SKILL.md"
        self.document.write_text("---\nname: demo\ndescription: Rename fixture.\n---\nVersion one\n", encoding="utf-8")
        self.dest = self.root / "project/.agents/skills"
        self.catalog = {
            "repository": OLD,
            "scope": "personal",
            "skills": {"demo": {"status": "approved", "scope": "personal", "version": "1", "sha256": hub.digest(self.source)}},
        }
        hub.deploy(self.plan(), self.dest)
        self.marker = self.dest / "demo" / hub.MARK
        self.catalog.update(repository=NEW, repository_id=REPOSITORY_ID, repository_aliases=[OLD, PREVIOUS])

    def plan(self):
        return hub.install_plan(self.root, self.catalog, ["demo"], self.dest)

    def receipt(self):
        return json.loads(self.marker.read_text(encoding="utf-8"))

    def write_receipt(self, **changes):
        receipt = self.receipt()
        receipt.update(changes)
        self.marker.write_text(json.dumps(receipt), encoding="utf-8")

    def test_legacy_receipt_without_id_verifies_and_repeat_install_is_unchanged(self):
        original_receipt = self.marker.read_bytes()
        self.assertNotIn("repository_id", self.receipt())
        self.assertEqual(self.plan()[0][-1], "unchanged")
        hub.require_installed(self.plan())
        hub.deploy(self.plan(), self.dest)
        self.assertEqual(self.marker.read_bytes(), original_receipt)
        self.assertFalse((self.dest.parent / ".skillhub-backups").exists())

    def test_hub_receipts_with_and_without_id_remain_unchanged(self):
        original = self.receipt()
        for repository_id in (None, REPOSITORY_ID):
            with self.subTest(repository_id=repository_id):
                receipt = dict(original, repository=PREVIOUS)
                if repository_id is not None:
                    receipt["repository_id"] = repository_id
                self.marker.write_text(json.dumps(receipt), encoding="utf-8")
                original_receipt = self.marker.read_bytes()
                self.assertEqual(self.plan()[0][-1], "unchanged")
                hub.require_installed(self.plan())
                hub.deploy(self.plan(), self.dest)
                self.assertEqual(self.marker.read_bytes(), original_receipt)
                self.assertFalse((self.dest.parent / ".skillhub-backups").exists())

    def test_production_catalog_keeps_both_explicit_historical_names(self):
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["repository"], NEW)
        self.assertEqual(catalog["repository_id"], REPOSITORY_ID)
        self.assertEqual(catalog["repository_aliases"], [OLD, PREVIOUS])

    def test_cli_works_from_all_three_checkout_folder_names(self):
        original_receipt = self.marker.read_bytes()
        catalog = dict(self.catalog, schema=1, profiles={"english": ["demo"]}, aliases={})
        for repository in (OLD, PREVIOUS, NEW):
            with self.subTest(repository=repository):
                checkout = self.root / repository.split("/")[1]
                (checkout / "tools").mkdir(parents=True)
                shutil.copy2(ROOT / "tools/skillhub.py", checkout / "tools/skillhub.py")
                shutil.copytree(self.source, checkout / "skills/demo")
                (checkout / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
                for command in ("install", "verify"):
                    args = [sys.executable, "-B", str(checkout / "tools/skillhub.py"), command,
                            "--agent", "codex", "--profile", "english", "--project", str(self.root / "project")]
                    if command == "install":
                        args.append("--apply")
                    result = subprocess.run(args, cwd=self.root, text=True, capture_output=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if command == "install":
                        self.assertIn("unchanged: demo@1", result.stdout)
                self.assertEqual(self.marker.read_bytes(), original_receipt)
        self.assertFalse((self.dest.parent / ".skillhub-backups").exists())

    def test_update_from_legacy_receipt_records_new_name_and_stable_id(self):
        self.document.write_text(self.document.read_text(encoding="utf-8") + "Version two\n", encoding="utf-8")
        self.catalog["skills"]["demo"].update(version="2", sha256=hub.digest(self.source))
        self.assertEqual(self.plan()[0][-1], "update")
        hub.deploy(self.plan(), self.dest)
        self.assertEqual(self.receipt()["repository"], NEW)
        self.assertEqual(self.receipt()["repository_id"], REPOSITORY_ID)
        self.assertEqual(self.plan()[0][-1], "unchanged")
        backups = list((self.dest.parent / ".skillhub-backups").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(json.loads((backups[0] / hub.MARK).read_text(encoding="utf-8"))["repository"], OLD)

    def test_unlisted_repository_rejected_even_with_matching_id(self):
        self.write_receipt(repository="someone/Unrelated", repository_id=REPOSITORY_ID)
        with self.assertRaisesRegex(ValueError, "different repository"):
            self.plan()

    def test_alias_with_conflicting_stable_id_rejected(self):
        for repository in (OLD, PREVIOUS, NEW):
            with self.subTest(repository=repository):
                self.write_receipt(repository=repository, repository_id="999999")
                with self.assertRaisesRegex(ValueError, "different repository ID"):
                    self.plan()

    def test_hub_name_requires_explicit_alias_even_with_matching_id(self):
        self.write_receipt(repository=PREVIOUS, repository_id=REPOSITORY_ID)
        self.catalog["repository_aliases"] = [OLD]
        with self.assertRaisesRegex(ValueError, "different repository"):
            self.plan()

    def test_rename_does_not_hide_local_changes(self):
        (self.dest / "demo/SKILL.md").write_text("Local learner changes\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Local changes"):
            self.plan()

    def test_name_matching_is_exact_and_aliases_are_explicit(self):
        for aliases in ([], ["Personal-Skills"], ["justintanghx/*"]):
            with self.subTest(aliases=aliases):
                self.catalog["repository_aliases"] = aliases
                with self.assertRaisesRegex(ValueError, "different repository"):
                    self.plan()
        self.catalog["repository_aliases"] = OLD
        with self.assertRaisesRegex(ValueError, "explicit list"):
            self.plan()


if __name__ == "__main__":
    unittest.main()

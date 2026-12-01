"""Shared release and rollback checks, scoped to the checked-out repository."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hub", ROOT / "tools/skillhub.py")
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)


class RepositoryTests(unittest.TestCase):
    def test_repository_catalog_and_all_approved_bytes(self):
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        self.assertIn(catalog["scope"], ("work", "personal"))
        skills = catalog["skills"]
        folders = {p.name for p in (ROOT / "skills").iterdir() if p.is_dir()}
        self.assertEqual(set(skills), folders)
        for name, item in skills.items():
            with self.subTest(name=name):
                self.assertEqual(item["scope"], catalog["scope"])
                self.assertEqual(item["status"], "approved")
                self.assertEqual(hub.check_skill(ROOT / "skills" / name, name), item["sha256"])
                self.assertTrue(item["checks"])
                for script, *args in item["checks"]:
                    self.assertTrue((ROOT / "skills" / name / script).is_file())
                self.assertTrue(set(item.get("test_peers", {}).values()) <= folders)
        self.assertEqual({n for group in catalog["profiles"].values() for n in group}, set(skills))
        self.assertTrue(set(catalog["aliases"].values()) <= folders)

    def test_update_repeat_rollback_and_repository_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "skills/demo"
            src.mkdir(parents=True)
            doc = src / "SKILL.md"
            first = "---\nname: demo\ndescription: Read local demo data.\n---\nOne\n"
            dest = root / "Demo Project/.agents/skills"
            item = {"status": "approved", "scope": "personal"}
            catalog = {"skills": {"demo": item}, "repository": "fixture/one", "scope": "personal"}
            def prepare(body, version):
                doc.write_text(body, encoding="utf-8")
                item.update(version=version, sha256=hub.digest(src))
                return hub.install_plan(root, catalog, ["demo"], dest)
            hub.deploy(prepare(first, "1"), dest)
            cache = dest / "demo/scripts/__pycache__"
            cache.mkdir(parents=True)
            (cache / "generated.cpython-312.pyc").write_bytes(b"x")
            self.assertEqual(prepare(first, "1")[0][-1], "unchanged")
            hub.deploy(prepare(first + "Two\n", "2"), dest)
            hub.deploy(prepare(first, "1"), dest)
            self.assertEqual((dest / "demo/SKILL.md").read_text(encoding="utf-8"), first)
            self.assertEqual(prepare(first, "1")[0][-1], "unchanged")
            self.assertEqual(len(list((dest.parent / ".skillhub-backups").iterdir())), 2)
            with self.assertRaisesRegex(ValueError, "different repository"):
                hub.install_plan(root, dict(catalog, repository="fixture/two"), ["demo"], dest)
            with self.assertRaisesRegex(ValueError, "scope differs"):
                hub.install_plan(root, dict(catalog, scope="work"), ["demo"], dest)

    def test_failed_second_swap_restores_entire_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "project/.agents/skills"
            catalog = {"repository": "fixture/one", "scope": "work", "skills": {}}
            names = ["one", "two"]
            for version in ("1", "2"):
                for name in names:
                    src = root / "skills" / name
                    src.mkdir(parents=True, exist_ok=True)
                    (src / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Sample\n---\n{version}", encoding="utf-8")
                    catalog["skills"][name] = dict(status="approved", scope="work", version=version, sha256=hub.digest(src))
                plan = hub.install_plan(root, catalog, names, dest)
                if version == "1":
                    hub.deploy(plan, dest)
                else:
                    original = Path.rename
                    def inject_failure(path, target):
                        if path.name == "two" and path.parent.name.startswith(".skillhub-stage-"):
                            raise OSError("simulated install interruption")
                        return original(path, target)
                    with patch.object(Path, "rename", inject_failure), self.assertRaises(OSError):
                        hub.deploy(plan, dest)
            for name in names:
                self.assertEqual(json.loads((dest / name / hub.MARK).read_text())["version"], "1")


if __name__ == "__main__":
    unittest.main()

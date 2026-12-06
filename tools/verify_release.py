#!/usr/bin/env python3
"""Run release checks and an isolated install/export lifecycle without learner data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "learn-english-systematically"


def run(arguments, *, cwd=ROOT, env=None, timeout=180):
    result = subprocess.run([sys.executable, "-B", *map(str, arguments)], cwd=cwd,
                            env=env, text=True, encoding="utf-8", capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout + result.stderr


def lifecycle():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    with tempfile.TemporaryDirectory(prefix="english-release-") as directory:
        project = Path(directory)
        args = ["--agent", "codex", "--profile", "english", "--project", project]
        run([ROOT / "tools/skillhub.py", "install", *args, "--apply"], env=env)
        run([ROOT / "tools/skillhub.py", "verify", *args], env=env)
        checks = run([ROOT / "tools/skillhub.py", "selftest", *args], env=env)
        repeated = run([ROOT / "tools/skillhub.py", "install", *args, "--apply"], env=env)
        if f"unchanged: {NAME}@" not in repeated:
            raise RuntimeError("Repeated install did not remain unchanged")
        installed = project / ".agents/skills" / NAME
        exported = project / "portable-teaching"
        run([installed / "scripts/export_handoff.py", exported], env=env)
        index = json.loads((exported / "protocol-files.json").read_text(encoding="utf-8"))
        for name, entry in index["files"].items():
            raw = (exported / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != entry["file_sha256"] or len(raw) != entry["bytes"]:
                raise RuntimeError(f"Exported file fingerprint differs: {name}")
        required = {"scripts/runtime_checks.py", "scripts/learning_archive.py", "scripts/learning_engine.py", "scripts/assessment_quality.py", "scripts/curriculum_runtime.py", "scripts/lesson_media.py", "scripts/voice_bridge.py", "scripts/adaptive_learning.py", "scripts/goal_management.py", "references/goal-management.md"}
        if not required <= index["files"].keys():
            raise RuntimeError("Portable export omitted a runtime dependency")
        run([exported / "scripts/learning_engine.py", "init", "--name", "Fictional", "--out", project / "state.json"], env=env)
        run([exported / "scripts/learning_engine.py", "validate", project / "state.json"], env=env)
        run([exported / "scripts/review_scheduler.py", "--selftest"], env=env)
        run([exported / "scripts/learning_archive.py", "--help"], env=env)
        run([exported / "scripts/assessment_quality.py", "--help"], env=env)
        run([exported / "scripts/curriculum_runtime.py", "validate", project / "state.json"], env=env)
        run([exported / "scripts/voice_bridge.py", "--help"], env=env)
        run([exported / "scripts/adaptive_learning.py", "metrics", "--state", project / "state.json"], env=env)
        run([exported / "scripts/goal_management.py", "metrics", "--state", project / "state.json"], env=env)
        run([exported / "scripts/lesson_media.py", "--help"], env=env)
        return {"install": "passed", "verify": "passed", "repeat": "unchanged",
                "registered_selftests": sum(line.startswith("PASS ") for line in checks.splitlines()),
                "portable_files_verified": len(index["files"]), "portable_runtime": "passed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lifecycle-only", action="store_true")
    args = parser.parse_args()
    if not args.lifecycle_only:
        print(run(["-m", "unittest", "discover", "-s", "tests", "-v"], timeout=900), end="")
    print(json.dumps(lifecycle(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error))

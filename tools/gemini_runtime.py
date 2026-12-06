#!/usr/bin/env python3
"""Verify and reconstruct an isolated English runtime from a released Full package.

This deployment adapter does not change teaching files, install packages, access
the network, or read a learner archive during preparation.  ``run`` always
prepares and tests the runtime before dispatching a named original tool.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from uuid import uuid4
import zipfile
import zlib


DEPLOYMENT_RELEASE = "2026.12.06.1"
TEACHING_VERSION = "1.3.0"
CANONICAL_SHA256 = "e3982e009b345b73f58bee7ec4b9489eb67e10f1a0c867a1e8d2e624be28cd46"
REPOSITORY_ID = "1478894447"
MANIFEST = "assets/runtime-integrity.json"
TIMEZONES = "assets/timezone-data.json"
ROOT_MARKER = ".english-runtime.json"
OWNER = "English-Learning-System/runtime"
MAX_BYTES = 8 * 1024 * 1024
CANONICAL_FILES = (
    "SKILL.md", "agents/openai.yaml", "assets/icon.svg",
    "assets/dashboard-template.html", "assets/assessment-blueprint.json",
    "assets/item-specimens.json", "assets/assessment-quality.example.json",
    "assets/video-lesson.example.json", "assets/voice-session.example.json",
    "references/assessment.md", "references/assessment-quality.md",
    "references/cloud-handoff.md", "references/curriculum.md",
    "references/adaptive-teaching.md",
    "references/goal-management.md",
    "references/multimodal.md", "references/voice-sessions.md",
    "references/data-contract.md", "references/memory-and-feedback.md",
    "references/pedagogy.md", "scripts/learning_engine.py",
    "scripts/learning_dashboard.py", "scripts/runtime_checks.py",
    "scripts/learning_archive.py", "scripts/export_handoff.py",
    "scripts/review_scheduler.py", "scripts/assessment_quality.py",
    "scripts/curriculum_runtime.py", "scripts/lesson_media.py", "scripts/voice_bridge.py",
    "scripts/adaptive_learning.py",
    "scripts/goal_management.py",
)
PACKAGE_FILES = set(CANONICAL_FILES) | {
    "references/release-entry.md", "scripts/gemini_runtime.py", MANIFEST,
    TIMEZONES, "references/runtime-recovery.md", "references/drive-sync.md",
}
TOOLS = ("learning_engine", "learning_archive", "runtime_checks",
         "review_scheduler", "export_handoff", "assessment_quality",
         "curriculum_runtime", "lesson_media", "voice_bridge", "adaptive_learning", "goal_management")
HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
GENERATION_RE = re.compile(r"runtime-[0-9a-f]{32}\Z")
CACHE_RE = re.compile(r"scripts/__pycache__/(?:learning_engine|learning_dashboard|"
                      r"runtime_checks|learning_archive|export_handoff|review_scheduler|"
                      r"assessment_quality|curriculum_runtime|lesson_media|voice_bridge|adaptive_learning|goal_management|gemini_runtime)\.[A-Za-z0-9_-]+(?:\.opt-[0-2])?\.pyc\Z")


class RecoveryError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical_digest(files):
    digest = hashlib.sha256()
    for name, data in sorted(files.items()):
        encoded = name.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big") + encoded + len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


def safe_relative(name):
    return (isinstance(name, str) and name and "\\" not in name and ":" not in name
            and not name.startswith("/") and
            all(part not in {"", ".", ".."} for part in name.split("/")))


def linklike(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def reject_link_chain(path, code):
    for component in (path, *path.parents):
        if linklike(component):
            raise RecoveryError(code, f"Use an ordinary resolved directory; link/reparse point: {component}")


def load_json(data, label):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise RecoveryError("invalid_json", f"Duplicate key in {label}: {key}")
            result[key] = value
        return result
    try:
        return json.loads(data, object_pairs_hook=pairs)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RecoveryError("invalid_json", f"Cannot parse {label}: {exc}") from exc


def decode_timezone_bundle(data):
    """Read plain JSON or one bounded data-only zlib envelope; never execute it."""
    bundle = load_json(data, TIMEZONES)
    if not isinstance(bundle, dict) or "encoding" not in bundle:
        return bundle
    fields = {"schema", "encoding", "uncompressed_bytes", "uncompressed_sha256", "data_base64"}
    metadata = {"distribution", "version", "iana_version", "source_url", "licenses"}
    size, digest = bundle.get("uncompressed_bytes"), bundle.get("uncompressed_sha256")
    if (not fields <= set(bundle) or set(bundle) - fields - metadata
            or type(bundle.get("schema")) is not int or bundle["schema"] != 1
            or bundle.get("encoding") != "zlib+base64" or type(size) is not int
            or not 0 < size <= MAX_BYTES or not isinstance(digest, str)
            or not HASH_RE.fullmatch(digest) or not isinstance(bundle.get("data_base64"), str)):
        raise RecoveryError("timezone_container", "Invalid or oversized IANA JSON data envelope.")
    try:
        compressed = base64.b64decode(bundle["data_base64"], validate=True)
        decoder = zlib.decompressobj()
        raw = decoder.decompress(compressed, size + 1)
    except (ValueError, TypeError, zlib.error) as exc:
        raise RecoveryError("timezone_container", "Cannot decode the IANA JSON data envelope.") from exc
    if (len(raw) != size or decoder.unconsumed_tail or not decoder.eof or decoder.unused_data
            or sha256(raw) != digest):
        raise RecoveryError("timezone_container", "IANA JSON data length, stream boundary, or checksum failed.")
    # The result is parsed once as the original schema; nested envelopes are not supported.
    decoded = load_json(raw, TIMEZONES + " decoded JSON")
    if not isinstance(decoded, dict) or any(key in bundle and bundle[key] != decoded.get(key) for key in metadata):
        raise RecoveryError("timezone_container", "IANA envelope metadata differs from its decoded JSON data.")
    return decoded


def read_package(source):
    source = Path(source)
    if linklike(source):
        raise RecoveryError("unsafe_source", "A symlink cannot be the package source.")
    files = {}
    if source.is_dir():
        for path in source.rglob("*"):
            if linklike(path):
                raise RecoveryError("unsafe_source", f"Symlink in package: {path}")
            if path.is_file():
                name = path.relative_to(source).as_posix()
                if CACHE_RE.fullmatch(name):
                    continue
                if name not in PACKAGE_FILES:
                    raise RecoveryError("package_layout", f"Unexpected Full package member: {name}")
                if path.stat().st_size > MAX_BYTES:
                    raise RecoveryError("package_too_large", f"Package member is too large: {name}")
                files[name] = path.read_bytes()
    elif source.is_file():
        try:
            with zipfile.ZipFile(source) as archive:
                entries = [info for info in archive.infolist() if not info.is_dir()]
                if sum(info.file_size for info in entries) > MAX_BYTES:
                    raise RecoveryError("package_too_large", "Expanded package exceeds the size limit.")
                for info in entries:
                    name = info.filename
                    if not safe_relative(name) or stat.S_ISLNK(info.external_attr >> 16):
                        raise RecoveryError("unsafe_source", f"Unsafe ZIP member: {name}")
                    if name in files:
                        raise RecoveryError("unsafe_source", f"Duplicate ZIP member: {name}")
                    if name not in PACKAGE_FILES:
                        raise RecoveryError("package_layout", f"Unexpected Full package member: {name}")
                    files[name] = archive.read(info)
        except (zipfile.BadZipFile, RuntimeError) as exc:
            raise RecoveryError("invalid_package", f"Unreadable Full package: {exc}") from exc
    else:
        raise RecoveryError("source_missing", "The Full package directory or ZIP is unavailable.")
    if set(files) != PACKAGE_FILES or sum(map(len, files.values())) > MAX_BYTES:
        raise RecoveryError("package_layout", "Full package layout mismatch: "
                            f"missing={sorted(PACKAGE_FILES-set(files))}, "
                            f"extra={sorted(set(files)-PACKAGE_FILES)}")
    manifest = load_json(files[MANIFEST], MANIFEST)
    if not isinstance(manifest, dict) or any(manifest.get(key) != value for key, value in {
        "schema": 1, "deployment_release": DEPLOYMENT_RELEASE,
        "teaching_version": TEACHING_VERSION, "canonical_sha256": CANONICAL_SHA256,
    }.items()):
        raise RecoveryError("version_mismatch", "The package is not the supported deployment/teaching version.")
    if not isinstance(manifest.get("files"), dict) or set(manifest["files"]) != PACKAGE_FILES - {MANIFEST}:
        raise RecoveryError("integrity_manifest", "The package integrity manifest is incomplete.")
    for name, expected in manifest["files"].items():
        if not isinstance(expected, str) or not HASH_RE.fullmatch(expected) or sha256(files[name]) != expected:
            raise RecoveryError("source_changed", f"Package integrity check failed: {name}")
    originals = {name: files["references/release-entry.md" if name == "SKILL.md" else name]
                 for name in CANONICAL_FILES}
    expected_canonical = {name: sha256(data) for name, data in originals.items()}
    if manifest.get("canonical_files") != expected_canonical or canonical_digest(originals) != CANONICAL_SHA256:
        raise RecoveryError("source_changed", f"Original teaching files do not match the pinned {TEACHING_VERSION} source.")
    bundle = decode_timezone_bundle(files[TIMEZONES])
    if (not isinstance(bundle, dict) or bundle.get("schema") != 1
            or bundle.get("distribution") != "tzdata" or bundle.get("version") != "2026.6"
            or bundle.get("iana_version") != "2026f" or not isinstance(bundle.get("licenses"), list)
            or not bundle["licenses"] or not isinstance(bundle.get("zones"), dict)
            or len(bundle["zones"]) != 598 or "UTC" not in bundle["zones"]
            or any(not isinstance(item, dict) or not isinstance(item.get("name"), str)
                   or not item["name"].strip() or not isinstance(item.get("text"), str)
                   or not item["text"].strip() for item in bundle["licenses"])):
        raise RecoveryError("timezone_bundle", "The bundled IANA data metadata is incomplete.")
    zones = {}
    for name, record in bundle["zones"].items():
        if not safe_relative(name) or not isinstance(record, dict):
            raise RecoveryError("timezone_bundle", "Unsafe or malformed IANA data member.")
        try:
            data = base64.b64decode(record["data_base64"], validate=True)
        except (KeyError, ValueError, TypeError) as exc:
            raise RecoveryError("timezone_bundle", f"Invalid encoded IANA data: {name}") from exc
        if not data.startswith(b"TZif") or sha256(data) != record.get("sha256"):
            raise RecoveryError("timezone_bundle", f"IANA data checksum failed: {name}")
        zones[name] = data
    return {"files": files, "canonical": originals, "manifest": manifest,
            "manifest_sha256": sha256(files[MANIFEST]), "bundle": bundle, "zones": zones}


def child_environment(zone_path=None):
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
               PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if zone_path is not None:
        env["PYTHONTZPATH"] = str(zone_path)
    return env


PROBE = r'''
import hashlib, importlib.resources, json, os, pathlib, sys, zoneinfo
sys.path.insert(0, sys.argv[1])
from runtime_checks import check_timezone
checks, fingerprints = {}, {}
for name in sorted(set(["UTC", sys.argv[2]])):
    checks[name] = check_timezone(name)
    if checks[name]["status"] == "ok":
        data, origin = None, None
        for root in zoneinfo.TZPATH:
            candidate = pathlib.Path(root).joinpath(*name.split("/"))
            if candidate.is_file():
                data, origin = candidate.read_bytes(), "TZPATH:" + str(candidate)
                break
        if data is None:
            try:
                node = importlib.resources.files("tzdata.zoneinfo")
                for part in name.split("/"):
                    node = node.joinpath(part)
                data, origin = node.read_bytes(), "python-package:tzdata"
            except (ImportError, OSError, ModuleNotFoundError):
                pass
        fingerprints[name] = {"sha256": hashlib.sha256(data).hexdigest() if data else None,
                              "origin": origin}
print(json.dumps({"checks": checks, "data": fingerprints, "python": sys.version,
                  "executable": sys.executable}, ensure_ascii=False))
'''


def probe_runtime(skill, tz_name, env):
    command = [sys.executable, "-B", "-s", "-c", PROBE, str(skill / "scripts"), tz_name]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            env=env, cwd=skill, timeout=30)
    if result.returncode:
        raise RecoveryError("python_unavailable", "The current Python cannot load the original tools/zoneinfo: "
                            + result.stderr[-2000:])
    probe = load_json(result.stdout, "runtime probe")
    return probe


def timezone_ok(probe):
    return all(check.get("status") == "ok" for check in probe["checks"].values())


def read_owned_marker(workspace):
    marker = workspace / ROOT_MARKER
    if linklike(marker):
        raise RecoveryError("unsafe_workspace", "Workspace ownership marker is a symlink.")
    if marker.exists():
        data = load_json(marker.read_bytes(), ROOT_MARKER)
        if not isinstance(data, dict) or data.get("owner") != OWNER or data.get("repository_id") != REPOSITORY_ID or data.get("schema") != 1:
            raise RecoveryError("workspace_unowned", "The existing directory is not an owned English runtime.")
        active = data.get("active_generation")
        if active is not None and (not isinstance(active, str) or not GENERATION_RE.fullmatch(active)):
            raise RecoveryError("unsafe_workspace", "Invalid active runtime generation name.")
        return data
    if workspace.exists() and any(workspace.iterdir()):
        raise RecoveryError("workspace_unowned", "Choose an empty runtime directory; existing user files will not be overwritten.")
    workspace.mkdir(parents=True, exist_ok=True)
    data = {"schema": 1, "owner": OWNER, "repository_id": REPOSITORY_ID, "active_generation": None}
    try:
        with marker.open("x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
    except FileExistsError:
        return read_owned_marker(workspace)
    return data


def inventory_matches(folder, expected):
    if linklike(folder) or not folder.is_dir():
        return False
    actual = {}
    for path in folder.rglob("*"):
        if linklike(path):
            return False
        if path.is_file():
            name = path.relative_to(folder).as_posix()
            if name not in expected:
                return False
            actual[name] = path.read_bytes()
    return actual == expected


def new_generation(workspace, package):
    generation = workspace / ("runtime-" + uuid4().hex)
    generation.mkdir()
    for dirname, contents in (("skill", package["canonical"]), ("zoneinfo", package["zones"])):
        for name, data in contents.items():
            destination = generation / dirname / PurePosixPath(name)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as handle:
                handle.write(data)
    metadata = {"schema": 1, "owner": OWNER, "deployment_release": DEPLOYMENT_RELEASE,
                "manifest_sha256": package["manifest_sha256"], "canonical_sha256": CANONICAL_SHA256}
    with (generation / "generation.json").open("x", encoding="utf-8") as handle:
        json.dump(metadata, handle, ensure_ascii=False)
    return generation


def generation_matches(generation, package):
    if linklike(generation) or not generation.is_dir():
        return False
    if {path.name for path in generation.iterdir()} != {"skill", "zoneinfo", "generation.json"}:
        return False
    metadata = generation / "generation.json"
    if linklike(metadata) or not metadata.is_file():
        return False
    try:
        data = load_json(metadata.read_bytes(), "generation metadata")
    except RecoveryError:
        return False
    return (isinstance(data, dict) and data.get("owner") == OWNER
            and data.get("deployment_release") == DEPLOYMENT_RELEASE
            and data.get("manifest_sha256") == package["manifest_sha256"]
            and data.get("canonical_sha256") == CANONICAL_SHA256
            and inventory_matches(generation / "skill", package["canonical"])
            and inventory_matches(generation / "zoneinfo", package["zones"]))


def atomic_marker(workspace, marker):
    # Only our previously verified ownership marker is ever replaced.
    read_owned_marker(workspace)
    temp = workspace / (".runtime-marker-" + uuid4().hex + ".tmp")
    try:
        with temp.open("x", encoding="utf-8") as handle:
            json.dump(marker, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp, workspace / ROOT_MARKER)
    finally:
        if temp.exists():
            temp.unlink()


def smoke_tests(skill, workspace, tz_name, env):
    checks = []
    with tempfile.TemporaryDirectory(prefix="runtime-selftest-", dir=workspace) as temporary:
        root = Path(temporary)
        state = root / "fictional-state.json"
        commands = (
            ("review_selftest", "review_scheduler.py", ["--selftest"]),
            ("archive_entry", "learning_archive.py", ["--help"]),
            ("fictional_init", "learning_engine.py", ["init", "--out", str(state), "--name", "RuntimeRecoveryCheck", "--timezone", tz_name]),
            ("fictional_validate", "learning_engine.py", ["validate", str(state)]),
            ("fictional_metrics", "learning_engine.py", ["metrics", str(state)]),
            ("adaptive_metrics", "adaptive_learning.py", ["metrics", "--state", str(state)]),
            ("goal_change_metrics", "goal_management.py", ["metrics", "--state", str(state)]),
            ("fictional_dashboard", "learning_engine.py", ["render", str(state), "--out", str(root / "dashboard.html")]),
            ("teaching_export", "export_handoff.py", [str(root / "teaching-export")]),
        )
        for name, script, args in commands:
            result = subprocess.run([sys.executable, "-B", "-s", str(skill / "scripts" / script), *args],
                                    capture_output=True, text=True, encoding="utf-8", env=env, timeout=45)
            if result.returncode:
                raise RecoveryError("selftest_failed", f"{name} failed ({result.returncode}): "
                                    + (result.stderr or result.stdout)[-3000:])
            checks.append({"name": name, "exit_code": 0, "stdout_sha256": sha256(result.stdout.encode("utf-8"))})
    return checks


def prepare(source, workspace, tz_name="UTC", timezone_source="auto"):
    if sys.version_info < (3, 10):
        raise RecoveryError("python_unavailable", "Use Python 3.10 or newer; this adapter does not install or replace Python.")
    if not safe_relative(tz_name) or not all(re.fullmatch(r"[A-Za-z0-9._+-]+", part) for part in tz_name.split("/")):
        raise RecoveryError("invalid_timezone", "Use the learner's existing valid IANA time-zone identifier.")
    source = Path(source).absolute()
    workspace = Path(workspace).absolute()
    reject_link_chain(workspace, "unsafe_workspace")
    source_resolved, workspace_resolved = source.resolve(), workspace.resolve()
    if source_resolved == workspace_resolved or source_resolved in workspace_resolved.parents or workspace_resolved in source_resolved.parents:
        raise RecoveryError("workspace_overlap", "The runtime workspace must be separate from the package and its ancestors.")
    package = read_package(source)
    marker = read_owned_marker(workspace)
    old_name = marker.get("active_generation")
    old = workspace / old_name if old_name else None
    reused = old is not None and generation_matches(old, package)
    generation = old if reused else new_generation(workspace, package)
    skill = generation / "skill"
    env = child_environment()
    if timezone_source == "bundled":
        env = child_environment(generation / "zoneinfo")
        probe = probe_runtime(skill, tz_name, env)
        selected = "bundled"
    else:
        probe = probe_runtime(skill, tz_name, env)
        selected = "host"
        if not timezone_ok(probe) and tz_name in package["zones"]:
            env = child_environment(generation / "zoneinfo")
            probe = probe_runtime(skill, tz_name, env)
            selected = "bundled"
    if not timezone_ok(probe):
        raise RecoveryError("timezone_unavailable", "Time-zone checks did not pass; retain the learner's record. "
                            + json.dumps(probe["checks"], ensure_ascii=False))
    checks = smoke_tests(skill, workspace, tz_name, env)
    # Recheck after real tool execution before marking this generation active.
    if not generation_matches(generation, package):
        raise RecoveryError("runtime_changed", "The runtime files changed during verification.")
    marker.update(active_generation=generation.name, deployment_release=DEPLOYMENT_RELEASE)
    atomic_marker(workspace, marker)
    report = {
        "schema": 1, "status": "ready", "deployment_release": DEPLOYMENT_RELEASE,
        "teaching_version": TEACHING_VERSION, "canonical_sha256": CANONICAL_SHA256,
        "source_manifest_sha256": package["manifest_sha256"],
        "source_path": str(source_resolved),
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "workspace": str(workspace), "runtime_path": str(skill),
        "generation": generation.name, "action": "reused" if reused else ("recovered" if old else "created"),
        "previous_generation_preserved": old_name if old and not reused else None,
        "python": {"executable": probe["executable"], "version": probe["python"]},
        "timezone": {"name": tz_name, "source": selected, "checks": probe["checks"],
                     "data_fingerprints": probe["data"],
                     "bundle_version": package["bundle"]["version"],
                     "iana_version": package["bundle"]["iana_version"]},
        "selftests": {"status": "passed", "cached": False, "checks": checks, "data": "fictional"},
        "learner_archive": {"status": "not_checked", "reason": "Preparation does not read learner data; inspect the original authorized archive separately."},
        "cloud_sync": {"status": "not_checked", "reason": "No connector or remote storage operation was performed."},
        "network_used": False, "global_environment_changed": False,
    }
    return report, env


def dispatch(report, env, tool, args):
    if tool not in TOOLS:
        raise RecoveryError("unsupported_tool", "Select an original supported command-line tool.")
    script = Path(report["runtime_path"]) / "scripts" / (tool + ".py")
    outputs = []
    for i, arg in enumerate(args):
        flag, equal, value = arg.partition("=")
        # The original argparse CLIs accept unambiguous long-option abbreviations.
        if len(flag) > 2 and flag.startswith("--") and "--out".startswith(flag):
            if equal:
                outputs.append(value)
            elif i + 1 < len(args):
                outputs.append(args[i + 1])
    if tool == "export_handoff":
        positional = False
        for arg in args:
            if arg == "--":
                positional = True
            elif positional or not arg.startswith("-"):
                outputs.append(arg)
                break
    for output in outputs:
        requested = Path(output).absolute()
        reject_link_chain(requested, "protected_output")
        destination = requested.resolve()
        if destination.exists():
            raise RecoveryError("existing_output", "Choose a new output path; existing files and directories are preserved, including dashboards.")
        for protected in (Path(report["workspace"]).resolve(), Path(report["source_path"]).resolve()):
            if destination == protected or protected in destination.parents:
                raise RecoveryError("protected_output", "Tool outputs must be separate from the package and owned runtime directory.")
    # Original tools retain their output-file and learner-identity protections.
    result = subprocess.run([sys.executable, "-B", "-s", str(script), *args],
                            capture_output=True, text=True, encoding="utf-8", env=env, timeout=180)
    report["tool"] = {"name": tool, "exit_code": result.returncode,
                      "stdout": result.stdout, "stderr": result.stderr}
    report["status"] = "completed" if result.returncode == 0 else "tool_failed"
    return report, result.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("prepare", "run"):
        item = sub.add_parser(command)
        item.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1], help="Full skill directory or ZIP")
        item.add_argument("--workspace", type=Path, required=True, help="Separate, empty or already-owned runtime directory")
        item.add_argument("--timezone", default="UTC", help="Use the timezone already recorded in the learner archive")
        item.add_argument("--timezone-source", choices=("auto", "bundled"), default="auto", help="Bundled mode verifies offline restoration without relying on host IANA data")
        if command == "run":
            item.add_argument("--tool", choices=TOOLS, required=True)
            item.add_argument("tool_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        report, env = prepare(args.source, args.workspace, args.timezone, args.timezone_source)
        code = 0
        if args.command == "run":
            tool_args = args.tool_args[1:] if args.tool_args[:1] == ["--"] else args.tool_args
            report, code = dispatch(report, env, args.tool, tool_args)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return code
    except (RecoveryError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"schema": 1, "status": "blocked", "code": getattr(exc, "code", "execution_error"),
                          "message": str(exc), "deployment_release": DEPLOYMENT_RELEASE,
                          "learner_archive": {"status": "not_checked"}, "cloud_sync": {"status": "not_checked"}},
                         ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

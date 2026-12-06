#!/usr/bin/env python3
"""Verify and reconstruct an isolated English runtime from a released Full package.

This deployment adapter does not change teaching files, install packages, access
the network, or read a learner archive during preparation.  ``run`` rechecks
package, runtime, interpreter and timezone integrity before dispatching a named
original tool. Successful smoke checks are reused only for the same verified
environment; their original execution time remains visible in the receipt.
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


DEPLOYMENT_RELEASE = "2026.12.06.4"
TEACHING_VERSION = "1.4.1"
CANONICAL_SHA256 = "eb4a7e42c14194f26d074203ec543175875717e618502ed21ebcaf56dd990600"
REPOSITORY_ID = "1478894447"
MANIFEST = "assets/runtime-integrity.json"
TIMEZONES = "assets/timezone-data.json"
ROOT_MARKER = ".english-runtime.json"
OWNER = "English-Learning-System/runtime"
MAX_BYTES = 8 * 1024 * 1024
CANONICAL_FILES = (
    "references/efficient-execution.md", "references/teaching-contract.md",
    "scripts/vocabulary_archive.py", "scripts/learning_context.py",
    "SKILL.md", "agents/openai.yaml", "assets/icon.svg",
    "assets/dashboard-template.html", "assets/assessment-blueprint.json",
    "assets/item-specimens.json", "assets/assessment-quality.example.json",
    "assets/video-lesson.example.json", "assets/voice-session.example.json",
    "assets/teaching-scenarios.example.json", "assets/teaching-media-bundle.json",
    "assets/teaching-enrollment.example.json",
    "assets/teaching-lifecycle.example.json",
    "assets/vocabulary-ngsl-1.2.json", "assets/vocabulary-ngsl-chat-forms.json",
    "assets/vocabulary-instruments.json",
    "references/assessment.md", "references/assessment-quality.md",
    "references/cloud-handoff.md", "references/curriculum.md",
    "references/adaptive-teaching.md",
    "references/goal-management.md",
    "references/goal-assessment.md", "references/teaching-design.md",
    "references/teaching-orchestration.md", "references/course-media.md",
    "references/vocabulary-assessment.md",
    "references/multimodal.md", "references/voice-sessions.md",
    "references/data-contract.md", "references/memory-and-feedback.md",
    "references/pedagogy.md", "scripts/learning_engine.py",
    "scripts/learning_dashboard.py", "scripts/runtime_checks.py",
    "scripts/learning_archive.py", "scripts/export_handoff.py",
    "scripts/review_scheduler.py", "scripts/assessment_quality.py",
    "scripts/curriculum_runtime.py", "scripts/lesson_media.py", "scripts/voice_bridge.py",
    "scripts/adaptive_learning.py",
    "scripts/goal_management.py",
    "scripts/goal_assessment.py", "scripts/teaching_design.py",
    "scripts/teaching_media.py", "scripts/vocabulary_assessment.py",
    "scripts/education_platform.py", "scripts/course_enrollment.py",
    "scripts/teaching_orchestrator.py", "scripts/course_media.py",
)
PACKAGE_FILES = set(CANONICAL_FILES) | {
    "references/release-entry.md", "scripts/gemini_runtime.py", MANIFEST,
    TIMEZONES, "references/runtime-recovery.md", "references/drive-sync.md",
}
TOOLS = ("vocabulary_archive", "learning_context", "learning_engine", "learning_archive", "runtime_checks",
         "review_scheduler", "export_handoff", "assessment_quality",
         "curriculum_runtime", "lesson_media", "voice_bridge", "adaptive_learning", "goal_management",
         "goal_assessment", "teaching_design", "teaching_media", "vocabulary_assessment",
         "education_platform", "course_enrollment", "teaching_orchestrator", "course_media")
HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
GENERATION_RE = re.compile(r"runtime-[0-9a-f]{32}\Z")
SELFTEST_RECEIPT_RE = re.compile(r"selftest-[0-9a-f]{32}\.json\Z")
CORE_CHECKS = ("review_selftest", "archive_entry", "fictional_init",
               "fictional_validate", "fictional_metrics", "adaptive_metrics",
               "goal_change_metrics", "fictional_dashboard", "teaching_export")
CACHE_RE = re.compile(
    r"scripts/__pycache__/(?:"
    + "|".join(re.escape(Path(name).stem) for name in (*CANONICAL_FILES, "scripts/gemini_runtime.py")
               if name.startswith("scripts/"))
    + r")\.[A-Za-z0-9_-]+(?:\.opt-[0-2])?\.pyc\Z"
)
TEACHING_CHECKS = ("goal_assessment_score", "teaching_design_resume",
                   "teaching_media_extract", "vocabulary_measurement",
                   "course_enrollment_delta", "education_platform_next",
                   "full_course_work_orders", "generic_media_work_order")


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
    for key, expected in (("canonical_file_count", len(CANONICAL_FILES)), ("package_file_count", len(PACKAGE_FILES))):
        if key in manifest and (type(manifest[key]) is not int or manifest[key] != expected):
            raise RecoveryError("integrity_manifest", "The package integrity manifest has an incorrect file count.")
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
import hashlib, importlib.resources, json, os, pathlib, sys, sysconfig, zoneinfo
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
def file_fingerprint(path):
    try:
        path = pathlib.Path(path).resolve(strict=True)
        return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    except (OSError, RuntimeError):
        return None

executable = file_fingerprint(sys.executable)
libraries = {}
library_name = sysconfig.get_config_var("LDLIBRARY")
if library_name:
    for root in (sysconfig.get_config_var("LIBDIR"), sys.base_prefix, pathlib.Path(sys.executable).parent):
        if root:
            candidate = pathlib.Path(root) / library_name
            if candidate.is_file():
                libraries[str(candidate)] = file_fingerprint(candidate)
# Hash the actual interpreter/probe dependencies, including extension modules.
# Package teaching files are separately verified against the canonical inventory.
dependencies = {}
for module in list(sys.modules.values()):
    name = getattr(module, "__file__", None)
    if name and pathlib.Path(name).is_file():
        dependencies[str(pathlib.Path(name).resolve())] = file_fingerprint(name)
identity = {"executable": executable, "version": sys.version,
            "implementation": sys.implementation.name, "cache_tag": sys.implementation.cache_tag,
            "prefix": sys.prefix, "base_prefix": sys.base_prefix, "flags": str(sys.flags),
            "libraries": libraries, "dependencies": dependencies}
print(json.dumps({"checks": checks, "data": fingerprints, "python": sys.version,
                  "executable": sys.executable, "interpreter_identity": identity}, ensure_ascii=False))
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


TEACHING_PROBE = r'''
import copy, hashlib, json, pathlib, socket, subprocess, sys
skill, output, tz_name = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(skill / "scripts"))
import course_enrollment, education_platform, goal_assessment, learning_archive
import learning_engine, teaching_design, teaching_media, vocabulary_assessment
import teaching_orchestrator, course_media

def forbidden(*args, **kwargs):
    raise RuntimeError("offline teaching smoke checks cannot use network or external programs")
socket.socket = socket.create_connection = forbidden
subprocess.Popen = forbidden
checks = []
def require(condition, message):
    if not condition:
        raise ValueError(message)
def checked(name, evidence):
    raw = json.dumps(evidence, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
    checks.append({"name": name, "exit_code": 0, "stdout_sha256": hashlib.sha256(raw).hexdigest(),
                   "evidence": evidence})

examples = json.loads((skill / "assets/teaching-scenarios.example.json").read_text(encoding="utf-8"))
scenario = copy.deepcopy(next(row for row in examples["scenarios"] if row["id"] == "office"))
require(scenario.get("fictional") is True, "only the bundled fictional scenario may be used")
plan, attempt, lesson = scenario["assessment_plan"], scenario["assessment_attempt"], scenario["lesson"]
baseline = copy.deepcopy(scenario)
score = goal_assessment.score_attempt(plan, attempt)
require(score["status"] == "scored" and score["score_pct"] is not None
        and score["completed_target_task_count"] > 0, "goal assessment did not score the fictional answers")
checked("goal_assessment_score", {"scored_tasks": score["completed_target_task_count"],
         "score_pct": score["score_pct"], "coverage_pct": score["coverage_pct"], "data": "fictional"})

media = teaching_media.bundled_examples()
require("office" in media, "the bundled teaching media is missing")
extracted = teaching_media.extract_example("office", output / "office")
raw = (output / "office/lesson.mp4").read_bytes()
require(raw and hashlib.sha256(raw).hexdigest() == media["office"]["sha256"], "extracted media byte mismatch")
require(not extracted["network_used"] and not extracted["learner_playback_confirmed"],
        "extraction cannot claim learner playback")
checked("teaching_media_extract", {"bundled_media_checked": len(media), "extracted_bytes": len(raw),
         "external_synthesis_tested": False, "learner_playback_confirmed": False})

course_errors = teaching_design.validate_course(scenario["course"], plan,
    scenario["course"].get("assessment_basis", {}).get("report_snapshot"))
require(not course_errors, "example course validation failed: " + "; ".join(course_errors))
session = teaching_design.start_session(lesson, plan["learner_id"])
session = teaching_design.apply_event(lesson, session, {"id": "runtime-fictional-orientation",
    "at": "2026-12-06T12:00:00+08:00", "type": "delivered", "section": "orientation"})
position = teaching_design.session_status(lesson, session)
require(position["next_action"] == "deliver_input" and not position["mastery_inferred"],
        "the teaching breakpoint or evidence boundary was lost")
html = teaching_design.render_lesson(lesson, media_root=output, learner_id=plan["learner_id"])
require("data:video/mp4;base64," in html and lesson["title"] in html, "teaching lesson lacks its real media")
(output / "teaching-lesson.html").write_text(html, encoding="utf-8")
require(scenario == baseline, "the teaching probe mutated a source example")
checked("teaching_design_resume", {"next_action": position["next_action"], "rendered_bytes": len(html.encode("utf-8")),
         "embedded_media": True, "mastery_inferred": False})

bank = vocabulary_assessment.load_bank()
vocabulary = vocabulary_assessment.start_session(bank, "RuntimeFictionalVocabulary", seed=140,
    sample_per_band=5, session_id="runtime-fictional-vocabulary", started_at="2026-12-06T04:00:00Z")
first = vocabulary_assessment.next_items(vocabulary, bank, 1)["items"][0]
require("definition" not in first and "answer" not in first, "vocabulary question leaked the answer")
vocabulary = vocabulary_assessment.record_response(vocabulary, bank, first["id"], unknown=True,
    responded_at="2026-12-06T04:01:00Z")
vocabulary_report = vocabulary_assessment.score_session(vocabulary, bank)
require(vocabulary_report["completion"]["scored"] == 1 and vocabulary_report["score"]["correct"] == 0
        and vocabulary_report["quantity_estimate"] is None and vocabulary_report["cefr_level"] is None,
        "unfinished vocabulary measurement must preserve the actual score without inventing a total")
checked("vocabulary_measurement", {"bank_population": bank["population"], "scored": 1,
         "planned": vocabulary_report["completion"]["planned"], "quantity_estimate": None, "cefr_level": None})

# The authored enrollment asset binds explicit criteria, original form bytes,
# actual fictional source prefixes, and a matching course acceptance record.
enrollment = course_enrollment.example_bundle("office")
require(enrollment.get("fictional") is True, "only fictional enrollment material may be exercised")
state, spec = enrollment["state"], enrollment["spec"]
before = copy.deepcopy(state)
native_attempt = spec["assessment_attempts"][0]
state_raw = json.dumps(state, ensure_ascii=False, sort_keys=True).encode("utf-8")
delta = course_enrollment.enroll_course(state, spec, hashlib.sha256(state_raw).hexdigest())
require(state == before and delta["kind"] == "checkpoint_delta", "enrollment mutated the input state")
enrolled = copy.deepcopy(state)
learning_archive._delta_event(enrolled, {"event": delta})
enrolled.update(revision=enrolled["revision"] + 1, updated_at=delta["occurred_at"])
enrolled["event_ids"].append(delta["event_id"])
require(not learning_engine.validate(enrolled), "enrolled fictional checkpoint is invalid")
require(enrolled["goal_assessment_attempts"][0] == native_attempt and not enrolled["observations"],
        "enrollment rewrote assessment answers or invented ability evidence")
checked("course_enrollment_delta", {"delta_kind": delta["kind"], "input_preserved": state == before,
         "native_lessons": len(enrolled["curriculum_plans"][0]["lessons"]), "new_ability_observations": 0})

platform_report = education_platform.metrics(enrolled)
require(platform_report["next_step"]["action"] == "explain_assessment_report", "scores must be explained before teaching")
report = goal_assessment.report_for_state(enrolled)
delivery = {"id": "runtime-fictional-report-delivered", "type": "report_delivered",
            "learner_id": enrolled["learner_id"], "occurred_at": "2026-12-06T12:01:00+08:00",
            "evidence_ref": "runtime-fictional-report-explanation", "report_sha256": education_platform.digest(report),
            "explained": {key: True for key in ("scores", "coverage", "gaps", "next_teaching")}}
platform_delta = education_platform.make_delta(enrolled, "f" * 64, appends={"education_events": [delivery]},
    event_id="runtime-fictional-platform-delta", occurred_at="2026-12-06T12:02:00+08:00")
continued = copy.deepcopy(enrolled)
learning_archive._delta_event(continued, {"event": platform_delta})
next_action = education_platform.next_step(continued)["action"]
require(next_action == "deliver_orientation", "report delivery did not lead to the teaching introduction")
require(not learning_engine.validate(continued), "platform teaching continuation is invalid")
checked("education_platform_next", {"before_report_delivery": platform_report["next_step"]["action"],
         "after_report_delivery": next_action, "archive_published": False})
complete = json.loads((skill / "assets/teaching-lifecycle.example.json").read_text(encoding="utf-8"))
node_count = lesson_count = checkpoint_count = 0
for example in complete["examples"]:
    contract = example["spec"]["course"]
    production_state = copy.deepcopy(example["state"])
    production_state["goal_assessment_plans"] = [example["spec"]["assessment_plan"]]
    production_state["goal_assessment_attempts"] = copy.deepcopy(example["spec"]["assessment_attempts"])
    production = teaching_orchestrator.build(production_state, course=contract)
    planned_nodes = {node["id"] for node in contract["nodes"]}
    require({order["node_id"] for order in production["work_orders"]} == planned_nodes,
            "teacher production does not cover every course node")
    node_count += len(planned_nodes)
    lesson_count += len(example["spec"]["lessons"])
    checkpoint_count += len(example["checkpoint_forms"])
require(node_count == 16 and lesson_count == 9 and checkpoint_count == 7, "complete course fixture inventory changed")
checked("full_course_work_orders", {"courses": len(complete["examples"]), "nodes": node_count,
    "actual_lesson_packets": lesson_count, "actual_checkpoint_forms": checkpoint_count,
    "work_orders_are_completed_materials": False})
media_order = course_media.prepare_lesson(complete["examples"][0]["spec"]["lessons"][0],
    output / "unavailable-media-engine", engine="none", rights="original")
require(media_order["status"] != "ready" and media_order.get("work_order"),
        "unavailable synthesis was misreported as real media")
checked("generic_media_work_order", {"packet_bound": True, "missing_engine_reported": True,
    "external_synthesis_tested": False, "learner_playback_confirmed": False})
print(json.dumps({"checks": checks, "data": "fictional", "network_used": False,
                  "external_programs_used": False}, ensure_ascii=False, allow_nan=False))
'''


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
        result = subprocess.run([sys.executable, "-B", "-s", "-c", TEACHING_PROBE,
                                 str(skill), str(root), tz_name], capture_output=True, text=True,
                                encoding="utf-8", env=env, cwd=skill, timeout=45)
        if result.returncode:
            raise RecoveryError("selftest_failed", "teaching capability checks failed: "
                                + (result.stderr or result.stdout)[-3000:])
        teaching = load_json(result.stdout, "teaching capability checks")
        items = teaching.get("checks") if isinstance(teaching, dict) else None
        if (not isinstance(items, list) or len(items) != len(TEACHING_CHECKS)
                or any(not isinstance(item, dict) or item.get("exit_code") != 0
                       or not isinstance(item.get("stdout_sha256"), str)
                       or not HASH_RE.fullmatch(item["stdout_sha256"]) for item in items)
                or {item.get("name") for item in items} != set(TEACHING_CHECKS)
                or teaching.get("data") != "fictional" or teaching.get("network_used") is not False
                or teaching.get("external_programs_used") is not False):
            raise RecoveryError("selftest_failed", "Teaching capability checks returned an incomplete receipt.")
        checks.extend(items)
    return checks


def _successful_checks(checks):
    expected = set(CORE_CHECKS + TEACHING_CHECKS)
    return (isinstance(checks, list) and len(checks) == len(expected)
            and all(isinstance(item, dict) and type(item.get("exit_code")) is int
                    and item["exit_code"] == 0 and isinstance(item.get("stdout_sha256"), str)
                    and HASH_RE.fullmatch(item["stdout_sha256"])
                    for item in checks)
            and {item.get("name") for item in checks} == expected)


def _selftest_binding(source, generation, package, tz_name, selected, probe, env):
    """Bind reuse to bytes checked now, never just a remembered version label."""
    identity = probe.get("interpreter_identity")
    if (not isinstance(identity, dict) or not isinstance(identity.get("executable"), dict)
            or not isinstance(identity.get("libraries"), dict)
            or not isinstance(identity.get("dependencies"), dict) or not identity["dependencies"]
            or not isinstance(probe.get("data"), dict)
            or set(probe["data"]) != set(probe["checks"])):
        return None
    fingerprints = [identity["executable"], *identity.get("libraries", {}).values(),
                    *identity.get("dependencies", {}).values(), *probe["data"].values()]
    if any(not isinstance(item, dict) or not isinstance(item.get("sha256"), str)
           or not HASH_RE.fullmatch(item["sha256"]) for item in fingerprints):
        return None
    return {"schema": 1, "generation": str(generation.resolve()), "source": str(source),
            "source_manifest_sha256": package["manifest_sha256"],
            "canonical_sha256": CANONICAL_SHA256,
            "adapter_sha256": sha256(Path(__file__).read_bytes()),
            "interpreter": identity,
            "environment_sha256": _receipt_digest({
                key: value for key, value in sorted(env.items())
                if key.startswith(("PYTHON", "LD_", "DYLD_"))}),
            "timezone": {"name": tz_name, "source": selected, "checks": probe["checks"],
                         "data_fingerprints": probe["data"]}}


def _receipt_digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8"))


def _read_selftest_receipt(workspace, marker, binding):
    """Return only a complete successful receipt pinned by the owned marker."""
    if binding is None:
        return None
    entries = marker.get("selftest_receipts", {})
    entry = entries.get(_receipt_digest(binding)) if isinstance(entries, dict) else None
    if (not isinstance(entry, dict) or not isinstance(entry.get("name"), str)
            or not SELFTEST_RECEIPT_RE.fullmatch(entry["name"])
            or not isinstance(entry.get("sha256"), str) or not HASH_RE.fullmatch(entry["sha256"])):
        return None
    path = workspace / entry["name"]
    try:
        if linklike(path) or not path.is_file() or path.stat().st_size > 256 * 1024:
            return None
        raw = path.read_bytes()
        if sha256(raw) != entry["sha256"]:
            return None
        receipt = load_json(raw, "selftest receipt")
        checked_at = datetime.fromisoformat(receipt["checked_at"])
        if (receipt.get("schema") != "english-runtime-selftest/1"
                or receipt.get("status") != "passed" or receipt.get("binding") != binding
                or receipt.get("data") != "fictional" or receipt.get("network_used") is not False
                or checked_at.tzinfo is None or checked_at > datetime.now(timezone.utc)
                or not _successful_checks(receipt.get("checks"))):
            return None
        return receipt, str(path)
    except (OSError, RecoveryError, KeyError, ValueError, TypeError, AttributeError):
        return None


def _save_selftest_receipt(workspace, marker, binding, checks, checked_at):
    receipt = {"schema": "english-runtime-selftest/1", "status": "passed",
               "binding": binding, "checked_at": checked_at, "checks": checks,
               "data": "fictional", "network_used": False}
    raw = (json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2,
                      allow_nan=False) + "\n").encode("utf-8")
    path = workspace / ("selftest-" + uuid4().hex + ".json")
    with path.open("xb") as output:
        output.write(raw)
    entries = marker.get("selftest_receipts")
    if not isinstance(entries, dict):
        entries = {}
    marker["selftest_receipts"] = entries
    if binding is not None:
        entries[_receipt_digest(binding)] = {"name": path.name, "sha256": sha256(raw)}
    return str(path)


def prepare(source, workspace, tz_name="UTC", timezone_source="auto", *, force_selftests=False):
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
    binding = _selftest_binding(source_resolved, generation, package, tz_name, selected, probe, env)
    prior = None if force_selftests else _read_selftest_receipt(workspace, marker, binding)
    cached = prior is not None
    if cached:
        receipt, receipt_path = prior
        checks, checked_at = receipt["checks"], receipt["checked_at"]
    else:
        # If an explicit recheck fails, an older pass must not become reusable.
        entries = marker.get("selftest_receipts", {})
        key = _receipt_digest(binding) if binding is not None else None
        if isinstance(entries, dict) and key in entries:
            del entries[key]
            atomic_marker(workspace, marker)
        checks = smoke_tests(skill, workspace, tz_name, env)
        if not _successful_checks(checks):
            raise RecoveryError("selftest_failed", "The smoke test suite did not return all successful checks.")
        checked_at = datetime.now(timezone.utc).isoformat()
    # Recheck after real tool execution before marking this generation active.
    if not generation_matches(generation, package):
        raise RecoveryError("runtime_changed", "The runtime files changed during verification.")
    if not cached:
        receipt_path = _save_selftest_receipt(workspace, marker, binding, checks, checked_at)
    marker.update(active_generation=generation.name, deployment_release=DEPLOYMENT_RELEASE)
    atomic_marker(workspace, marker)
    report = {
        "schema": 1, "status": "ready", "deployment_release": DEPLOYMENT_RELEASE,
        "teaching_version": TEACHING_VERSION, "canonical_sha256": CANONICAL_SHA256,
        "canonical_file_count": len(package["canonical"]), "package_file_count": len(package["files"]),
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
        "integrity_checked_now": True,
        "selftests": {"status": "passed", "cached": cached,
                      "execution": "reused" if cached else "performed",
                      "checked_at": checked_at, "receipt_path": receipt_path,
                      "binding_sha256": _receipt_digest(binding) if binding is not None else None,
                      "checks": checks, "data": "fictional"},
        "learner_archive": {"status": "not_checked", "reason": "Preparation does not read learner data; inspect the original authorized archive separately."},
        "cloud_sync": {"status": "not_checked", "reason": "No connector or remote storage operation was performed."},
        "network_used": False, "global_environment_changed": False,
    }
    return report, env


def compact_report(report):
    """Keep execution results; omit repeated internal selftest evidence by default."""
    result = {key: report[key] for key in (
        "schema", "status", "deployment_release", "teaching_version", "canonical_sha256",
        "generation", "action", "runtime_path", "integrity_checked_now", "network_used",
        "global_environment_changed")}
    checks = report["selftests"]
    result["selftests"] = {key: checks[key] for key in (
        "status", "cached", "execution", "checked_at", "receipt_path")}
    result["selftests"]["check_count"] = len(checks["checks"])
    zone = report["timezone"]
    result["timezone"] = {"name": zone["name"], "source": zone["source"],
                          "checks": {name: {"status": value["status"]}
                                     for name, value in zone["checks"].items()}}
    for key in ("learner_archive", "cloud_sync"):
        result[key] = {"status": report[key]["status"]}
    if "tool" in report:
        result["tool"] = report["tool"]
    return result


def reusable_media_cache(path):
    """Recognize a dedicated media cache without opening unrelated records.

    An empty directory or the producer's bounded object/manifest layout may be
    reused. Actual object hashes, streams and samples are rechecked by the
    original media tool before it uses an object.
    """
    try:
        if not path.is_dir() or path.is_symlink():
            return False
        members = {item.name: item for item in path.iterdir()}
        if set(members) - {"objects", "course-media.json"} or any(item.is_symlink() for item in members.values()):
            return False
        manifest = members.get("course-media.json")
        if manifest is not None:
            if not manifest.is_file() or manifest.stat().st_size > MAX_BYTES:
                return False
            if json.loads(manifest.read_text(encoding="utf-8")).get("schema") != "english-course-media-bundle/1":
                return False
        objects = members.get("objects")
        if objects is None:
            return True
        if not objects.is_dir():
            return False
        for obj in objects.iterdir():
            if obj.is_symlink() or not obj.is_dir() or not HASH_RE.fullmatch(obj.name):
                return False
            receipt_path = obj / "media-receipt.json"
            if receipt_path.is_symlink() or not receipt_path.is_file() or receipt_path.stat().st_size > MAX_BYTES:
                return False
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if receipt.get("schema") != "english-course-media-object/1" or receipt.get("request_sha256") != obj.name:
                return False
            expected = ({"lesson.mp4", "narration.wav", "captions-en.vtt"} if receipt.get("purpose") == "teaching"
                        else {"stimulus.wav"} if receipt.get("purpose") == "assessment" else set())
            if not expected or set(receipt.get("files", {})) != expected:
                return False
            if {item.name for item in obj.iterdir()} != expected | {"media-receipt.json"}:
                return False
            if any((obj / name).is_symlink() or not (obj / name).is_file() for name in expected):
                return False
        return True
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def reusable_vocabulary_output(path, command):
    """Recognize a complete immutable result before its producer rechecks inputs.

    This is a narrow retry exception, not permission to overwrite a directory.
    The vocabulary tool still compares every current input hash and rechecks
    these output bytes before returning its existing receipt.
    """
    schemas = {"prepare": "vocabulary-archive-receipt/1", "queue-plan": "vocabulary-queue-plan/1"}
    if command not in schemas:
        return False
    try:
        if linklike(path) or not path.is_dir():
            return False
        members = {item.name: item for item in path.iterdir()}
        if ("receipt.json" not in members or
                any(linklike(item) or not item.is_file() for item in members.values())):
            return False
        receipt_path = members["receipt.json"]
        if receipt_path.stat().st_size > 256 * 1024:
            return False
        receipt = load_json(receipt_path.read_bytes(), "vocabulary retry receipt")
        if (not isinstance(receipt, dict) or receipt.get("schema") != schemas[command]
                or receipt.get("cloud_write_performed") is not False):
            return False
        sources, files = receipt.get("sources"), receipt.get("files")
        if not isinstance(sources, dict) or not isinstance(files, dict):
            return False
        if command == "prepare":
            hashes = {"manifest_sha256", "checkpoint_sha256", "session_sha256", "bank_sha256"}
            if (set(sources) != hashes | {"report_requested"}
                    or type(sources.get("report_requested")) is not bool
                    or type(receipt.get("changed")) is not bool):
                return False
            expected = {"event.json", "checkpoint.json"} if receipt["changed"] else set()
            status = "pending_cloud_upload" if receipt["changed"] else "already_in_checkpoint"
            if receipt.get("status") != status:
                return False
            if sources["report_requested"]:
                expected.add("score.json")
        else:
            hashes = {"prepared_receipt_sha256", "manifest_sha256", "config_sha256", "upload_observations_sha256"}
            layouts = {"pending_sync": set(), "already_in_checkpoint": set(), "awaiting_uploaded_files": set(),
                       "awaiting_candidate_upload": {"candidate_manifest.json"},
                       "pending_request_upload": {"sync_request.json"}}
            if (set(sources) != hashes | {"candidate_sha256"}
                    or receipt.get("provider_readback_performed") is not False
                    or receipt.get("observations_source") != "caller_supplied"
                    or receipt.get("status") not in layouts):
                return False
            if sources["candidate_sha256"] is not None:
                hashes.add("candidate_sha256")
            expected = layouts[receipt["status"]]
        if any(not isinstance(sources.get(key), str) or not HASH_RE.fullmatch(sources[key]) for key in hashes):
            return False
        if set(files) != expected or set(members) != expected | {"receipt.json"}:
            return False
        for name, metadata in files.items():
            if (not isinstance(metadata, dict) or set(metadata) != {"sha256", "bytes"}
                    or not isinstance(metadata["sha256"], str) or not HASH_RE.fullmatch(metadata["sha256"])
                    or type(metadata["bytes"]) is not int or metadata["bytes"] < 0
                    or members[name].stat().st_size != metadata["bytes"]):
                return False
            fingerprint = hashlib.sha256()
            with members[name].open("rb") as contents:
                for block in iter(lambda: contents.read(1024 * 1024), b""):
                    fingerprint.update(block)
            if fingerprint.hexdigest() != metadata["sha256"]:
                return False
        return True
    except (OSError, RecoveryError, ValueError, TypeError, AttributeError):
        return False


def dispatch(report, env, tool, args):
    if tool not in TOOLS:
        raise RecoveryError("unsupported_tool", "Select an original supported command-line tool.")
    script = Path(report["runtime_path"]) / "scripts" / (tool + ".py")
    args = list(args)
    outputs = []
    output_options = ("--out", "--out-dir", "--cache") if tool == "course_media" else ("--out", "--out-dir")
    for i, arg in enumerate(args):
        flag, equal, value = arg.partition("=")
        # The original argparse CLIs accept unambiguous long-option abbreviations.
        options = [option for option in output_options if option.startswith(flag)] if len(flag) > 2 and flag.startswith("--") else []
        if options:
            cache = options == ["--cache"]
            if equal:
                outputs.append((i, flag + "=", value, cache))
            elif i + 1 < len(args):
                outputs.append((i + 1, "", args[i + 1], cache))
    if tool == "export_handoff":
        positional = False
        for i, arg in enumerate(args):
            if arg == "--":
                positional = True
            elif positional or not arg.startswith("-"):
                outputs.append((i, "", arg, False))
                break
    for index, prefix, output, cache in outputs:
        # export_handoff expands '~'; normalize and forward the same absolute
        # value for every tool so validation and execution cannot disagree.
        try:
            requested = Path(output).expanduser().absolute()
        except RuntimeError as exc:
            raise RecoveryError("invalid_output", "The requested output home directory cannot be resolved.") from exc
        reject_link_chain(requested, "protected_output")
        destination = requested.resolve()
        for protected in (Path(report["workspace"]).resolve(), Path(report["source_path"]).resolve()):
            if destination == protected or protected in destination.parents:
                raise RecoveryError("protected_output", "Tool outputs must be separate from the package and owned runtime directory.")
        reusable = ((cache and reusable_media_cache(destination)) or
                    (tool == "vocabulary_archive" and args and reusable_vocabulary_output(destination, args[0])))
        if destination.exists() and not reusable:
            raise RecoveryError("existing_output", "Choose a new output path; only a recognized course-media cache or an unchanged vocabulary archive result may be reused.")
        args[index] = prefix + str(requested)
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
        item.add_argument("--details", action="store_true", help="Print the complete integrity and smoke-test report")
        item.add_argument("--refresh-selftests", action="store_true", help="Repeat smoke checks even when a matching successful receipt exists")
        if command == "run":
            item.add_argument("--tool", choices=TOOLS, required=True)
            item.add_argument("tool_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        report, env = prepare(args.source, args.workspace, args.timezone, args.timezone_source,
                              force_selftests=args.refresh_selftests)
        code = 0
        if args.command == "run":
            tool_args = args.tool_args[1:] if args.tool_args[:1] == ["--"] else args.tool_args
            report, code = dispatch(report, env, args.tool, tool_args)
        print(json.dumps(report if args.details else compact_report(report), ensure_ascii=False,
                         indent=2 if args.details else None,
                         separators=None if args.details else (",", ":"), allow_nan=False))
        return code
    except (RecoveryError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"schema": 1, "status": "blocked", "code": getattr(exc, "code", "execution_error"),
                          "message": str(exc), "deployment_release": DEPLOYMENT_RELEASE,
                          "learner_archive": {"status": "not_checked"}, "cloud_sync": {"status": "not_checked"}},
                         ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

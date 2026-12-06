#!/usr/bin/env python3
"""English Learning Protocol 1.0.1. Deterministic bookkeeping, not psychometric validation."""
import argparse
import hashlib
import json
import math
import os
import re
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from learning_dashboard import render_page
from assessment_quality import report_context
from runtime_checks import check_timezone
from curriculum_runtime import validate_state as validate_curriculum, curriculum_metrics

VERSION = "1.0.1"
SKILLS = ("listening", "speaking", "reading", "writing")
ASSESSMENT_DOMAINS = (*SKILLS, "language")
LEARNER_STATUSES = ("needs_goal", "diagnosing", "learning", "review_required", "graduation_pending",
                    "graduated", "maintenance", "archived")
SYNC_STATUSES = ("pending_sync", "verified", "offline", "conflict", "failed", "synced")
COUNTS = {
    "baseline": {"language": 24, "reading": 20, "listening": 20, "speaking": 3, "writing": 2},
    "stage": {"language": 12, "reading": 8, "listening": 8, "speaking": 2, "writing": 1},
    "final": {"language": 24, "reading": 20, "listening": 20, "speaking": 3, "writing": 2},
}


def output_parent(destination):
    """Open each output directory without following symbolic links."""
    path = Path(destination)
    if not path.name or path.name in (".", ".."):
        raise ValueError("Output must name a file, not a directory")
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise ValueError("This platform does not support safe no-follow output paths")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(path.anchor or ".", flags)
    parts = path.parts[1:-1] if path.is_absolute() else path.parts[:-1]
    try:
        for component in parts:
            info = os.stat(component, dir_fd=descriptor, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                raise ValueError("Refusing a symbolic link in the output path")
            child = os.open(component, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        return descriptor, path.name
    except BaseException:
        os.close(descriptor)
        raise


def check_dashboard(handle):
    header = handle.read(1024)
    if b'<meta name="generator" content="English Learning Dashboard">' not in header and '<title>英语学习驾驶舱</title>'.encode("utf-8") not in header:
        raise ValueError("--replace requires a previously generated learning dashboard")


def write_windows_output(destination, content, *, source, replace):
    path = Path(destination).absolute()
    for part in (*path.parents, path):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Output path contains a Windows reparse point")
    if path.exists():
        if not path.is_file() or source is not None and os.path.samefile(source, path):
            raise ValueError("Output must be separate from the input")
        if not replace:
            raise FileExistsError("Choose a new output filename")
        with path.open("rb") as handle:
            check_dashboard(handle)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".learning-output-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        # Windows rename refuses an existing target. Only the dashboard may be replaced.
        if replace and path.exists():
            with path.open("rb") as handle:
                check_dashboard(handle)
            os.replace(temporary, path)
        else:
            os.rename(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_new_output(destination, content, *, source=None, replace=False):
    """Publish a new file; only explicit dashboard replacement may overwrite."""
    if os.name == "nt":
        return write_windows_output(destination, content, source=source, replace=replace)
    parent, name = output_parent(destination)
    temporary = None

    def target_info():
        try:
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Refusing a symbolic-link output target")
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Output target must be a regular file")
        if source is not None and os.path.samestat(info, os.stat(source)):
            raise ValueError("Input and output must not be the same file")
        if not replace:
            raise FileExistsError("Output already exists; choose a new file (render alone supports --replace)")
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent), "rb") as handle:
            check_dashboard(handle)
        return info

    try:
        target_info()
        candidate = ".learning-output-" + uuid4().hex + ".tmp"
        descriptor = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=parent)
        temporary = candidate
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        existing = target_info()
        if existing is not None:
            os.replace(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
            temporary = None
        else:
            # A hard-link publication is atomic and fails if another file appeared.
            os.link(temporary, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        os.fsync(parent)
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary, dir_fd=parent)
            except FileNotFoundError:
                pass
        os.close(parent)


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def goal_digest(goal):
    return digest({k: v for k, v in goal.items() if k != "definition_sha256"})


def now():
    return datetime.now(timezone.utc).isoformat()


def instant(text):
    if not isinstance(text, str):
        raise ValueError("Timestamp must be a string")
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timestamp must include timezone")
    return dt


def number(x, low=None, high=None):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and (low is None or x >= low) and (high is None or x <= high)


def percentage(numerator, denominator, complete=None):
    if not denominator:
        return None
    value = round(100 * numerator / denominator, 1)
    if complete is False and value >= 100:
        return 99.9
    return value


def comparison_key_valid(key):
    required = {"blueprint_id", "level_by_skill", "task_domain", "mode", "tool_conditions", "playback_conditions", "rubric_version", "scoring_method"}
    if not isinstance(key, dict) or not required <= key.keys():
        return False
    levels = key.get("level_by_skill")
    if not isinstance(levels, dict) or not set(SKILLS) <= levels.keys():
        return False
    return all(isinstance(levels[s], str) and bool(levels[s].strip()) for s in SKILLS) and all(key[k] is not None and key[k] != "" for k in required - {"level_by_skill"})


def nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def hash_valid(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) is not None


def new_state(name="学习者", tz="Asia/Shanghai"):
    return {
        "schema_version": "1.0", "protocol_version": VERSION,
        "learner_id": str(uuid4()), "revision": 0, "updated_at": now(),
        "status": "needs_goal", "profile": {"display_name": name, "instruction_language": "zh-CN", "timezone": tz,
            "weekly_minutes": None, "session_minutes": None, "audio_input": None, "audio_output": None},
        "active_goal_id": None, "goal_versions": [], "baseline_at": {},
        "observations": [], "assessments": [], "sessions": [], "learning_items": [],
        "event_ids": [], "next_actions": ["确定总体目标与时间预算", "检查音频条件并开始分段初测"],
        "sync": {"status": "pending_sync", "provider": None, "manifest_file_id": None, "last_verified_at": None},
    }


def required_assessment_domains(goal):
    """An absent scope preserves the full assessment required by legacy goals."""
    return tuple(goal.get("required_assessment_domains", ASSESSMENT_DOMAINS))


def review_tracks(state):
    """Yield optional flat or modality-specific tracks without modifying them."""
    for item in state.get("learning_items", []):
        if not isinstance(item, dict):
            continue
        for mode in ("recognition", "production"):
            track = item.get(mode)
            if track is None:
                continue
            label = f"learning_items[{item.get('id', '?')}].{mode}"
            yield label, mode, track
            if isinstance(track, dict):
                for modality in ("written", "audio", "spoken"):
                    if modality in track:
                        yield label + "." + modality, mode, track[modality]


def review_track_errors(label, mode, track):
    errors = []
    if track is None:
        return errors
    if not isinstance(track, dict):
        return [label + " must be an object or null"]
    if "schema_version" in track and track["schema_version"] != "1.0":
        errors.append(label + ": unsupported review schema; migrate explicitly")
    if "track" in track and track["track"] != mode:
        errors.append(label + ": review track does not match " + mode)
    if "modality" in track and track["modality"] not in ("written", "audio", "spoken"):
        errors.append(label + ": invalid review modality")
    if "learner_timezone" in track:
        zone = check_timezone(track["learner_timezone"])
        if zone["status"] == "invalid":
            errors.append(label + ".learner_timezone: " + zone["message"])
    if "review_level" in track and (type(track["review_level"]) is not int or not 0 <= track["review_level"] <= 5):
        errors.append(label + ": review_level must be an integer from 0 through 5")
    for key in ("independent_success_count", "distinct_transfer_contexts"):
        if key in track and (type(track[key]) is not int or track[key] < 0):
            errors.append(label + ": " + key + " must be a nonnegative integer")
    for key in ("course_completed", "maintenance_active", "retry_pending", "needs_repair", "retained",
                "transfer_confirmed", "ladder_completed"):
        if key in track and type(track[key]) is not bool:
            errors.append(label + ": " + key + " must be boolean")
    for key in ("last_event_at", "last_direct_practice_at", "last_repair_at", "next_due_at"):
        if track.get(key) is not None:
            try:
                instant(track[key])
            except (ValueError, TypeError):
                errors.append(label + ": " + key + " must be a timezone-aware timestamp or null")
    for key in ("events", "retention_evidence", "transfer_evidence"):
        if key not in track:
            continue
        rows = track[key]
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            errors.append(label + ": " + key + " must be an object array")
            continue
        ids = []
        for row in rows:
            if "event_id" in row:
                if not nonempty_string(row["event_id"]):
                    errors.append(label + ": review event_id must be a nonempty string")
                else:
                    ids.append(row["event_id"])
            if "occurred_at" in row:
                try:
                    instant(row["occurred_at"])
                except (ValueError, TypeError):
                    errors.append(label + ": review event timestamp must include a timezone")
        if len(ids) != len(set(ids)):
            errors.append(label + ": duplicate event_id in " + key)
    return errors


def runtime_warnings(state):
    """Missing timezone data is a runtime limitation, not a corrupt archive."""
    candidates = [("profile.timezone", state.get("profile", {}).get("timezone"))]
    candidates.extend((label + ".learner_timezone", track["learner_timezone"])
                      for label, _, track in review_tracks(state)
                      if isinstance(track, dict) and "learner_timezone" in track)
    warnings = []
    checked = set()
    for field, name in candidates:
        if not isinstance(name, str) or name in checked:
            continue
        checked.add(name)
        result = check_timezone(name)
        if result["status"] == "missing_data":
            warnings.append({"field": field, **result})
    return warnings


def validate(state, allow_unsealed=False):
    errors = []
    if not isinstance(state, dict):
        return ["State must be a JSON object"]
    if state.get("schema_version") != "1.0" or state.get("protocol_version") != VERSION:
        errors.append("Unsupported schema/protocol version; migrate explicitly")
    if not nonempty_string(state.get("learner_id")):
        errors.append("learner_id must be a nonempty stable identifier")
    if state.get("status") not in LEARNER_STATUSES:
        errors.append("Unsupported learner status")
    if state.get("active_goal_id") is not None and not nonempty_string(state["active_goal_id"]):
        errors.append("active_goal_id must be a nonempty identifier or null")
    for field in ("profile", "sync", "baseline_at"):
        if not isinstance(state.get(field), dict):
            errors.append(field + " must be an object")
    if not isinstance(state.get("next_actions"), list) or any(not isinstance(x, str) for x in state.get("next_actions", [])):
        errors.append("next_actions must be a string array")
    if type(state.get("revision")) is not int or state.get("revision", -1) < 0:
        errors.append("revision must be a nonnegative integer")
    try:
        instant(state["updated_at"])
    except (ValueError, KeyError, TypeError):
        errors.append("updated_at must be a timezone-aware ISO timestamp")
    for key in ("goal_versions", "observations", "assessments", "sessions", "learning_items", "event_ids"):
        if not isinstance(state.get(key), list):
            errors.append(key + " must be an array")
    if errors:
        return errors
    profile = state["profile"]
    zone = check_timezone(profile.get("timezone"))
    if zone["status"] == "invalid":
        errors.append("profile.timezone: " + zone["message"])
    for field in ("weekly_minutes", "session_minutes"):
        if profile.get(field) is not None and not number(profile[field], 0):
            errors.append("profile." + field + " must be a nonnegative finite number or null")
    sync = state["sync"]
    if sync.get("status") not in SYNC_STATUSES:
        errors.append("Unsupported sync status")
    for field in ("provider", "manifest_file_id"):
        if sync.get(field) is not None and not nonempty_string(sync[field]):
            errors.append("sync." + field + " must be a nonempty string or null")
    if sync.get("last_verified_at") is not None:
        try:
            instant(sync["last_verified_at"])
        except (ValueError, TypeError):
            errors.append("sync.last_verified_at must be a timezone-aware timestamp or null")
    if sync.get("status") == "verified" and sync.get("last_verified_at") is None:
        errors.append("Verified sync requires its historical last_verified_at")
    for key in ("goal_versions", "observations", "assessments", "sessions", "learning_items"):
        if any(not isinstance(x, dict) for x in state[key]):
            errors.append(key + " entries must be objects")
            continue
        ids = [x.get("id") for x in state[key]]
        if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
            errors.append(key + " requires unique non-null ids")
    if errors:
        return errors
    for label, mode, track in review_tracks(state):
        errors.extend(review_track_errors(label, mode, track))
    if any(not isinstance(e, str) or not e for e in state["event_ids"]):
        return ["event_ids must be nonempty strings"]
    if len(set(state["event_ids"])) != len(state["event_ids"]):
        errors.append("Duplicate event_ids")
    goals = {g["id"]: g for g in state["goal_versions"] if g.get("id")}
    if state.get("active_goal_id") and state["active_goal_id"] not in goals:
        errors.append("active_goal_id is absent from goal_versions")
    for gid, cutoff in state["baseline_at"].items():
        try:
            instant(cutoff)
            if gid not in goals:
                raise ValueError("Unknown goal")
        except ValueError:
            errors.append("baseline_at requires a known goal and timestamp")
    for g in goals.values():
        label = g["id"]
        try:
            if g.get("definition_sha256") != goal_digest(g) and not (allow_unsealed and not g.get("definition_sha256")):
                errors.append(label + ": frozen goal digest mismatch or missing")
        except (ValueError, TypeError):
            errors.append(label + ": goal contains invalid JSON values")
        atoms = g.get("atoms", [])
        if not isinstance(atoms, list) or any(not isinstance(a, dict) for a in atoms):
            errors.append(label + ": atoms must be an object array")
            continue
        aids = [a.get("id") for a in atoms]
        if not atoms or any(not isinstance(aid, str) or not aid for aid in aids):
            errors.append(label + ": atoms must have unique ids and be nonempty")
            continue
        if len(aids) != len(set(aids)):
            errors.append(label + ": atoms must have unique ids and be nonempty")
        weights = g.get("score_weights", {})
        if not isinstance(weights, dict) or set(weights) != set(SKILLS) or any(not number(v, 0, 1) for v in weights.values()) or abs(sum(weights.values()) - 1) > 1e-8:
            errors.append(label + ": score_weights must contain all four skills and sum to 1")
        if "required_assessment_domains" in g:
            domains = g["required_assessment_domains"]
            if (not isinstance(domains, list) or not domains
                    or any(not isinstance(d, str) or d not in ASSESSMENT_DOMAINS for d in domains)
                    or len(domains) != len(set(domains))):
                errors.append(label + ": required_assessment_domains must list unique known domains")
            else:
                required = {"language"} | {a.get("skill") for a in atoms if a.get("skill") in SKILLS}
                if isinstance(weights, dict):
                    required |= {s for s, w in weights.items() if s in SKILLS and number(w, 0) and w > 0}
                if not required <= set(domains):
                    errors.append(label + ": assessment scope must include language, weighted skills and all goal-atom skills")
        for a in atoms:
            if not nonempty_string(a.get("title")):
                errors.append(label + ": atom needs a title")
            if a.get("skill") not in SKILLS or not number(a.get("weight"), 0.000001):
                errors.append(label + ": invalid atom skill/weight")
            c = a.get("criteria", {})
            if not isinstance(c, dict):
                errors.append(label + ": criteria must be an object")
                continue
            checks = c.get("required_checks")
            if c.get("kind") not in ("objective", "performance") or not isinstance(checks, list) or any(not isinstance(k, str) or not k for k in (checks or [])) or not {"key_facts_correct", "within_allowed_conditions"} <= set(checks or []):
                errors.append(label + ": each atom needs kind and nonempty required_checks")
            dims = c.get("required_dimensions")
            if c.get("kind") == "performance" and (not isinstance(dims, list) or not dims or any(not isinstance(d, str) or d not in {"task", "delivery", "organization", "language"} for d in dims) or not number(c.get("min_dimension_score", 3), 3, 4)):
                errors.append(label + ": performance dimensions/threshold invalid (minimum 3/4)")
            if c.get("kind") == "objective" and (type(c.get("min_items", 5)) is not int or c.get("min_items", 5) < 5 or not number(c.get("min_percent", 80), 80, 100)):
                errors.append(label + ": objective threshold invalid (minimum 5 items and 80%)")
            if not isinstance(a.get("prerequisites", []), list) or any(p not in aids for p in a.get("prerequisites", [])):
                errors.append(label + ": unknown prerequisite")
        if atoms and all(number(a.get("weight"), 0.000001) for a in atoms) and not math.isfinite(sum(a["weight"] for a in atoms)):
            errors.append(label + ": total atom weight must be finite")
        if errors:
            return errors
        # Prerequisites must be acyclic.
        graph = {a.get("id"): a.get("prerequisites", []) for a in atoms}
        def visit(aid, stack, seen):
            if aid in stack:
                raise ValueError("cycle")
            if aid in seen:
                return
            for dep in graph.get(aid, []):
                visit(dep, stack | {aid}, seen)
            seen.add(aid)
        try:
            seen = set()
            for aid in graph:
                visit(aid, set(), seen)
        except ValueError:
            errors.append(label + ": cyclic prerequisites")
        if not isinstance(g.get("stages", []), list) or any(not isinstance(s, dict) for s in g.get("stages", [])):
            errors.append(label + ": stages must be an object array")
            continue
        stage_ids = [stage.get("id") for stage in g.get("stages", [])]
        if any(not nonempty_string(value) for value in stage_ids) or len(set(stage_ids)) != len(stage_ids):
            errors.append(label + ": stages require unique ids")
        for stage in g.get("stages", []):
            if not isinstance(stage.get("atom_ids"), list) or not stage["atom_ids"] or any(a not in aids for a in stage["atom_ids"]):
                errors.append(label + ": stage must reference known atoms")
        units = g.get("units", [])
        if not isinstance(units, list) or any(not isinstance(u, dict) for u in units):
            errors.append(label + ": units must be an object array")
            continue
        uids = [u.get("id") for u in units]
        if any(not isinstance(uid, str) or not uid for uid in uids) or len(uids) != len(set(uids)) or any(not number(u.get("planned_minutes"), 1) for u in units):
            errors.append(label + ": invalid unit ids or planned_minutes")
    for o in state["observations"]:
        g = goals.get(o.get("goal_id"))
        if not g or o.get("atom_id") not in {a["id"] for a in g.get("atoms", [])}:
            errors.append("Observation references unknown goal/atom: " + str(o.get("id")))
        try:
            instant(o["occurred_at"])
        except (ValueError, KeyError, TypeError, AttributeError):
            errors.append("Observation timestamp invalid: " + str(o.get("id")))
    for session in state["sessions"]:
        if session.get("goal_id") not in goals:
            errors.append("Session references unknown goal: " + session["id"])
        if not isinstance(session.get("completed_unit_ids", []), list) or any(not isinstance(x, str) for x in session.get("completed_unit_ids", [])):
            errors.append("Session completed_unit_ids must be a string array: " + session["id"])
    for a in state["assessments"]:
        if a.get("goal_id") not in goals:
            errors.append("Assessment references unknown goal: " + a["id"])
        try:
            instant(a["occurred_at"])
        except (ValueError, KeyError, TypeError, AttributeError):
            errors.append("Assessment timestamp invalid: " + a["id"])
        if a.get("comparison_key") is not None and not isinstance(a.get("comparison_key"), dict):
            errors.append("comparison_key must be an object or null: " + a["id"])
        for field in ("responses", "performances"):
            rows = a.get(field, [])
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                errors.append("Assessment " + field + " must be an object array: " + a["id"])
        for field in ("independent", "unseen", "within_allowed_conditions", "audio_delivered", "audio_observed", "transcript_exposed"):
            if field in a and not isinstance(a[field], bool):
                errors.append("Assessment " + field + " must be boolean: " + a["id"])
    errors.extend(validate_curriculum(state))
    # Import at call time: the bridge uses the existing engine only for CLI
    # reconciliation, so archive validation remains free of import cycles.
    from voice_bridge import validate_state as validate_voice
    errors.extend(validate_voice(state))
    from lesson_media import validate_reviews
    errors.extend(validate_reviews(state))
    from adaptive_learning import validate_state as validate_adaptive
    errors.extend(validate_adaptive(state))
    from goal_management import validate_state as validate_goal_changes
    errors.extend(validate_goal_changes(state))
    from goal_assessment import validate_state as validate_target_assessment
    errors.extend(validate_target_assessment(state))
    from education_platform import validate_state as validate_education
    errors.extend(validate_education(state))
    return errors


def evidence_result(atom, obs):
    """None=unusable/missing; False=valid failed performance; True=valid pass."""
    if obs.get("valid") is not True or obs.get("independent") is not True or obs.get("unseen") is not True:
        return None
    if obs.get("review_status") not in ("reviewed", "single_rater_disclosed"):
        return None
    if not obs.get("evidence_ref") or not hash_valid(obs.get("task_fingerprint")) or not nonempty_string(obs.get("context_id")):
        return None
    if atom["skill"] == "listening" and (obs.get("audio_delivered") is not True or obs.get("transcript_exposed") is not False):
        return None
    if atom["skill"] == "speaking" and obs.get("audio_observed") is not True:
        return None
    c = atom["criteria"]
    if c.get("kind") == "objective" and (not number(c.get("min_percent", 80), 80, 100) or type(c.get("min_items", 5)) is not int or c.get("min_items", 5) < 5):
        return None
    if c.get("kind") == "performance" and not number(c.get("min_dimension_score", 3), 3, 4):
        return None
    checks = obs.get("checks", {})
    if not isinstance(checks, dict) or checks.get("within_allowed_conditions") is not True:
        return None
    if any(k not in checks or not isinstance(checks[k], bool) for k in c["required_checks"]):
        return None
    checks_ok = all(checks[k] for k in c["required_checks"])
    if c["kind"] == "objective":
        correct, total = obs.get("correct"), obs.get("total")
        if type(total) is not int or not number(total, c.get("min_items", 5)) or not number(correct, 0, total):
            return None
        return checks_ok and 100 * correct / total >= c.get("min_percent", 80)
    dims = obs.get("dimensions", {})
    if not isinstance(dims, dict):
        return None
    required = c["required_dimensions"]
    if any(not number(dims.get(k), 0, 4) for k in required):
        return None
    return checks_ok and all(dims[k] >= c.get("min_dimension_score", 3) for k in required)


def atom_status(atom, observations, at=None):
    eligible = []
    disputed = False
    for obs in observations:
        if at and instant(obs["occurred_at"]) > instant(at):
            continue
        if obs.get("review_status") == "disputed":
            disputed = True
        outcome = evidence_result(atom, obs)
        if outcome is not None:
            eligible.append((instant(obs["occurred_at"]), obs, outcome))
    eligible.sort(key=lambda row: (row[0], row[1]["id"]))
    if disputed:
        return {"status": "needs_review", "mastered": False, "covered": bool(eligible), "evidence_ids": [x[1]["id"] for x in eligible]}
    if not eligible:
        return {"status": "missing", "mastered": False, "covered": False, "evidence_ids": []}
    last_failure = max((i for i, row in enumerate(eligible) if not row[2]), default=-1)
    passes = eligible[last_failure + 1:]
    mastered = False
    for j, right in enumerate(passes):
        for left in passes[:j]:
            days = (right[0] - left[0]).total_seconds() / 86400
            if days >= 7 and right[1]["task_fingerprint"].lower() != left[1]["task_fingerprint"].lower() and right[1]["context_id"] != left[1]["context_id"]:
                mastered = True
    status = "retention_verified" if mastered else ("provisional" if passes else "not_met")
    return {"status": status, "mastered": mastered, "covered": True,
            "independent_samples": len(eligible), "evidence_ids": [x[1]["id"] for x in eligible],
            "latest_at": eligible[-1][1]["occurred_at"]}


def assessment_scores(a, *, previously_exposed=False):
    """Aggregate a complete domain only. Invalid/missing tasks never shrink the denominator."""
    expected = COUNTS.get(a.get("kind"))
    result = {s: None for s in (*SKILLS, "language")}
    if previously_exposed or not expected or a.get("review_status") not in ("reviewed", "single_rater_disclosed"):
        return result
    if any(a.get(k) is not True for k in ("independent", "unseen", "within_allowed_conditions")):
        return result
    if not nonempty_string(a.get("form_id")) or not hash_valid(a.get("form_sha256")):
        return result
    responses = a.get("responses", [])
    for domain in ("language", "reading", "listening"):
        rows = [r for r in responses if r.get("domain") == domain]
        if len(rows) != expected[domain] or any(not nonempty_string(r.get("item_id")) for r in rows) or len({r.get("item_id") for r in rows}) != len(rows):
            continue
        if any(r.get("valid") is not True or not r.get("evidence_ref") or not number(r.get("max_score"), 0.000001) or not number(r.get("score"), 0, r["max_score"]) for r in rows):
            continue
        if domain == "listening" and (a.get("audio_delivered") is not True or a.get("transcript_exposed") is not False):
            continue
        result[domain] = round(100 * sum(r["score"] for r in rows) / sum(r["max_score"] for r in rows), 1)
    for domain in ("speaking", "writing"):
        tasks = [t for t in a.get("performances", []) if t.get("domain") == domain]
        if len(tasks) != expected[domain] or any(not nonempty_string(t.get("task_id")) for t in tasks) or len({t.get("task_id") for t in tasks}) != len(tasks):
            continue
        if domain == "speaking" and a.get("audio_observed") is not True:
            continue
        vals = []
        for t in tasks:
            dims = t.get("dimensions", {})
            if t.get("valid") is not True or not t.get("evidence_ref") or not isinstance(dims, dict) or set(dims) != {"task", "delivery", "organization", "language"} or any(not number(v, 0, 4) for v in dims.values()):
                break
            vals.append(sum(dims.values()) / 16 * 100)
        if len(vals) == expected[domain]:
            result[domain] = round(sum(vals) / len(vals), 1)
    return result


def composite(scores, weights):
    if any(scores.get(s) is None for s, w in weights.items() if w > 0):
        return None
    return round(sum(weights[s] * (scores.get(s) or 0) for s in weights), 1)


def assessment_score_reasons(record, scores):
    """Explain absent report scores without changing scoring or any source record.

    ``scores`` must be the existing scorer's result, including its cross-record
    exposure checks. A saved completion label is not an eligibility decision.
    """
    reasons = {domain: [] for domain in ASSESSMENT_DOMAINS}
    for domain in ASSESSMENT_DOMAINS:
        if number(scores.get(domain), 0, 100):
            continue
        missing = reasons[domain]
        if not isinstance(record, dict):
            missing.append("本目标尚无该轮正式测评记录；历史诊断记录仍可单独查看")
            continue
        expected = COUNTS.get(record.get("kind"))
        if not expected:
            missing.append("该记录未采用本系统的正式测评规格")
            continue
        if record.get("review_status") not in ("reviewed", "single_rater_disclosed"):
            missing.append("评分尚未完成复核，或存在待处理争议")
        if any(record.get(key) is not True for key in ("independent", "unseen", "within_allowed_conditions")):
            missing.append("独立作答、未见材料或约定作答条件尚未全部确认")
        if not nonempty_string(record.get("form_id")) or not hash_valid(record.get("form_sha256")):
            missing.append("冻结题卷身份或原文件摘要未齐备")
        if domain == "listening":
            if record.get("audio_delivered") is not True:
                missing.append("待音频核对：尚未确认实际听到测评音频")
            if record.get("transcript_exposed") is not False:
                missing.append("听力作答前文字是否保持隐藏尚未确认")
        if domain == "speaking" and record.get("audio_observed") is not True:
            missing.append("待音频：尚未确认实际听取口语原音；键入或转写不能补足声音证据")
        key = "performances" if domain in ("speaking", "writing") else "responses"
        rows = record.get(key, [])
        rows = [row for row in rows if isinstance(row, dict) and row.get("domain") == domain] if isinstance(rows, list) else []
        identity = "task_id" if key == "performances" else "item_id"
        if len(rows) != expected[domain] or len({row.get(identity) for row in rows if nonempty_string(row.get(identity))}) != len(rows):
            missing.append(f"完整有效任务数量待核对：记录 {len(rows)} 项，规格要求 {expected[domain]} 项")
        if any(row.get("valid") is not True or not row.get("evidence_ref") for row in rows):
            missing.append("部分作答的有效性或原始证据引用未齐备")
        if key == "performances":
            dimensions = ("task", "delivery", "organization", "language")
            if any(not isinstance(row.get("dimensions"), dict) or
                   set(row["dimensions"]) != set(dimensions) or
                   any(not number(row["dimensions"].get(name), 0, 4) for name in dimensions) for row in rows):
                missing.append("部分表现任务的四维评分不完整；缺失维度未按零分或其他维度补齐")
        elif any(not number(row.get("max_score"), 0.000001) or
                 not number(row.get("score"), 0, row.get("max_score")) for row in rows):
            missing.append("部分客观题得分或满分尚待核对")
        if not missing:
            missing.append("该域未通过完整有效评分检查；需核对原卷、作答及跨记录曝光情况")
    return reasons


def assessment_source(record):
    if record is None:
        return None
    return {key: record.get(key) for key in
            ("id", "kind", "occurred_at", "form_id", "comparison_key", "review_status")}


def metrics(state, goal_id=None):
    gid = goal_id or state.get("active_goal_id")
    goal = next((g for g in state["goal_versions"] if g["id"] == gid), None)
    from goal_assessment import report_for_state
    goal_assessment_report = report_for_state(state, gid)
    empty = {"goal_id": gid, "goal_title": "待设定总体目标", "mastery_pct": None, "coverage_pct": None,
             "provisional_pct": None, "course_pct": None, "course_minutes_pct": None,
             "baseline_score": None, "current_score": None, "score_change": None,
             "comparison_valid": False, "skill_scores": {s: None for s in ASSESSMENT_DOMAINS},
             "skill_score_sources": {s: None for s in ASSESSMENT_DOMAINS},
             "current_assessment_skill_scores": {s: None for s in ASSESSMENT_DOMAINS},
             "current_assessment_missing_domains": [],
             "required_assessment_domains": [], "assessment_scope_source": None,
             "baseline_skill_scores": {s: None for s in SKILLS}, "stages": [], "atoms": [],
             "trend": [], "graduation_ready": False, "total_units": 0, "completed_units": 0,
             "remaining": state.get("next_actions", [])[:3], "gap_closure_pct": None,
             "baseline_assessment": None, "current_assessment": None,
             "graduation_assessment_source": None, "graduation_assessment_reused": False,
             "graduation_applicability_status": "missing",
             "runtime_warnings": runtime_warnings(state), "goal_assessment": goal_assessment_report,
             "assessment_mode": goal.get("assessment_mode", "legacy_fixed") if goal else None}
    if not goal:
        empty["curriculum"] = curriculum_metrics(state)
        return empty
    from goal_management import effective_observations
    obs = effective_observations(state, gid)
    atoms = []
    for atom in goal["atoms"]:
        relevant = [o for o in obs if o["atom_id"] == atom["id"]]
        atoms.append({**atom, **atom_status(atom, relevant)})
    total = sum(a["weight"] for a in atoms)
    pct = lambda flag, group=atoms: percentage(sum(a["weight"] for a in group if flag(a)), sum(a["weight"] for a in group), all(flag(a) for a in group)) if group else None
    stages = []
    for st in goal.get("stages", []):
        group = [a for a in atoms if a["id"] in st["atom_ids"]]
        stages.append({"id": st["id"], "title": st.get("title", st["id"]), "mastery_pct": pct(lambda a: a["mastered"], group),
                       "coverage_pct": pct(lambda a: a["covered"], group)})
    done = set()
    for session in state["sessions"]:
        if session.get("goal_id") == gid and session.get("status") == "completed":
            done.update(session.get("completed_unit_ids", []))
    units = goal.get("units", [])
    plans = [p for p in state.get("curriculum_plans", []) if p.get("goal_id") == gid]
    selected_plan = next((p for p in plans if p["id"] == state.get("active_curriculum_id")), plans[-1] if plans else None)
    course = curriculum_metrics(state, selected_plan["id"]) if selected_plan else {"status": "not_planned"}
    if selected_plan:
        # Contracted courses use reviewed activity evidence, not a session's
        # unchecked claim that whole units were completed.
        done = set(course["completed_unit_ids"])
    valid_done = {u["id"] for u in units} & done
    planned_m = sum(u["planned_minutes"] for u in units)
    completed_m = sum(u["planned_minutes"] for u in units if u["id"] in valid_done)
    assessments = sorted([a for a in state["assessments"] if a.get("goal_id") == gid and a.get("kind") in COUNTS], key=lambda a: instant(a["occurred_at"]))
    baseline = next((a for a in assessments if a.get("kind") == "baseline"), None)
    current = assessments[-1] if assessments else None
    # Another goal or a completed earlier block can expose a form. A resumed block
    # stays in its original assessment; item validity is still checked per response.
    seen_forms = set()
    exposed_ids = set()
    for record in sorted(state["assessments"], key=lambda a: instant(a["occurred_at"])):
        form_hash = record.get("form_sha256")
        if not hash_valid(form_hash):
            continue
        form_hash = form_hash.lower()
        if form_hash in seen_forms:
            exposed_ids.add(record["id"])
        if record.get("responses") or record.get("performances"):
            seen_forms.add(form_hash)

    def usable_scores(record):
        return assessment_scores(record, previously_exposed=record["id"] in exposed_ids)

    bs = usable_scores(baseline) if baseline else empty["baseline_skill_scores"]
    cs = usable_scores(current) if current else empty["skill_scores"]
    recent_scores = {s: None for s in ASSESSMENT_DOMAINS}
    score_sources = {s: None for s in ASSESSMENT_DOMAINS}
    for record in reversed(assessments):
        record_scores = usable_scores(record)
        for domain in ASSESSMENT_DOMAINS:
            if score_sources[domain] is None and record_scores[domain] is not None:
                recent_scores[domain] = record_scores[domain]
                score_sources[domain] = assessment_source(record)
    required_domains = required_assessment_domains(goal)
    weights = goal["score_weights"]
    comparable = bool(baseline and current and comparison_key_valid(baseline.get("comparison_key")) and comparison_key_valid(current.get("comparison_key")) and canonical(baseline["comparison_key"]) == canonical(current.get("comparison_key")) and baseline.get("kind") == current.get("kind"))
    # Baseline and final may share exact test specifications; kind itself need not match.
    if baseline and current and {baseline.get("kind"), current.get("kind")} <= {"baseline", "final"}:
        comparable = bool(comparison_key_valid(baseline.get("comparison_key")) and comparison_key_valid(current.get("comparison_key")) and canonical(baseline["comparison_key"]) == canonical(current.get("comparison_key")))
    if baseline is current or (current and current["id"] in exposed_ids) or (baseline and baseline["id"] in exposed_ids):
        comparable = False
    if comparable:
        prior_rater, current_rater = baseline.get("rater"), current.get("rater")
        change_record = current.get("rater_change", {})
        verified_change = isinstance(change_record, dict) and change_record.get("verified") is True and nonempty_string(change_record.get("anchor_review_ref"))
        explicitly_unverified = isinstance(change_record, dict) and change_record.get("verified") is False
        comparable = bool(prior_rater and current_rater and not explicitly_unverified and (canonical(prior_rater) == canonical(current_rater) or verified_change))
    bscore, cscore = composite(bs, weights), composite(cs, weights)
    change = round(cscore - bscore, 1) if comparable and cscore is not None and bscore is not None else None
    cutoff = state.get("baseline_at", {}).get(gid)
    gap_pct = None
    if cutoff:
        base = {a["id"]: atom_status(a, [o for o in obs if o["atom_id"] == a["id"]], cutoff) for a in goal["atoms"]}
        if all(v["covered"] for v in base.values()):
            gaps = [a for a in atoms if base[a["id"]]["status"] == "not_met"]
            gap_pct = pct(lambda a: a["mastered"], gaps)
    # History always recomputed under one frozen goal definition.
    dates = sorted({o["occurred_at"] for o in obs}, key=instant)
    trend = []
    for date in dates:
        mastered_w = sum(a["weight"] for a in goal["atoms"] if atom_status(a, [o for o in obs if o["atom_id"] == a["id"]], date)["mastered"])
        all_at = all(atom_status(a, [o for o in obs if o["atom_id"] == a["id"]], date)["mastered"] for a in goal["atoms"])
        trend.append({"at": date, "mastery_pct": percentage(mastered_w, total, all_at)})
    # Preserve native grades and baselines. A separately reviewed accepted
    # structural successor may reference a Final without creating an assessment.
    from goal_management import graduation_assessment
    graduation = graduation_assessment(state, gid)
    final_ok = graduation["eligible"]
    mastery = pct(lambda a: a["mastered"])
    return {**empty, "goal_title": goal.get("title", gid), "mastery_pct": mastery,
            "coverage_pct": pct(lambda a: a["covered"]),
            "provisional_pct": pct(lambda a: a["status"] in ("provisional", "retention_verified")),
            "course_pct": percentage(len(valid_done), len(units), len(valid_done) == len(units)),
            "course_minutes_pct": percentage(completed_m, planned_m, len(valid_done) == len(units)),
            "total_units": len(units), "completed_units": len(valid_done),
            "baseline_score": bscore, "current_score": cscore, "score_change": change,
            "comparison_valid": comparable, "skill_scores": recent_scores, "baseline_skill_scores": bs,
            "skill_score_sources": score_sources, "current_assessment_skill_scores": cs,
            "current_assessment_missing_domains": [s for s in required_domains if cs.get(s) is None],
            "required_assessment_domains": list(required_domains),
            "assessment_scope_source": "explicit_goal" if "required_assessment_domains" in goal else "legacy_full",
            "stages": stages, "atoms": atoms, "trend": trend,
            "graduation_ready": all(a["mastered"] for a in atoms) and final_ok,
            "graduation_assessment_source": graduation["source"],
            "graduation_assessment_reused": graduation["reused"],
            "graduation_applicability_status": graduation["status"],
            "gap_closure_pct": gap_pct, "remaining": [a["title"] for a in atoms if not a["mastered"]][:3],
            "baseline_assessment": assessment_source(baseline),
            "current_assessment": assessment_source(current), "curriculum": course}


def verification_context(receipt_path, state, checkpoint_path):
    """Bind a prior cloud-readback receipt to these exact checkpoint bytes.

    This validates the supplied evidence's scope, not a live cloud connection.
    A caller must obtain receipts from its authorized archive, not learner text.
    """
    if checkpoint_path is None:
        raise ValueError("A verification receipt requires the original checkpoint file")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate verification receipt key: {key}")
            result[key] = value
        return result

    receipt = json.loads(Path(receipt_path).read_text(encoding="utf-8"), object_pairs_hook=unique_pairs,
                         parse_constant=lambda text: (_ for _ in ()).throw(
                             ValueError(f"Invalid verification receipt number: {text}")))
    if not isinstance(receipt, dict):
        raise ValueError("Verification receipt must be a JSON object")
    if receipt.get("scope") != "archive_pointer" or receipt.get("status") != "verified":
        raise ValueError("Verification receipt must describe a verified archive pointer")
    if receipt.get("learner_id") != state["learner_id"]:
        raise ValueError("Verification receipt belongs to a different learner")
    if type(receipt.get("revision")) is not int or receipt["revision"] != state["revision"]:
        raise ValueError("Verification receipt describes a different checkpoint revision")
    for key in ("manifest_file_id", "checkpoint_file_id", "provider"):
        if not isinstance(receipt.get(key), str) or not receipt[key].strip():
            raise ValueError(f"Verification receipt requires {key}")
    selected_manifest = state.get("sync", {}).get("manifest_file_id")
    if selected_manifest and receipt["manifest_file_id"] != selected_manifest:
        raise ValueError("Verification receipt describes a different archive manifest")
    expected_last = state["event_ids"][-1] if state["event_ids"] else None
    if receipt.get("last_event_id") != expected_last:
        raise ValueError("Verification receipt describes a different last applied event")
    instant(receipt.get("verified_at"))
    raw = Path(checkpoint_path).read_bytes()
    if json.loads(raw.decode("utf-8")) != state:
        raise ValueError("Checkpoint file changed after it was loaded")
    checksum = receipt.get("checkpoint_sha256")
    if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("Verification receipt requires a SHA-256 checkpoint byte hash")
    if checksum != hashlib.sha256(raw).hexdigest():
        raise ValueError("Verification receipt checkpoint byte hash differs")
    derived = receipt.get("derived_views", "unknown")
    if derived not in ("current", "stale", "unknown"):
        derived = "unknown"
    return {"verified": True, "revision": receipt["revision"],
            "manifest_revision": receipt["revision"], "verified_at": receipt["verified_at"],
            "checkpoint_sha256": checksum, "derived_views": derived}


def render(state, out, *, replace=False, source=None, verification_receipt=None,
           quality_reviews=None, quality_forms=None):
    goals = [metrics(state, goal["id"]) for goal in state["goal_versions"]] or [metrics(state)]
    context = verification_context(verification_receipt, state, source) if verification_receipt else None
    quality = None
    if quality_reviews or quality_forms:
        if not quality_reviews or not quality_forms or source is None:
            raise ValueError("Quality reviews require matching original forms and checkpoint bytes")
        quality = report_context(quality_reviews, quality_forms, source)
    write_new_output(out, render_page(state, goals, verification_receipt=context, quality_review=quality),
                     source=source, replace=replace)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--out", required=True)
    init.add_argument("--name", default="学习者")
    init.add_argument("--timezone", default="Asia/Shanghai")
    for cmd in ("validate", "metrics", "render", "seal-goal"):
        c = sub.add_parser(cmd)
        c.add_argument("state")
        if cmd in ("render", "seal-goal"):
            c.add_argument("--out", required=True)
        if cmd == "render":
            c.add_argument("--replace", action="store_true", help="Explicitly replace an existing dashboard atomically")
            c.add_argument("--verification-receipt", help="Bind a prior cloud-readback receipt to these exact checkpoint bytes")
            c.add_argument("--quality-review", action="append", help="Retrospective quality record bound to this checkpoint; repeat for each form")
            c.add_argument("--quality-form", action="append", help="Original frozen form for a quality record; repeat for each form")
    args = p.parse_args()
    if args.command == "init":
        result = new_state(args.name, args.timezone)
        errors = validate(result)
        if errors:
            raise SystemExit(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
        write_new_output(args.out, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"created": args.out, "status": result["status"], "runtime_warnings": runtime_warnings(result)}, ensure_ascii=False))
        return
    from learning_archive import read_object
    state, _ = read_object(args.state)
    errors = validate(state, allow_unsealed=args.command == "seal-goal")
    if errors:
        raise SystemExit(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
    if args.command == "validate":
        print(json.dumps({"valid": True, "revision": state["revision"], "protocol_version": VERSION,
                          "runtime_warnings": runtime_warnings(state)}, ensure_ascii=False))
    elif args.command == "seal-goal":
        for goal in state["goal_versions"]:
            if not goal.get("definition_sha256"):
                goal["definition_sha256"] = goal_digest(goal)
        write_new_output(args.out, json.dumps(state, ensure_ascii=False, indent=2) + "\n", source=args.state)
        print(json.dumps({"sealed": args.out, "runtime_warnings": runtime_warnings(state)}, ensure_ascii=False))
    elif args.command == "metrics":
        print(json.dumps(metrics(state), ensure_ascii=False, indent=2))
    elif args.command == "render":
        render(state, args.out, replace=args.replace, source=args.state,
               verification_receipt=args.verification_receipt,
               quality_reviews=args.quality_review, quality_forms=args.quality_form)
        print(json.dumps({"rendered": args.out, "runtime_warnings": runtime_warnings(state)}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(json.dumps({"error": str(exc)}, ensure_ascii=False))

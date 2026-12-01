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

VERSION = "1.0.1"
SKILLS = ("listening", "speaking", "reading", "writing")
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


def validate(state, allow_unsealed=False):
    errors = []
    if not isinstance(state, dict):
        return ["State must be a JSON object"]
    if state.get("schema_version") != "1.0" or state.get("protocol_version") != VERSION:
        errors.append("Unsupported schema/protocol version; migrate explicitly")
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
    for key in ("goal_versions", "observations", "assessments", "sessions", "learning_items"):
        if any(not isinstance(x, dict) for x in state[key]):
            errors.append(key + " entries must be objects")
            continue
        ids = [x.get("id") for x in state[key]]
        if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
            errors.append(key + " requires unique non-null ids")
    if errors:
        return errors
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


def metrics(state, goal_id=None):
    gid = goal_id or state.get("active_goal_id")
    goal = next((g for g in state["goal_versions"] if g["id"] == gid), None)
    empty = {"goal_id": gid, "goal_title": "待设定总体目标", "mastery_pct": None, "coverage_pct": None,
             "provisional_pct": None, "course_pct": None, "course_minutes_pct": None,
             "baseline_score": None, "current_score": None, "score_change": None,
             "comparison_valid": False, "skill_scores": {s: None for s in SKILLS},
             "baseline_skill_scores": {s: None for s in SKILLS}, "stages": [], "atoms": [],
             "trend": [], "graduation_ready": False, "total_units": 0, "completed_units": 0,
             "remaining": state.get("next_actions", [])[:3], "gap_closure_pct": None,
             "baseline_assessment": None, "current_assessment": None}
    if not goal:
        return empty
    obs = [o for o in state["observations"] if o["goal_id"] == gid]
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
    finals = [a for a in assessments if a.get("kind") == "final"]
    final = finals[-1] if finals else None
    capstone_refs = final.get("capstone_evidence_refs", []) if final else []
    final_scores = usable_scores(final) if final else {}
    final_ok = bool(
        final and final.get("review_status") in ("reviewed", "single_rater_disclosed")
        and final.get("capstone_pass") is True
        and isinstance(capstone_refs, list) and capstone_refs
        and all(nonempty_string(ref) for ref in capstone_refs)
        and all(final_scores.get(skill) is not None for skill in (*SKILLS, "language"))
    )
    mastery = pct(lambda a: a["mastered"])
    return {**empty, "goal_title": goal.get("title", gid), "mastery_pct": mastery,
            "coverage_pct": pct(lambda a: a["covered"]),
            "provisional_pct": pct(lambda a: a["status"] in ("provisional", "retention_verified")),
            "course_pct": percentage(len(valid_done), len(units), len(valid_done) == len(units)),
            "course_minutes_pct": percentage(completed_m, planned_m, len(valid_done) == len(units)),
            "total_units": len(units), "completed_units": len(valid_done),
            "baseline_score": bscore, "current_score": cscore, "score_change": change,
            "comparison_valid": comparable, "skill_scores": cs, "baseline_skill_scores": bs,
            "stages": stages, "atoms": atoms, "trend": trend,
            "graduation_ready": all(a["mastered"] for a in atoms) and final_ok,
            "gap_closure_pct": gap_pct, "remaining": [a["title"] for a in atoms if not a["mastered"]][:3],
            "baseline_assessment": {k: baseline.get(k) for k in ("id", "kind", "occurred_at", "comparison_key")} if baseline else None,
            "current_assessment": {k: current.get(k) for k in ("id", "kind", "occurred_at", "comparison_key")} if current else None}


def render(state, out, *, replace=False, source=None):
    goals = [metrics(state, goal["id"]) for goal in state["goal_versions"]] or [metrics(state)]
    write_new_output(out, render_page(state, goals), source=source, replace=replace)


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
    args = p.parse_args()
    if args.command == "init":
        result = new_state(args.name, args.timezone)
        write_new_output(args.out, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"created": args.out, "status": result["status"]}))
        return
    state = json.loads(Path(args.state).read_text(encoding="utf-8"))
    errors = validate(state, allow_unsealed=args.command == "seal-goal")
    if errors:
        raise SystemExit(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
    if args.command == "validate":
        print(json.dumps({"valid": True, "revision": state["revision"], "protocol_version": VERSION}))
    elif args.command == "seal-goal":
        for goal in state["goal_versions"]:
            if not goal.get("definition_sha256"):
                goal["definition_sha256"] = goal_digest(goal)
        write_new_output(args.out, json.dumps(state, ensure_ascii=False, indent=2) + "\n", source=args.state)
        print(json.dumps({"sealed": args.out}))
    elif args.command == "metrics":
        print(json.dumps(metrics(state), ensure_ascii=False, indent=2))
    elif args.command == "render":
        render(state, args.out, replace=args.replace, source=args.state)
        print(json.dumps({"rendered": args.out}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(json.dumps({"error": str(exc)}, ensure_ascii=False))

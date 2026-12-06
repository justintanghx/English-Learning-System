#!/usr/bin/env python3
"""Generate a fictional goal-change report through public CLIs; never read a learner archive."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/learn-english-systematically/scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tests"))
from test_curriculum_runtime import fictional_state, event
from test_goal_management import expanded_spec
import adaptive_learning
import curriculum_runtime
import goal_management
import learning_engine


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_cli(script, *arguments):
    result = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, arguments)],
                            capture_output=True, text=True, encoding="utf-8", check=False)
    require(result.returncode == 0, script + ": " + (result.stdout + result.stderr).strip())
    return json.loads(result.stdout)


def apply_through_archive(state, root, label, script, command, spec):
    """Only files created from this demonstration's fixtures enter the archive CLI."""
    folder = root / label
    folder.mkdir()
    checkpoint, specification = folder / "checkpoint.json", folder / "spec.json"
    base_hash = write_json(checkpoint, state)
    original = checkpoint.read_bytes()
    write_json(specification, spec)
    events = folder / "events"
    events.mkdir()
    generated = run_cli(script, command, "--state", checkpoint, "--spec", specification,
                        "--base-sha256", base_hash, "--out", events / "delta.json")
    require(generated["cloud_write_performed"] is False and generated["learning_credit_created"] is False,
            "The demonstration must not claim a cloud write or create learning credit")
    manifest = folder / "manifest.json"
    write_json(manifest, {"learner_id": state["learner_id"], "schema_version": state["schema_version"],
        "protocol_version": state["protocol_version"], "revision": state["revision"],
        "current_checkpoint": {"file_id": "fictional-demo-checkpoint-" + label, "file_sha256": base_hash},
        "last_event_id": state["event_ids"][-1] if state["event_ids"] else None})
    restored = folder / "restored.json"
    receipt = run_cli("learning_archive.py", "restore", "--manifest", manifest, "--checkpoint", checkpoint,
                      "--events", events, "--expected-learner", state["learner_id"], "--out", restored)
    require(receipt["changed"] is True and receipt["cloud_write_performed"] is False,
            "Every demonstration decision must pass through local archive restoration")
    require(checkpoint.read_bytes() == original, "Archive restoration changed its source checkpoint")
    result = json.loads(restored.read_text(encoding="utf-8"))
    errors = learning_engine.validate(result)
    require(not errors, "; ".join(errors))
    return result


def build(destination):
    destination = Path(destination)
    require(not destination.exists() and not destination.is_symlink(),
            "Choose a new destination; the demonstration never replaces an existing file")
    state = fictional_state()
    state["profile"].update(display_name="虚构演示 · 半课中扩展目标（无真实学员或成绩）", timezone="Asia/Shanghai")
    state["created_at"] = "2026-01-01T09:00:00Z"
    state["updated_at"] = "2026-01-02T09:00:00Z"
    state["lesson_events"] = [event(status="paused", activities=["act-video"], minutes=4)]
    original = copy.deepcopy(state)
    spec = expanded_spec(state)
    spec["proposed_goal"]["title"] = "读懂工作指令，并独立写出简短确认"
    spec["proposed_curriculum"]["title"] = "工作指令与书面确认 · 协商后的三课目录"
    spec["proposed_curriculum"]["lessons"][-1]["title"] = "写出简短、准确的工作确认"
    spec["reason"] = "虚构学习者在第一课中途明确增加书面确认目标，并要求每次最多十五分钟；保留已经完成的观察活动、原输出断点和四分钟投入。"
    spec["mappings"][0].update(reason="原课仍相容；当前只有课堂活动记录，独立目标证据尚未建立。",
        next_check="接续原输出活动，用一条未见工作指令独立确认人物、动作和期限；保留首答与帮助条件。")
    spec["mappings"][1].update(reason="新增书面确认范围，目前没有相应测评证据。",
        next_check="先用新的工作情境写出简短确认，核对动作与期限；根据首答决定后续写作支持。")
    with tempfile.TemporaryDirectory(prefix="fictional-goal-change-demo-") as directory:
        root = Path(directory)
        pending = apply_through_archive(state, root, "proposal", "goal_management.py", "propose", spec)
        require(pending["active_goal_id"] == original["active_goal_id"] and
                pending["active_curriculum_id"] == original["active_curriculum_id"] and
                pending["goal_versions"] == original["goal_versions"],
                "A discussion proposal must not activate a different goal")
        require(goal_management.metrics(pending)["proposals"][0]["status"] == "proposed",
                "The proposal must remain reviewable before acceptance")
        proposal = pending["goal_proposals"][0]
        acceptance = {"id": "fictional-accepted-writing-expansion", "proposal_id": proposal["id"],
            "proposal_sha256": proposal["definition_sha256"], "basis_sha256": proposal["basis_sha256"],
            "accepted_at": "2026-01-04T09:05:00Z", "occurred_at": "2026-01-04T09:05:00Z",
            "authorization_kind": "learner_request", "acceptance_ref": "fictional-explicit-writing-and-time-request"}
        accepted = apply_through_archive(pending, root, "acceptance", "goal_management.py", "accept", acceptance)
        schedule = {"id": "fictional-expanded-goal-15-minute-forecast", "occurred_at": "2026-01-04T09:10:00Z",
            "request_ref": "fictional-explicit-writing-and-time-request", "session_minutes": 15, "weekly_minutes": 75}
        state = apply_through_archive(accepted, root, "schedule", "adaptive_learning.py", "schedule", schedule)
    require(state["goal_versions"][0] == original["goal_versions"][0] and
            state["curriculum_plans"][0] == original["curriculum_plans"][0] and
            state["lesson_events"] == original["lesson_events"], "Goal expansion must preserve the original learning facts")
    require(state["observations"] == original["observations"] == [] and
            state["assessments"] == original["assessments"] == [], "The demonstration must not manufacture scores or mastery")
    course = curriculum_runtime.curriculum_metrics(state, at=schedule["occurred_at"])
    planning = adaptive_learning.metrics(state)
    forecast = planning["forecast"]
    revision = state["goal_revisions"][0]
    impact = revision["impact"]
    first = course["lessons"][0]
    require(first["status"] == "paused" and first["completed_activity_ids"] == ["act-video"] and
            first["resume_activity_id"] == "act-output" and course["actual_minutes"] == 4,
            "The four-minute half-lesson and exact continuation must survive the goal change")
    require(impact["old_ability_count"] == 1 and impact["new_ability_count"] == 2 and
            impact["old_lesson_count"] == 2 and impact["new_lesson_count"] == 3 and
            impact["added_assessment_domains"] == ["writing"], "The demo must expose the actual added scope")
    require(course["planned_minutes"]["likely_minutes"] == 30 and
            course["remaining_minutes"]["likely_minutes"] == 26 and
            all(session["minutes"] <= 15 for session in forecast["sessions"]) and
            len(forecast["sessions"]) == 3, "The expanded course must respect the fifteen-minute delivery constraint")
    require(learning_engine.metrics(state)["mastery_pct"] == 0 and state["sync"]["status"] == "pending_sync",
            "A local demonstration cannot claim mastery or verified cloud synchronization")
    destination.parent.mkdir(parents=True, exist_ok=True)
    learning_engine.render(state, destination)
    return {"fictional_only": True, "public_archive_restorations": 3, "proposal_activated_goal": False,
        "old_ability_count": 1, "new_ability_count": 2, "old_lesson_count": 2, "new_lesson_count": 3,
        "original_minutes": 20, "current_minutes": 30, "actual_minutes": course["actual_minutes"],
        "old_remaining_likely_minutes": impact["old_remaining_minutes"]["likely_minutes"],
        "remaining_likely_minutes": course["remaining_minutes"]["likely_minutes"],
        "session_cap": 15, "weekly_minutes": 75, "session_count": len(forecast["sessions"]),
        "resume_activity": first["resume_activity_id"], "preserved_activity": "act-video",
        "added_assessment_domains": impact["added_assessment_domains"], "mastery_credit_created": False,
        "cloud_write_performed": False, "save_status": state["sync"]["status"],
        "html_sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.out), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, str(error) + "\n")

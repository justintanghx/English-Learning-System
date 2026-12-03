#!/usr/bin/env python3
"""Observe learning-state behavior using fictional records; not a quality gate.

No learner files or network services are read. The only file-writing exercise
uses an automatically cleaned temporary directory. Results are observations of
the currently checked-out implementation, not pass/fail teaching judgments.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/learn-english-systematically/scripts"
# Import the installed repository code without creating caches in the skill.
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import learning_engine as engine
import review_scheduler as scheduler


def fictional_reading_state(explicit_scope=False):
    state = engine.new_state("Fictional audit learner", "Asia/Shanghai")
    goal = {
        "id": "audit-reading", "title": "Read an English schedule",
        "frozen_at": "2026-11-01T00:00:00Z",
        "score_weights": {"listening": 0, "speaking": 0, "reading": 1, "writing": 0},
        "atoms": [{
            "id": "read-schedule", "title": "Read five schedule facts",
            "skill": "reading", "weight": 1, "prerequisites": [],
            "criteria": {
                "kind": "objective", "min_items": 5, "min_percent": 80,
                "required_checks": ["key_facts_correct", "within_allowed_conditions"],
            },
        }],
        "stages": [{"id": "stage-one", "atom_ids": ["read-schedule"]}],
        "units": [{"id": "unit-one", "planned_minutes": 30}],
        "remediation_limit": 2,
    }
    if explicit_scope:
        goal["required_assessment_domains"] = ["language", "reading"]
    goal["definition_sha256"] = engine.goal_digest(goal)
    state.update(goal_versions=[goal], active_goal_id=goal["id"], status="learning")
    for index, day in enumerate(("2026-11-01", "2026-11-08")):
        state["observations"].append({
            "id": f"observation-{index}", "goal_id": goal["id"],
            "atom_id": "read-schedule", "occurred_at": day + "T00:00:00Z",
            "valid": True, "independent": True, "unseen": True,
            "review_status": "single_rater_disclosed",
            "evidence_ref": f"fictional-evidence-{index}",
            "task_fingerprint": str(index) * 64, "context_id": f"context-{index}",
            "checks": {"key_facts_correct": True, "within_allowed_conditions": True},
            "correct": 5, "total": 5,
        })
    for index, kind in enumerate(("baseline", "final")):
        state["assessments"].append({
            "id": f"assessment-{index}", "kind": kind, "goal_id": goal["id"],
            "occurred_at": ("2026-11-01" if index == 0 else "2026-11-08") + "T00:00:00Z",
            "review_status": "single_rater_disclosed", "independent": True,
            "unseen": True, "within_allowed_conditions": True,
            "form_id": f"audit-form-{index}", "form_sha256": str(index + 2) * 64,
            "rater": "fictional-rater", "capstone_pass": True,
            "capstone_evidence_refs": ["fictional-capstone"],
            "responses": [{
                "item_id": f"{domain}-{number}", "domain": domain,
                "score": 1, "max_score": 1, "valid": True,
                "evidence_ref": f"fictional-response-{number}",
            } for domain, count in (("reading", 20), ("language", 24)) for number in range(count)],
            "performances": [],
        })
    return state


def reading_graduation(explicit_scope=False):
    state = fictional_reading_state(explicit_scope)
    calculated = engine.metrics(state)
    return {
        "fixture_validation_errors": engine.validate(state),
        **{key: calculated[key] for key in (
            "mastery_pct", "current_score", "skill_scores", "graduation_ready", "assessment_scope_source"
        )},
    }


def incomplete_assessment():
    state = fictional_reading_state()
    before = engine.metrics(state)
    state["assessments"].append({
        "id": "unfinished-stage", "goal_id": state["active_goal_id"], "kind": "stage",
        "occurred_at": "2026-11-09T00:00:00Z", "responses": [], "performances": [],
    })
    after = engine.metrics(state)
    return {
        "fixture_validation_errors": engine.validate(state),
        "previous_reading": before["skill_scores"]["reading"],
        "displayed_reading": after["skill_scores"]["reading"],
        "assessment_records_still_present": len(state["assessments"]),
    }


def unknown_review_version():
    original = {"schema_version": "99.0", "learner_timezone": "Asia/Shanghai", "modality": "written"}
    try:
        converted = scheduler.update_track(
            copy.deepcopy(original), "introduced", "2026-11-01T00:00:00Z",
            "fictional-evidence", "production", False, False,
        )
    except ValueError as error:
        return {"input_schema_version": original["schema_version"], "rejected": True, "detail": str(error)}
    return {"input_schema_version": original["schema_version"], "output_schema_version": converted.get("schema_version")}


def identity_and_state_validation():
    state = engine.new_state("Fictional")
    state.pop("learner_id")
    state["status"] = "not-a-real-status"
    state["profile"]["timezone"] = "Not/ARealZone"
    return {"validation_errors": engine.validate(state)}


def top_level_version_validation():
    state = engine.new_state("Fictional")
    state["schema_version"] = "99.0"
    return {"validation_errors": engine.validate(state)}


def init_existing_file():
    with tempfile.TemporaryDirectory(prefix="english-state-audit-") as directory:
        destination = Path(directory) / "state.json"
        command = [sys.executable, "-B", str(SCRIPTS / "learning_engine.py"),
                   "init", "--name", "Fictional", "--out", str(destination)]
        first = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=30)
        if not destination.exists():
            return {"first_exit": first.returncode, "initial_file_created": False, "detail": first.stderr.strip()}
        original = destination.read_bytes()
        repeated = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=30)
        return {"first_exit": first.returncode, "repeat_exit": repeated.returncode,
                "bytes_unchanged": original == destination.read_bytes()}


def audio_and_anchor_inventory():
    specimens = json.loads((SCRIPTS.parent / "assets/item-specimens.json").read_text(encoding="utf-8"))
    listening = specimens["listening_script_specimens"]
    writing = specimens["writing_rating_anchors"]
    speaking = specimens["speaking_transcript_rating_anchors"]
    return {
        "listening_scripts": len(listening),
        "listening_audio_ready": sum(item.get("audio_ready") is True for item in listening),
        "writing_anchor_count": len(writing),
        "writing_anchor_task_ids": sorted({item["task_id"] for item in writing}),
        "speaking_transcript_anchor_count": len(speaking),
        "speaking_anchor_task_ids": sorted({item["task_id"] for item in speaking}),
        "speaking_delivery_unscored": sum(item.get("scores", {}).get("delivery") is None for item in speaking),
    }


def simulate_missing_timezone_data():
    payload = {
        "track": {"modality": "written", "learner_timezone": "Asia/Shanghai"},
        "event": {"outcome": "introduced", "occurred_at": "2026-11-01T00:00:00Z",
                  "evidence_ref": "fictional-evidence", "mode": "production",
                  "independent": False, "unseen": False},
    }
    # -S excludes site-packages (including tzdata); the empty search path excludes
    # the OS IANA database. Only this child process receives the setting.
    run = subprocess.run(
        [sys.executable, "-B", "-S", str(SCRIPTS / "review_scheduler.py")],
        input=json.dumps(payload), text=True, capture_output=True, encoding="utf-8",
        env=dict(os.environ, PYTHONTZPATH="", PYTHONIOENCODING="utf-8"), timeout=30,
    )
    return {"condition": "Isolated child process without either timezone data source",
            "exit": run.returncode, "stderr": run.stderr.strip()}


def observe(name, description, operation):
    try:
        return {"case": name, "description": description, "observations": operation()}
    except Exception as error:
        return {"case": name, "description": description,
                "observed_exception": type(error).__name__, "detail": str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate-missing-timezone-data", action="store_true",
                        help="Additionally observe an isolated runtime with no IANA data or tzdata.")
    args = parser.parse_args()
    cases = [
        ("legacy_reading_graduation", "旧目标未声明必测域时保留旧完整范围", reading_graduation),
        ("explicit_reading_graduation", "新目标明确冻结阅读专项范围后的结业结果", lambda: reading_graduation(True)),
        ("latest_incomplete_assessment", "新建未完成测评后最近成绩的显示", incomplete_assessment),
        ("unknown_review_schema", "复习轨道对未知结构版本的处理", unknown_review_version),
        ("identity_and_state_validation", "缺身份、非法状态及非法时区的校验", identity_and_state_validation),
        ("top_level_schema_guard", "主档案对未知结构版本的处理", top_level_version_validation),
        ("init_existing_file", "重复建档是否保留原文件", init_existing_file),
        ("audio_and_anchor_inventory", "听力材料与评分锚样的当前数量", audio_and_anchor_inventory),
    ]
    if args.simulate_missing_timezone_data:
        cases.append(("missing_timezone_data_simulation", "缺时区数据库环境的隔离模拟", simulate_missing_timezone_data))
    report = {
        "mode": "diagnostic_observations",
        "notice": "仅使用虚构记录观察当前源码；不是学员能力证据，也不是通过/失败质量门槛。",
        "protocol_version": engine.VERSION,
        "observations": [observe(*case) for case in cases],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

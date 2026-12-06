#!/usr/bin/env python3
"""Goal-referenced scoring and an explicitly labelled legacy planning summary.

This module calculates from supplied evidence; it does not grade language,
validate a test's psychometrics, infer CEFR levels, or change learner records.
"""
import argparse
import copy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys

SCHEMA_VERSION = "1.0"
DOMAINS = ("language", "reading", "writing", "listening", "speaking")
DOMAIN_NAMES = {"language": "语言支撑", "reading": "阅读", "writing": "写作", "listening": "听力", "speaking": "口语"}
REVIEWED = ("reviewed", "single_rater_disclosed")
DIMENSIONS = ("task", "delivery", "organization", "language")


def _number(value, low=None, high=None):
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            and (low is None or value >= low) and (high is None or value <= high))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _time(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def plan_digest(plan):
    return hashlib.sha256(_canonical({k: v for k, v in plan.items() if k != "definition_sha256"}).encode("utf-8")).hexdigest()


def response_digest(response):
    return hashlib.sha256(_canonical(response).encode("utf-8")).hexdigest()


def validate_plan(plan, *, allow_unsealed=False):
    """Validate a test specification. Content and scoring still require review."""
    if not isinstance(plan, dict):
        return ["goal assessment plan must be an object"]
    errors = []
    if plan.get("schema_version") != SCHEMA_VERSION:
        errors.append("goal assessment plan schema_version must be 1.0")
    for key in ("id", "learner_id", "goal_id", "title", "target_description"):
        if not _text(plan.get(key)):
            errors.append("plan requires " + key)
    try:
        _time(plan.get("frozen_at"))
    except (ValueError, TypeError):
        errors.append("plan frozen_at must include a timezone")
    if "goal_definition_sha256" in plan and not _hash(plan["goal_definition_sha256"]):
        errors.append("plan goal_definition_sha256 must be a SHA-256 digest")
    try:
        expected = plan_digest(plan)
        if not (allow_unsealed and not plan.get("definition_sha256")) and plan.get("definition_sha256") != expected:
            errors.append("plan immutable definition digest mismatch")
    except (ValueError, TypeError):
        errors.append("plan contains non-JSON or non-finite values")
    review = plan.get("alignment_review")
    if review is not None:
        if not isinstance(review, dict) or any(not _text(review.get(k)) for k in ("reviewer", "evidence_ref")) or any(review.get(k) is not True for k in ("scope_matches", "conditions_match", "criteria_match")):
            errors.append("alignment_review requires an attributed scope, conditions and criteria review")
        else:
            try:
                if _time(review.get("reviewed_at")) > _time(plan.get("frozen_at")):
                    errors.append("alignment_review must precede the frozen plan")
            except (ValueError, TypeError):
                errors.append("alignment_review requires a timezone-aware reviewed_at")
    outcomes = plan.get("outcomes")
    if not isinstance(outcomes, list) or not outcomes or any(not isinstance(o, dict) for o in outcomes):
        return errors + ["plan outcomes must be a nonempty object array"]
    outcome_ids, task_ids = set(), set()
    for outcome in outcomes:
        label = str(outcome.get("id", "?"))
        if not _text(outcome.get("id")) or outcome["id"] in outcome_ids:
            errors.append("outcomes require unique nonempty ids")
        else:
            outcome_ids.add(outcome["id"])
        if not _text(outcome.get("title")) or outcome.get("domain") not in DOMAINS:
            errors.append(label + ": outcome requires title and known domain")
        if not _number(outcome.get("weight"), 0):
            errors.append(label + ": outcome weight must be nonnegative and finite")
        criteria = outcome.get("success_criteria")
        if not isinstance(criteria, dict) or not _number(criteria.get("minimum_percent"), 0, 100):
            errors.append(label + ": success_criteria requires minimum_percent from 0 through 100")
        checks = criteria.get("required_checks") if isinstance(criteria, dict) else None
        if not isinstance(checks, list) or any(not _text(c) for c in checks) or len(set(checks)) != len(checks):
            errors.append(label + ": required_checks must be a unique string array")
        dimensions = criteria.get("required_dimensions") if isinstance(criteria, dict) else None
        if dimensions is not None:
            if not isinstance(dimensions, list) or not dimensions or any(d not in DIMENSIONS for d in dimensions) or len(set(dimensions)) != len(dimensions) or not _number(criteria.get("min_dimension_score"), 0, 4):
                errors.append(label + ": performance criteria require named dimensions and a threshold from 0 through 4")
        conditions = outcome.get("target_conditions")
        if not isinstance(conditions, dict) or conditions.get("independent") is not True or conditions.get("unseen") is not True or conditions.get("within_allowed_conditions") is not True:
            errors.append(label + ": target_conditions must define independent, unseen and within_allowed_conditions as true")
        else:
            if any(not _text(k) or not isinstance(v, (str, bool, int, float)) or isinstance(v, (int, float)) and not isinstance(v, bool) and not _number(v) for k, v in conditions.items()):
                errors.append(label + ": target_conditions must contain named finite scalar requirements")
            if outcome.get("domain") == "listening" and (conditions.get("audio_delivered") is not True or conditions.get("transcript_exposed") is not False):
                errors.append(label + ": listening requires delivered audio and an unexposed transcript")
            if outcome.get("domain") == "speaking" and conditions.get("audio_observed") is not True:
                errors.append(label + ": speaking requires observed original audio")
        focus = outcome.get("teaching_focus")
        if not isinstance(focus, list) or not focus or any(not _text(f) for f in focus):
            errors.append(label + ": teaching_focus must describe language/content to teach")
        tasks = outcome.get("tasks")
        if not isinstance(tasks, list) or not tasks or any(not isinstance(t, dict) for t in tasks):
            errors.append(label + ": tasks must be a nonempty object array")
            continue
        for task in tasks:
            tid = task.get("id")
            if not _text(tid) or tid in task_ids:
                errors.append(label + ": task ids must be unique throughout the plan")
            else:
                task_ids.add(tid)
            for key in ("criterion", "form_id", "evidence_requirement"):
                if not _text(task.get(key)):
                    errors.append(label + ": task requires " + key)
            if not _hash(task.get("form_sha256")):
                errors.append(label + ": task requires its frozen form SHA-256")
            if "scoring_unit" in task and task["scoring_unit"] not in ("items", "rubric_points", "score_points"):
                errors.append(label + ": unknown task scoring_unit")
            if task.get("scoring_unit") == "items" and (type(task.get("item_count")) is not int or task.get("max_score") != task.get("item_count")):
                errors.append(label + ": item-unit scoring requires matching item_count and max_score")
            if "item_count" in task and (type(task["item_count"]) is not int or task["item_count"] < 1):
                errors.append(label + ": optional task item_count must be a positive integer")
            if not _number(task.get("max_score"), 0.000001) or not _number(task.get("weight"), 0.000001):
                errors.append(label + ": task max_score and weight must be positive finite numbers")
        if all(_number(t.get("weight"), 0.000001) for t in tasks) and not math.isfinite(sum(t["weight"] for t in tasks)):
            errors.append(label + ": summed task weights must be finite")
    if all(_number(o.get("weight"), 0) for o in outcomes) and (not math.isfinite(sum(o["weight"] for o in outcomes)) or sum(o["weight"] for o in outcomes) <= 0):
        errors.append("summed outcome weights must be positive and finite")
    return errors


def seal_plan(plan):
    """Return a sealed copy of a new specification, never reseal an existing one."""
    if isinstance(plan, dict) and plan.get("definition_sha256"):
        raise ValueError("Existing plans cannot be resealed; create a new version")
    errors = validate_plan(plan, allow_unsealed=True)
    if errors:
        raise ValueError("; ".join(errors))
    result = copy.deepcopy(plan)
    result["definition_sha256"] = plan_digest(result)
    return result


def validate_attempt(plan, attempt):
    errors = validate_plan(plan)
    if errors:
        return errors
    if not isinstance(attempt, dict):
        return ["goal assessment attempt must be an object"]
    for key in ("id", "assessment_id", "learner_id", "goal_id", "plan_id"):
        if not _text(attempt.get(key)):
            errors.append("attempt requires " + key)
    for key in ("learner_id", "goal_id"):
        if attempt.get(key) != plan[key]:
            errors.append("attempt " + key + " does not match plan")
    if attempt.get("plan_id") != plan["id"] or attempt.get("plan_sha256") != plan["definition_sha256"]:
        errors.append("attempt must bind the exact sealed plan")
    if attempt.get("kind") not in ("baseline", "stage", "final", "diagnostic"):
        errors.append("attempt kind must be baseline, stage, final or diagnostic")
    try:
        if _time(attempt.get("occurred_at")) < _time(plan["frozen_at"]):
            errors.append("attempt predates its plan; do not fabricate a pre-test specification")
    except (ValueError, TypeError):
        errors.append("attempt occurred_at must include timezone")
    rows = attempt.get("responses")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return errors + ["attempt responses must be an object array"]
    tasks = {t["id"]: t for o in plan["outcomes"] for t in o["tasks"]}
    seen = set()
    for row in rows:
        tid = row.get("task_id")
        if not isinstance(tid, str) or tid not in tasks or tid in seen:
            errors.append("response task_id must be known and unique within an assessment")
            continue
        seen.add(tid)
        if not isinstance(row.get("valid"), bool):
            errors.append(tid + ": response must declare valid true or false")
        if row.get("score") is not None and not _number(row["score"], 0, tasks[tid]["max_score"]):
            errors.append(tid + ": score is outside the declared task scale")
        if "correct" in row or "total" in row:
            if type(row.get("correct")) is not int or type(row.get("total")) is not int or row["total"] < 1 or not 0 <= row["correct"] <= row["total"]:
                errors.append(tid + ": actual correct/total must be nonnegative integer item counts")
        if tasks[tid].get("scoring_unit") == "items" and (row.get("total") != tasks[tid].get("item_count") or row.get("score") is not None and (type(row["score"]) is not int or row.get("correct") != row["score"])):
            errors.append(tid + ": item-unit response scores must match actual item counts")
        if row.get("review_status") not in (*REVIEWED, "pending", "disputed"):
            errors.append(tid + ": response requires an explicit review_status")
        if not _text(row.get("evidence_ref")) or not _text(row.get("rationale")):
            errors.append(tid + ": response requires original evidence_ref and scoring rationale")
        if "dimensions" in row and (not isinstance(row["dimensions"], dict) or any(k not in DIMENSIONS or not _number(v, 0, 4) for k, v in row["dimensions"].items())):
            errors.append(tid + ": dimensions must contain finite rubric scores from 0 through 4")
        if not isinstance(row.get("conditions"), dict):
            errors.append(tid + ": response requires observed conditions")
        if not isinstance(row.get("checks"), dict) or any(not _text(k) or not isinstance(v, bool) for k, v in row.get("checks", {}).items()):
            errors.append(tid + ": response checks must map names to booleans")
    try:
        _canonical(attempt)
    except (ValueError, TypeError):
        errors.append("attempt contains non-JSON or non-finite values")
    return errors


def _pct(numerator, denominator):
    return round(100 * (numerator / denominator), 1) if denominator else None


def _target_row(outcome, task, response):
    if response is None:
        return {"task_id": task["id"], "status": "unmeasured", "score_pct": None, "evidence_ref": None,
                "reasons": ["尚未取得该目标任务的作答证据"]}
    reasons = []
    if response["valid"] is not True:
        reasons.append("该条记录标为无效；保留原记录，不作为能力失败")
    if response["review_status"] not in REVIEWED:
        reasons.append("评分待复核或争议尚未解决")
    if response.get("score") is None:
        reasons.append("已有作答，分数尚待给出")
    for key, expected in outcome["target_conditions"].items():
        if key not in response["conditions"] or _canonical(response["conditions"][key]) != _canonical(expected):
            reasons.append("目标作答条件未满足或未确认：" + key)
    usable = not reasons
    observed = _pct(response["score"], task["max_score"]) if _number(response.get("score"), 0) else None
    return {"task_id": task["id"], "status": "scored" if usable else "not_target_evidence",
            "score_pct": observed if usable else None, "recorded_score_pct": observed,
            "score": response.get("score"), "max_score": task["max_score"],
            "evidence_ref": response["evidence_ref"], "rationale": response["rationale"],
            "checks": copy.deepcopy(response["checks"]), "dimensions": copy.deepcopy(response.get("dimensions", {})),
            "original_score": response.get("original_score", response.get("score")),
            "review_ids": list(response.get("review_ids", [])), "reasons": reasons}


def score_attempt(plan, attempt):
    """Score one complete or partial assessment without changing either object.

    Each outcome contributes its fixed weight; within it each task contributes
    its fixed relative weight. Partial scores divide by observed target weight.
    Unknown tasks never contribute zero to the score or a failed criterion.
    """
    errors = validate_attempt(plan, attempt)
    if errors:
        raise ValueError("; ".join(errors))
    by_task = {r["task_id"]: r for r in attempt["responses"]}
    outcomes = []
    total = sum(o["weight"] for o in plan["outcomes"])
    available_weight = earned_weight = met_weight = 0.0
    for outcome in plan["outcomes"]:
        task_total = sum(t["weight"] for t in outcome["tasks"])
        task_results = [_target_row(outcome, t, by_task.get(t["id"])) for t in outcome["tasks"]]
        by_id = {r["task_id"]: r for r in task_results}
        observed_task_weight = earned_task_weight = 0.0
        for task in outcome["tasks"]:
            row = by_id[task["id"]]
            if row["status"] == "scored":
                observed_task_weight += task["weight"]
                earned_task_weight += task["weight"] * (row["score"] / task["max_score"])
        available = outcome["weight"] * (observed_task_weight / task_total)
        earned = outcome["weight"] * (earned_task_weight / task_total)
        score = _pct(earned_task_weight, observed_task_weight)
        complete = all(row["status"] == "scored" for row in task_results)
        threshold = outcome["success_criteria"]["minimum_percent"]
        required_checks = outcome["success_criteria"]["required_checks"]
        failures = sorted({check for row in task_results if row["status"] == "scored" for check in required_checks if row["checks"].get(check) is False})
        pending_checks = sorted({check for row in task_results if row["status"] == "scored" for check in required_checks if check not in row["checks"]})
        for row in task_results:
            if row["status"] != "scored":
                continue
            for dimension in outcome["success_criteria"].get("required_dimensions", []):
                if dimension not in row["dimensions"]:
                    pending_checks.append("dimension:" + dimension)
                elif row["dimensions"][dimension] < outcome["success_criteria"]["min_dimension_score"]:
                    failures.append("dimension:" + dimension)
        failures, pending_checks = sorted(set(failures)), sorted(set(pending_checks))
        # Compare unrounded values so 79.96% cannot satisfy an 80% criterion.
        meets_score = bool(observed_task_weight and 100 * (earned_task_weight / observed_task_weight) + 1e-10 >= threshold)
        if not observed_task_weight:
            status = "unmeasured"
        elif failures:
            status = "needs_teaching"
        elif not complete or pending_checks:
            status = "partial"
        elif meets_score:
            status = "met"
            met_weight += outcome["weight"]
        else:
            status = "needs_teaching"
        gap = round(max(0.0, threshold - 100 * (earned_task_weight / observed_task_weight)), 1) if observed_task_weight else None
        evidence_refs = list(dict.fromkeys(r["evidence_ref"] for r in task_results if r.get("evidence_ref")))
        reasons = [reason for row in task_results for reason in row["reasons"]]
        if failures:
            reasons.append("未达到必要检查：" + "、".join(failures))
        if pending_checks:
            reasons.append("必要检查尚未完成：" + "、".join(pending_checks))
        if complete and not meets_score:
            reasons.append(f"本次得分 {score:g}/100，目标要求 {threshold:g}/100")
        if status == "met":
            action = "本次目标标准已满足；安排新情境与保持检查，避免重复讲授已会内容"
        elif status == "unmeasured":
            action = "补足该目标任务的证据；可先提供相关输入和示范，不把缺测称为不会"
        elif status == "partial":
            action = "先依据已暴露的困难教学，同时补齐尚未完成的目标任务或检查"
        else:
            action = "先讲解并示范：" + "；".join(outcome["teaching_focus"]) + "；再引导练习、反馈订正和独立迁移"
        outcomes.append({"id": outcome["id"], "title": outcome["title"], "domain": outcome["domain"],
                         "status": status, "weight": outcome["weight"], "score_pct": score,
                         "target_percent": threshold, "remaining_to_target_points": gap,
                         "criterion_gap": {"score_points": gap, "failed_checks": failures, "pending_checks": pending_checks,
                                           "unmeasured_task_ids": [r["task_id"] for r in task_results if r["status"] != "scored"]},
                         "coverage_pct": _pct(observed_task_weight, task_total),
                         "available_weight": available, "total_weight": outcome["weight"],
                         "evidence_refs": evidence_refs, "teaching_focus": copy.deepcopy(outcome["teaching_focus"]),
                         "next_teaching": action, "reasons": reasons, "tasks": task_results})
        available_weight += available
        earned_weight += earned
    required_complete = all(not o["criterion_gap"]["unmeasured_task_ids"] for o in outcomes)
    complete = all(o["weight"] == 0 or not o["criterion_gap"]["unmeasured_task_ids"] for o in outcomes)
    required_tasks = sum(len(o["tasks"]) for o in outcomes)
    scored_tasks = sum(sum(t["status"] == "scored" for t in o["tasks"]) for o in outcomes)
    completed_score = _pct(earned_weight, available_weight)
    if not available_weight and scored_tasks:
        # Report actual support-only work even before any weighted goal domain.
        observed_outcomes = [o["score_pct"] for o in outcomes if o["score_pct"] is not None]
        completed_score = round(sum(observed_outcomes) / len(observed_outcomes), 1)
    priorities = [copy.deepcopy(o) for o in outcomes if o["status"] != "met"]
    rank = {"needs_teaching": 0, "partial": 1, "unmeasured": 2}
    priorities.sort(key=lambda o: (rank[o["status"]], -o["weight"], -(o["remaining_to_target_points"] or 0), o["id"]))
    return {"schema_version": SCHEMA_VERSION, "source": "predeclared_goal_assessment", "status": "scored" if scored_tasks else "awaiting_evidence",
            "learner_id": plan["learner_id"], "goal_id": plan["goal_id"], "goal_title": plan["title"],
            "target_description": plan["target_description"], "plan_id": plan["id"], "plan_sha256": plan["definition_sha256"],
            "assessment_id": attempt["assessment_id"], "attempt_id": attempt["id"], "kind": attempt["kind"],
            "score_label": ("目标测评已完成部分成绩" if not complete else ("目标测评成绩" if required_complete else "目标测评成绩（另有必查项目待补证）")) if available_weight else "已完成支撑项目成绩（目标加权任务待测）",
            "score_pct": completed_score, "coverage_pct": _pct(available_weight, total),
            "required_task_count": required_tasks, "completed_target_task_count": scored_tasks,
            "required_task_coverage_pct": _pct(scored_tasks, required_tasks), "required_tasks_complete": required_complete,
            "required_outcomes_met_count": sum(o["status"] == "met" for o in outcomes), "required_outcome_count": len(outcomes),
            "earned_target_points": round(100 * (earned_weight / total), 4),
            "assessed_target_points": round(100 * (available_weight / total), 4),
            "full_target_score_pct": completed_score if complete else None,
            "criterion_attainment_pct": _pct(met_weight, total),
            "criterion_not_met_pct": _pct(sum(o["weight"] for o in outcomes if o["status"] == "needs_teaching"), total),
            "criterion_unknown_pct": _pct(sum(o["weight"] for o in outcomes if o["status"] in ("partial", "unmeasured")), total),
            "criterion_attainment_label": "本轮已证实达到标准的目标权重占比（缺测部分未确认）",
            "all_target_criteria_met": all(o["status"] == "met" for o in outcomes),
            "weight_basis": "predeclared" if available_weight else "supporting_only_descriptive", "outcomes": outcomes, "priorities": priorities,
            "limitations": ["分数描述本轮目标任务表现；不等于 CEFR 认证、长期掌握率或课程完成率。",
                            "已测成绩使用已取得目标证据的权重作分母，同时显示其占完整目标的覆盖；未测项不记零。",
                            "零权重的必查支撑项目单独显示成绩和完成情况；加权覆盖达到 100% 不代表这些项目或全部目标标准均已完成。",
                            "结构与算术校验不能替代题目内容、难度及评分质量的审查。"]}


def _group_attempts(attempts):
    groups = {}
    for attempt in attempts:
        group = groups.setdefault(attempt["assessment_id"], [])
        group.append(attempt)
    merged = []
    for records in groups.values():
        records = sorted(records, key=lambda a: _time(a["occurred_at"]))
        latest = copy.deepcopy(records[-1])
        latest["responses"] = [copy.deepcopy(r) for record in records for r in record["responses"]]
        latest["source_attempt_ids"] = [r["id"] for r in records]
        latest["started_at"] = records[0]["occurred_at"]
        merged.append(latest)
    return sorted(merged, key=lambda a: _time(a["occurred_at"]))


def _reviewed_attempts(state):
    """Build effective copies while preserving every original and review record."""
    attempts = copy.deepcopy(state.get("goal_assessment_attempts", []))
    reviews = state.get("goal_assessment_reviews", [])
    if not isinstance(reviews, list) or any(not isinstance(r, dict) for r in reviews):
        return attempts, ["goal_assessment_reviews must be an object array"]
    plans = {p["id"]: p for p in state.get("goal_assessment_plans", [])}
    originals = {a["id"]: a for a in state.get("goal_assessment_attempts", [])}
    effective = {a["id"]: a for a in attempts}
    errors, seen = [], set()
    valid_reviews = []
    for review in reviews:
        if not _text(review.get("id")) or review["id"] in seen:
            errors.append("goal_assessment_reviews require unique nonempty ids")
        else:
            seen.add(review["id"])
        for key in ("attempt_id", "task_id", "reviewer", "evidence_ref", "rationale"):
            if not _text(review.get(key)):
                errors.append("goal assessment review requires " + key)
        if review.get("learner_id") != state.get("learner_id"):
            errors.append("goal assessment review belongs to another learner")
        if review.get("review_status") not in (*REVIEWED, "pending", "disputed"):
            errors.append("goal assessment review requires an explicit review_status")
        try:
            _time(review.get("occurred_at"))
        except (TypeError, ValueError):
            errors.append("goal assessment review requires a timezone-aware occurred_at")
        else:
            valid_reviews.append(review)
    if errors:
        return attempts, errors
    previous_times = {}
    for review in sorted(valid_reviews, key=lambda r: _time(r["occurred_at"])):
        original_attempt = originals.get(review["attempt_id"])
        if original_attempt is None:
            errors.append("goal assessment review references an unknown attempt")
            continue
        original = next((r for r in original_attempt["responses"] if r["task_id"] == review["task_id"]), None)
        current = next((r for r in effective[review["attempt_id"]]["responses"] if r["task_id"] == review["task_id"]), None)
        if original is None:
            errors.append("goal assessment review references an unknown task response")
            continue
        if review.get("source_response_sha256") != response_digest(original):
            errors.append("goal assessment review source-response digest mismatch")
        if review.get("prior_effective_sha256") != response_digest(current):
            errors.append("goal assessment review must follow the exact previous effective rating")
        key = (review["attempt_id"], review["task_id"])
        if _time(review["occurred_at"]) < previous_times.get(key, _time(original_attempt["occurred_at"])):
            errors.append("goal assessment review predates its source or previous review")
        previous_times[key] = _time(review["occurred_at"])
        plan = plans[original_attempt["plan_id"]]
        task = next(t for o in plan["outcomes"] for t in o["tasks"] if t["id"] == review["task_id"])
        if "replacement_score" not in review or review["replacement_score"] is not None and not _number(review["replacement_score"], 0, task["max_score"]):
            errors.append("goal assessment review replacement_score is outside the frozen scale")
        if task.get("scoring_unit") == "items" and review.get("replacement_score") is not None and type(review["replacement_score"]) is not int:
            errors.append("item-unit review needs an integer corrected item score")
        if "prior_score" in review and (not _number(review["prior_score"], 0, task["max_score"]) or review["prior_score"] != current.get("score")):
            errors.append("goal assessment review prior_score does not match its predecessor")
        if "replacement_checks" in review and (not isinstance(review["replacement_checks"], dict) or any(not _text(k) or type(v) is not bool for k, v in review["replacement_checks"].items())):
            errors.append("goal assessment review replacement_checks must be boolean judgments")
        if "replacement_dimensions" in review and (not isinstance(review["replacement_dimensions"], dict) or any(k not in DIMENSIONS or not _number(v, 0, 4) for k, v in review["replacement_dimensions"].items())):
            errors.append("goal assessment review replacement_dimensions must be rubric scores")
        if errors:
            continue
        current["original_score"] = original.get("score")
        current["score"] = review["replacement_score"]
        if task.get("scoring_unit") == "items" and review["replacement_score"] is not None:
            current["correct"] = review["replacement_score"]
        current["review_status"] = review["review_status"]
        current["rationale"] = review["rationale"]
        current.setdefault("review_ids", []).append(review["id"])
        if "replacement_checks" in review:
            current["checks"] = copy.deepcopy(review["replacement_checks"])
        if "replacement_dimensions" in review:
            current["dimensions"] = copy.deepcopy(review["replacement_dimensions"])
    return attempts, errors


def effective_response(state, attempt_id, task_id):
    """Return a derived rating and its digest for an append-only review chain."""
    errors = validate_state(state)
    if errors:
        raise ValueError("; ".join(errors))
    attempts, _ = _reviewed_attempts(state)
    attempt = next((a for a in attempts if a["id"] == attempt_id), None)
    response = next((r for r in attempt["responses"] if r["task_id"] == task_id), None) if attempt else None
    if response is None:
        raise ValueError("unknown task response")
    original_attempt = next(a for a in state["goal_assessment_attempts"] if a["id"] == attempt_id)
    original = next(r for r in original_attempt["responses"] if r["task_id"] == task_id)
    return {"response": copy.deepcopy(response), "sha256": response_digest(response), "source_response_sha256": response_digest(original)}


def _apply_exposure(state, plan, current):
    """Exclude material already encountered in another run, across all goals."""
    result = copy.deepcopy(current)
    plans = {p["id"]: p for p in state.get("goal_assessment_plans", [])}
    exposures = []
    current_times = {}
    for attempt in state.get("goal_assessment_attempts", []):
        other_plan = plans[attempt["plan_id"]]
        task_forms = {t["id"]: t["form_sha256"] for o in other_plan["outcomes"] for t in o["tasks"]}
        for row in attempt["responses"]:
            if attempt["assessment_id"] == current["assessment_id"]:
                current_times[row["task_id"]] = _time(attempt["occurred_at"])
            else:
                exposures.append((_time(attempt["occurred_at"]), task_forms[row["task_id"]]))
    diagnostic = state.get("diagnostic", {})
    diagnostic_blocks = diagnostic.get("blocks", []) if isinstance(diagnostic, dict) else []
    prior_records = list(state.get("assessments", [])) + (diagnostic_blocks if isinstance(diagnostic_blocks, list) else [])
    for record in prior_records:
        if not isinstance(record, dict) or not (record.get("responses") or record.get("performances")):
            continue
        form_hash = record.get("form_sha256")
        if not isinstance(form_hash, str) or not _hash(form_hash.lower()):
            continue
        try:
            exposures.append((_time(record.get("occurred_at")), form_hash.lower()))
        except (TypeError, ValueError):
            continue
    task_forms = {t["id"]: t["form_sha256"] for o in plan["outcomes"] for t in o["tasks"]}
    exposed = []
    for row in result["responses"]:
        submitted = current_times.get(row["task_id"], _time(current["occurred_at"]))
        if any(when <= submitted and form_hash == task_forms[row["task_id"]] for when, form_hash in exposures):
            row["valid"] = False
            exposed.append(row["task_id"])
    result["previously_exposed_task_ids"] = exposed
    return result


def validate_state(state):
    if not isinstance(state, dict):
        return ["state must be a JSON object"]
    errors = []
    plans = state.get("goal_assessment_plans", [])
    attempts = state.get("goal_assessment_attempts", [])
    if not isinstance(plans, list) or any(not isinstance(p, dict) for p in plans):
        return ["goal_assessment_plans must be an object array"]
    if not isinstance(attempts, list) or any(not isinstance(a, dict) for a in attempts):
        return ["goal_assessment_attempts must be an object array"]
    goals = state.get("goal_versions", [])
    if not isinstance(goals, list) or any(not isinstance(g, dict) or not _text(g.get("id")) for g in goals):
        return ["goal_versions must contain goals with nonempty ids"]
    allowed_goals = {g["id"] for g in goals}
    diagnostic = state.get("diagnostic", {})
    if isinstance(diagnostic, dict):
        allowed_goals.update(diagnostic[k] for k in ("goal_id", "reserved_goal_id") if _text(diagnostic.get(k)))
    allowed_goals.discard(None)
    by_id = {}
    for plan in plans:
        errors.extend(validate_plan(plan))
        if not isinstance(plan.get("id"), str) or plan.get("id") in by_id:
            errors.append("goal_assessment_plans require unique ids")
            continue
        by_id[plan["id"]] = plan
        if plan.get("learner_id") != state.get("learner_id"):
            errors.append("goal assessment plan belongs to another learner")
        if plan.get("goal_id") not in allowed_goals:
            errors.append("goal assessment plan must reference a known or reserved goal")
        if plan.get("goal_definition_sha256"):
            goal = next((g for g in state.get("goal_versions", []) if isinstance(g, dict) and g.get("id") == plan.get("goal_id")), None)
            if goal is None or goal.get("definition_sha256") != plan["goal_definition_sha256"]:
                errors.append("goal assessment plan goal-definition binding mismatch")
    seen = set()
    for attempt in attempts:
        if not isinstance(attempt.get("id"), str) or attempt.get("id") in seen:
            errors.append("goal_assessment_attempts require unique ids")
        else:
            seen.add(attempt["id"])
        plan = by_id.get(attempt.get("plan_id")) if isinstance(attempt.get("plan_id"), str) else None
        if plan is None:
            errors.append("goal assessment attempt references an unknown plan")
        else:
            errors.extend(validate_attempt(plan, attempt))
    if errors:
        return errors
    _, review_errors = _reviewed_attempts(state)
    errors.extend(review_errors)
    grouped = _group_attempts(attempts)
    for attempt in grouped:
        records = [a for a in attempts if a["assessment_id"] == attempt["assessment_id"]]
        if any(any(a[key] != attempt[key] for key in ("learner_id", "goal_id", "plan_id", "plan_sha256", "kind")) for a in records):
            errors.append("assessment continuation changed its identity, target or test specification")
        errors.extend(validate_attempt(by_id[attempt["plan_id"]], attempt))
    return errors


def _legacy_score(score):
    if isinstance(score, dict):
        correct, total = score.get("correct"), score.get("total")
        if _number(total, 0.000001) and _number(correct, 0, total):
            return correct, total
    return None


def _legacy_condition(block, domain):
    nodes = [block]
    for key in ("conditions", "assessment_conditions"):
        if isinstance(block.get(key), dict):
            nodes.append(block[key])
    for key in ("responses", "performances", "tasks"):
        if isinstance(block.get(key), list):
            nodes.extend(r for r in block[key] if isinstance(r, dict) and r.get("submitted") is not False and r.get("answered") is not False and r.get("status") not in ("unanswered", "not_administered", "pending"))
    if any(node.get("valid") is False for node in nodes):
        return "原记录包含待剔除或复核的无效任务；先复核已有作答"
    if any(node.get("review_status") in ("pending", "disputed") for node in nodes):
        return "原评分尚待复核或存在争议"
    for key in ("independent", "unseen", "within_allowed_conditions"):
        if any(node.get(key) is False for node in nodes):
            return "未满足已约定的独立作答或测试条件；先教学并保留原记录"
    if domain == "speaking":
        if any(n.get("audio_observed") is False or any(n.get(k) in ("typed", "text", "transcript") for k in ("modality", "input_mode", "response_mode")) for n in nodes):
            return "口语声音证据待补足；已有文字表达和原始分数仍保留"
        if not any(n.get("audio_observed") is True for n in nodes):
            return "口语原音是否实际听取尚待核对"
        if any(isinstance(n.get("dimensions"), dict) and n["dimensions"].get("delivery") is None for n in nodes):
            return "已有原音的声音维度尚待评分；先复核原音"
    if domain == "listening":
        if any(n.get("audio_delivered") is False or n.get("transcript_exposed") is True for n in nodes):
            return "原听音或隐藏文字条件需要复核"
        if not any(n.get("audio_delivered") is True for n in nodes) or not any(n.get("transcript_exposed") is False for n in nodes):
            return "实际音频及文字隐藏条件尚待核对"
    return None


def legacy_report(state, goal_id=None):
    """Report existing diagnostic scores without pretending weights were frozen.

    Post-hoc goal-priority aggregation is permitted here for instructional
    planning, clearly labelled and never inserted into native formal grades.
    """
    diagnostic = state.get("diagnostic", {})
    if not isinstance(diagnostic, dict):
        diagnostic = {}
    intent = diagnostic.get("goal_intent", {})
    intent = intent if isinstance(intent, dict) else {}
    blocks = diagnostic.get("blocks", [])
    blocks = [b for b in blocks if isinstance(b, dict)] if isinstance(blocks, list) else []
    selected = {}
    superseded = {b["supersedes_partial_event_id"] for b in blocks if isinstance(b.get("supersedes_partial_event_id"), str)}
    for block in blocks:
        if block.get("kind") != "baseline_block_completed" or block.get("event_id", block.get("id")) in superseded:
            continue
        domain = "language" if block.get("domain") == "language_support" else block.get("domain")
        if domain not in DOMAINS:
            continue
        try:
            when = _time(block.get("occurred_at"))
        except (TypeError, ValueError):
            continue
        if domain not in selected or when >= _time(selected[domain]["occurred_at"]):
            selected[domain] = block
    goals = {g["id"]: g for g in state.get("goal_versions", []) if isinstance(g, dict) and isinstance(g.get("id"), str)}
    source_ids = {n[k] for n in (diagnostic, intent, *selected.values()) for k in ("goal_id", "reserved_goal_id") if _text(n.get(k))}
    requested_id = goal_id or state.get("active_goal_id") or (next(iter(source_ids)) if len(source_ids) == 1 else None)
    related = bool(requested_id and source_ids == {requested_id})
    weights = intent.get("proposed_weights", intent.get("score_weights"))
    weight_source = "goal_intent.proposed_weights" if "proposed_weights" in intent else "goal_intent.score_weights"
    if related and requested_id in goals:
        weights = goals[requested_id].get("score_weights")
        weight_source = "goal_versions.score_weights"
    valid_weights = isinstance(weights, dict) and bool(weights) and all(k in DOMAINS and _number(v, 0) for k, v in weights.items()) and math.isfinite(sum(weights.values())) and sum(weights.values()) > 0
    used_weights = copy.deepcopy(weights) if valid_weights else {}
    domains = []
    for domain in DOMAINS:
        block = selected.get(domain)
        values = _legacy_score(block.get("score")) if block else None
        reason = _legacy_condition(block, domain) if block else "尚无该域已完成诊断记录"
        available = values is not None and reason is None
        domains.append({"id": domain, "title": DOMAIN_NAMES[domain], "domain": domain,
                        "score_pct": _pct(*values) if available else None,
                        "recorded_score_pct": _pct(*values) if values else None,
                        "score": values[0] if values else None, "max_score": values[1] if values else None,
                        "status": "scored" if available else "unmeasured", "weight": used_weights.get(domain, 0),
                        "evidence_refs": [block.get("event_id", block.get("id"))] if block else [],
                        "reason": reason, "target_percent": None,
                        "target_criteria_status": "旧记录未冻结逐目标任务映射，不能事后补造达标判定"})
    available = [d for d in domains if d["score_pct"] is not None]
    weighted = [d for d in available if d["weight"] > 0]
    # Use the exact preserved fraction, not the rounded displayed percentage.
    earned = sum(d["weight"] * (d["score"] / d["max_score"]) for d in weighted)
    covered = sum(d["weight"] for d in weighted)
    total = sum(used_weights.values()) if valid_weights else 0
    score = _pct(earned, covered) if covered else None
    if not covered and available:
        # A transparent equal-domain descriptive mean is still useful; it is
        # not advertised as the user's target weighting or an official grade.
        score = round(sum(100 * (d["score"] / d["max_score"]) for d in available) / len(available), 1)
    if len(source_ids) > 1 or not related and requested_id is not None:
        return {"source": "legacy_diagnostic", "status": "historical_only", "goal_id": requested_id,
                "source_goal_ids": sorted(source_ids), "score_pct": None, "coverage_pct": None,
                "domains": domains, "outcomes": [], "priorities": [],
                "score_label": "当前目标需核对历史证据的适用范围",
                "limitations": ["历史诊断仍可查看；没有把旧目标成绩直接复制为当前目标成绩。"]}
    interpretation = diagnostic.get("interpretation", {})
    interpretations = interpretation.get("skills", []) if isinstance(interpretation, dict) and interpretation.get("review_status") in REVIEWED else []
    record_refs = {str(b.get("event_id", b.get("id"))) for b in selected.values()}
    for block in selected.values():
        for key in ("responses", "performances"):
            for row in block.get(key, []) if isinstance(block.get(key), list) else []:
                if isinstance(row, dict):
                    record_refs.update(row[k] for k in ("item_id", "task_id", "evidence_ref") if _text(row.get(k)))
    priorities = []
    for row in interpretations if isinstance(interpretations, list) else []:
        refs = row.get("evidence_refs") if isinstance(row, dict) else None
        if not isinstance(refs, list) or not refs or any(r not in record_refs for r in refs):
            continue
        if row.get("domain") not in DOMAINS:
            continue
        for gap in row.get("gaps", []) if isinstance(row.get("gaps"), list) else []:
            if _text(gap):
                priorities.append({"domain": row["domain"], "gap": gap, "evidence_refs": list(refs),
                                   "next_teaching": "依据该具体缺口准备讲解、完整示范、引导练习和反馈，再安排新任务检查"})
    label = "按目标优先级汇总的已测成绩（规划参考）" if covered else ("已完成支撑领域平均成绩（目标加权域待测）" if valid_weights else "已完成领域平均成绩（等权描述）")
    return {"source": "legacy_diagnostic", "status": "scored" if score is not None else "awaiting_evidence",
            "learner_id": state.get("learner_id"), "goal_id": requested_id, "source_goal_ids": sorted(source_ids),
            "goal_title": goals.get(requested_id, {}).get("title", intent.get("summary", "已记录的学习目标")),
            "score_label": label, "score_pct": score,
            "coverage_pct": _pct(covered, total) if valid_weights else None,
            "earned_target_points": round(100 * (earned / total), 4) if valid_weights else None,
            "assessed_target_points": round(100 * (covered / total), 4) if valid_weights else None,
            "full_target_score_pct": None, "criterion_attainment_pct": None,
            "all_target_criteria_met": False, "weight_basis": "posthoc_planning" if covered else "equal_domain_descriptive",
            "weight_source": weight_source if valid_weights else "explicit_equal_domain_display_only", "weights": used_weights,
            "domains": domains, "outcomes": [], "priorities": priorities,
            "completed_domain_count": len(available), "recorded_domain_count": len(selected),
            "limitations": ["这份汇总采用已有实际成绩，不要求重做初测，也不改写原始分数。",
                            "旧记录没有完整的考前目标蓝图；按目标权重的汇总是透明的教学规划参考，不冒充考前冻结的正式目标指数。",
                            "未测能力单列；它不阻止已测成绩、已知困难和后续教学安排的交付。",
                            "各域得分率并不自动说明某个具体目标条目已达标；逐项目标差距需引用原作或补齐针对性证据。"]}



def native_assessment_report(state, goal_id):
    """Summarise one existing native assessment; never mix different rounds.

    The old full-composite scorer remains unchanged. This separate display
    delivers the weighted score for its completed domains even with oral gaps.
    """
    from learning_engine import assessment_scores, assessment_score_reasons
    goal = next((g for g in state.get("goal_versions", []) if g.get("id") == goal_id), None)
    if not goal:
        return None
    weights = goal.get("score_weights")
    if not isinstance(weights, dict) or not weights or any(k not in DOMAINS or not _number(v, 0) for k, v in weights.items()) or not math.isfinite(sum(weights.values())) or sum(weights.values()) <= 0:
        return None
    records = []
    for record in state.get("assessments", []):
        if not isinstance(record, dict):
            continue
        try:
            _time(record.get("occurred_at"))
        except (TypeError, ValueError):
            continue
        records.append(record)
    records.sort(key=lambda a: _time(a["occurred_at"]))
    seen_forms, candidates = set(), []
    for record in records:
        form_hash = record.get("form_sha256")
        form_hash = form_hash.lower() if isinstance(form_hash, str) else None
        scores = assessment_scores(record, previously_exposed=form_hash in seen_forms)
        if _hash(form_hash) and (record.get("responses") or record.get("performances")):
            seen_forms.add(form_hash)
        if record.get("goal_id") == goal_id:
            candidates.append((record, scores))
    if not candidates:
        return None
    useful = [(record, scores) for record, scores in candidates if any(value is not None for value in scores.values())]
    record, scores = useful[-1] if useful else candidates[-1]
    reasons = assessment_score_reasons(record, scores)
    domains = []
    for domain in DOMAINS:
        score = maximum = None
        if scores.get(domain) is not None:
            if domain in ("speaking", "writing"):
                rows = [r for r in record.get("performances", []) if r.get("domain") == domain]
                score, maximum = sum(sum(r["dimensions"].values()) for r in rows), 16 * len(rows)
            else:
                rows = [r for r in record.get("responses", []) if r.get("domain") == domain]
                score, maximum = sum(r["score"] for r in rows), sum(r["max_score"] for r in rows)
        domains.append({"id": domain, "title": DOMAIN_NAMES[domain], "domain": domain,
                        "score_pct": _pct(score, maximum) if maximum else None, "score": score, "max_score": maximum,
                        "recorded_score_pct": _pct(score, maximum) if maximum else None,
                        "status": "scored" if maximum else "unmeasured", "weight": weights.get(domain, 0),
                        "evidence_refs": [record["id"]], "reason": "；".join(reasons.get(domain, [])) if not maximum else None,
                        "target_percent": None, "target_criteria_status": "具体能力条目另按原始观察与冻结标准判定"})
    total = sum(weights.values())
    weighted = [d for d in domains if d["weight"] > 0 and d["score_pct"] is not None]
    covered = sum(d["weight"] for d in weighted)
    earned = sum(d["weight"] * (d["score"] / d["max_score"]) for d in weighted)
    complete = all(d["score_pct"] is not None for d in domains if d["weight"] > 0)
    declared_before = False
    try:
        declared_before = _time(goal.get("frozen_at")) <= _time(record["occurred_at"])
    except (ValueError, TypeError):
        pass
    score = _pct(earned, covered)
    if score is None:
        available = [d for d in domains if d["score_pct"] is not None]
        if available:
            score = round(sum(100 * (d["score"] / d["max_score"]) for d in available) / len(available), 1)
    return {"source": "native_assessment", "status": "scored" if score is not None else "awaiting_evidence",
            "learner_id": state.get("learner_id"), "goal_id": goal_id, "goal_title": goal.get("title", goal_id),
            "assessment_id": record["id"], "kind": record.get("kind"), "occurred_at": record["occurred_at"],
            "score_label": (("目标测评成绩" if complete else "目标测评已完成部分成绩") if declared_before else "按目标优先级汇总的已测成绩（规划参考）") if covered else "已完成支撑领域平均成绩（目标加权域待测）",
            "score_pct": score, "coverage_pct": _pct(covered, total),
            "earned_target_points": round(100 * (earned / total), 4), "assessed_target_points": round(100 * (covered / total), 4),
            "full_target_score_pct": score if complete and declared_before else None,
            "criterion_attainment_pct": None, "all_target_criteria_met": False,
            "weight_basis": ("frozen_goal" if declared_before else "posthoc_planning") if covered else "equal_domain_descriptive",
            "weight_source": "goal_versions.score_weights", "weights": copy.deepcopy(weights),
            "domains": domains, "outcomes": [], "priorities": [],
            "next_unscored_assessment_id": candidates[-1][0]["id"] if record["id"] != candidates[-1][0]["id"] else None,
            "limitations": ["保留原正式测评分数；本区同时交付同一轮已完成领域的加权成绩和覆盖，不拼接其他轮次分项。",
                            "缺测项不计零；原系统的完整综合分、可比进步与结业规则保持原状。",
                            "任务成绩不自动等于每个具体目标条目的达标或长期掌握。"] +
                           ([] if declared_before else ["目标冻结晚于本次测评或时间证据不足，汇总明确作为规划参考，不补造考前权重冻结。"])}


def report_for_state(state, goal_id=None):
    """Select the latest assessment for this learner and goal, or legacy data."""
    errors = validate_state(state)
    if errors:
        raise ValueError("; ".join(errors))
    gid = goal_id or state.get("active_goal_id")
    if not gid and isinstance(state.get("diagnostic"), dict):
        gid = state["diagnostic"].get("reserved_goal_id", state["diagnostic"].get("goal_id"))
    plans = [p for p in state.get("goal_assessment_plans", []) if p["goal_id"] == gid]
    if not plans:
        native = native_assessment_report(state, gid)
        legacy = legacy_report(state, gid)
        if native is not None and native.get("score_pct") is not None:
            return native
        return legacy if legacy.get("score_pct") is not None or native is None else native
    planned = max(plans, key=lambda p: _time(p["frozen_at"]))
    effective_attempts, _ = _reviewed_attempts(state)
    goal_attempts = [a for a in effective_attempts if a["goal_id"] == gid]
    # Preparing or opening a future form cannot erase already earned scores.
    if not goal_attempts:
        plan = planned
        placeholder = {"id": "not-administered", "assessment_id": "not-administered", "learner_id": plan["learner_id"],
                       "goal_id": plan["goal_id"], "plan_id": plan["id"], "plan_sha256": plan["definition_sha256"],
                       "kind": "diagnostic", "occurred_at": plan["frozen_at"], "responses": []}
        report = score_attempt(plan, placeholder)
        report.update(attempt_id=None, assessment_id=None, source_attempt_ids=[])
        return report
    plans_by_id = {p["id"]: p for p in plans}
    evaluations = []
    for group in _group_attempts(goal_attempts):
        plan = plans_by_id[group["plan_id"]]
        current = _apply_exposure(state, plan, group)
        evaluations.append((plan, current, score_attempt(plan, current)))
    useful = [entry for entry in evaluations if entry[2]["score_pct"] is not None]
    plan, current, report = useful[-1] if useful else evaluations[-1]
    latest_plan, latest_run, latest_report = evaluations[-1]
    report["previously_exposed_task_ids"] = current["previously_exposed_task_ids"]
    report["source_attempt_ids"] = current["source_attempt_ids"]
    report["next_unadministered_plan_id"] = planned["id"] if planned["id"] != plan["id"] and not any(a["plan_id"] == planned["id"] for a in goal_attempts) else None
    report["next_unscored_assessment_id"] = None
    if current["assessment_id"] != latest_run["assessment_id"]:
        report["next_unscored_assessment_id"] = latest_run["assessment_id"]
        report["pending_latest_assessment"] = {"assessment_id": latest_run["assessment_id"], "plan_id": latest_plan["id"],
                                                "kind": latest_run["kind"], "status": latest_report["status"],
                                                "previously_exposed_task_ids": latest_run["previously_exposed_task_ids"]}
        report["limitations"].append("较新轮次尚无合格目标分数；继续显示注明来源的已取得成绩，不把它冒充新一轮结果。")
    if current["previously_exposed_task_ids"]:
        report["limitations"].append("其他轮次已接触过的同一冻结任务只保留练习表现，不作为新的独立目标测评证据。")
    return report


def final_eligibility(state, goal_id):
    """Eligibility of an opted-in goal's target-based Final, not graduation.

    Existing mastery/retention observations remain an independent requirement.
    The helper never changes legacy fixed-blueprint goals or historical grades.
    """
    result = {"record": None, "source": None, "reused": False, "status": "missing", "eligible": False, "reasons": []}
    goal = next((g for g in state.get("goal_versions", []) if g.get("id") == goal_id), None)
    if goal is None or goal.get("assessment_mode") != "goal_referenced_v1":
        return {**result, "reasons": ["目标未选择目标任务终测模式；继续沿用其冻结的原测评规则"]}
    errors = validate_state(state)
    if errors:
        return {**result, "status": "current_final_not_eligible", "reasons": errors}
    plans = {p["id"]: p for p in state.get("goal_assessment_plans", []) if p["goal_id"] == goal_id}
    effective, _ = _reviewed_attempts(state)
    groups = _group_attempts([a for a in effective if a["goal_id"] == goal_id])
    if not groups:
        return result
    current = groups[-1]
    plan = plans[current["plan_id"]]
    current = _apply_exposure(state, plan, current)
    source = {"assessment_id": current["assessment_id"], "attempt_id": current["id"], "source_goal_id": goal_id,
              "target_goal_id": goal_id, "occurred_at": current["occurred_at"], "kind": current["kind"],
              "review_status": "single_rater_disclosed" if any(r["review_status"] == "single_rater_disclosed" for r in current["responses"]) else "reviewed",
              "plan_id": plan["id"], "plan_sha256": plan["definition_sha256"], "mode": "goal_referenced_v1"}
    if current["kind"] != "final":
        return {**result, "record": current, "source": source, "status": "current_final_not_eligible", "reasons": ["当前最新目标测评不是终测"]}
    reasons = []
    expected_goal_digest = hashlib.sha256(_canonical({k: v for k, v in goal.items() if k != "definition_sha256"}).encode("utf-8")).hexdigest()
    if plan.get("goal_definition_sha256") != goal.get("definition_sha256") or goal.get("definition_sha256") != expected_goal_digest:
        reasons.append("终测规格未绑定本目标原始定义")
    if not isinstance(plan.get("alignment_review"), dict):
        reasons.append("终测缺少考前任务范围、条件与标准的有据审查")
    else:
        try:
            if _time(plan["alignment_review"].get("reviewed_at")) < _time(goal.get("frozen_at")):
                reasons.append("终测目标一致性审查早于该目标的冻结")
        except (ValueError, TypeError):
            reasons.append("终测与目标的封存时间尚待核对")
    atoms = goal.get("atoms", [])
    outcomes = {o["id"]: o for o in plan["outcomes"]}
    if not atoms or any(a.get("id") not in outcomes for a in atoms):
        reasons.append("终测未逐项覆盖全部目标能力")
    atom_ids = {a.get("id") for a in atoms}
    if any(o["id"] not in atom_ids and o["domain"] != "language" for o in plan["outcomes"]):
        reasons.append("终测包含未映射到目标的能力条目")
    domains = {o["domain"] for o in plan["outcomes"]}
    if not set(goal.get("required_assessment_domains", DOMAINS)) <= domains:
        reasons.append("终测未覆盖本目标要求的全部测评领域")
    comparable = [a for a in atoms if a.get("id") in outcomes]
    if any(not _number(a.get("weight"), 0.000001) for a in comparable):
        reasons.append("目标能力权重无效")
    elif comparable:
        atom_total = sum(a["weight"] for a in comparable)
        outcome_total = sum(outcomes[a["id"]]["weight"] for a in comparable)
        if outcome_total <= 0 or any(abs(a["weight"] / atom_total - outcomes[a["id"]]["weight"] / outcome_total) > 1e-9 for a in comparable):
            reasons.append("终测能力权重与冻结目标不一致")
    for atom in comparable:
        outcome = outcomes[atom["id"]]
        criteria = atom.get("criteria", {})
        declared = outcome["success_criteria"]
        if outcome["domain"] != atom.get("skill"):
            reasons.append(atom["id"] + "：终测领域与目标不一致")
        enforced_checks = set(declared["required_checks"]) | {k for k, v in outcome["target_conditions"].items() if v is True}
        if not set(criteria.get("required_checks", [])) <= enforced_checks:
            reasons.append(atom["id"] + "：终测未检查全部目标必要条件")
        if criteria.get("kind") == "objective":
            if declared["minimum_percent"] < criteria.get("min_percent", 80):
                reasons.append(atom["id"] + "：终测数值标准低于目标")
            if sum(t.get("item_count", 1) for t in outcome["tasks"]) < criteria.get("min_items", 5):
                reasons.append(atom["id"] + "：终测客观证据数量不足")
        elif criteria.get("kind") == "performance":
            if not set(criteria.get("required_dimensions", [])) <= set(declared.get("required_dimensions", [])) or declared.get("min_dimension_score", -1) < criteria.get("min_dimension_score", 3):
                reasons.append(atom["id"] + "：终测未保留全部表现维度和门槛")
        else:
            reasons.append(atom["id"] + "：目标评分标准类型无效")
    report = score_attempt(plan, current)
    if not report["all_target_criteria_met"]:
        reasons.append("本轮尚未在全部目标任务上满足分数、必要检查与实际作答条件")
    if current["previously_exposed_task_ids"]:
        reasons.append("终测包含在本档案其他轮次已经接触的冻结材料")
    eligible = not reasons
    return {**result, "record": current, "source": source, "status": "current_goal_final" if eligible else "current_final_not_eligible",
            "eligible": eligible, "reasons": reasons}


def assessment_evidence(state, assessment_id):
    """Return the exact effective assessment snapshot for an attributed review."""
    errors = validate_state(state)
    if errors:
        raise ValueError("; ".join(errors))
    attempts, _ = _reviewed_attempts(state)
    groups = _group_attempts([a for a in attempts if a["assessment_id"] == assessment_id])
    if not groups:
        raise ValueError("unknown goal assessment run")
    current = groups[0]
    plan = next(p for p in state["goal_assessment_plans"] if p["id"] == current["plan_id"])
    current = _apply_exposure(state, plan, current)
    return {"plan": copy.deepcopy(plan), "assessment": current,
            "source_assessment_sha256": response_digest(current)}


def _outcome_source(state, plan, current, outcome):
    ids = {t["id"] for t in outcome["tasks"]}
    rows = [r for r in current["responses"] if r["task_id"] in ids]
    blocks = [{"id": a["id"], "occurred_at": a["occurred_at"],
               "task_ids": sorted(r["task_id"] for r in a["responses"] if r["task_id"] in ids)}
              for a in state["goal_assessment_attempts"]
              if a["assessment_id"] == current["assessment_id"] and any(r["task_id"] in ids for r in a["responses"])]
    value = {"plan_id": plan["id"], "plan_sha256": plan["definition_sha256"], "outcome_id": outcome["id"],
             "assessment_id": current["assessment_id"], "responses": sorted(rows, key=lambda r: r["task_id"]),
             "blocks": sorted(blocks, key=lambda b: b["id"])}
    return value, response_digest(value)


def observation_source_valid(state, observation):
    """Existing observations remain unchanged; derived ones need current evidence."""
    source = observation.get("goal_assessment_source")
    if source is None:
        return True
    if not isinstance(source, dict):
        return False
    try:
        evidence = assessment_evidence(state, source.get("assessment_id"))
        plan, current = evidence["plan"], evidence["assessment"]
        if plan["goal_id"] != observation.get("goal_id") or plan["learner_id"] != state.get("learner_id"):
            return False
        outcome = next(o for o in plan["outcomes"] if o["id"] == observation.get("atom_id"))
        value, current_digest = _outcome_source(state, plan, current, outcome)
        if source.get("outcome_source_sha256") != current_digest or source.get("plan_sha256") != plan["definition_sha256"]:
            return False
        # A matching source hash is not permission to alter its derived grade.
        rows = value["responses"]
        if not rows or not all(r["valid"] is True for r in rows):
            return False
        goal = next(g for g in state["goal_versions"] if g["id"] == plan["goal_id"])
        atom = next(a for a in goal["atoms"] if a["id"] == outcome["id"])
        review = source.get("review", {})
        selected = next(o for o in review.get("outcomes", []) if o.get("outcome_id") == outcome["id"])
        if review.get("review_status") not in REVIEWED or any(review.get(k) is not True for k in ("scope_matches", "conditions_match", "criteria_match")):
            return False
        fingerprint = response_digest({"forms": sorted({t["form_sha256"] for t in outcome["tasks"]}),
                                       "task_ids": sorted(t["id"] for t in outcome["tasks"])})
        expected_time = max(value["blocks"], key=lambda b: _time(b["occurred_at"]))["occurred_at"]
        if (observation.get("task_fingerprint") != fingerprint or observation.get("form_id") != plan["id"]
                or observation.get("occurred_at") != expected_time or observation.get("context_id") != selected.get("context_id")
                or observation.get("context_description") != selected.get("context_description")
                or observation.get("review_status") != review.get("review_status")
                or observation.get("evidence_ref") != review.get("evidence_ref")
                or observation.get("rationale") != review.get("rationale")
                or observation.get("rater", {}).get("id") != review.get("reviewer")
                or any(observation.get(k) is not True for k in ("valid", "independent", "unseen"))):
            return False
        for check in atom["criteria"]["required_checks"]:
            actual = [r["checks"].get(check, r["conditions"].get(check)) for r in rows]
            if any(type(v) is not bool for v in actual) or observation.get("checks", {}).get(check) is not all(actual):
                return False
        if atom["criteria"]["kind"] == "objective":
            if any(type(r.get("correct")) is not int or type(r.get("total")) is not int for r in rows):
                return False
            if observation.get("correct") != sum(r["correct"] for r in rows) or observation.get("total") != sum(r["total"] for r in rows):
                return False
        else:
            for dimension in atom["criteria"]["required_dimensions"]:
                if observation.get("dimensions", {}).get(dimension) != min(r["dimensions"][dimension] for r in rows):
                    return False
        if outcome["domain"] == "speaking" and observation.get("audio_observed") is not True:
            return False
        if outcome["domain"] == "listening" and (observation.get("audio_delivered") is not True or observation.get("transcript_exposed") is not False):
            return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError, StopIteration):
        return False


def observation_candidates(state, assessment_id, review_spec):
    """Create explicitly reviewed native observations from actual target evidence.

    Objective conversion requires item-unit counts already present in the
    responses. Performance dimensions use the minimum across the actual tasks,
    so a weak dimension cannot disappear through averaging. No files are written.
    """
    evidence = assessment_evidence(state, assessment_id)
    plan, current = evidence["plan"], evidence["assessment"]
    goal = next((g for g in state.get("goal_versions", []) if g.get("id") == plan["goal_id"]), None)
    if goal is None or plan.get("goal_definition_sha256") != goal.get("definition_sha256"):
        raise ValueError("observation candidates require the exact established goal definition")
    expected_goal = response_digest({k: v for k, v in goal.items() if k != "definition_sha256"})
    if goal.get("definition_sha256") != expected_goal:
        raise ValueError("goal definition was altered")
    if not isinstance(review_spec, dict) or any(not _text(review_spec.get(k)) for k in ("id", "reviewer", "evidence_ref", "rationale")):
        raise ValueError("observation conversion requires an attributed review with evidence and rationale")
    if review_spec.get("source_assessment_sha256") != evidence["source_assessment_sha256"]:
        raise ValueError("observation review must bind this exact effective assessment snapshot")
    if review_spec.get("review_status") not in REVIEWED or any(review_spec.get(k) is not True for k in ("scope_matches", "conditions_match", "criteria_match")):
        raise ValueError("observation conversion needs a completed scope, conditions and criteria review")
    if _time(review_spec.get("reviewed_at")) < _time(current["occurred_at"]):
        raise ValueError("observation review predates its actual assessment evidence")
    selections = review_spec.get("outcomes")
    if not isinstance(selections, list) or not selections or any(not isinstance(o, dict) for o in selections):
        raise ValueError("observation review must identify outcomes and actual contexts")
    seen = set()
    for selection in selections:
        oid = selection.get("outcome_id")
        if not _text(oid) or oid in seen or not _text(selection.get("context_id")) or not _text(selection.get("context_description")):
            raise ValueError("observation outcomes need unique ids and explicit actual contexts")
        seen.add(oid)
    report = score_attempt(plan, current)
    results = {o["id"]: o for o in report["outcomes"]}
    atoms = {a["id"]: a for a in goal.get("atoms", [])}
    outcomes = {o["id"]: o for o in plan["outcomes"]}
    candidates = []
    for selection in selections:
        oid = selection["outcome_id"]
        if oid not in atoms or oid not in outcomes:
            raise ValueError("observation outcome is not mapped to a native goal atom: " + oid)
        atom, outcome, result = atoms[oid], outcomes[oid], results[oid]
        if atom.get("skill") != outcome["domain"] or result["criterion_gap"]["unmeasured_task_ids"] or result["criterion_gap"]["pending_checks"]:
            raise ValueError("observation requires complete compatible evidence for the selected outcome: " + oid)
        value, source_digest = _outcome_source(state, plan, current, outcome)
        rows = value["responses"]
        criteria = atom["criteria"]
        checks = {}
        for check in criteria["required_checks"]:
            actual = [r["checks"].get(check, r["conditions"].get(check)) for r in rows]
            if any(type(v) is not bool for v in actual):
                raise ValueError("observation lacks a required actual check: " + check)
            checks[check] = all(actual)
        if checks.get("within_allowed_conditions") is not True:
            raise ValueError("invalid testing conditions cannot be converted into a valid ability failure")
        occurred_at = max(value["blocks"], key=lambda b: _time(b["occurred_at"]))["occurred_at"]
        fingerprint = response_digest({"forms": sorted({t["form_sha256"] for t in outcome["tasks"]}),
                                       "task_ids": sorted(t["id"] for t in outcome["tasks"])})
        identity = "goal-evidence-" + response_digest({"review_id": review_spec["id"], "goal_id": goal["id"],
                                                       "assessment_id": assessment_id, "outcome_id": oid})[:24]
        observation = {"id": identity, "goal_id": goal["id"], "atom_id": oid, "occurred_at": occurred_at,
                       "valid": True, "independent": True, "unseen": True, "form_id": plan["id"],
                       "task_fingerprint": fingerprint, "context_id": selection["context_id"],
                       "context_description": selection["context_description"], "evidence_ref": review_spec["evidence_ref"],
                       "review_status": review_spec["review_status"], "rater": {"id": review_spec["reviewer"], "method": "reviewed_goal_assessment_adapter"},
                       "rationale": review_spec["rationale"], "checks": checks,
                       "goal_assessment_source": {"assessment_id": assessment_id, "plan_id": plan["id"],
                                                   "plan_sha256": plan["definition_sha256"], "outcome_source_sha256": source_digest,
                                                   "source_attempt_ids": [b["id"] for b in value["blocks"]],
                                                   "evidence_refs": [r["evidence_ref"] for r in rows], "review": copy.deepcopy(review_spec)}}
        if criteria["kind"] == "objective":
            tasks = {t["id"]: t for t in outcome["tasks"]}
            if outcome["success_criteria"]["minimum_percent"] < criteria.get("min_percent", 80):
                raise ValueError("objective assessment standard is weaker than the frozen goal")
            for row in rows:
                task = tasks[row["task_id"]]
                if (task.get("scoring_unit") != "items" or type(row.get("correct")) is not int or type(row.get("total")) is not int
                        or row["total"] != task.get("item_count") or task["max_score"] != row["total"] or row["score"] != row["correct"]):
                    raise ValueError("objective observations need actual item-unit correct/total counts; rubric points cannot become item counts")
            observation.update(correct=sum(r["correct"] for r in rows), total=sum(r["total"] for r in rows))
            if observation["total"] < criteria.get("min_items", 5):
                raise ValueError("objective observation has too few actual items")
        elif criteria["kind"] == "performance":
            required = criteria["required_dimensions"]
            declared = outcome["success_criteria"]
            if not set(required) <= set(declared.get("required_dimensions", [])) or declared.get("min_dimension_score", -1) < criteria.get("min_dimension_score", 3):
                raise ValueError("performance assessment does not preserve the frozen dimensions and standard")
            if any(not isinstance(r.get("dimensions"), dict) or any(not _number(r["dimensions"].get(d), 0, 4) for d in required) for r in rows):
                raise ValueError("performance observations need each actual required rubric dimension")
            observation["dimensions"] = {d: min(r["dimensions"][d] for r in rows) for d in required}
            observation["dimension_aggregation"] = "minimum_across_observed_tasks"
        else:
            raise ValueError("unknown native goal criterion kind")
        if outcome["domain"] == "listening":
            observation.update(audio_delivered=True, transcript_exposed=False)
        if outcome["domain"] == "speaking":
            observation["audio_observed"] = True
        candidates.append(observation)
    return {"assessment_id": assessment_id, "goal_id": goal["id"], "observations": candidates,
            "source_assessment_sha256": evidence["source_assessment_sha256"], "archive_written": False,
            "requires_archive_restore_and_readback": True,
            "mastery_rule": "Native goal criteria, distinct material/context and retention intervals remain in force"}


def _read(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite JSON value: " + value)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate-plan", "seal-plan"):
        command = sub.add_parser(name)
        command.add_argument("--plan", required=True)
    command = sub.add_parser("score")
    command.add_argument("--plan", required=True)
    command.add_argument("--attempt", required=True)
    command = sub.add_parser("report")
    command.add_argument("--state", required=True)
    command.add_argument("--goal-id")
    command = sub.add_parser("effective-response")
    command.add_argument("--state", required=True)
    command.add_argument("--attempt-id", required=True)
    command.add_argument("--task-id", required=True)
    command = sub.add_parser("assessment-evidence")
    command.add_argument("--state", required=True)
    command.add_argument("--assessment-id", required=True)
    command = sub.add_parser("observation-candidates")
    command.add_argument("--state", required=True)
    command.add_argument("--assessment-id", required=True)
    command.add_argument("--review", required=True)
    args = parser.parse_args()
    try:
        if args.command == "validate-plan":
            errors = validate_plan(_read(args.plan))
            result = {"valid": not errors, "errors": errors}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1 if errors else 0
        if args.command == "seal-plan":
            result = seal_plan(_read(args.plan))
        elif args.command == "score":
            result = score_attempt(_read(args.plan), _read(args.attempt))
        elif args.command == "assessment-evidence":
            result = assessment_evidence(_read(args.state), args.assessment_id)
        elif args.command == "observation-candidates":
            result = observation_candidates(_read(args.state), args.assessment_id, _read(args.review))
        elif args.command == "effective-response":
            result = effective_response(_read(args.state), args.attempt_id, args.task_id)
        else:
            result = report_for_state(_read(args.state), args.goal_id)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as error:
        print("goal assessment: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

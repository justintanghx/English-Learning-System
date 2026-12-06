#!/usr/bin/env python3
"""Evidence-led teaching changes and session forecasts, without learning credit.

These deterministic bookkeeping rules support a teacher's diagnosis; they do not
infer a learner's level, authorise themselves, teach content, or write to Drive.
All mutations are immutable checkpoint_delta events for the existing archive.
"""
import argparse
import copy
import hashlib
import json
import math
import re
from datetime import datetime

import curriculum_runtime as curriculum

POLICY_ACTIONS = {"scaffold", "targeted_practice", "reorder_future", "reschedule", "recheck"}
ACTIONS = POLICY_ACTIONS | {"escalate", "continue"}
TRIGGERS = {"learner_difficulty", "performance_gap", "time_preference", "follow_up"}
HISTORIES = ("adaptation_policies", "adaptation_events", "planning_forecasts")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def text(value):
    return isinstance(value, str) and bool(value.strip())


def identity(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", value) is not None


def sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp requires a timezone")
    return result


def number(value, low=0, high=1e7):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def refs(value, empty=False):
    return (isinstance(value, list) and (empty or bool(value)) and
            all(text(x) for x in value) and len(set(value)) == len(value))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _active(state):
    errors = curriculum.validate_state(state)
    require(not errors, "; ".join(errors))
    plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
    plan = plans.get(state.get("active_curriculum_id"))
    require(plan is not None and plan["goal_id"] == state.get("active_goal_id"),
            "Finish the required diagnosis and accept a complete curriculum before adapting lessons")
    goal = next(g for g in state["goal_versions"] if g["id"] == plan["goal_id"])
    return goal, plan


def _binding(state, spec, plan=True):
    goal, current = _active(state)
    require(identity(spec.get("id")), "A stable record id is required")
    at = instant(spec.get("occurred_at"))
    require(at >= instant(current["frozen_at"]), "Record predates the active curriculum")
    binding = {"schema_version": "1.0", "id": spec["id"], "learner_id": state["learner_id"],
               "goal_id": goal["id"], "occurred_at": spec["occurred_at"]}
    if plan:
        binding["plan_id"] = current["id"]
    return binding


def progress_digest(state, plan_id):
    """Time passing or a cosmetic profile change does not invent new progress."""
    plan = next(p for p in state.get("curriculum_plans", []) if p["id"] == plan_id)
    return digest({"plan_sha256": plan["definition_sha256"],
                   "lesson_events": state.get("lesson_events", []),
                   "readiness_events": state.get("readiness_events", [])})


def _current_progress_time(state, at):
    latest = [instant(e["occurred_at"]) for field in ("lesson_events", "readiness_events")
              for e in state.get(field, [])]
    require(not latest or instant(at) >= max(latest),
            "Forecast time predates already saved progress; use the current checkpoint and a current planning time")


def _policy_check(row, goals, learner):
    require(row.get("learner_id") == learner and row.get("goal_id") in goals, "Policy learner/goal binding differs")
    require(row.get("goal_definition_sha256") == goals[row["goal_id"]].get("definition_sha256"),
            "Policy goal seal differs")
    require(text(row.get("acceptance_ref")), "Policy needs actual learner acceptance evidence")
    require(instant(row.get("accepted_at")) <= instant(row.get("occurred_at")), "Policy acceptance is in the future")
    require(refs(row.get("allowed_actions")) and set(row["allowed_actions"]) <= POLICY_ACTIONS,
            "Policy actions are missing or unsupported")
    require(number(row.get("max_added_minutes")), "Policy added-minute limit must be finite and nonnegative")


def _event_check(row, goals, plans, policies, events, forecasts, learner):
    plan = plans.get(row.get("plan_id"))
    require(plan is not None and row.get("goal_id") == plan["goal_id"] and row.get("learner_id") == learner,
            "Adaptation event learner/goal/plan binding differs")
    at = instant(row.get("occurred_at"))
    require(at >= instant(plan["frozen_at"]), "Adaptation event predates its plan")
    successor = next((p for p in plans.values() if p.get("supersedes_plan_id") == plan["id"]), None)
    require(successor is None or at <= instant(successor["frozen_at"]), "Adaptation event postdates its source plan's active period")
    require(row.get("kind") in {"decision", "revision", "follow_up", "schedule"} and row.get("action") in ACTIONS,
            "Unsupported adaptation event kind/action")
    lesson_ids = {l["id"] for l in plan["lessons"]}
    require(refs(row.get("lesson_ids"), empty=True) and set(row["lesson_ids"]) <= lesson_ids,
            "Adaptation references unknown lessons")
    require(text(row.get("reason")) and text(row.get("review_after_ref")), "Adaptation needs a reason and follow-up checkpoint")
    trigger = row.get("trigger", {})
    require(isinstance(trigger, dict) and trigger.get("kind") in TRIGGERS and text(trigger.get("detail")) and
            refs(trigger.get("evidence_refs")), "Adaptation needs observed trigger evidence")
    auth = row.get("authorization", {})
    require(isinstance(auth, dict) and auth.get("kind") in {"learner_request", "policy", "proposal"} and text(auth.get("ref")),
            "Adaptation authorization is missing")
    if auth["kind"] == "policy":
        policy = policies.get(row.get("policy_id"))
        require(policy is not None and policy["goal_id"] == row["goal_id"] and
                instant(policy["occurred_at"]) <= at and auth["ref"] == policy["acceptance_ref"],
                "Adaptation policy binding/acceptance differs")
        require(row["action"] in policy["allowed_actions"] or row["kind"] == "follow_up", "Action exceeds the accepted policy")
        applicable = [p for p in policies.values() if p["goal_id"] == row["goal_id"] and instant(p["occurred_at"]) <= at]
        require(not applicable or applicable[-1]["id"] == policy["id"], "An obsolete policy cannot authorize new work")
    if row["kind"] == "revision":
        target = plans.get(row.get("target_plan_id"))
        require(auth["kind"] != "proposal", "A proposed change cannot activate a curriculum")
        require(target is not None and target.get("supersedes_plan_id") == plan["id"] and
                target["goal_id"] == plan["goal_id"], "Revision must name the immediately succeeding plan for the same goal")
        require(target.get("change", {}).get("approval_ref") == auth["ref"], "Revision approval does not match its recorded authority")
        require(at <= instant(target["frozen_at"]), "Revision decision cannot postdate the revised plan")
        require(number(row.get("added_minutes")), "Revision needs a nonnegative additional-minute amount")
        difference = max(0, sum(l["budget"]["likely_minutes"] for l in target["lessons"]) -
                         sum(l["budget"]["likely_minutes"] for l in plan["lessons"]))
        require(abs(row["added_minutes"] - difference) < 0.001, "Revision added-minute amount differs from the actual plans")
    if row["kind"] == "follow_up":
        prior = events.get(row.get("follow_up_of"))
        require(prior is not None and prior["id"] != row["id"] and prior["goal_id"] == row["goal_id"] and
                instant(prior["occurred_at"]) <= at, "Follow-up needs an earlier intervention for the same goal")
        require(row.get("outcome") in {"resolved", "still_needs_support", "inconclusive"}, "Follow-up outcome is missing")
    if row["kind"] == "schedule":
        forecast = forecasts.get(row.get("forecast_id"))
        require(forecast is not None and forecast["plan_id"] == plan["id"] and auth["kind"] == "learner_request" and
                auth["ref"] == forecast["request_ref"], "Schedule needs its forecast and explicit preference evidence")


def _forecast_source(state, row):
    """Recover the append-only progress prefix that the forecast actually read.

    Later learning must mark a snapshot stale, not silently change the work it
    originally scheduled. Counts bind new snapshots without copying responses;
    older snapshots can recover the same prefix from time and archive history.
    The existing progress digest authenticates either reconstruction.
    """
    fields = ("lesson_events", "readiness_events")
    later_ids = {field: set() for field in fields}
    for record in state.get("event_history", []):
        event = record.get("event", {}) if isinstance(record, dict) else {}
        if event.get("kind") != "checkpoint_delta":
            continue
        appends = event.get("append", {})
        for saved in appends.get("planning_forecasts", []):
            if saved.get("id") == row["id"]:
                require(saved == row, "Forecast differs from its archived delta")
                require(event.get("base_revision") == row["base_revision"] and
                        event.get("base_checkpoint_sha256") == row["base_checkpoint_sha256"],
                        "Forecast source differs from its archived checkpoint binding")
        # A later checkpoint can legitimately contain a backdated observation.
        # An event from the forecast's own base revision cannot justify omitting
        # evidence already present in that source checkpoint.
        if type(event.get("base_revision")) is int and event["base_revision"] > row["base_revision"]:
            for field in fields:
                later_ids[field].update(item["id"] for item in appends.get(field, []))
    counts = row.get("progress_counts")
    if counts is not None:
        require(isinstance(counts, dict) and set(counts) == set(fields) and
                all(type(counts[field]) is int and 0 <= counts[field] <= len(state.get(field, [])) for field in fields),
                "Forecast progress prefix counts are invalid")
    source = copy.deepcopy(state)
    for field in fields:
        records = state.get(field, [])
        def later(record):
            return (instant(record["occurred_at"]) > instant(row["occurred_at"]) or
                    record["id"] in later_ids[field])
        count = (counts[field] if counts is not None else
                 next((i for i, record in enumerate(records) if later(record)), len(records)))
        require(all(later(record) for record in records[count:]),
                "Forecast omits progress already available at its source checkpoint")
        source[field] = copy.deepcopy(records[:count])
    require(progress_digest(source, row["plan_id"]) == row["progress_sha256"],
            "Forecast historical progress binding differs")
    _current_progress_time(source, row["occurred_at"])
    return source


def _forecast_work(course, cap):
    """Describe all eligible activity work and every explicit blocking reason."""
    support_sources = {lesson["id"] for lesson in course["lessons"]
                       if lesson.get("readiness_status") == "needs_support"}
    dependent, excluded, eligible = set(), set(), {}
    for lesson in course["lessons"]:
        if any(dep in dependent or dep in support_sources for dep in lesson["prerequisite_lesson_ids"]):
            dependent.add(lesson["id"])
        remaining = [activity for activity in lesson["activities"]
                     if activity["id"] in lesson["remaining_activity_ids"]]
        if lesson["status"] == "completed" and not remaining:
            continue
        formal = lesson["assessment"]["kind"] != "practice"
        if (lesson["id"] in dependent or not remaining or
                (formal and sum(activity["minutes"] for activity in remaining) > cap + 0.001)):
            excluded.add(lesson["id"])
            continue
        for activity in remaining:
            splittable = not formal and activity.get("splittable", activity["kind"] in {"input", "practice", "review"}) is True
            if activity["minutes"] > cap and not splittable:
                excluded.add(lesson["id"])
                continue
            eligible[(lesson["id"], activity["id"])] = {
                "minutes": activity["minutes"], "splittable": splittable,
                "conditional": lesson["availability"] != "ready"}
    complete = course["remaining_lessons"] == 0 and not any(l["remaining_activity_ids"] for l in course["lessons"])
    status = ("complete" if complete else "blocked" if excluded else
              "conditional" if any(work["conditional"] for work in eligible.values()) else "ready")
    return eligible, excluded, status


def _forecast_check(row, plans, learner, revision, state):
    plan = plans.get(row.get("plan_id"))
    require(plan is not None and row.get("learner_id") == learner and row.get("goal_id") == plan["goal_id"] and
            row.get("plan_definition_sha256") == plan["definition_sha256"], "Forecast learner/goal/plan seal differs")
    require(instant(row.get("occurred_at")) >= instant(plan["frozen_at"]), "Forecast predates its plan")
    successor = next((p for p in plans.values() if p.get("supersedes_plan_id") == plan["id"]), None)
    require(successor is None or instant(row["occurred_at"]) <= instant(successor["frozen_at"]),
            "Forecast postdates its source plan's active period")
    require(type(row.get("base_revision")) is int and 0 <= row["base_revision"] <= revision and
            sha(row.get("base_checkpoint_sha256")) and sha(row.get("progress_sha256")), "Forecast source binding is invalid")
    require(text(row.get("request_ref")), "Forecast needs actual preference/request evidence")
    constraints = row.get("constraints", {})
    require(isinstance(constraints, dict) and number(constraints.get("session_minutes"), 5, 240) and
            number(constraints.get("weekly_minutes"), constraints["session_minutes"], 10080), "Invalid time constraints")
    require(row.get("status") in {"ready", "conditional", "complete", "blocked"}, "Invalid forecast status")
    lessons = {l["id"]: l for l in plan["lessons"]}
    require(refs(row.get("excluded_lesson_ids"), empty=True) and set(row["excluded_lesson_ids"]) <= lessons.keys(),
            "Forecast excludes an unknown lesson")
    source = _forecast_source(state, row)
    course = curriculum.curriculum_metrics(source, plan_id=plan["id"], at=row["occurred_at"])
    eligible, excluded, expected_status = _forecast_work(course, constraints["session_minutes"])
    require(set(row["excluded_lesson_ids"]) == excluded,
            "Forecast blocked lessons differ from its unfinished work and time constraints")
    require(row["status"] == expected_status,
            "Forecast status differs from its remaining lessons and blocking conditions")
    sessions = row.get("sessions")
    require(isinstance(sessions, list) and all(isinstance(s, dict) for s in sessions), "Forecast sessions must be an array")
    ids, parts, formal_sessions, total = set(), {}, {}, 0
    for ordinal, session in enumerate(sessions, 1):
        require(identity(session.get("id")) and session["id"] not in ids and session.get("ordinal") == ordinal,
                "Forecast session IDs/order are invalid")
        ids.add(session["id"])
        require(number(session.get("minutes"), 0.001, constraints["session_minutes"]) and
                isinstance(session.get("blocks"), list) and session["blocks"], "Forecast session exceeds its time cap or has no work")
        subtotal = 0
        for block in session["blocks"]:
            lesson = lessons.get(block.get("lesson_id")) if isinstance(block, dict) else None
            activity = next((a for a in lesson["activities"] if a["id"] == block.get("activity_id")), None) if lesson else None
            require(activity is not None and number(block.get("minutes"), 0.001) and type(block.get("conditional")) is bool,
                    "Forecast block activity/time/condition is invalid")
            key = (lesson["id"], activity["id"])
            require(key in eligible, "Forecast includes completed or blocked activity work")
            require(block["conditional"] == eligible[key]["conditional"],
                    "Forecast cannot bypass a prerequisite or date condition")
            require(eligible[key]["splittable"] or block.get("part") == 1,
                    "This activity cannot be segmented across forecast blocks or sessions")
            if lesson["assessment"]["kind"] != "practice":
                require(block.get("part") == 1, "Formal assessment activities cannot be segmented")
                formal_sessions.setdefault(lesson["id"], set()).add(session["id"])
                require(len(formal_sessions[lesson["id"]]) == 1, "Formal assessment conditions cannot be split across forecast sessions")
            prior_part, prior_minutes = parts.get(key, (0, 0))
            require(type(block.get("part")) is int and block["part"] == prior_part + 1, "Forecast activity parts are not consecutive")
            require(prior_minutes + block["minutes"] <= activity["minutes"] + 0.001, "Forecast duplicates activity workload")
            parts[key] = (block["part"], prior_minutes + block["minutes"])
            subtotal += block["minutes"]
        require(abs(subtotal - session["minutes"]) < 0.001, "Forecast session minutes differ from its blocks")
        total += subtotal
    require(set(parts) == set(eligible), "Forecast does not cover every eligible unfinished activity")
    for (lid, aid), (_, allocated) in parts.items():
        activity = next(a for a in lessons[lid]["activities"] if a["id"] == aid)
        require(abs(allocated - activity["minutes"]) < 0.001, "Forecast silently drops part of an unfinished activity")
    remaining = row.get("remaining_minutes", {})
    require(isinstance(remaining, dict) and all(number(remaining.get(k)) for k in ("min_minutes", "likely_minutes", "max_minutes")) and
            remaining["min_minutes"] <= remaining["likely_minutes"] <= remaining["max_minutes"], "Forecast remaining range is invalid")
    require(all(abs(remaining[key] - course["remaining_minutes"][key]) < 0.001 for key in course["remaining_minutes"]),
            "Forecast remaining minutes differ from its unfinished evidenced activities")
    require(number(row.get("scheduled_minutes")) and abs(total - row["scheduled_minutes"]) < 0.001 and
            total <= remaining["likely_minutes"] + 0.01, "Forecast scheduled workload differs")
    weeks = row.get("nominal_weeks", {})
    require(isinstance(weeks, dict), "Forecast nominal weeks missing")
    for key, budget_key in (("min", "min_minutes"), ("likely", "likely_minutes"), ("max", "max_minutes")):
        require(number(weeks.get(key)) and abs(weeks[key] - remaining[budget_key] / constraints["weekly_minutes"]) < 0.002,
                "Forecast weeks must derive from remaining workload, not time already spent")


def _revision_safety(state, previous, proposed, row):
    mapped = proposed.get("change", {}).get("lesson_mapping", {})
    new_lessons = {l["id"]: l for l in proposed["lessons"]}
    old_lessons = {l["id"]: l for l in previous["lessons"]}
    progress = curriculum.curriculum_metrics(state, plan_id=previous["id"], at=proposed["frozen_at"])
    for old_progress in progress["lessons"]:
        old = old_lessons[old_progress["id"]]
        new = new_lessons.get(mapped.get(old["id"]))
        if old_progress["status"] == "completed":
            require(new is not None and curriculum._lesson_signature(old) == curriculum._lesson_signature(new),
                    "A future-route revision cannot remove or replace an already completed lesson")
        for aid in old_progress["completed_activity_ids"]:
            old_activity = next(a for a in old["activities"] if a["id"] == aid)
            new_activity = next((a for a in new["activities"] if a["id"] == aid), None) if new else None
            require(new_activity is not None and curriculum._activity_signature(old_activity, old) == curriculum._activity_signature(new_activity, new),
                    "A future-route revision cannot erase or re-label a completed activity")
        if row["authorization"]["kind"] == "policy":
            require(new is not None, "Removing a logical lesson needs explicit learner acceptance")
            if row["action"] in {"reschedule", "reorder_future"}:
                require(curriculum._lesson_signature(old) == curriculum._lesson_signature(new),
                        "A scheduling policy cannot change lesson content or evidence standards")
            else:
                for field in ("outcome", "atom_ids", "language_targets", "assessment", "release_condition"):
                    require(old.get(field) == new.get(field), "A support policy cannot change the lesson's intended outcome or assessment")
                old_completion = {k: v for k, v in old["completion"].items() if k != "required_activity_ids"}
                new_completion = {k: v for k, v in new["completion"].items() if k != "required_activity_ids"}
                require(old_completion == new_completion and
                        set(old["completion"]["required_activity_ids"]) <= set(new["completion"]["required_activity_ids"]),
                        "A support policy cannot silently weaken completion requirements")
                new_activities = {a["id"]: a for a in new["activities"]}
                for activity in old["activities"]:
                    target = new_activities.get(activity["id"])
                    if activity.get("required") or activity.get("evidence_required"):
                        require(target is not None and target.get("kind") == activity.get("kind") and
                                (not activity.get("required") or target.get("required") is True) and
                                (not activity.get("evidence_required") or target.get("evidence_required") is True),
                                "A support policy cannot weaken activity evidence, required participation or task type")
    if row["authorization"]["kind"] == "policy" and row["action"] in {"reschedule", "reorder_future"}:
        require(len(new_lessons) == len(old_lessons), "A scheduling policy cannot add or remove logical lessons")


def validate_state(state):
    errors, indices = [], {}
    try:
        goals = {g["id"]: g for g in state.get("goal_versions", [])}
        plans = {p["id"]: p for p in state.get("curriculum_plans", [])}
        for field in HISTORIES:
            rows = state.get(field, [])
            require(isinstance(rows, list), field + " must be an array")
            require(all(isinstance(r, dict) and identity(r.get("id")) for r in rows), field + " requires stable IDs")
            require(len({r["id"] for r in rows}) == len(rows), field + " contains duplicate IDs")
            indices[field] = {r["id"]: r for r in rows}
        policies, events, forecasts = (indices[f] for f in HISTORIES)
        last_policy = {}
        for row in policies.values():
            _policy_check(row, goals, state.get("learner_id"))
            at = instant(row["occurred_at"])
            require(row["goal_id"] not in last_policy or at >= last_policy[row["goal_id"]], "Policy history time regresses")
            last_policy[row["goal_id"]] = at
        for row in events.values():
            _event_check(row, goals, plans, policies, events, forecasts, state.get("learner_id"))
            if row["kind"] == "revision":
                _revision_safety(state, plans[row["plan_id"]], plans[row["target_plan_id"]], row)
        for policy in policies.values():
            used = sum(e.get("added_minutes", 0) for e in events.values()
                       if e.get("policy_id") == policy["id"] and e.get("kind") == "revision" and e["authorization"]["kind"] == "policy")
            require(used <= policy["max_added_minutes"] + 0.001, "Cumulative added teaching time exceeds the accepted policy")
        prior_revisions, prior_forecast_times = {}, {}
        for row in forecasts.values():
            _forecast_check(row, plans, state.get("learner_id"), state.get("revision", -1), state)
            if row["progress_sha256"] == progress_digest(state, row["plan_id"]):
                _current_progress_time(state, row["occurred_at"])
            require(row["base_revision"] >= prior_revisions.get(row["plan_id"], -1), "Forecast base revisions regress")
            prior_revisions[row["plan_id"]] = row["base_revision"]
            require(row["goal_id"] not in prior_forecast_times or instant(row["occurred_at"]) >= prior_forecast_times[row["goal_id"]],
                    "Forecast time regresses behind a newer saved time preference")
            prior_forecast_times[row["goal_id"]] = instant(row["occurred_at"])
        applicable = [f for f in forecasts.values() if f["goal_id"] == state.get("active_goal_id") and f["plan_id"] == state.get("active_curriculum_id")]
        expected = applicable[-1]["id"] if applicable else None
        require(state.get("active_forecast_id") == expected, "Current forecast pointer is stale or references another curriculum")
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as error:
        errors.append("Adaptive teaching: " + str(error))
    return errors


def _delta(state, base_sha256, record_id, at, appends, changes=None):
    require(sha(base_sha256), "The source checkpoint raw SHA-256 is required")
    event = {"event_id": "adaptive-event-" + record_id, "learner_id": state["learner_id"],
             "protocol_version": state["protocol_version"], "kind": "checkpoint_delta", "occurred_at": at,
             "base_revision": state["revision"], "base_checkpoint_sha256": base_sha256,
             "append": copy.deepcopy(appends), "set_fields": copy.deepcopy(changes or {})}
    candidate = copy.deepcopy(state)
    for field, rows in appends.items():
        candidate.setdefault(field, []).extend(copy.deepcopy(rows))
    for field, change in (changes or {}).items():
        require(candidate.get(field) == change["before"], "Stale current-field change")
        candidate[field] = copy.deepcopy(change["after"])
    errors = curriculum.validate_state(candidate) + validate_state(candidate)
    require(not errors, "; ".join(errors))
    return event


def policy(state, spec, base_sha256):
    goal, _ = _active(state)
    row = {**_binding(state, spec, plan=False), "goal_definition_sha256": goal["definition_sha256"]}
    for key in ("accepted_at", "acceptance_ref", "allowed_actions", "max_added_minutes"):
        row[key] = copy.deepcopy(spec.get(key))
    return _delta(state, base_sha256, row["id"], row["occurred_at"], {"adaptation_policies": [row]})


def decision_record(state, spec, kind="decision"):
    row = {**_binding(state, spec), "kind": kind}
    for key in ("trigger", "lesson_ids", "reason", "review_after_ref", "authorization"):
        row[key] = copy.deepcopy(spec.get(key))
    require(isinstance(row["trigger"], dict) and isinstance(row["authorization"], dict),
            "Trigger and authorization must be structured objects")
    if "policy_id" in spec:
        row["policy_id"] = spec["policy_id"]
    suggested = {"learner_difficulty": "scaffold", "performance_gap": "targeted_practice",
                 "time_preference": "reschedule", "follow_up": "recheck"}
    row["action"] = spec.get("action", suggested.get((row.get("trigger") or {}).get("kind"), "escalate"))
    return row


def decide(state, spec, base_sha256):
    row = decision_record(state, spec)
    return _delta(state, base_sha256, row["id"], row["occurred_at"], {"adaptation_events": [row]})


def revise(state, proposed, spec, base_sha256):
    """Apply a reviewed route change; never mutate the frozen goal or past work."""
    _, previous = _active(state)
    require(proposed.get("supersedes_plan_id") == previous["id"] and proposed.get("goal_id") == previous["goal_id"],
            "Revision must extend the active plan for the same goal")
    require(proposed.get("goal_definition_sha256") == previous["goal_definition_sha256"], "A teaching revision cannot change the goal standard")
    row = decision_record(state, spec, "revision")
    row["target_plan_id"] = proposed["id"]
    row["added_minutes"] = round(max(0, sum(l["budget"]["likely_minutes"] for l in proposed["lessons"]) -
                                    sum(l["budget"]["likely_minutes"] for l in previous["lessons"])), 3)
    _revision_safety(state, previous, proposed, row)
    changes = {"active_curriculum_id": {"before": previous["id"], "after": proposed["id"]},
               "active_forecast_id": {"before": state.get("active_forecast_id"), "after": None}}
    return _delta(state, base_sha256, row["id"], row["occurred_at"],
                  {"curriculum_plans": [proposed], "adaptation_events": [row]}, changes)


def schedule(state, spec, base_sha256):
    _, plan = _active(state)
    _current_progress_time(state, spec.get("occurred_at"))
    row = {**_binding(state, spec), "plan_definition_sha256": plan["definition_sha256"],
           "base_revision": state["revision"], "base_checkpoint_sha256": base_sha256,
           "progress_sha256": progress_digest(state, plan["id"]), "request_ref": spec.get("request_ref"),
           "progress_counts": {field: len(state.get(field, [])) for field in ("lesson_events", "readiness_events")},
           "constraints": {"session_minutes": spec.get("session_minutes"), "weekly_minutes": spec.get("weekly_minutes")}}
    cap, weekly = spec.get("session_minutes"), spec.get("weekly_minutes")
    require(number(cap, 5, 240) and number(weekly, cap, 10080), "Session time must be 5–240 minutes within the weekly budget")
    require(text(row["request_ref"]), "Record the learner's actual time preference before rescheduling")
    course = curriculum.curriculum_metrics(state, at=spec["occurred_at"])
    sessions, pending, excluded = [], [], []
    support_sources = {l["id"] for l in course["lessons"] if l.get("readiness_status") == "needs_support"}
    excluded_set = set()
    for lesson in course["lessons"]:
        if any(dep in excluded_set or dep in support_sources for dep in lesson["prerequisite_lesson_ids"]):
            excluded_set.add(lesson["id"])
    def flush():
        if pending:
            ordinal = len(sessions) + 1
            sessions.append({"id": row["id"] + "-s" + str(ordinal), "ordinal": ordinal,
                             "minutes": round(sum(b["minutes"] for b in pending), 3), "blocks": copy.deepcopy(pending)})
            pending.clear()
    for lesson in course["lessons"]:
        remaining_ids = lesson.get("remaining_activity_ids", [a["id"] for a in lesson["activities"] if a["id"] not in lesson["completed_activity_ids"]])
        if lesson["status"] == "completed" and not remaining_ids:
            continue
        if lesson["id"] in excluded_set or not remaining_ids:
            excluded.append(lesson["id"])
            continue
        conditional = lesson["availability"] != "ready"
        formal = lesson["assessment"]["kind"] != "practice"
        # Formal tasks keep their frozen administration conditions. A shorter
        # preference cannot silently divide a timed or independent assessment.
        remaining_activities = [a for a in lesson["activities"] if a["id"] in remaining_ids]
        if formal and sum(a["minutes"] for a in remaining_activities) > cap + 0.001:
            excluded.append(lesson["id"])
            continue
        # A future prerequisite/date is a conditional plan, not permission to teach it now.
        if conditional:
            flush()
        for activity in lesson["activities"]:
            if activity["id"] not in remaining_ids:
                continue
            amount, part = activity["minutes"], 1
            splittable = not formal and activity.get("splittable", activity["kind"] in {"input", "practice", "review"}) is True
            if amount > cap and not splittable:
                if lesson["id"] not in excluded:
                    excluded.append(lesson["id"])
                continue
            if not splittable and amount > cap - sum(b["minutes"] for b in pending) + 0.0001:
                flush()
            while amount > 0.0001:
                available = cap - sum(b["minutes"] for b in pending)
                if available < 0.0001:
                    flush()
                    available = cap
                chunk = round(min(amount, available), 3)
                pending.append({"lesson_id": lesson["id"], "activity_id": activity["id"],
                                "minutes": chunk, "part": part, "conditional": conditional})
                amount = round(amount - chunk, 3)
                part += 1
        # Preserve a clear lesson boundary; sessions are delivery chunks, not new lessons.
        flush()
    flush()
    row.update(sessions=sessions, excluded_lesson_ids=excluded,
               remaining_minutes=copy.deepcopy(course["remaining_minutes"]),
               scheduled_minutes=round(sum(s["minutes"] for s in sessions), 3))
    row["nominal_weeks"] = {key: round(row["remaining_minutes"][budget] / weekly, 3)
                            for key, budget in (("min", "min_minutes"), ("likely", "likely_minutes"), ("max", "max_minutes"))}
    complete = course["remaining_lessons"] == 0 and not any(l["remaining_activity_ids"] for l in course["lessons"])
    row["status"] = ("complete" if complete else "blocked" if excluded else
                     "conditional" if any(b["conditional"] for s in sessions for b in s["blocks"]) else "ready")
    pref = copy.deepcopy(state["profile"])
    pref.update(session_minutes=cap, weekly_minutes=weekly)
    event_spec = {"id": spec["id"] + "-decision", "occurred_at": spec["occurred_at"], "action": "reschedule", "lesson_ids": [],
                  "trigger": {"kind": "time_preference", "detail": "Apply the learner's recorded session and weekly time preferences",
                              "evidence_refs": [row["request_ref"]]},
                  "authorization": {"kind": "learner_request", "ref": row["request_ref"]},
                  "reason": "Repack unfinished activities; preserve curriculum IDs, goals, completed evidence and actual time",
                  "review_after_ref": "Review the forecast after the next saved lesson or new time preference"}
    event = decision_record(state, event_spec, "schedule")
    event["forecast_id"] = row["id"]
    changes = {"active_forecast_id": {"before": state.get("active_forecast_id"), "after": row["id"]},
               "profile": {"before": state["profile"], "after": pref}}
    return _delta(state, base_sha256, row["id"], row["occurred_at"],
                  {"planning_forecasts": [row], "adaptation_events": [event]}, changes)


def follow_up(state, spec, base_sha256):
    row = decision_record(state, spec, "follow_up")
    row.update(follow_up_of=spec.get("follow_up_of"), outcome=spec.get("outcome"))
    return _delta(state, base_sha256, row["id"], row["occurred_at"], {"adaptation_events": [row]})


def metrics(state):
    errors = validate_state(state)
    require(not errors, "; ".join(errors))
    forecast = next((f for f in state.get("planning_forecasts", []) if f["id"] == state.get("active_forecast_id")), None)
    events = [e for e in state.get("adaptation_events", []) if e["goal_id"] == state.get("active_goal_id")]
    followed = {e.get("follow_up_of") for e in events if e["kind"] == "follow_up"}
    pending = [e["id"] for e in events if e["kind"] in {"decision", "revision"} and e["id"] not in followed]
    result = {"status": "not_scheduled" if forecast is None else forecast["status"], "forecast": copy.deepcopy(forecast),
              "pending_follow_up_ids": pending, "events": copy.deepcopy(events), "learning_credit_created": False}
    if forecast:
        result["stale"] = forecast["progress_sha256"] != progress_digest(state, forecast["plan_id"])
        result["session_count"] = len(forecast["sessions"])
        if result["stale"]:
            result["status"] = "needs_refresh"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("policy", "decide", "revise", "schedule", "follow-up", "metrics"):
        p = sub.add_parser(command)
        p.add_argument("--state", required=True)
        p.add_argument("--out", required=command != "metrics")
        if command != "metrics":
            p.add_argument("--spec", required=True)
            p.add_argument("--base-sha256", required=True)
        if command == "revise":
            p.add_argument("--plan", required=True)
    args = parser.parse_args()
    try:
        from learning_archive import read_object
        from learning_engine import validate, write_new_output
        state, raw = read_object(args.state)
        errors = validate(state)
        require(not errors, "; ".join(errors))
        if args.command == "metrics":
            output = metrics(state)
        else:
            require(hashlib.sha256(raw).hexdigest() == args.base_sha256, "Checkpoint bytes changed; restore the latest archive before retrying")
            spec, _ = read_object(args.spec)
            if args.command == "revise":
                proposed, _ = read_object(args.plan)
                output = revise(state, proposed, spec, args.base_sha256)
            else:
                output = {"policy": policy, "decide": decide, "schedule": schedule, "follow-up": follow_up}[args.command](state, spec, args.base_sha256)
        rendered = json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.out:
            write_new_output(args.out, rendered, source=args.state)
            print(json.dumps({"status": "pending_sync" if args.command != "metrics" else "rendered",
                              "cloud_write_performed": False, "learning_credit_created": False}))
        else:
            print(rendered, end="")
        return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError) as error:
        print(json.dumps({"status": "blocked", "error": str(error), "cloud_write_performed": False}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

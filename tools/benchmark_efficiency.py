#!/usr/bin/env python3
"""Offline, fixed-fixture transport benchmark; UTF-8 bytes are not model tokens.

The baseline is the repository's preregistered immutable Git commit. Both
implementations execute their CLI entry points against identical fictional
answers and supplied semantic judgments. No provider, learner archive, or
network is accessed. Actual Gemini quota requires a separate native meter.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import importlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types


ROOT = Path(__file__).resolve().parents[1]
SKILL = "skills/learn-english-systematically"
MODULE_PATH = SKILL + "/scripts/vocabulary_assessment.py"
BANK_PATH = SKILL + "/assets/vocabulary-ngsl-1.2.json"
REGISTRATION = ROOT / "docs/validation/efficiency-preregistered.json"
FIXTURE_START = datetime(2026, 12, 6, tzinfo=timezone.utc)
RATER = "fictional-reviewed-fixture-v1"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def git_bytes(ref, path):
    result = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT,
                            capture_output=True, check=True)
    return result.stdout


def load_module(name, raw):
    module = types.ModuleType(name)
    module.__file__ = str(ROOT / MODULE_PATH)
    exec(compile(raw, module.__file__, "exec"), module.__dict__)
    return module


def modules_and_bank(registration):
    baseline = registration["baseline_commit"]
    old_raw = git_bytes(baseline, MODULE_PATH)
    new_raw = (ROOT / MODULE_PATH).read_bytes()
    bank_raw = git_bytes(baseline, BANK_PATH)
    if bank_raw != (ROOT / BANK_PATH).read_bytes():
        raise ValueError("the preregistered bank changed; do not compare different instruments")
    return (load_module("efficiency_baseline", old_raw),
            load_module("efficiency_candidate", new_raw), json.loads(bank_raw),
            {"baseline_module_sha256": sha256(old_raw),
             "candidate_module_sha256": sha256(new_raw), "bank_file_sha256": sha256(bank_raw)})


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def write_json(path, value):
    path.write_bytes(json_bytes(value))
    return path


def read_json(path):
    return json.loads(path.read_bytes())


def fixture(module, bank, items, seed):
    if items not in (30, 60):
        raise ValueError("only preregistered 30/60-item fixtures are supported")
    initial = module.start_session(bank, "fictional-efficiency-learner", seed=seed,
        sample_per_band=items // 3, session_id=f"fictional-{items}-{seed}",
        started_at=FIXTURE_START.isoformat(),
        conditions={"independence": "learner_confirmed", "mode": "diagnostic"})
    lookup = {row["id"]: row for row in bank["items"]}
    answers, ratings = [], []
    for index, item_id in enumerate(initial["planned_item_ids"]):
        unknown, correct = index % 7 == 0, index % 5 != 0
        answer = "" if unknown else (lookup[item_id]["reference_definition"] if correct
                                    else "A deliberately unrelated fictional answer.")
        answers.append({"item_id": item_id, "answer": answer, "unknown": unknown,
                        "assistance": "none", "responded_at": (FIXTURE_START + timedelta(seconds=index + 1)).isoformat()})
        if not unknown:
            ratings.append({"item_id": item_id, "correct": correct,
                "rationale": ("The fictional answer states this word's supplied reference meaning."
                              if correct else "The fictional answer is explicitly unrelated and does not demonstrate an ordinary meaning."),
                "rated_at": (FIXTURE_START + timedelta(minutes=10, seconds=index)).isoformat()})
    return initial, answers, ratings


def run_cli(module, directory, statistics, command, *arguments, clock=None):
    output, errors = io.StringIO(), io.StringIO()
    original_now = module.now
    if clock is not None:
        module.now = lambda: clock
    try:
        with redirect_stdout(output), redirect_stderr(errors):
            status = module.main([command, *[str(arg) for arg in arguments]])
    finally:
        module.now = original_now
    if status != 0:
        raise ValueError(f"{command} failed: {errors.getvalue().strip()}")
    # Workspace path lengths are not an efficiency difference. Only path text
    # in actual CLI stdout is normalized; lesson and evidence text is intact.
    raw_output = output.getvalue().replace(str(directory), "<WORKDIR>")
    entry = statistics.setdefault(command, {"executed_cli_invocations": 0, "stdout_utf8_bytes": 0})
    entry["executed_cli_invocations"] += 1
    entry["stdout_utf8_bytes"] += len(raw_output.encode("utf-8"))
    return json.loads(output.getvalue())


def differences(left, right, path="$", limit=20):
    """Return concrete value paths; do not hide changed evidence behind totals."""
    if type(left) is not type(right):
        return [path + " (type)"]
    found = []
    if isinstance(left, dict):
        for key in sorted(set(left) | set(right)):
            if key not in left or key not in right:
                found.append(path + "." + key + " (missing)")
            else:
                found.extend(differences(left[key], right[key], path + "." + key, limit))
            if len(found) >= limit:
                return found[:limit]
    elif isinstance(left, list):
        if len(left) != len(right):
            found.append(path + " (length)")
        for index, (a, b) in enumerate(zip(left, right)):
            found.extend(differences(a, b, f"{path}[{index}]", limit))
            if len(found) >= limit:
                return found[:limit]
    elif left != right:
        found.append(path)
    return found[:limit]


def compare_results(old_session, new_session, old_report, new_report):
    session_diff = differences(old_session, new_session)
    report_diff = differences(old_report, new_report)
    checks = {
        "frozen_sample_and_order_equal": old_session["planned_item_ids"] == new_session["planned_item_ids"],
        "frozen_plan_equal": old_session["plan_sha256"] == new_session["plan_sha256"],
        "first_answers_and_conditions_equal": old_session["responses"] == new_session["responses"] and old_session["conditions"] == new_session["conditions"],
        "semantic_judgments_and_rationales_equal": old_session["ratings"] == new_session["ratings"],
        "complete_session_fieldwise_equal": not session_diff,
        "complete_report_fieldwise_equal": not report_diff,
        "score_and_sampling_interval_equal": old_report["score"] == new_report["score"] and old_report["quantity_estimate"] == new_report["quantity_estimate"],
    }
    return {"all_passed": all(checks.values()), "checks": checks,
            "session_difference_paths": session_diff, "report_difference_paths": report_diff}


def context_index_measurements(bank, sessions):
    """Measure the new route index only; do not invent an old full-state read."""
    script_directory = str(ROOT / SKILL / "scripts")
    sys.path.insert(0, script_directory)
    try:
        engine = importlib.import_module("learning_engine")
        routing = importlib.import_module("learning_context")
        state = engine.new_state("Fictional efficiency route", tz="Asia/Shanghai")
        state["learner_id"] = sessions[0][1]["learner_id"]
        state["updated_at"] = FIXTURE_START.isoformat()
        checkpoint_hash = sha256(json_bytes(state))
        rows = []
        for phase, session in sessions:
            packet = routing.context(state, checkpoint_sha256=checkpoint_hash,
                                     purpose="vocabulary", session=session, bank=bank)
            size = len(routing.encoded(packet)) + 1
            if size > routing.MAX_ROUTE_BYTES + 1:
                raise ValueError("context index exceeded its declared byte budget")
            rows.append({"phase": phase, "utf8_bytes_including_cli_newline": size,
                         "action": packet["action"], "bound_session_sha256": packet["vocabulary"]["base_session_sha256"]})
    finally:
        sys.path.pop(0)
    return {"unit": "UTF-8 index bytes", "phases": rows,
            "implementation_sha256": sha256((ROOT / SKILL / "scripts/learning_context.py").read_bytes()),
            "scope": "Routing index only; original answers and current teaching content still require their bound packets.",
            "old_full_state_read_assumed": False, "whole_session_usage_inferred": False}


def benchmark_case(old, new, bank, items, seed):
    initial, answers, ratings = fixture(old, bank, items, seed)
    new_initial, new_answers, new_ratings = fixture(new, bank, items, seed)
    if (initial, answers, ratings) != (new_initial, new_answers, new_ratings):
        raise ValueError("fixture changed between versions")
    old_stats, new_stats = {}, {}
    learner_packets_safe = True
    with tempfile.TemporaryDirectory(prefix="english-efficiency-") as temp:
        directory = Path(temp)
        bank_path = write_json(directory / "bank.json", bank)
        old_path = write_json(directory / "old-000.json", initial)
        new_path = write_json(directory / "new-000.json", initial)
        serial = 0
        for offset in range(0, items, 5):
            old_next = run_cli(old, directory, old_stats, "next", "--bank", bank_path, "--session", old_path, "--count", 5)
            new_next = run_cli(new, directory, new_stats, "next", "--bank", bank_path, "--session", new_path, "--count", 5)
            if old_next["items"] != new_next["items"]:
                raise ValueError("the learner's words or prompts changed")
            for packet in (old_next, new_next):
                learner_packets_safe &= all(set(row) <= {"id", "word", "prompt"} for row in packet["items"])
            block = answers[offset:offset + 5]
            for row in block:
                serial += 1
                output = directory / f"old-{serial:03d}.json"
                args = ["--bank", bank_path, "--session", old_path, "--item", row["item_id"],
                        "--assistance", row["assistance"], "--out", output]
                args += ["--unknown"] if row["unknown"] else ["--answer", row["answer"]]
                run_cli(old, directory, old_stats, "respond", *args, clock=row["responded_at"])
                old_path = output
            bundle = {"schema": "vocabulary-response-batch-1.0", **new.session_binding(read_json(new_path)), "responses": block}
            bundle_path = write_json(directory / f"answers-{offset:03d}.json", bundle)
            output = directory / f"new-{offset + len(block):03d}.json"
            run_cli(new, directory, new_stats, "respond-batch", "--bank", bank_path, "--session", new_path,
                    "--responses", bundle_path, "--out", output)
            new_path = output
        # Both sides receive the same supplied individual semantic judgments.
        # This benchmark measures transport and does not evaluate AI grading.
        new_answered_session = read_json(new_path)
        run_cli(old, directory, old_stats, "teacher-review", "--bank", bank_path, "--session", old_path)
        for row in ratings:
            serial += 1
            output = directory / f"old-{serial:03d}.json"
            run_cli(old, directory, old_stats, "rate", "--bank", bank_path, "--session", old_path,
                    "--item", row["item_id"], "--correct", "yes" if row["correct"] else "no",
                    "--rater", RATER, "--rationale", row["rationale"], "--out", output, clock=row["rated_at"])
            old_path = output
        for offset in range(0, len(ratings), 20):
            packet = run_cli(new, directory, new_stats, "teacher-review", "--bank", bank_path,
                             "--session", new_path, "--compact", "--limit", 20)
            selected = ratings[offset:offset + 20]
            if [row[0] for row in packet["pending"]] != [row["item_id"] for row in selected]:
                raise ValueError("compact review omitted or reordered a pending answer")
            bundle = {"schema": "vocabulary-rating-batch-1.0", **new.session_binding(read_json(new_path)),
                      "rater": RATER, "ratings": selected}
            bundle_path = write_json(directory / f"ratings-{offset:03d}.json", bundle)
            output = directory / f"rated-{offset:03d}.json"
            run_cli(new, directory, new_stats, "rate-batch", "--bank", bank_path, "--session", new_path,
                    "--ratings", bundle_path, "--out", output)
            new_path = output
        old_report = run_cli(old, directory, old_stats, "score", "--bank", bank_path, "--session", old_path)
        report_path = directory / "final-report.json"
        run_cli(new, directory, new_stats, "score", "--bank", bank_path, "--session", new_path, "--out", report_path)
        old_session, new_session, new_report = read_json(old_path), read_json(new_path), read_json(report_path)
        comparison = compare_results(old_session, new_session, old_report, new_report)
        comparison["checks"]["learner_packets_expose_no_keys"] = learner_packets_safe
        comparison["all_passed"] = all(comparison["checks"].values())
        if not comparison["all_passed"]:
            raise ValueError("quality equivalence failed: " + json.dumps(comparison))
        old_totals = {key: sum(row[key] for row in old_stats.values()) for key in ("executed_cli_invocations", "stdout_utf8_bytes")}
        new_totals = {key: sum(row[key] for row in new_stats.values()) for key in ("executed_cli_invocations", "stdout_utf8_bytes")}
        return {"fixture": {"learner": "fictional", "items": items, "seed": seed, "chat_block_size": 5,
                            "semantic_review_page_size": 20, "explicit_unknown": items - len(ratings),
                            "semantic_ratings": len(ratings), "synthetic_clock": FIXTURE_START.isoformat()},
                "equivalence": comparison,
                "fingerprints": {"final_session_sha256": new.digest(new_session), "final_report_sha256": new.digest(new_report)},
                "context_index": context_index_measurements(bank, [("frozen_start", initial),
                    ("all_answered_pending_review", new_answered_session), ("reviewed_complete", new_session)]),
                "measurement": {"unit": "UTF-8 bytes and executed in-process CLI invocations",
                    "path_normalization": "Temporary work directory prefixes in stdout become <WORKDIR>; content and evidence are unchanged.",
                    "baseline_by_command": old_stats, "candidate_by_command": new_stats,
                    "baseline_totals": old_totals, "candidate_totals": new_totals,
                    "stdout_utf8_bytes_reduction_percent": round(100 * (1 - new_totals["stdout_utf8_bytes"] / old_totals["stdout_utf8_bytes"]), 4),
                    "final_report_file_utf8_bytes": report_path.stat().st_size,
                    "actual_gemini_model_calls": "not_available",
                    "actual_gemini_provider_usage": "not_available"},
                "interpretation": [
                    "CLI invocations are actual local entry-point executions, not model turns or Gemini tool calls.",
                    "The documented old single-answer CLI recipe is the baseline for this API benchmark. The observed Gemini session already grouped five answers in a shell call; no fivefold Gemini-call reduction is claimed.",
                    "Compact review retains all supplied semantic evidence; one packet is capped at 20. This does not validate the correctness of future AI grading.",
                    "The final complete report is unchanged and stored in a file. Its shorter stdout receipt alone does not prove lower whole-session usage or that feedback was delivered."]}


def instruction_measurements(registration):
    files = [SKILL + "/SKILL.md", SKILL + "/references/cloud-handoff.md", SKILL + "/references/vocabulary-assessment.md"]
    rows = [{"path": path, "baseline_utf8_bytes": len(git_bytes(registration["baseline_commit"], path)),
             "candidate_utf8_bytes": (ROOT / path).stat().st_size} for path in files]
    return {"unit": "UTF-8 file bytes", "files": rows,
            "scope": "Static sizes of three prior vocabulary-related instructions. Not observed model input, repeated loading, or native quota.",
            "candidate_route_status": "Current vocabulary routing index sizes are recorded per case; necessary evidence is separate.",
            "all_document_bytes_are_not_actual_usage": True}


def build_report(registration_path=REGISTRATION):
    registration_raw = Path(registration_path).read_bytes()
    registration = json.loads(registration_raw)
    old, new, bank, fingerprints = modules_and_bank(registration)
    cases = [benchmark_case(old, new, bank, items, seed)
             for items in registration["fixture"]["ngsl_items"] for seed in registration["fixture"]["seeds"]]
    return {"schema": "english-efficiency-benchmark/1", "candidate_version": "1.4.1",
            "baseline_commit": registration["baseline_commit"],
            "preregistration_sha256": sha256(registration_raw), "source_fingerprints": fingerprints,
            "execution": {"offline": True, "real_learner_data_accessed": False, "synthetic_clock": True,
                          "provider_calls": 0, "benchmark_kind": "engineering transport and deterministic equivalence"},
            "cases": cases, "instructions": instruction_measurements(registration),
            "quality_scope": {"deterministic_vocabulary_equivalence": "passed", "fixtures": len(cases),
                "semantic_grading_quality": "not_measured; supplied fictional judgments are held identical",
                "actual_learning_outcomes": "not_measured", "archive_replay": "measured_by_separate_archive_tests",
                "runtime_cache": "measured_by_separate_runtime_tests"},
            "native_usage": {"status": "not_available", "target_relative_to_baseline": registration["native_usage"]["target_relative_to_baseline"],
                "candidate_percent": None, "comparable_metered_sessions": 0,
                "whole_session_99_percent_verified": False,
                "reason": "No comparable provider-native input/output/cache/reasoning/quota records are available. Bytes and CLI counts are not a conversion to the five-hour quota."},
            "conclusion": "The listed local transport reductions and unchanged measurement outputs are reproducible. A 99 percent reduction of the complete Gemini session is not verified."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="machine-readable report; omit to print JSON")
    args = parser.parse_args(argv)
    report = build_report()
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(json_bytes(report))
        print(json.dumps({"report": str(args.out), "equivalent_fixtures": len(report["cases"]),
                          "native_usage": "not_available", "whole_session_99_percent_verified": False}))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

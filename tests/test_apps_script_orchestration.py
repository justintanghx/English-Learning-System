"""Real fictional runtime events must survive the publisher's preservation gate."""
import copy
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
sys.dont_write_bytecode = True
import course_enrollment
import learning_engine
import teaching_orchestrator as teacher


def source_hash(state):
    return hashlib.sha256(teacher.checkpoint_bytes(state)).hexdigest()


def after(state, *, minutes=0, seconds=1):
    return (datetime.fromisoformat(state["updated_at"]) + timedelta(minutes=minutes, seconds=seconds)).isoformat()


@unittest.skipUnless(shutil.which("node"), "Publisher contract check requires Node.js")
class AppsScriptOrchestrationTests(unittest.TestCase):
    def test_real_runtime_pause_and_later_checkpoint_preserve_original_evidence(self):
        example = course_enrollment.example_bundle("office")
        state = teacher.apply_delta(example["state"], course_enrollment.enroll_course(
            example["state"], example["spec"], source_hash(example["state"])))
        for fields in (
            {"type": "time_constraint", "session_minutes": 15, "weekly_minutes": 60},
            {"type": "continue_learning", "text": "Fictional learner: I am ready for a new fifteen-minute visit."},
        ):
            raw = {"learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
                   "evidence_ref": "fictional-visit-contract:" + fields["type"],
                   "occurred_at": after(state), **fields}
            state = teacher.apply_delta(state, teacher.consume_input(state, raw, source_hash(state)))
        original_attempts = copy.deepcopy(state["goal_assessment_attempts"])
        course = next(c for c in state["teaching_courses"] if c["id"] == state["active_teaching_course_id"])
        node = next(n for n in course["nodes"] if n.get("lesson_id"))
        observed_at = after(state, minutes=16, seconds=0)
        step = {"actor": "system", "action": "record_visit_pause", "continue_automatically": True,
                "visit_budget": teacher._visit_budget(state, course, observed_at),
                "breakpoint": {"course_id": course["id"], "node_id": node["id"], "lesson_id": node["lesson_id"],
                               "session_id": None, "source_snapshot_id": None, "position": None}}
        paused = teacher.apply_delta(state, teacher.consume_system_step(state, step, source_hash(state), observed_at))
        event = paused["education_events"][-1]
        self.assertEqual("visit_pause", event["action"])
        self.assertEqual([], teacher.validate_event(event, paused))
        self.assertFalse(event["actual_learning_minutes_created"])
        continuation = {"type": "continue_learning", "learner_id": paused["learner_id"], "goal_id": paused["active_goal_id"],
                        "text": "Fictional learner: I can begin another visit now.",
                        "evidence_ref": "fictional-visit-contract:next-visit", "occurred_at": after(paused)}
        continued = teacher.apply_delta(paused, teacher.consume_input(paused, continuation, source_hash(paused)))
        for checkpoint in (state, paused, continued):
            self.assertEqual([], learning_engine.validate(checkpoint))
            self.assertEqual(original_attempts, checkpoint["goal_assessment_attempts"])
        self.assertEqual(paused["education_events"], continued["education_events"][:-1])
        script = r"""
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const context = vm.createContext({console});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
const states = JSON.parse(fs.readFileSync(0, 'utf8'));
assert.deepEqual(JSON.parse(JSON.stringify(context.englishSyncFictionalVisitPause_())), states.paused.education_events.at(-1));
context.EnglishSync.preserveState(states.before, states.paused);
context.EnglishSync.preserveState(states.paused, states.continued);
process.stdout.write(JSON.stringify({verified_transitions: 2}));
"""
        process = subprocess.run([shutil.which("node"), "-e", script, str(ROOT / "tools/apps-script-sync/Code.gs")],
                                 input=json.dumps({"before": state, "paused": paused, "continued": continued}),
                                 capture_output=True, text=True, timeout=20)
        self.assertEqual(0, process.returncode, process.stderr)
        self.assertEqual({"verified_transitions": 2}, json.loads(process.stdout))


if __name__ == "__main__":
    unittest.main()

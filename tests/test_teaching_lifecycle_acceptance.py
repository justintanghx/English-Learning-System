"""Independent lifecycle acceptance: two new goals and separate fictional users.

The content provider below is an explicit deterministic stand-in for an AI host.
It supplies reviewed teaching materials and grades only preserved fixture
responses. It never supplies learner consent, responses or playback claims.
Original learner and performance-rater inputs are injected separately.
No shipped travel/office/academic lesson or enrollment fixture is imported.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("ENGLISH_SKILL_ROOT", ROOT / "skills/learn-english-systematically"))
sys.path.insert(0, str(SKILL / "scripts"))
sys.dont_write_bytecode = True
import course_enrollment
import curriculum_runtime
import education_platform
import goal_assessment
import goal_management
import learning_archive
import learning_engine
import teaching_design
import teaching_media
import adaptive_learning
import teaching_orchestrator

SCENARIOS = {
    "garden": {
        "learner": "fictional-garden-mira",
        "name": "Fictional Mira",
        "title": "Understand community-garden volunteer shifts",
        "goal": "Read a volunteer roster and understand spoken changes to duties, sequence and meeting points during a community-garden shift.",
        "main_domain": "listening",
        "reading_title": "Identify duties, deadlines and dependencies in a volunteer roster",
        "main_title": "Follow a short spoken shift briefing and its corrected arrangements",
        "reading_focus": "Pair each volunteer with the action; distinguish the sequence from the deadline.",
        "main_focus": "Notice corrections and conditional instructions; repeat the final arrangement.",
        "baseline_text": "Saturday shift: Lee checks seed trays at nine. Noor labels the pots after watering. Return tools to the shed by eleven. If it rains, meet in the greenhouse.",
        "baseline_questions": [
            ("Who checks the seed trays?", "Lee"),
            ("When does Lee check them?", "nine"),
            ("Does Noor label before or after watering?", "after watering"),
            ("What is the tool-return deadline?", "eleven"),
            ("Where does the group meet if it rains?", "the greenhouse"),
        ],
        "baseline_responses": ["Lee", "ten", "before watering", "eleven", "the greenhouse"],
        "main_baseline_prompt": "Listen to the original briefing and give the final meeting point, start time, first duty, second duty and wet-weather entrance.",
        "language_questions": [
            ("In 'by eleven', does by mean a latest time or an exact start?", "a latest time"),
            ("What happens first in 'label after watering'?", "watering"),
            ("Does if state a condition or something certain?", "a condition"),
            ("In 'put them in the shed', what can them refer to?", "the tools"),
            ("Does instead introduce the original choice or a replacement?", "a replacement"),
        ],
        "lessons": [
            {
                "slug": "roster", "title": "Find who does what and when", "outcomes": ["reading", "language"],
                "objective": "Match people, actions and deadlines without exchanging dates between jobs.",
                "input": "Nadia brings labels before the nine-o'clock briefing. Ben returns the watering cans after lunch. Everyone leaves the gate clear until the delivery arrives.",
                "form": "before / after / until", "meaning": "Before and after order two actions; until marks how long a situation continues.",
                "example": "Keep the gate clear until the delivery arrives.",
                "explanation": "Start with each action. Nadia brings labels before the briefing; Ben returns cans after lunch. Until does not tell everyone to block the gate when the delivery arrives: it states the period for keeping it clear.",
                "model": "Nadia brings the labels before nine. Ben returns the cans after lunch. We keep the gate clear while waiting for the delivery.",
                "reasoning": ["Underline the action and its person.", "Connect the time phrase to that action.", "Restate the order without moving a time phrase to another job."],
                "guided": ("Ravi signs in before collecting gloves. Which comes first?", "Look at the action immediately before 'before'.", "Ravi signs in first.", "Before collecting gloves places signing in earlier."),
                "transfer": ("Jo locks the shed after counting the tools. Kim calls the driver before opening the gate. State the first action for each person.", "Jo counts the tools first. Kim calls the driver first.", "After makes counting earlier than locking; before makes calling earlier than opening."),
                "review": "Tomorrow read a different roster and connect every named action to its own time phrase.",
            },
            {
                "slug": "correction", "title": "Hear the final arrangement", "outcomes": ["main"],
                "objective": "Keep the corrected meeting point and time when a briefing replaces an earlier plan.",
                "input": "We planned to meet by the shed at nine thirty. The delivery is late, so meet by the blue gate at ten instead. Bring the empty trays, not the filled ones.",
                "form": "instead / we planned to / so", "meaning": "Instead replaces an earlier arrangement; planned to describes the earlier intention.",
                "example": "Meet by the blue gate at ten instead.",
                "explanation": "A briefing may mention an old plan before correcting it. Keep the later instruction after instead. Here nine thirty and the shed belong to the old plan; ten and the blue gate are current.",
                "model": "The current plan is to meet at ten by the blue gate and bring empty trays.",
                "reasoning": ["Listen for words that announce a change.", "Set aside the old place and time.", "Repeat the final place, time and item as one arrangement."],
                "guided": ("The speaker says, 'Bring two bags. Actually, bring three.' How many are needed?", "Actually signals a correction.", "Three bags are needed.", "The later instruction replaces two with three."),
                "transfer": ("After hearing 'We were using the front path, but it is closed. Use the side path and arrive at ten fifteen,' confirm the route and time.", "Use the side path and arrive at ten fifteen.", "The closed front path is background; the usable route and arrival time are the final instruction."),
                "review": "At the next session, listen to a new corrected arrangement and retain only the final instructions.",
            },
            {
                "slug": "conditions", "title": "Follow the condition before choosing an action", "outcomes": ["reading", "main", "language"],
                "objective": "Choose the correct next action from a short conditional volunteer instruction.",
                "input": "If the compost arrives before eleven, fill the large tubs outside. If it arrives later, leave the tubs empty and label the seed packets indoors.",
                "form": "if ... , ... / otherwise", "meaning": "A condition selects which instruction applies; the two branches are alternatives.",
                "example": "If the compost is late, label the seed packets indoors.",
                "explanation": "First check the condition. The arrival time decides the job. You do not perform both branches. At eleven thirty, the compost is late, so the indoor labeling instruction applies.",
                "model": "The delivery arrives at eleven thirty, so we leave the tubs empty and label seed packets indoors.",
                "reasoning": ["Identify the event that chooses the branch.", "Compare the actual fact with the stated condition.", "Carry out only the applicable instruction."],
                "guided": ("If the tray is dry, add water. The tray is dry. What should you do?", "Check whether the stated condition is true.", "Add water.", "The dry-tray condition is satisfied."),
                "transfer": ("If the labels are ready, attach them before moving the pots. Otherwise keep the pots on the bench. The labels are missing. What should you do?", "Keep the pots on the bench.", "The labels are not ready, so the otherwise branch applies."),
                "review": "Use a new conditional briefing after a delay; preserve the condition when restating the action.",
            },
        ],
    },
    "bookclub": {
        "learner": "fictional-bookclub-owen",
        "name": "Fictional Owen",
        "title": "Discuss a short story in a local book club",
        "goal": "Read a short fictional scene, distinguish stated facts from an interpretation, and discuss a view politely with a reason and a follow-up question.",
        "main_domain": "speaking",
        "reading_title": "Separate details explicitly stated in a story from plausible interpretations",
        "main_title": "Offer and question an interpretation in a polite short spoken exchange",
        "reading_focus": "Locate a text clue and avoid presenting an unstated motive as a certain fact.",
        "main_focus": "State a view, support it with a clue, acknowledge another reading and ask a relevant follow-up.",
        "baseline_text": "Elena placed an invitation beside the lamp. When the doorbell rang, she switched off the light. In the morning, the invitation was still unopened.",
        "baseline_questions": [
            ("What did Elena place beside the lamp?", "an invitation"),
            ("What sound occurred?", "the doorbell"),
            ("What did she do after that sound?", "switched off the light"),
            ("Was the invitation open in the morning?", "no"),
            ("Does the text explicitly say why she switched off the light?", "no"),
        ],
        "baseline_responses": ["an invitation", "a telephone", "switched off the light", "yes", "no"],
        "main_baseline_prompt": "Give one possible interpretation of Elena's action, support it with a detail, acknowledge a different interpretation and ask another reader a follow-up question.",
        "language_questions": [
            ("Does might express certainty or possibility?", "possibility"),
            ("Does because introduce a reason or an opposing view?", "a reason"),
            ("Does however continue the same idea or mark a contrast?", "a contrast"),
            ("What does 'I see your point' acknowledge?", "the other person's view"),
            ("What is a clue in a discussion of a story?", "a detail that supports an interpretation"),
        ],
        "lessons": [
            {
                "slug": "clues", "title": "Separate the line from the interpretation", "outcomes": ["reading", "language"],
                "objective": "Support one possible interpretation with an accurately quoted or paraphrased detail.",
                "input": "Sam waited on the empty platform. He checked the clock three times, then put the unopened letter back into his coat.",
                "form": "might / suggests / the text says", "meaning": "Might and suggests mark interpretation; the text says introduces an explicit detail.",
                "example": "Sam might be anxious because he checks the clock repeatedly.",
                "explanation": "The story states that Sam checks the clock three times. It does not state his emotion. Repeated checking can support anxiety, impatience or practical concern. Use might when the clue permits more than one interpretation.",
                "model": "Sam might be anxious. The repeated clock-checking supports that reading, although he could simply be watching for a late train.",
                "reasoning": ["Find the exact observable detail.", "State an interpretation as a possibility.", "Explain the connection without inventing another event."],
                "guided": ("The text says a character hides a letter. Is 'she is ashamed' a stated fact or an interpretation?", "Separate the observable action from a possible motive.", "It is an interpretation.", "Hiding is stated; shame is a possible explanation."),
                "transfer": ("A character smiles while tearing up an old timetable. Offer one interpretation and preserve uncertainty.", "The character might feel relieved because the old timetable is no longer needed.", "Might distinguishes the proposed feeling from the stated action."),
                "review": "Choose a new sentence later and identify one fact, one possible reading and the clue linking them.",
            },
            {
                "slug": "disagree", "title": "Disagree while keeping the discussion open", "outcomes": ["main"],
                "objective": "Acknowledge another reading before offering an alternative with a text-based reason.",
                "input": "Ari: I think Sam is angry. Bea: I see why you read it that way. I read him as worried, because he keeps checking the clock. What detail made you think of anger?",
                "form": "I see why ... / I read it as ... / What detail ...?", "meaning": "Acknowledge the other view, offer your own, then invite its supporting evidence.",
                "example": "I see your point. I read her as uncertain because she pauses at the door.",
                "explanation": "You can challenge an interpretation while showing that you heard it. The response has three jobs: acknowledge, explain your alternative, and invite the other reader's evidence. A direct 'you are wrong' closes this exchange.",
                "model": "I see why you think Elena is afraid. I read her as wanting privacy, because she switches off the light when the bell rings. Which detail supports fear for you?",
                "reasoning": ["Name the other reading fairly.", "State your different reading and a clue.", "Ask a question that lets the partner explain."],
                "guided": ("Your partner says the narrator is selfish. Politely offer loneliness as another reading, using the empty room as your clue.", "I see why ... . I read ... because ... .", "I see why you think that. I read the narrator as lonely because the room is empty.", "The response acknowledges a view and supports an alternative without attacking the partner."),
                "transfer": ("A partner thinks a character's silence proves anger. Offer a different interpretation and ask for their evidence.", "I can see that reading. The silence might show uncertainty instead. Which detail made you think the character was angry?", "The alternative remains tentative and the question asks about textual evidence."),
                "review": "In a later discussion, disagree with a new interpretation using acknowledgment, a clue and a real follow-up.",
            },
            {
                "slug": "followup", "title": "Build on a partner's reason", "outcomes": ["reading", "main", "language"],
                "objective": "Summarize a partner's actual point and ask a question that develops that point.",
                "input": "Mina: The unopened letter suggests that Sam is avoiding a decision. Jules: So you think the delay is his choice, rather than a problem with the train. What in the scene suggests he could act now?",
                "form": "So you think ... / What makes you ...?", "meaning": "A short paraphrase checks your understanding; a specific question develops the partner's reason.",
                "example": "So you think the letter matters more than the train. What detail connects the letter to his hesitation?",
                "explanation": "A follow-up should grow from what the other person actually said. First paraphrase the claim without changing it. Then ask about its clue, implication or possible alternative. A memorized unrelated question does not develop the exchange.",
                "model": "So you think Sam is avoiding a decision. What detail suggests that he has a choice about opening the letter?",
                "reasoning": ["Identify the partner's claim.", "Restate it accurately in fewer words.", "Ask for the missing link between claim and clue."],
                "guided": ("A partner says the empty platform makes Sam seem isolated. Check that claim and ask about its effect.", "So you think ... . How does ... ?", "So you think the empty platform makes Sam seem isolated. How does that change your reading of the letter?", "The question follows the stated isolation claim rather than starting another topic."),
                "transfer": ("A partner says Elena leaves the invitation unopened because she wants to postpone a choice. Respond with an accurate paraphrase and a relevant follow-up.", "So you think Elena is delaying a decision. What in the scene makes postponement more likely than simple forgetfulness?", "The response keeps the partner's claim and asks about evidence for the proposed motive."),
                "review": "After a delay, respond to a new partner comment without reading a prepared question.",
            },
        ],
    },
}

CONDITIONS = {"independent": True, "unseen": True, "within_allowed_conditions": True}
DIMENSIONS = ("task", "delivery", "organization", "language")
BASE_TIME = datetime(2026, 12, 7, 8, tzinfo=timezone.utc)


def stamp(minutes=0, days=0):
    return (BASE_TIME + timedelta(minutes=minutes, days=days)).isoformat()


def raw_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def checkpoint_hash(state):
    return hashlib.sha256(raw_bytes(state)).hexdigest()


def objective_form(scenario, name, questions, content, domain="reading"):
    return {"schema": "fictional-lifecycle-form/1", "id": name, "fictional": True,
            "domain": domain, "input": content,
            "items": [{"id": f"{name}-q{i}", "prompt": q, "acceptable_answer": a, "max_score": 1}
                      for i, (q, a) in enumerate(questions, 1)],
            "score_rule": "Each item earns one point for the stated fact or an equivalent answer; preserve the original response."}


def seed_scenario(name):
    """Only a frozen baseline and explicit fictional first answers exist here."""
    data = copy.deepcopy(SCENARIOS[name])
    state = learning_engine.new_state(data["name"], "UTC")
    goal_id = name + "-goal-1"
    state.update(learner_id=data["learner"], status="diagnosing", updated_at=stamp(12),
                 diagnostic={"reserved_goal_id": goal_id, "goal_intent": {"summary": data["goal"]}, "blocks": []})
    state["profile"].update(weekly_minutes=90, session_minutes=30)
    reading = objective_form(data, name + "-baseline-reading", data["baseline_questions"], data["baseline_text"])
    language = objective_form(data, name + "-baseline-language", data["language_questions"], "Explain the meaning used in each question.", "language")
    main = {"schema": "fictional-lifecycle-form/1", "id": name + "-baseline-main", "fictional": True,
            "domain": data["main_domain"], "prompt": data["main_baseline_prompt"],
            "audio_status": "not_administered: the fictional learner explicitly deferred audio at this baseline"}
    if data["main_domain"] == "listening":
        main.update(input="Today meet by the blue gate at ten. Bring empty trays. Fill the pots before labeling them. Use the back entrance if the path is wet.",
                    items=[{"id": f"{name}-listen-{i}", "prompt": question, "acceptable_answer": answer, "max_score": 1}
                           for i, (question, answer) in enumerate([
                               ("Where should the group meet?", "the blue gate"), ("When?", "ten"),
                               ("Which trays should they bring?", "empty trays"), ("Which action comes first?", "fill the pots"),
                               ("Which entrance is used if the path is wet?", "the back entrance")], 1)])
    else:
        main["rubric"] = {"dimensions": list(DIMENSIONS), "minimum_each": 3, "maximum_each": 4,
                          "task": "Offer a reading, clue, fair acknowledgment and relevant follow-up.",
                          "delivery": "Actual original audio is audible and intelligible.",
                          "organization": "The contribution connects clearly to the prior turn.",
                          "language": "Language communicates the intended uncertainty and reason accurately."}
    forms = [reading, main, language]
    outcomes = []
    for key, domain, title, focus, weight, form in [
        ("reading", "reading", data["reading_title"], data["reading_focus"], .4, reading),
        ("main", data["main_domain"], data["main_title"], data["main_focus"], .6, main),
        ("language", "language", "Interpret the language supporting this goal", "Use the current meanings of time, condition, reason or possibility markers.", 0, language),
    ]:
        condition = copy.deepcopy(CONDITIONS)
        if domain == "listening": condition.update(audio_delivered=True, transcript_exposed=False)
        if domain == "speaking": condition.update(audio_observed=True)
        criteria = {"minimum_percent": 80 if domain != "speaking" else 75,
                    "required_checks": ["key_facts_correct", "within_allowed_conditions"]}
        task = {"id": f"{name}-baseline-{key}-task", "weight": 1,
                "form_id": form["id"], "form_sha256": teaching_design.definition_digest(form),
                "criterion": title, "evidence_requirement": "Preserve the unprompted first answer and actual modality evidence."}
        if domain == "speaking":
            criteria.update(required_dimensions=list(DIMENSIONS), min_dimension_score=3)
            task.update(max_score=16, scoring_unit="rubric_points")
        else:
            task.update(max_score=5, item_count=5, scoring_unit="items")
        outcomes.append({"id": key, "title": title, "domain": domain, "weight": weight,
                         "success_criteria": criteria, "target_conditions": condition,
                         "teaching_focus": [focus], "tasks": [task]})
    plan = goal_assessment.seal_plan({"schema_version": "1.0", "id": name + "-baseline-plan",
        "learner_id": state["learner_id"], "goal_id": goal_id, "title": data["title"],
        "target_description": data["goal"], "frozen_at": stamp(5), "outcomes": outcomes})
    responses = []
    for key, answers, form in [("reading", data["baseline_responses"], reading),
                                ("language", [a for _, a in data["language_questions"]], language)]:
        earned = sum(answer == item["acceptable_answer"] for answer, item in zip(answers, form["items"]))
        responses.append({"task_id": f"{name}-baseline-{key}-task", "score": earned, "correct": earned, "total": 5,
                          "valid": True, "review_status": "single_rater_disclosed", "conditions": copy.deepcopy(CONDITIONS),
                          "checks": {"key_facts_correct": earned == 5, "within_allowed_conditions": True},
                          "original_answers": answers, "evidence_ref": f"fictional-learner-input:{name}/baseline/{key}",
                          "rationale": "The explicit fictional first answers were compared item by item with the frozen factual key."})
    attempt = {"id": name + "-baseline-block", "assessment_id": name + "-baseline-run", "learner_id": state["learner_id"],
        "goal_id": goal_id, "plan_id": plan["id"], "plan_sha256": plan["definition_sha256"], "kind": "baseline",
        "occurred_at": stamp(10), "responses": responses}
    state["goal_assessment_plans"] = [plan]
    state["goal_assessment_attempts"] = [attempt]
    report = goal_assessment.report_for_state(state)
    state["education_events"] = [
        {"id": name + "-baseline-explained", "type": "report_delivered", "learner_id": state["learner_id"],
         "occurred_at": stamp(11), "report_sha256": education_platform.digest(report),
         "evidence_ref": "fictional-teacher-transcript:baseline-explanation",
         "explained": {k: True for k in ("scores", "coverage", "gaps", "next_teaching")}},
        {"id": name + "-audio-deferred", "type": "assessment_task_status", "learner_id": state["learner_id"],
         "occurred_at": stamp(11), "evidence_ref": "fictional-learner-input:audio-unavailable-now",
         "plan_id": plan["id"], "assessment_id": attempt["assessment_id"], "task_id": f"{name}-baseline-main-task",
         "status": "deferred", "reason": "The fictional learner explicitly requests text assessment now and original audio assessment later."},
    ]
    return {"name": name, "data": data, "state": state, "plan": plan, "forms": forms, "report": report}


def authored_course(seed):
    """Host-authored finite contract; acceptance is deliberately absent."""
    name, data, state, plan, report = (seed[k] for k in ("name", "data", "state", "plan", "report"))
    needs = []
    for row in report["outcomes"]:
        status = "ready" if row["status"] == "met" else "unmeasured" if row["status"] == "unmeasured" else "gap"
        needs.append({"id": name + "-need-" + row["id"], "outcome_id": row["id"], "status": status,
                      "description": row["title"] + (": awaiting original audio evidence" if status == "unmeasured" else ": inspect the preserved first answers and their specific errors"),
                      "teaching_focus": row["teaching_focus"], "evidence_refs": row["evidence_refs"]})
    def materials(description, outcomes, status="planned"):
        return {"input_type": "mixed", "content_description": description,
                "source_policy": "Original fictional content; all later checks use new material.",
                "learner_output": "Complete the stated task and explain or repair any misunderstood relation.",
                "language_focus": [next(o["title"] for o in plan["outcomes"] if o["id"] == oid) for oid in outcomes],
                "support": ["Plain-language explanation and a complete worked model during teaching only"],
                "status": status, "max_words": 140}
    nodes = []
    for index, lesson in enumerate(data["lessons"], 1):
        lid = name + "-lesson-" + str(index)
        prerequisites = [] if index == 1 else [name + "-node-1"] if index == 2 else [name + "-checkpoint-1"]
        nodes.append({"id": name + "-node-" + str(index), "kind": "teaching", "lesson_id": lid,
                      "title": lesson["title"], "outcome_ids": lesson["outcomes"],
                      "need_ids": [name + "-need-" + oid for oid in lesson["outcomes"]], "prerequisites": prerequisites,
                      "budget": {"teaching": 7, "guided_practice": 5, "independent_practice": 5, "feedback": 6, "review": 2, "assessment": 0},
                      "materials": materials(lesson["input"], lesson["outcomes"])})
        if index in (2, 3):
            number = index - 1
            nodes.append({"id": name + "-checkpoint-" + str(number), "kind": "assessment",
                          "title": "New-context checkpoint" if number == 1 else "Independent full-goal check",
                          "outcome_ids": ["reading", "main", "language"], "need_ids": [n["id"] for n in needs],
                          "prerequisites": [name + "-node-" + str(index)],
                          "budget": {"teaching": 0, "guided_practice": 0, "independent_practice": 0, "feedback": 0, "review": 0, "assessment": 12},
                          "materials": materials("A distinct unseen scene or volunteer instruction with matching task demands", ["reading", "main", "language"]),
                          "assessment_spec": {"task_description": "Use new materials to demonstrate the three declared outcomes.",
                              "kind": "stage" if number == 1 else "final",
                              "conditions": "Independent, unseen; real audio for listening or speaking; no instructional scaffolds.",
                              "scoring_criteria": "Five actual factual opportunities per objective outcome; four 0–4 dimensions for speaking, each at least 3.",
                              "form_policy": "Archive the complete task prompts and private scoring material before administration.",
                              "minimum_response_minutes": 12, "task_count": 3}})
            if number == 2:
                nodes[-1]["prerequisites"].append(name + "-checkpoint-1")
                nodes[-1]["release_condition"] = {"after_node_id": name + "-checkpoint-1", "min_elapsed_hours": 168}
    course = {"schema": teaching_design.COURSE_SCHEMA, "id": name + "-course-1", "learner_id": state["learner_id"],
              "goal_id": plan["goal_id"], "assessment_plan_id": plan["id"], "assessment_plan_sha256": plan["definition_sha256"],
              "status": "draft", "title": data["title"], "goal_statement": data["goal"],
              "design_rationale": "The preserved reading errors require explicit interpretation teaching; the unmeasured audio task receives a teaching route and separate original-audio evidence collection.",
              "outcomes": [{k: o[k] for k in ("id", "title", "domain")} for o in plan["outcomes"]],
              "learning_needs": needs, "nodes": nodes, "planned_minutes": 99,
              "assessment_basis": teaching_design.make_assessment_basis(state, plan["goal_id"], state["updated_at"])}
    atoms = []
    for outcome in plan["outcomes"]:
        if outcome["domain"] == "language": continue
        criteria = {"kind": "performance", "required_dimensions": list(DIMENSIONS), "min_dimension_score": 3} if outcome["domain"] == "speaking" else {"kind": "objective", "min_items": 5, "min_percent": 80}
        criteria["required_checks"] = ["key_facts_correct", "within_allowed_conditions"]
        atoms.append({"id": outcome["id"], "title": outcome["title"], "skill": outcome["domain"], "weight": outcome["weight"],
                      "critical": True, "prerequisites": [], "criteria": criteria})
    native_goal = {"id": plan["goal_id"], "title": data["title"], "atoms": atoms,
                   "score_weights": {domain: sum(o["weight"] for o in plan["outcomes"] if o["domain"] == domain) for domain in ("reading", "writing", "listening", "speaking")},
                   "required_assessment_domains": ["language", "reading", data["main_domain"]], "remediation_limit": 2,
                   "assessment_mode": "goal_referenced_v1"}
    return {"course": course, "native_goal": native_goal, "curriculum_id": name + "-native-course-1"}


def authored_lesson(seed, course, node_id):
    node = next(n for n in course["nodes"] if n["id"] == node_id)
    index = int(node_id.rsplit("-", 1)[1]) - 1
    row = seed["data"]["lessons"][index]
    activities = []
    for kind, values in (("guided", row["guided"]), ("independent", row["transfer"])):
        prompt, support, answer, reason = values if kind == "guided" else (values[0], "", values[1], values[2])
        activity = {"id": node["lesson_id"] + "-" + kind, "kind": kind, "prompt": prompt,
                    "acceptable_answer": answer, "rationale": reason,
                    "repair_prompt": "Compare your original response with the specific relation explained above, then produce a corrected complete response.",
                    "success_checks": ["Preserve the relevant facts or text clue", "Express the stated relationship accurately"]}
        if support: activity["support"] = support
        activities.append(activity)
    return {"schema": teaching_design.LESSON_SCHEMA, "purpose": "teaching", "id": node["lesson_id"],
            "course_id": course["id"], "goal_id": course["goal_id"], "node_id": node["id"], "outcome_ids": node["outcome_ids"],
            "title": row["title"], "objective": row["objective"], "why_this_lesson": course["design_rationale"],
            "input": {"content": row["input"], "source_note": "Original fictional material authored for the independent lifecycle acceptance test"},
            "language_points": [{"form": row["form"], "meaning": row["meaning"], "example": row["example"], "usage_note": "Use this expression for the stated relationship; check which fact or viewpoint it applies to."}],
            "explanation": row["explanation"], "worked_model": {"answer": row["model"], "reasoning_steps": row["reasoning"]},
            "activities": activities, "review_prompt": row["review"], "media": []}


def apply_event(state, event):
    """Exercise the production archive transition, not a direct record patch."""
    original = copy.deepcopy(state)
    if event["base_checkpoint_sha256"] != checkpoint_hash(state):
        raise AssertionError("Lifecycle event did not bind the exact current checkpoint bytes")
    result = copy.deepcopy(state)
    learning_archive._delta_event(result, {"event": event, "event_id": event["event_id"]})
    result["revision"] += 1
    result["updated_at"] = event["occurred_at"]
    result["event_ids"].append(event["event_id"])
    result.setdefault("event_history", []).append({"event_id": event["event_id"], "event": copy.deepcopy(event)})
    if state != original:
        raise AssertionError("An operation mutated the source checkpoint")
    errors = learning_engine.validate(result)
    if errors:
        raise AssertionError("Invalid lifecycle checkpoint: " + "; ".join(errors))
    return result


def enrolled_fixture(name, mutate_contract=None):
    """Core-routing fixture only; the separate orchestration tests author first.

    This helper is not claimed as a content-generation lifecycle. It creates a
    fully authored contract through the actual enrollment API for core routing
    and goal-revision boundary tests.
    """
    seed = seed_scenario(name)
    contract = authored_course(seed)
    if mutate_contract is not None:
        mutate_contract(contract)
    course = contract["course"]
    acceptance = {"accepted_at": stamp(20), "evidence_ref": "fictional-learner-input:explicit-course-acceptance"}
    course.update(status="accepted", acceptance=acceptance)
    packets = [authored_lesson(seed, course, n["id"]) for n in course["nodes"] if n["kind"] == "teaching"]
    spec = {"id": name + "-initial-enrollment", "goal": contract["native_goal"], "assessment_plan": seed["plan"],
            "course": course, "lessons": packets, "curriculum_id": contract["curriculum_id"],
            "acceptance_ref": acceptance["evidence_ref"], "accepted_at": acceptance["accepted_at"],
            "frozen_at": stamp(21), "occurred_at": stamp(22)}
    state = apply_event(seed["state"], course_enrollment.enroll_course(seed["state"], spec, checkpoint_hash(seed["state"])))
    return seed, state


def teaching_snapshot(state, packet, *, complete=True, last_correct=True, minutes=30):
    """Explicit fictional delivery, learner responses and teacher judgments."""
    session = teaching_design.start_session(packet, state["learner_id"])
    events = []
    def add(kind, **kwargs):
        at = (BASE_TIME + timedelta(minutes=minutes, seconds=30 * len(events))).isoformat()
        row = {"id": packet["id"] + "-event-" + str(len(events)), "at": at, "type": kind, **kwargs}
        events.append(row)
    for section in teaching_design.SECTIONS:
        add("delivered", section=section)
        if not complete and section == "input": break
    if complete:
        for index, activity in enumerate(packet["activities"]):
            add("show_practice", activity_id=activity["id"])
            correct = last_correct or index != len(packet["activities"]) - 1
            add("response", activity_id=activity["id"],
                text=activity["acceptable_answer"] if correct else "Fictional first answer confuses the condition with the action.")
            add("feedback", activity_id=activity["id"], reviewer="fictional-independent-teacher",
                specific_observation="The required relationship is preserved." if correct else "The response selects the opposite condition.",
                acceptable_answer=activity["acceptable_answer"], explanation=activity["rationale"],
                next_action="Continue to the next planned activity." if correct else "Explain the conditional branch and ask for a repair.",
                verdict="correct" if correct else "partial", needs_repair=not correct)
    for event in events:
        session = teaching_design.apply_event(packet, session, event)
    return education_platform.snapshot(session, session_id=packet["id"] + "-session", revision=0,
                                       occurred_at=events[-1]["at"], record_id=packet["id"] + "-snapshot-0")


def archive_snapshot(state, snapshot):
    event = education_platform.make_delta(state, checkpoint_hash(state), appends={"teaching_sessions": [snapshot]},
        event_id=snapshot["id"] + "-archive", occurred_at=snapshot["occurred_at"])
    return apply_event(state, event)


def explicit_node_review(state, packet, snapshot, *, ready=True, minutes=40):
    course = next(c for c in state["teaching_courses"] if c["id"] == packet["course_id"])
    binding = course["curriculum_node_map"][packet["node_id"]]
    ids = list(binding["activities"].values())
    return {"id": packet["id"] + "-node-review", "course_id": course["id"], "node_id": packet["node_id"],
            "occurred_at": stamp(minutes), "reviewer": "fictional-independent-teacher",
            "evidence_ref": "fictional-teacher-transcript:" + packet["id"] + "/completion-review",
            "evidence_refs": [snapshot["id"]], "source_teaching_snapshot_id": snapshot["id"],
            "next_action": "Continue with the next available node." if ready else "Reteach the misunderstood relation with a new short model, then review the learner's repair.",
            "status": "ready" if ready else "needs_support", "lesson_status": "completed",
            "actual_minutes": 6, "actual_time_ref": "fictional-observed-six-minute-interval:" + packet["id"],
            "session_id": packet["id"] + "-observed-class", "completed_activity_ids": ids,
            "activity_evidence": {identity: ["fictional-teacher-transcript:" + identity] for identity in ids},
            "completion_review": {"reviewer": "fictional-independent-teacher", "criteria_met": True,
                "rationale": "All planned classroom participation, feedback and review occurred; accuracy is considered separately.",
                "evidence_ref": "fictional-teacher-transcript:" + packet["id"] + "/participation"},
            "readiness_reason": "Original responses meet the prerequisite expectations." if ready else "The final response still reverses the condition and cannot support the dependent lesson."}


CHECKPOINT_SCENES = {
    "garden": [
        {
            "reading": "Monday: Eva washes the small pots before the noon break. Omar counts the tools after sweeping. Leave the side entrance open until the supply van arrives at two.",
            "questions": [("Who washes the pots?", "Eva"), ("Which pots?", "the small pots"),
                          ("When does Omar count the tools?", "after sweeping"),
                          ("Which entrance stays open?", "the side entrance"), ("When does the van arrive?", "two")],
            "audio": "We originally planned to start at eight by the pond. The ground is wet, so start at eight thirty by the greenhouse instead. Bring the red bucket. Put the gloves away before washing the tools.",
            "audio_questions": [("What is the final starting time?", "eight thirty"), ("Where is the final meeting place?", "the greenhouse"),
                                ("Why did the place change?", "the ground is wet"), ("What should volunteers bring?", "the red bucket"),
                                ("What happens before washing the tools?", "put the gloves away")],
        },
        {
            "reading": "On Thursday, Luis checks the fence before collecting litter. Asha brings the blue crates after the briefing. If the north path is closed, wait by the water tank. The truck comes at four.",
            "questions": [("Who checks the fence?", "Luis"), ("Which action does Luis do first?", "checks the fence"),
                          ("What does Asha bring?", "the blue crates"), ("Where should volunteers wait if the path is closed?", "the water tank"),
                          ("When does the truck come?", "four")],
            "audio": "Today's talk was scheduled for eleven in the shed. It will now begin at eleven fifteen beside the herb beds. If the wind gets stronger, move into the greenhouse. Bring clean pots, and count them before filling them.",
            "audio_questions": [("What is the new starting time?", "eleven fifteen"), ("Where does the talk begin?", "beside the herb beds"),
                                ("Where should people go if the wind gets stronger?", "the greenhouse"), ("Which pots are needed?", "clean pots"),
                                ("What happens before filling the pots?", "count them")],
        },
    ],
    "bookclub": [
        {
            "reading": "Nora set two cups on the table. At six she put one cup back in the cupboard. She left the porch lamp on until morning.",
            "questions": [("How many cups did Nora first set out?", "two"), ("When did she put a cup away?", "six"),
                          ("Where did she put it?", "the cupboard"), ("What remained on until morning?", "the porch lamp"),
                          ("Does the scene explicitly state that Nora was disappointed?", "no")],
            "partner": "I think Nora no longer expects anyone, because she puts away a cup.",
        },
        {
            "reading": "Ilan carried the repaired radio to the station. When the train arrived, he placed it on an empty bench and walked home. A label on the handle read For Mara.",
            "questions": [("What did Ilan carry?", "a repaired radio"), ("Where did he take it?", "the station"),
                          ("Where did he leave it?", "an empty bench"), ("Whose name was on the label?", "Mara"),
                          ("Does the scene explicitly say that Mara boarded the train?", "no")],
            "partner": "I think Ilan has given up, because he walks home without the radio.",
        },
    ],
}


def make_fixture_media(root, identity, narration, *, video=False, required_for=None):
    """Actual synthetic *teaching/test input*, never a learner recording.

    FFmpeg is a rendering capability of this fictional host. It does not author
    the lesson and its existence does not establish learner playback or skill.
    """
    root = Path(root)
    destination = root / identity
    destination.mkdir(parents=True, exist_ok=True)
    source = destination / "narration.txt"
    source.write_text(narration, encoding="utf-8")
    audio = destination / "narration.wav"
    if not audio.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "flite=textfile=narration.txt:voice=slt",
                        "-ar", "16000", "narration.wav"], cwd=destination, check=True, capture_output=True, timeout=30)
    path = audio
    if video:
        screen = destination / "screen.txt"
        screen.write_text("\n".join(narration[i:i + 64] for i in range(0, min(len(narration), 384), 64)), encoding="utf-8")
        path = destination / "lesson.mp4"
        if not path.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x183849:s=640x360:r=6",
                            "-i", "narration.wav", "-vf", "drawtext=textfile=screen.txt:fontcolor=white:fontsize=17:x=24:y=48",
                            "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "lesson.mp4"], cwd=destination, check=True, capture_output=True, timeout=30)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                           check=True, capture_output=True, text=True, timeout=10)
    return {"id": identity, "kind": "video" if video else "audio", "duration_seconds": float(json.loads(probe.stdout)["format"]["duration"]),
            "source": {"kind": "local", "path": str(path.relative_to(root)), "rights": "original",
                       "attribution": "Original fictional acceptance-test input, synthetic English narration; never a learner recording"},
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "transcript": narration,
            "required_for": list(required_for or [])}


def authored_checkpoint(seed, course, node_id, media_root, *, scenario_override=None):
    node = next(n for n in course["nodes"] if n["id"] == node_id)
    index = int(node_id.rsplit("-", 1)[1]) - 1
    scene_key = seed.get("scene_key", seed["name"])
    scenario = scenario_override or CHECKPOINT_SCENES[scene_key][index]
    if seed.get("exchange_context") and scenario_override is None:
        scenario = exchange_context(scenario)
    packet_id = seed.get("form_prefix", "") + node_id + "-form"
    tasks = []
    def objective(outcome_id, domain, text, questions):
        return {"id": packet_id + "-" + outcome_id, "outcome_id": outcome_id, "domain": domain,
                "prompt": "Answer these five independent questions: " + " ".join(str(i) + ". " + q for i, (q, _) in enumerate(questions, 1)),
                "input": {"content": text, "source_note": "Original unseen fictional checkpoint; separate from all lesson examples"},
                "max_score": 5, "item_count": 5, "scoring_unit": "items",
                "items": [{"id": packet_id + "-" + outcome_id + "-item-" + str(i), "prompt": question}
                          for i, (question, _) in enumerate(questions, 1)],
                "scoring": {"kind": "objective", "answer_key": [{"item": i, "acceptable_answer": answer} for i, (_, answer) in enumerate(questions, 1)]},
                "model_answer": "; ".join(answer for _, answer in questions),
                "explanation": "Award one point for each preserved stated fact or equivalent meaning; an invented motive, old arrangement, or reversed relation does not earn that point."}
    tasks.append(objective("reading", "reading", scenario["reading"], scenario["questions"]))
    media = []
    if seed["data"]["main_domain"] == "listening":
        item = make_fixture_media(media_root, packet_id + "-audio", scenario["audio"])
        media.append(item)
        task = objective("main", "listening", "Listen to the supplied original announcement. Its transcript stays private during the assessment.", scenario["audio_questions"])
        task["input"]["media_id"] = item["id"]
        tasks.append(task)
    else:
        levels = {"0": "No usable original evidence for this dimension.", "1": "The response only partly attempts the dimension and cannot sustain the intended message.",
                  "2": "The response conveys part of the intended meaning with a material gap.", "3": "The response clearly fulfills the dimension with minor lapses.",
                  "4": "The response fulfills the dimension consistently and independently."}
        tasks.append({"id": packet_id + "-main", "outcome_id": "main", "domain": "speaking",
                      "prompt": "Respond aloud to the partner. Acknowledge their view, offer another plausible interpretation supported by a scene detail, and ask a relevant follow-up question. Preserve original audio.",
                      "input": {"content": scenario["reading"] + " Partner: " + scenario["partner"], "source_note": "Original unseen book-club exchange; the learner's original recording is required"},
                      "max_score": 16, "scoring": {"kind": "performance", "rubric": {"dimensions": [
                          {"id": dimension, "description": description, "levels": copy.deepcopy(levels)} for dimension, description in zip(DIMENSIONS, [
                              "Acknowledge the partner, support a plausible alternative, and ask a connected question.",
                              "Use original audible speech with intelligible phrasing and turn delivery.",
                              "Connect the acknowledgment, evidence and follow-up coherently.",
                              "Use language that accurately expresses the intended uncertainty and reason."])]}},
                      "model_answer": ("I see why putting away a cup suggests she expects no one. She might still be hopeful because she leaves the porch lamp on. What do you think the lamp suggests?" if index == 0 else
                                       "I see why walking home suggests giving up. He might be leaving a gift for Mara because the radio is repaired and labelled for her. What detail makes giving up more likely than leaving a gift?"),
                      "explanation": "A model illustrates a response structure, not a sole correct interpretation. Credit accurate clues, genuine acknowledgment and a connected question; assess delivery only from original audio."})
    language_questions = ([("Which action is earlier in 'check before moving'?", "check"), ("Which action is later in 'label after filling'?", "label"),
                           ("What does instead signal?", "a replacement"), ("What does otherwise introduce?", "the alternative condition"),
                           ("What does until mark?", "the end of a continuing period")] if scene_key == "garden" else
                          [("What does could mark in an interpretation?", "possibility"), ("What does however introduce?", "a contrast"),
                           ("What does because supply?", "a reason"), ("What does a paraphrase preserve?", "the speaker's meaning"),
                           ("What should a relevant follow-up connect to?", "the partner's actual point")])
    language_questions = seed.get("language_questions_override", language_questions)
    tasks.append(objective("language", "language", "Interpret each relation in its own question; do not copy a memorized scene answer.", language_questions))
    return {"schema": teaching_orchestrator.CHECKPOINT_SCHEMA, "id": packet_id, "learner_id": course["learner_id"],
            "course_id": course["id"], "goal_id": course["goal_id"], "node_id": node_id,
            "outcome_ids": list(node["outcome_ids"]), "purpose": "stage" if index == 0 else "final",
            "instructions": "Use new material independently. Submit each original response once. Keys and explanations remain private until scoring is complete.",
            "conditions": {**CONDITIONS, "minimum_response_minutes": 12}, "tasks": tasks, "media": media}


def result_envelope(order, payload, at):
    return {"schema": teaching_orchestrator.RESULT_SCHEMA, "work_order_id": order["id"],
            "work_order_sha256": teaching_orchestrator.digest(order),
            **{key: order.get(key) for key in ("learner_id", "goal_id", "course_id", "node_id")},
            "payload": copy.deepcopy(payload), "occurred_at": at,
            "review": {"reviewer": "fictional-independent-host-reviewer", "evidence_ref": "fictional-host-review:" + order["id"],
                       "payload_sha256": teaching_orchestrator.digest(payload),
                       "checks": {key: True for key in teaching_orchestrator.QUALITY_CHECKS}}}


def goal_change_proposal(state, request, at):
    """Concrete new priority, with no new achievement or response implied."""
    current_goal = next(g for g in state["goal_versions"] if g["id"] == state["active_goal_id"])
    current_plan = next(p for p in state["curriculum_plans"] if p["id"] == state["active_curriculum_id"])
    goal, plan = copy.deepcopy(current_goal), copy.deepcopy(current_plan)
    goal.update(id="garden-goal-2", title="Coordinate seed-exchange pickup instructions", communication_context="Seed-exchange collection instructions and last-minute arrangements")
    plan.update(id="garden-native-course-2-proposed", title="Reviewed seed-exchange communication course")
    return {"id": "garden-goal-change-proposal", "occurred_at": at, "request_ref": request["evidence_ref"],
            "reason": "The fictional learner explicitly requested seed-exchange duties as the new communication priority.",
            "change_kind": "goal_revision", "proposed_goal": goal, "proposed_curriculum": plan,
            "lesson_mapping": {lesson["id"]: lesson["id"] for lesson in current_plan["lessons"]},
            "mappings": [{"from_atom_id": atom["id"], "to_atom_id": atom["id"], "status": "needs_check", "evidence_ids": [],
                          "reason": "The new context requires a current independent demonstration; old answers remain historical evidence.",
                          "next_check": "Use a new seed-exchange instruction and preserve the original answer under the declared conditions."}
                         for atom in goal["atoms"]],
            "constraints": {"session_minutes": state["profile"]["session_minutes"], "weekly_minutes": state["profile"]["weekly_minutes"]}}


class FictionalHost:
    """A recorded content/teacher provider, separate from fictional user input.

    The callback reads real bound requests. It produces actual material or a
    concrete capability blocker. All feedback is a judgment of an already
    preserved fixture response, never a replacement first answer.
    """
    def __init__(self, seed, media_root):
        self.seed = seed
        self.media_root = Path(media_root)
        self.calls = []
        self.block_kind = None
        self.performance_evidence = {}
        self.clock_at = None

    def next_time(self, state):
        checkpoint_time = datetime.fromisoformat(state["updated_at"])
        if self.clock_at is not None:
            checkpoint_time = max(checkpoint_time, datetime.fromisoformat(self.clock_at))
        return (checkpoint_time + timedelta(seconds=30)).isoformat()

    def __call__(self, order, state):
        self.calls.append(copy.deepcopy(order))
        kind, context, at = order["kind"], order["context"], self.next_time(state)
        if kind == self.block_kind:
            return {"blocked": {"capability": "fictional media renderer unavailable", "reason": "The requested real media bytes have not been produced.", "evidence_ref": "fictional-host-capability-check:missing-renderer"}}
        if kind == "author_full_course":
            current_seed = {**self.seed, "state": state}
            payload = authored_course(current_seed)
        elif kind == "author_lesson":
            payload = {"lesson": authored_lesson(self.seed, context["course"], order["node_id"])}
        elif kind == "author_checkpoint":
            payload = {"checkpoint": authored_checkpoint(self.seed, context["course"], order["node_id"], self.media_root)}
        elif kind == "produce_media":
            lesson = context["lesson"]
            narration = lesson["explanation"] + " Model: " + lesson["worked_model"]["answer"]
            payload = {"lesson_id": lesson["id"], "media": [make_fixture_media(self.media_root, lesson["id"] + "-explanation", narration, video=True)]}
        elif kind == "enroll_complete_course":
            payload = {"operation": "Enroll only the actual accepted complete course."}
        elif kind == "propose_goal_change":
            payload = {"proposal": goal_change_proposal(state, context["input"], at)}
        elif kind == "accept_goal_change":
            proposal, actual = context["proposal"], context["authorization_input"]
            payload = {"acceptance": {"id": "garden-accepted-goal-change", "proposal_id": proposal["id"],
                       "proposal_sha256": proposal["definition_sha256"], "basis_sha256": proposal["basis_sha256"],
                       "accepted_at": actual["occurred_at"], "occurred_at": at,
                       "authorization_kind": "explicit_acceptance", "acceptance_ref": actual["evidence_ref"]}}
        elif kind == "deliver_teaching":
            payload = {"content_sha256": teaching_orchestrator.digest(context["content"]),
                       "delivery_ref": "fictional-delivery-log:" + order["id"]}
        elif kind == "deliver_practice":
            payload = {"activity_id": context["activity"]["id"], "delivery_ref": "fictional-delivery-log:" + order["id"]}
        elif kind == "review_response":
            activity_id = context["position"]["current_activity_id"]
            activity = next(a for a in context["lesson"]["activities"] if a["id"] == activity_id)
            actual = context["position"]["last_response"]
            correct = actual.get("text") == activity["acceptable_answer"]
            feedback = {"activity_id": activity_id, "reviewer": "fictional-independent-teacher",
                        "specific_observation": "The response preserves the required relationship." if correct else "The first answer does not preserve the relationship explained by the supplied model.",
                        "acceptable_answer": activity["acceptable_answer"], "explanation": activity["rationale"],
                        "next_action": "Proceed to the next planned activity." if correct else activity["repair_prompt"],
                        "verdict": "correct" if correct else "partial", "needs_repair": not correct}
            payload = {"response_sha256": teaching_orchestrator.digest(actual), "feedback": feedback}
        elif kind == "review_continuation":
            source, target, snapshot = context["source_lesson"], context["target_lesson"], context["source_snapshot"]
            payload = {"continuation_review": {"id": target["id"] + "-compatibility-review", "decision": "compatible_teaching_content",
                       "reviewer": "fictional-independent-continuation-reviewer", "reason": "The identical time-relation instruction supports the revised communication goal; continue its exact uncompleted activity without transferring achievement.",
                       "reviewed_at": at, "evidence_refs": [snapshot["id"]],
                       "source_lesson_sha256": teaching_design.definition_digest(source), "target_lesson_sha256": teaching_design.definition_digest(target)}}
        elif kind == "review_node":
            course = teaching_orchestrator._course(state, order["course_id"])
            node = next(n for n in course["nodes"] if n["id"] == order["node_id"])
            if node["kind"] == "teaching":
                lesson = next(p for p in state["teaching_lessons"] if p["id"] == node["lesson_id"])
                snapshot = teaching_orchestrator._session(state, lesson)
                spec = explicit_node_review(state, lesson, snapshot)
            else:
                native_ids = list(course["curriculum_node_map"][node["id"]]["activities"].values())
                assessment_id = context["assessment_id"]
                spec = {"id": node["id"] + "-node-review", "course_id": course["id"], "node_id": node["id"],
                        "reviewer": "fictional-independent-teacher", "evidence_ref": "fictional-checkpoint-review:" + assessment_id,
                        "evidence_refs": ["fictional-original-responses:" + assessment_id], "source_assessment_id": assessment_id,
                        "next_action": "Proceed after reviewing all real checkpoint responses.", "status": "ready", "lesson_status": "completed",
                        "actual_minutes": 12, "actual_time_ref": "fictional-observed-assessment-interval:" + assessment_id,
                        "session_id": assessment_id + "-session", "completed_activity_ids": native_ids,
                        "activity_evidence": {identity: ["fictional-original-responses:" + assessment_id] for identity in native_ids},
                        "completion_review": {"reviewer": "fictional-independent-teacher", "criteria_met": True,
                            "rationale": "All preserved original tasks were administered and reviewed.", "evidence_ref": "fictional-checkpoint-completion:" + assessment_id},
                        "readiness_reason": "Actual fixture first responses meet every required criterion in this checkpoint."}
            spec["occurred_at"] = at
            payload = {"node_review": spec}
        elif kind == "prepare_checkpoint_administration":
            checkpoint = context["checkpoint"]
            alignment = {"reviewer": "fictional-independent-pretest-reviewer", "evidence_ref": "fictional-pretest-alignment:" + checkpoint["id"],
                         "reviewed_at": at, "scope_matches": True, "conditions_match": True, "criteria_match": True}
            plan = teaching_orchestrator.prepare_checkpoint_plan(state, order["course_id"], order["node_id"], checkpoint["id"] + "-plan", at,
                                                                alignment_review=alignment)
            payload = {"assessment_plan": plan, "assessment_id": checkpoint["id"] + "-run"}
        elif kind == "review_assessment_input":
            raw = context["input"]
            plan = next(p for p in state["goal_assessment_plans"] if p["id"] == raw["plan_id"])
            outcome = next(o for o in plan["outcomes"] if any(t["id"] == raw["task_id"] for t in o["tasks"]))
            task = next(t for t in outcome["tasks"] if t["id"] == raw["task_id"])
            forms = []
            for event in state["education_events"]:
                if event.get("action") != "work_result": continue
                if event["order"]["kind"] == "author_checkpoint":
                    forms.append(event["result"]["payload"]["checkpoint"])
                elif event["order"]["kind"] == "author_assessment_plan":
                    forms.extend(event["result"]["payload"]["forms"])
            source = next(form for form in forms if any(t["id"] == raw["task_id"] for t in form["tasks"]))
            actual_task = next(t for t in source["tasks"] if t["id"] == raw["task_id"])
            if outcome["domain"] == "speaking":
                if not raw.get("audio_ref") or raw["conditions"].get("audio_observed") is not True:
                    return {"blocked": {"capability": "original learner audio", "reason": "A transcript cannot establish speaking delivery.", "evidence_ref": raw["evidence_ref"]}}
                judgment = self.performance_evidence.get(raw["evidence_ref"])
                if judgment is None or judgment["original_input_sha256"] != teaching_orchestrator.digest(raw):
                    return {"blocked": {"capability": "source-bound performance review", "reason": "This fixture has no explicit teacher judgment for the preserved original audio response.", "evidence_ref": raw["evidence_ref"]}}
                dimensions = copy.deepcopy(judgment["dimensions"])
                score = sum(dimensions.values())
            else:
                answers = [part.strip() for part in raw["text"].split(";")]
                expected = [item["acceptable_answer"] for item in actual_task["scoring"]["answer_key"]]
                score = sum(actual.strip().casefold() == answer.casefold() for actual, answer in zip(answers, expected))
                dimensions = None
            response = {"task_id": raw["task_id"], "original_response": raw["text"], "evidence_ref": raw["evidence_ref"],
                        "conditions": copy.deepcopy(raw["conditions"]), "score": score, "max_score": task["max_score"],
                        "valid": True, "review_status": "single_rater_disclosed",
                        "rationale": "Original fixture response compared with the archived actual key or explicit independent rater evidence.",
                        "checks": {"key_facts_correct": score >= .75 * task["max_score"], "within_allowed_conditions": True}}
            if dimensions:
                response["dimensions"] = dimensions
                response["audio_ref"] = raw["audio_ref"]
            else:
                response.update(correct=score, total=5)
            attempt = {"id": raw["evidence_ref"].replace(":", "-") + "-graded",
                       "learner_id": state["learner_id"], "goal_id": plan["goal_id"], "plan_id": plan["id"],
                       "plan_sha256": plan["definition_sha256"], "assessment_id": raw["assessment_id"],
                       "kind": source["purpose"], "occurred_at": raw["occurred_at"], "responses": [response]}
            payload = {"attempt": attempt}
        elif kind == "deliver_report":
            report = context["report"]
            payload = {"explanation": f"Recorded outcome score {report.get('score_pct')} percent, required coverage {report.get('coverage_pct')} percent. The actual outcome evidence remains separate from classroom participation.",
                       "delivery_ref": "fictional-report-delivery:" + order["id"]}
        elif kind == "review_course_against_new_evidence":
            payload = {"course_evidence_review": {"id": "review-current-" + order["id"], "type": "course_evidence_review",
                        "learner_id": state["learner_id"], "course_id": order["course_id"], "goal_id": order["goal_id"],
                        "occurred_at": at, "evidence_ref": "fictional-evidence-review:" + order["id"],
                        "report_sha256": teaching_orchestrator.digest(context["report"]), "decision": "retain_course",
                        "reason": "The planned later unseen transfer task remains relevant to the recorded gains and remaining evidence need.",
                        "next_action": "Continue the next available node while preserving every prior result.",
                        "reviewer": "fictional-independent-teacher"}}
        elif kind == "review_course_results":
            review_rows = []
            course = teaching_orchestrator._course(state, order["course_id"])
            for assessment_id in sorted({a["assessment_id"] for a in state["goal_assessment_attempts"]
                                         if a["goal_id"] == course["goal_id"] and a["kind"] in {"stage", "final"}}):
                evidence = goal_assessment.assessment_evidence(state, assessment_id)
                review_rows.append({"assessment_id": assessment_id, "review": {
                    "id": assessment_id + "-native-evidence-review", "reviewer": "fictional-independent-evidence-reviewer",
                    "evidence_ref": "fictional-source-assessment-review:" + assessment_id,
                    "rationale": "The recorded independent first responses, original conditions and unchanged criteria support only the demonstrated outcomes.",
                    "source_assessment_sha256": evidence["source_assessment_sha256"], "review_status": "single_rater_disclosed",
                    "scope_matches": True, "conditions_match": True, "criteria_match": True, "reviewed_at": at,
                    "outcomes": [{"outcome_id": oid, "context_id": assessment_id + "-" + oid,
                                  "context_description": "Distinct unseen " + assessment_id + " material for " + oid}
                                 for oid in ("reading", "main")]}})
            payload = {"observation_reviews": review_rows,
                       "completion_review": {"reviewer": "fictional-independent-course-reviewer", "evidence_ref": "fictional-final-review:" + course["id"],
                                             "rationale": "All planned work is complete; mastery still depends on actual independent contexts, timing and final-assessment criteria.",
                                             "next_action": "Report demonstrated attainment and schedule any still-missing retention evidence."}}
        else:
            raise AssertionError("Independent host encountered an unsupported lifecycle request: " + kind)
        return result_envelope(order, payload, at)


def exchange_context(value):
    """New authored setting while keeping the linguistic relationship stable."""
    if isinstance(value, str):
        for original, revised in (("compost", "seed delivery"), ("large tubs", "collection boxes"),
                                  ("watering cans", "empty envelopes"), ("gloves", "envelopes"),
                                  ("tools", "registration slips"), ("greenhouse", "indoor hall"),
                                  ("shed", "seed library"), ("trays", "seed boxes"), ("pots", "seed packets")):
            value = value.replace(original, revised)
        return value
    if isinstance(value, dict): return {key: exchange_context(item) for key, item in value.items()}
    if isinstance(value, list): return [exchange_context(item) for item in value]
    if isinstance(value, tuple): return tuple(exchange_context(item) for item in value)
    return copy.deepcopy(value)


class RevisionFictionalHost(FictionalHost):
    """Use the same public production loop for support and an accepted new goal."""
    def __init__(self, seed, media_root, mode, source_lesson=None, policy=None):
        super().__init__(seed, media_root)
        self.mode = mode
        self.source_lesson = copy.deepcopy(source_lesson)
        self.original_seed = copy.deepcopy(seed)
        self.policy = copy.deepcopy(policy)

    def _revision_seed(self, state):
        source = self.original_seed
        goal_id = state["active_goal_id"]
        plan = max((p for p in state["goal_assessment_plans"] if p["goal_id"] == goal_id), key=lambda p: p["frozen_at"])
        data = copy.deepcopy(source["data"])
        if self.mode == "changed_goal":
            data = exchange_context(data)
            data["lessons"][0] = copy.deepcopy(source["data"]["lessons"][0])
            data.update(title="Coordinate seed-exchange pickup instructions", goal="Read seed-exchange duty notices and understand corrected pickup arrangements and conditional instructions.")
            name = "seedexchange"
        else:
            name = "garden-support"
            data["lessons"][0].update(title="Repair the reversed order of two actions",
                objective="Use a before-or-after relation to state which action occurs first, then check the result against the actual instruction.",
                input="Pia records each number before sealing its envelope. Arun checks the list after counting the packets. Do each pair in the stated order.",
                explanation="The first attempt reversed a relationship. Isolate the two verbs. For before, the action before the marker occurs first; for after, the action after the marker occurred earlier. Pia records then seals; Arun counts then checks.",
                model="Pia records first and seals second. Arun counts first and checks second.",
                reasoning=["Identify the pair of actions without guessing from sentence order.", "Use the connector to decide which occurs earlier.", "Restate the ordered pair and compare it with the instruction."],
                guided=("Dana sorts the cards after numbering them. What happens first?", "After places numbering earlier than sorting.", "Dana numbers the cards first.", "The after-clause names the earlier action."),
                transfer=("Mo packs the labels before calling the driver. Tia signs the sheet after checking the count. State each first action.", "Mo packs the labels first. Tia checks the count first.", "Before and after must each be interpreted within their own pair."),
                review="At the later checkpoint, use a new pair of actions without the ordering cue.")
        return {"name": name, "scene_key": "garden", "exchange_context": self.mode == "changed_goal",
                "data": data, "state": state, "plan": plan, "report": goal_assessment.report_for_state(state), "forms": []}

    def __call__(self, order, state):
        kind, at = order["kind"], self.next_time(state)
        if kind == "review_node" and self.mode == "support" and order["course_id"] == "garden-course-1":
            result = super().__call__(order, state)
            spec = result["payload"]["node_review"]
            source = next(s for s in state["teaching_sessions"] if s["id"] == spec["source_teaching_snapshot_id"])
            if not any(e.get("type") == "feedback" and e.get("verdict") == "partial" for e in source["payload"]["events"]):
                raise AssertionError("Support fixture cannot invent an earlier difficulty")
            spec.update(status="needs_support",
                        readiness_reason="The independent first answer reversed the order and was repaired only after an explicit model; new unsupported ordering practice is still needed.",
                        next_action="Teach one bounded twelve-minute ordering repair, then retain the remaining independent checkpoints.")
            result["review"]["payload_sha256"] = teaching_orchestrator.digest(result["payload"])
            return result
        if kind == "author_assessment_plan" and self.mode == "changed_goal":
            self.calls.append(copy.deepcopy(order))
            source_plan = self.original_seed["plan"]
            goal_id = state["active_goal_id"]
            mini = {"id": "seedexchange-diagnostic-material", "learner_id": state["learner_id"], "goal_id": goal_id,
                    "outcomes": [{k: o[k] for k in ("id", "domain")} for o in source_plan["outcomes"]],
                    "nodes": [{"id": "seedexchange-diagnostic-checkpoint-1", "outcome_ids": ["reading", "main", "language"]}]}
            scene = {
                "reading": "On Friday, Rina checks the seed labels before counting the packets. Milo stacks empty envelopes after the briefing. The collection desk opens at three. If rain starts, use the covered porch.",
                "questions": [("Who checks the seed labels?", "Rina"), ("What does Rina do first?", "checks the seed labels"),
                              ("What does Milo stack?", "empty envelopes"), ("When does the collection desk open?", "three"),
                              ("Where should people go if rain starts?", "the covered porch")],
                "audio": "The seed pickup was going to be at two by the main door. The delivery is delayed, so collect your packets at two forty by the west window instead. Bring your numbered ticket and check the variety before leaving.",
                "audio_questions": [("What is the revised pickup time?", "two forty"), ("Where is pickup now?", "the west window"),
                                    ("Why did the time change?", "the delivery is delayed"), ("What should people bring?", "a numbered ticket"),
                                    ("What should they check before leaving?", "the variety")],
            }
            special = {**self.original_seed, "name": "seedexchange", "scene_key": "garden", "language_questions_override": [
                ("Does before the doors open describe an earlier or later action?", "earlier"),
                ("Does after the queue leaves describe an earlier or later action?", "later"),
                ("Instead of Monday, use Tuesday. Which day applies?", "Tuesday"),
                ("Use the hall if it rains. It is dry. Does the rain instruction apply?", "no"),
                ("Keep the desk open until noon. When does that period end?", "noon")]}
            form = authored_checkpoint(special, mini, mini["nodes"][0]["id"], self.media_root, scenario_override=scene)
            form["purpose"] = "diagnostic"
            plan = {key: copy.deepcopy(value) for key, value in source_plan.items() if key not in ("definition_sha256", "frozen_at")}
            goal = next(g for g in state["goal_versions"] if g["id"] == goal_id)
            plan.update(id="seedexchange-diagnostic-plan", goal_id=goal_id, frozen_at=at,
                        title="Seed-exchange communication diagnostic", target_description="Read seed-exchange instructions and follow changed pickup arrangements.",
                        goal_definition_sha256=goal["definition_sha256"])
            for outcome in plan["outcomes"]:
                item = next(t for t in form["tasks"] if t["outcome_id"] == outcome["id"])
                outcome["tasks"] = [{"id": item["id"], "weight": 1, "max_score": 5, "scoring_unit": "items", "item_count": 5,
                    "criterion": outcome["title"], "form_id": form["id"], "form_sha256": teaching_orchestrator.digest(form),
                    "evidence_requirement": "Preserve the independent first response and actual audio conditions for this new goal."}]
            payload = {"assessment_plan": goal_assessment.seal_plan(plan), "forms": [form]}
            return result_envelope(order, payload, at)
        if kind in {"author_full_course", "author_course_revision"}:
            self.calls.append(copy.deepcopy(order))
            self.seed = self._revision_seed(state)
            payload = authored_course(self.seed)
            if self.mode == "support":
                node = payload["course"]["nodes"][0]
                node["budget"] = {"teaching": 3, "guided_practice": 3, "independent_practice": 2, "feedback": 2, "review": 2, "assessment": 0}
                payload["course"]["planned_minutes"] = 86
                payload["course"]["design_rationale"] = "The recorded final classroom response reversed the relationship. Add one twelve-minute support lesson, preserve the completed source lesson and retain the remaining independent target checks."
                if self.policy is not None:
                    replacements = {"garden-support-node-2": "garden-node-2", "garden-support-node-3": "garden-node-3",
                                    "garden-support-checkpoint-1": "garden-checkpoint-1", "garden-support-checkpoint-2": "garden-checkpoint-2"}
                    for planned in payload["course"]["nodes"]:
                        planned["id"] = replacements.get(planned["id"], planned["id"])
                        planned["prerequisites"] = [replacements.get(nid, nid) for nid in planned["prerequisites"]]
                        if "release_condition" in planned:
                            source = planned["release_condition"]["after_node_id"]
                            planned["release_condition"]["after_node_id"] = replacements.get(source, source)
                    self.seed["form_prefix"] = "garden-support-policy-"
                    payload.update(authorization={"kind": "policy", "ref": self.policy["acceptance_ref"]},
                                   policy_id=self.policy["id"], action="targeted_practice")
            else:
                payload["course"]["design_rationale"] = "The new diagnostic preserves a reading gap and an adequate first listening sample. Continue the identical time-relation instruction already begun, then practise changed pickup arrangements and conditional seed-exchange tasks before two distinct independent checks. The old goal's score is not transferred."
            return result_envelope(order, payload, at)
        if kind == "author_lesson" and self.mode == "changed_goal" and order["node_id"].endswith("node-1"):
            self.calls.append(copy.deepcopy(order))
            packet = copy.deepcopy(self.source_lesson)
            node = order["context"]["node"]
            packet.update(id=node["lesson_id"], course_id=order["course_id"], goal_id=order["goal_id"], node_id=node["id"],
                          outcome_ids=list(node["outcome_ids"]), continuation_of=self.source_lesson["id"])
            return result_envelope(order, {"lesson": packet}, at)
        return super().__call__(order, state)


class IndependentFixtureTests(unittest.TestCase):
    def test_two_new_goals_have_real_partial_baselines_and_all_distinct_lesson_content(self):
        inputs = set()
        for name in SCENARIOS:
            seed = seed_scenario(name)
            self.assertEqual([], learning_engine.validate(seed["state"]))
            self.assertEqual(60.0, seed["report"]["score_pct"])
            self.assertEqual(40.0, seed["report"]["coverage_pct"])
            self.assertFalse(seed["report"]["required_tasks_complete"])
            contract = authored_course(seed)
            self.assertEqual([], teaching_design.validate_course(contract["course"], seed["plan"], seed["report"]))
            self.assertEqual(5, len(contract["course"]["nodes"]))
            for node in contract["course"]["nodes"]:
                if node["kind"] != "teaching": continue
                lesson = authored_lesson(seed, contract["course"], node["id"])
                self.assertEqual([], teaching_design.validate_lesson(lesson))
                inputs.add(lesson["input"]["content"])
            self.assertNotIn("acceptance", contract["course"])
            self.assertEqual([], seed["state"]["assessments"])
        self.assertEqual(6, len(inputs))


class CoreLifecycleRoutingTests(unittest.TestCase):
    def test_delayed_node_does_not_block_an_independent_available_teaching_branch(self):
        def independent_branch(contract):
            nodes = {node["id"]: node for node in contract["course"]["nodes"]}
            nodes["garden-node-1"]["not_before"] = stamp(60)
            nodes["garden-node-2"]["prerequisites"] = []
            nodes["garden-checkpoint-1"]["prerequisites"] = ["garden-node-1", "garden-node-2"]
        _, state = enrolled_fixture("garden", independent_branch)
        original = copy.deepcopy(state)
        route = education_platform.next_step(state, at=stamp(30))
        self.assertEqual("deliver_orientation", route["action"])
        self.assertEqual("garden-lesson-2", route["lesson_id"])
        self.assertEqual(original, state)
        course = state["teaching_courses"][0]
        final_id = course["curriculum_node_map"]["garden-checkpoint-2"]["lesson_id"]
        final = next(l for l in state["curriculum_plans"][0]["lessons"] if l["id"] == final_id)
        self.assertEqual("final", final["assessment"]["kind"])
        self.assertEqual(168, final["release_condition"]["min_elapsed_hours"])

    def test_partial_checkpoint_cannot_be_promoted_by_a_host_ready_claim(self):
        seed, state = enrolled_fixture("garden")
        course = state["teaching_courses"][0]
        node = next(n for n in course["nodes"] if n["id"] == "garden-checkpoint-1")
        partial = copy.deepcopy(state["goal_assessment_attempts"][0])
        partial.update(id="garden-partial-stage-block", assessment_id="garden-partial-stage-run", kind="stage", occurred_at=stamp(40))
        partial["responses"] = [partial["responses"][0]]
        state = apply_event(state, education_platform.make_delta(state, checkpoint_hash(state),
            appends={"goal_assessment_attempts": [partial]}, event_id="garden-partial-stage-archive", occurred_at=stamp(40)))
        identities = list(course["curriculum_node_map"][node["id"]]["activities"].values())
        claimed = {"id": "garden-premature-stage-review", "course_id": course["id"], "node_id": node["id"], "occurred_at": stamp(41),
                   "reviewer": "fictional-teacher", "evidence_ref": "fictional-premature-ready-claim", "evidence_refs": [partial["id"]],
                   "source_assessment_id": partial["assessment_id"], "next_action": "Claim the next node is ready.", "status": "ready", "lesson_status": "completed",
                   "actual_minutes": 2, "actual_time_ref": "fictional-observed-partial-stage-interval", "session_id": "garden-partial-stage-session",
                   "completed_activity_ids": identities, "activity_evidence": {identity: [partial["id"]] for identity in identities},
                   "completion_review": {"reviewer": "fictional-teacher", "criteria_met": True, "rationale": "This intentionally malformed host review overclaims completion.", "evidence_ref": "fictional-overclaim"},
                   "readiness_reason": "This intentionally malformed claim must not override the missing original answers."}
        with self.assertRaisesRegex(ValueError, "complete|task|outcome|met|scored"):
            course_enrollment.node_review_bridge(state, claimed, checkpoint_hash(state))

    def test_actual_response_and_time_change_still_invalidate_a_pending_goal_proposal(self):
        for change in ("original_answer", "time_constraint"):
            with self.subTest(change=change):
                seed, state = enrolled_fixture("garden")
                request = {"evidence_ref": "fictional-goal-change-request-for-stale-check"}
                spec = goal_change_proposal(state, request, stamp(30))
                state = apply_event(state, goal_management.propose(state, spec, checkpoint_hash(state)))
                proposal = state["goal_proposals"][-1]
                before = goal_management.basis_digest(state)
                raw = {"type": "time_constraint" if change == "time_constraint" else "assessment_response",
                       "learner_id": state["learner_id"], "goal_id": state["active_goal_id"], "occurred_at": stamp(31),
                       "evidence_ref": "fictional-substantive-input:" + change}
                if change == "time_constraint":
                    raw.update(session_minutes=15, weekly_minutes=60)
                else:
                    raw.update(plan_id=seed["plan"]["id"], assessment_id="garden-baseline-run", task_id="garden-baseline-main-task",
                               text="Fictional original response submitted after the proposal; this text has not established listening ability.",
                               conditions={**CONDITIONS, "audio_delivered": False, "transcript_exposed": True})
                state = apply_event(state, teaching_orchestrator.consume_input(state, raw, checkpoint_hash(state)))
                self.assertNotEqual(before, goal_management.basis_digest(state))
                acceptance = {"id": "stale-goal-acceptance-" + change, "proposal_id": proposal["id"],
                              "proposal_sha256": proposal["definition_sha256"], "basis_sha256": proposal["basis_sha256"],
                              "accepted_at": stamp(32), "occurred_at": stamp(32), "authorization_kind": "explicit_acceptance",
                              "acceptance_ref": "fictional-actual-acceptance-after-substantive-change"}
                with self.assertRaisesRegex(ValueError, "stale|source|changed"):
                    goal_management.accept(state, acceptance, checkpoint_hash(state))

    def test_goal_change_uses_actual_request_and_acceptance_without_staling_its_own_receipts(self):
        seed, state = enrolled_fixture("garden")
        packet = state["teaching_lessons"][0]
        state = archive_snapshot(state, teaching_snapshot(state, packet, complete=False))
        original = copy.deepcopy(state)
        host = FictionalHost(seed, Path(tempfile.gettempdir()) / "unused-goal-change-media")
        request = {"type": "goal_change", "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
                   "text": "Fictional learner: please change my goal to coordinating seed-exchange pickup instructions; show me the concrete new scope first.",
                   "evidence_ref": "fictional-explicit-new-priority", "occurred_at": stamp(34)}
        state = apply_event(state, teaching_orchestrator.consume_input(state, request, checkpoint_hash(state)))
        order = teaching_orchestrator.next_step(state)["work_order"]
        self.assertEqual("propose_goal_change", order["kind"])
        response = host(order, state)
        state = apply_event(state, teaching_orchestrator.consume_result(state, order, response, checkpoint_hash(state)))
        decision = teaching_orchestrator.next_step(state)
        self.assertEqual("accept_goal_change", decision["action"])
        self.assertEqual("learner", decision["actor"])
        self.assertEqual(original["active_goal_id"], state["active_goal_id"])
        proposal = decision["proposal"]
        acceptance = {"type": "goal_change_acceptance", "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
                      "proposal_id": proposal["id"], "proposal_sha256": proposal["definition_sha256"],
                      "text": "Fictional learner: I accept that concrete seed-exchange scope and the reviewed time commitment.",
                      "evidence_ref": "fictional-goal-change-explicit-acceptance", "occurred_at": host.next_time(state)}
        state = apply_event(state, teaching_orchestrator.consume_input(state, acceptance, checkpoint_hash(state)))
        order = teaching_orchestrator.next_step(state)["work_order"]
        self.assertEqual("accept_goal_change", order["kind"])
        state = apply_event(state, teaching_orchestrator.consume_result(state, order, host(order, state), checkpoint_hash(state)))
        self.assertEqual("garden-goal-2", state["active_goal_id"])
        self.assertIsNone(state["active_teaching_course_id"])
        for field in ("goal_assessment_attempts", "teaching_courses", "teaching_lessons", "teaching_sessions", "observations", "assessments"):
            self.assertEqual(original.get(field, []), state.get(field, []), field)
        self.assertEqual(original["goal_versions"], state["goal_versions"][:1])
        self.assertEqual("author_assessment_plan", teaching_orchestrator.next_step(state)["action"])

    def test_exact_archived_work_and_input_retries_are_noops_after_later_progress(self):
        seed, state = enrolled_fixture("garden")
        host = FictionalHost(seed, Path(tempfile.gettempdir()) / "unused-goal-change-media")
        request = {"type": "goal_change", "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
                   "text": "Fictional learner: propose seed-exchange communication as my next goal.",
                   "evidence_ref": "fictional-retry-safe-change-request", "occurred_at": stamp(30)}
        state = apply_event(state, teaching_orchestrator.consume_input(state, request, checkpoint_hash(state)))
        order = teaching_orchestrator.next_step(state)["work_order"]
        result = host(order, state)
        state = apply_event(state, teaching_orchestrator.consume_result(state, order, result, checkpoint_hash(state)))
        proposal = state["goal_proposals"][-1]
        acceptance = {"type": "goal_change_acceptance", "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
                      "proposal_id": proposal["id"], "proposal_sha256": proposal["definition_sha256"],
                      "text": "Fictional learner: I accept the reviewed proposal.", "evidence_ref": "fictional-retry-safe-change-acceptance", "occurred_at": host.next_time(state)}
        state = apply_event(state, teaching_orchestrator.consume_input(state, acceptance, checkpoint_hash(state)))
        original = copy.deepcopy(state)
        self.assertEqual("orchestration_noop", teaching_orchestrator.consume_input(state, request, checkpoint_hash(state))["kind"])
        self.assertEqual("orchestration_noop", teaching_orchestrator.consume_result(state, order, result, checkpoint_hash(state))["kind"])
        self.assertEqual(original, state)
        changed = copy.deepcopy(result)
        changed["payload"]["proposal"]["reason"] = "A different proposal must never reuse an archived work identity."
        changed["review"]["payload_sha256"] = teaching_orchestrator.digest(changed["payload"])
        with self.assertRaises(ValueError):
            teaching_orchestrator.consume_result(state, order, changed, checkpoint_hash(state))

    def test_completed_first_lesson_requests_review_then_advances_to_second(self):
        for name in SCENARIOS:
            seed, state = enrolled_fixture(name)
            packet = state["teaching_lessons"][0]
            original_answers = copy.deepcopy(state["goal_assessment_attempts"])
            snapshot = teaching_snapshot(state, packet)
            state = archive_snapshot(state, snapshot)
            self.assertEqual("review_classroom_node", education_platform.next_step(state)["action"])
            review = explicit_node_review(state, packet, snapshot)
            state = apply_event(state, course_enrollment.node_review_bridge(state, review, checkpoint_hash(state)))
            route = education_platform.next_step(state)
            self.assertEqual("deliver_orientation", route["action"])
            self.assertEqual(name + "-lesson-2", route["lesson_id"])
            self.assertEqual(original_answers, state["goal_assessment_attempts"])
            self.assertEqual([], state["observations"])
            self.assertEqual(1, curriculum_runtime.curriculum_metrics(state, at=stamp(41))["completed_lessons"])

    def test_needs_support_routes_to_remediation_instead_of_repeating_summary(self):
        _, state = enrolled_fixture("garden")
        packet = state["teaching_lessons"][0]
        snapshot = teaching_snapshot(state, packet, last_correct=False)
        state = archive_snapshot(state, snapshot)
        review = explicit_node_review(state, packet, snapshot, ready=False)
        state = apply_event(state, course_enrollment.node_review_bridge(state, review, checkpoint_hash(state)))
        route = education_platform.next_step(state)
        self.assertEqual("teach_identified_gap", route["action"])
        self.assertEqual(review["id"], route["review_id"])
        self.assertEqual(packet["id"], route["lesson_id"])
        self.assertTrue(route["requires_evidence_based_support"])
        self.assertNotEqual("summarize_and_schedule_later_transfer_check", route["action"])
        self.assertEqual([], state["observations"])

    def test_fifteen_minute_change_preserves_half_lesson_and_bounds_every_scheduled_session(self):
        _, state = enrolled_fixture("bookclub")
        packet = state["teaching_lessons"][0]
        snapshot = teaching_snapshot(state, packet, complete=False)
        state = archive_snapshot(state, snapshot)
        original = copy.deepcopy(snapshot)
        preference = {"id": "bookclub-fifteen-minute-preference", "occurred_at": stamp(35),
                      "request_ref": "fictional-learner-input:I-have-fifteen-minutes-per-session",
                      "session_minutes": 15, "weekly_minutes": 60}
        state = apply_event(state, adaptive_learning.schedule(state, preference, checkpoint_hash(state)))
        route = education_platform.next_step(state)
        self.assertEqual("deliver_language", route["action"])
        self.assertEqual(15, route["session_budget"]["limit_minutes"])
        self.assertTrue(route["session_budget"]["requires_multiple_sessions"])
        self.assertFalse(route["session_budget"]["actual_minutes_inferred"])
        self.assertEqual(original, state["teaching_sessions"][0])
        self.assertTrue(all(session["minutes"] <= 15 for session in state["planning_forecasts"][-1]["sessions"]))
        restored = json.loads(raw_bytes(state))
        self.assertEqual(route, education_platform.next_step(restored))
        self.assertEqual([], restored.get("lesson_events", []))

    def test_an_explicit_pause_and_resume_preserve_the_current_teaching_section(self):
        _, state = enrolled_fixture("garden")
        packet = state["teaching_lessons"][0]
        snapshot = teaching_snapshot(state, packet, complete=False)
        state = archive_snapshot(state, snapshot)
        paused = teaching_design.apply_event(packet, snapshot["payload"], {
            "id": "garden-actual-pause", "at": stamp(32), "type": "explanation_only",
            "learner_request": "Fictional learner: please just explain today; I will practise next time."})
        paused_row = education_platform.snapshot(paused, session_id=snapshot["session_id"], revision=1,
                                                  occurred_at=stamp(32), record_id="garden-pause-snapshot")
        state = archive_snapshot(state, paused_row)
        self.assertEqual("explain_and_save_breakpoint", education_platform.next_step(state)["action"])
        restored = json.loads(raw_bytes(state))
        resumed = teaching_design.apply_event(packet, paused, {
            "id": "garden-actual-resume", "at": stamp(30, days=1), "type": "resume_practice",
            "learner_request": "Fictional learner: I am back and can practise now."})
        state = archive_snapshot(restored, education_platform.snapshot(resumed, session_id=snapshot["session_id"], revision=2,
            occurred_at=stamp(30, days=1), record_id="garden-resume-snapshot"))
        self.assertEqual("deliver_language", education_platform.next_step(state)["action"])
        self.assertEqual(snapshot["payload"]["events"], state["teaching_sessions"][-1]["payload"]["events"][:2])


class CompleteOrchestrationAcceptanceTests(unittest.TestCase):
    """Independent production and learner-boundary checks against the real API."""
    @classmethod
    def setUpClass(cls):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise unittest.SkipTest("Full actual-media acceptance requires the documented optional FFmpeg/FFprobe capability")
        capabilities = teaching_media.capabilities()
        if not all(capabilities.get(k) for k in ("flite", "drawtext", "libx264")):
            raise unittest.SkipTest("Full actual-media acceptance requires the documented optional rendering filters")
        cls.temporary = tempfile.TemporaryDirectory(prefix="independent-complete-teaching-")
        cls.media_root = Path(cls.temporary.name)
        cls.prepared = {}
        for name in SCENARIOS:
            seed = seed_scenario(name)
            host = FictionalHost(seed, cls.media_root)
            result = teaching_orchestrator.drive(seed["state"], host, base_sha256=checkpoint_hash(seed["state"]),
                occurred_at=stamp(13), media_root=cls.media_root)
            cls.prepared[name] = (seed, host, result)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temporary"):
            cls.temporary.cleanup()

    def start_course(self, name):
        seed, _, initial = self.prepared[name]
        state = copy.deepcopy(initial["state"])
        stop = initial["stop"]
        self.assertEqual("accept_complete_course", stop["action"])
        raw = {"type": "course_acceptance", "learner_id": state["learner_id"], "goal_id": seed["plan"]["goal_id"],
               "course_id": stop["course_id"], "course_sha256": stop["course_sha256"],
               "text": "Fictional learner: I accept this concrete three-lesson course and its two independent checkpoints.",
               "evidence_ref": "fictional-explicit-acceptance:" + name, "occurred_at": FictionalHost(seed, self.media_root).next_time(state)}
        state = apply_event(state, teaching_orchestrator.consume_input(state, raw, checkpoint_hash(state)))
        host = FictionalHost(seed, self.media_root)
        result = teaching_orchestrator.drive(state, host, base_sha256=checkpoint_hash(state),
            occurred_at=host.next_time(state), media_root=self.media_root)
        self.assertEqual([], learning_engine.validate(result["state"]))
        return seed, host, result

    def user_input(self, seed, state, kind, **fields):
        raw = {"type": kind, "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
               "occurred_at": FictionalHost(seed, self.media_root).next_time(state),
               "evidence_ref": f"fictional-learner-origin:{seed['name']}-{state['revision']}-{kind}", **fields}
        return apply_event(state, teaching_orchestrator.consume_input(state, raw, checkpoint_hash(state)))

    def run_host(self, state, host):
        result = teaching_orchestrator.drive(state, host, base_sha256=checkpoint_hash(state),
            occurred_at=host.next_time(state), media_root=self.media_root)
        self.assertEqual([], learning_engine.validate(result["state"]))
        return result

    def test_every_node_has_real_reviewed_material_before_actual_acceptance(self):
        for name, (seed, host, result) in self.prepared.items():
            with self.subTest(goal=name):
                state = result["state"]
                self.assertEqual("accept_complete_course", result["stop"]["action"])
                self.assertEqual("learner", result["stop"]["actor"])
                self.assertFalse(result["archive_written"])
                self.assertTrue(result["archive_sync_required"])
                self.assertEqual([], state.get("goal_versions", []))
                self.assertEqual([], state.get("teaching_courses", []))
                self.assertEqual([], state.get("teaching_lessons", []))
                self.assertEqual(seed["state"]["goal_assessment_attempts"], state["goal_assessment_attempts"])
                readiness = teaching_orchestrator.readiness(state, media_root=self.media_root)
                self.assertTrue(readiness["materials_ready"])
                self.assertFalse(readiness["accepted"])
                self.assertFalse(readiness["publishable"])
                self.assertFalse(readiness["actual_learner_playback_claimed"])
                self.assertEqual(5, len(readiness["coverage"]))
                self.assertTrue(all(row["ready"] for row in readiness["coverage"]))
                kinds = [order["kind"] for order in host.calls]
                self.assertEqual(1, kinds.count("author_full_course"))
                self.assertEqual(3, kinds.count("author_lesson"))
                self.assertEqual(3, kinds.count("produce_media"))
                self.assertEqual(2, kinds.count("author_checkpoint"))
                self.assertNotIn("enroll_complete_course", kinds)
                self.assertEqual([], learning_engine.validate(state))
                staged = [e for e in state["education_events"] if e.get("action") == "work_result"]
                self.assertEqual(len(host.calls), len(staged))
                self.assertTrue(all(e["order"]["learner_id"] == seed["data"]["learner"] for e in staged))

    def test_actual_acceptance_atomically_enrolls_all_packets_and_teaches_before_questions(self):
        for name in SCENARIOS:
            with self.subTest(goal=name):
                seed, host, result = self.start_course(name)
                state = result["state"]
                self.assertEqual(3, len(state["teaching_lessons"]))
                self.assertEqual(1, len(state["teaching_courses"]))
                self.assertEqual(seed["plan"]["goal_id"], state["active_goal_id"])
                self.assertEqual("respond_to_activity", result["stop"]["action"])
                session = state["teaching_sessions"][-1]["payload"]
                self.assertEqual(list(teaching_design.SECTIONS), [e["section"] for e in session["events"] if e["type"] == "delivered"])
                self.assertEqual([], [e for e in session["events"] if e["type"] in {"response", "repair"}])
                self.assertEqual([], state["observations"])
                self.assertEqual(seed["state"]["goal_assessment_attempts"], state["goal_assessment_attempts"])
                self.assertEqual(1, [c["kind"] for c in host.calls].count("enroll_complete_course"))
                ready = teaching_orchestrator.readiness(state, media_root=self.media_root)
                self.assertTrue(ready["accepted"] and ready["archived"] and ready["materials_ready"])

    def test_unavailable_media_stays_a_concrete_host_blocker_with_no_false_enrollment(self):
        seed = seed_scenario("garden")
        host = FictionalHost(seed, self.media_root)
        host.block_kind = "produce_media"
        result = teaching_orchestrator.drive(seed["state"], host, base_sha256=checkpoint_hash(seed["state"]), occurred_at=stamp(13), media_root=self.media_root)
        self.assertEqual("capability_blocked", result["stop"]["action"])
        self.assertEqual("host", result["stop"]["actor"])
        self.assertFalse(teaching_orchestrator.readiness(result["state"], media_root=self.media_root)["materials_ready"])
        self.assertEqual([], result["state"].get("teaching_courses", []))
        self.assertEqual([], result["state"].get("teaching_sessions", []))
        self.assertEqual(seed["state"]["goal_assessment_attempts"], result["state"]["goal_assessment_attempts"])

    def test_another_user_or_changed_reviewed_payload_is_rejected(self):
        seed = seed_scenario("garden")
        state = seed["state"]
        order = teaching_orchestrator.next_step(state, media_root=self.media_root)["work_order"]
        host = FictionalHost(seed, self.media_root)
        result = host(order, state)
        with self.assertRaisesRegex(ValueError, "another learner|binding"):
            teaching_orchestrator.consume_result(seed_scenario("bookclub")["state"], order, result, checkpoint_hash(seed_scenario("bookclub")["state"]), media_root=self.media_root)
        changed = copy.deepcopy(result)
        changed["payload"]["course"]["title"] = "An unreviewed replacement title"
        with self.assertRaisesRegex(ValueError, "payload|review"):
            teaching_orchestrator.consume_result(state, order, changed, checkpoint_hash(state), media_root=self.media_root)
        forged = copy.deepcopy(result)
        forged["payload"]["course"].update(status="accepted", acceptance={"accepted_at": host.next_time(state), "evidence_ref": "host-invented-consent"})
        forged["review"]["payload_sha256"] = teaching_orchestrator.digest(forged["payload"])
        with self.assertRaisesRegex(ValueError, "accepted|acceptance"):
            teaching_orchestrator.consume_result(state, order, forged, checkpoint_hash(state), media_root=self.media_root)

    def test_fifteen_minute_pause_resume_and_wrong_first_answer_repair_use_only_real_inputs(self):
        seed, host, result = self.start_course("garden")
        state, stop = result["state"], result["stop"]
        state = self.user_input(seed, state, "time_constraint", session_minutes=15, weekly_minutes=60)
        state = self.user_input(seed, state, "pause", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                text="Fictional learner: stop here today; I will continue with this exact activity tomorrow.")
        paused = self.run_host(state, host)
        self.assertEqual("resume_when_available", paused["stop"]["action"])
        state = json.loads(raw_bytes(paused["state"]))
        preserved = copy.deepcopy(state["teaching_sessions"][-1]["payload"]["events"])
        state = self.user_input(seed, state, "resume", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                text="Fictional learner: I am ready to resume the saved activity.")
        result = self.run_host(state, host)
        self.assertEqual("respond_to_activity", result["stop"]["action"])
        self.assertEqual(15, result["stop"]["session_budget"]["limit_minutes"])
        state, stop = result["state"], result["stop"]
        aid = stop["position"]["current_activity_id"]
        wrong = "Fictional learner first answer: Ravi collects gloves before signing in."
        state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"], activity_id=aid, text=wrong)
        result = self.run_host(state, host)
        self.assertEqual("respond_to_repair", result["stop"]["action"])
        state = result["state"]
        events = state["teaching_sessions"][-1]["payload"]["events"]
        self.assertEqual(preserved, events[:len(preserved)])
        feedback = events[-1]
        self.assertEqual("feedback", feedback["type"])
        self.assertTrue(feedback["specific_observation"] and feedback["acceptable_answer"] and feedback["explanation"])
        self.assertEqual(wrong, next(e["text"] for e in events if e["type"] == "response"))
        state = self.user_input(seed, state, "repair_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"], activity_id=aid,
                                text="Ravi signs in first.")
        result = self.run_host(state, host)
        self.assertEqual("respond_to_activity", result["stop"]["action"])
        self.assertNotEqual(aid, result["stop"]["position"]["current_activity_id"])
        self.assertEqual([], result["state"]["observations"])
        self.assertEqual(seed["state"]["goal_assessment_attempts"], result["state"]["goal_assessment_attempts"])

    def test_observed_fifteen_minute_limit_saves_breakpoint_before_a_new_activity(self):
        seed, host, result = self.start_course("garden")
        state, stop = result["state"], result["stop"]
        state = self.user_input(seed, state, "time_constraint", session_minutes=15, weekly_minutes=60)
        first_delivery = min(datetime.fromisoformat(e["occurred_at"]) for e in state["education_events"]
                             if e.get("action") == "work_result" and e["order"]["kind"] == "deliver_teaching")
        actual_answer_time = (first_delivery + timedelta(minutes=16)).isoformat()
        state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                activity_id=stop["position"]["current_activity_id"], text="Ravi signs in first.", occurred_at=actual_answer_time)
        result = self.run_host(state, host)
        self.assertEqual("resume_when_available", result["stop"]["action"])
        self.assertEqual("session_time_limit", result["stop"]["pause_reason"])
        self.assertTrue(result["stop"]["resume_requires_actual_learner_input"])
        state = result["state"]
        pause = next(e for e in state["education_events"] if e.get("action") == "visit_pause")
        self.assertFalse(pause["actual_learning_minutes_created"])
        self.assertGreaterEqual(pause["visit_budget"]["elapsed_wallclock_minutes"], 15)
        events = state["teaching_sessions"][-1]["payload"]["events"]
        self.assertFalse(any(e.get("type") == "show_practice" and e.get("activity_id", "").endswith("independent") for e in events))
        self.assertEqual([], state.get("lesson_events", []))
        self.assertEqual([], state["observations"])
        state = self.user_input(seed, state, "continue_learning", text="Fictional learner: I am back for a new fifteen-minute study visit.")
        resumed = self.run_host(json.loads(raw_bytes(state)), host)
        self.assertEqual("respond_to_activity", resumed["stop"]["action"])
        self.assertTrue(resumed["stop"]["position"]["current_activity_id"].endswith("independent"))

    def test_full_curriculum_advances_through_lesson_two_and_both_unseen_checkpoints(self):
        for name in SCENARIOS:
            with self.subTest(goal=name):
                seed, host, result = self.start_course(name)
                result = self.run_host(self.user_input(seed, result["state"], "time_constraint", session_minutes=15, weekly_minutes=60), host)
                baseline = copy.deepcopy(seed["state"]["goal_assessment_attempts"])
                seen_lessons, seen_checkpoints, actual_inputs = set(), set(), []
                waited_for_retention = False
                for _ in range(24):
                    state, stop = result["state"], result["stop"]
                    if stop["action"] == "respond_to_activity":
                        seen_lessons.add(stop["lesson_id"])
                        index = int(stop["lesson_id"].rsplit("-", 1)[1]) - 1
                        row = seed["data"]["lessons"][index]
                        activity_id = stop["position"]["current_activity_id"]
                        # Explicit fictional learner-origin responses are injected
                        # here, outside the host callback and its content jobs.
                        response = row["guided"][2] if activity_id.endswith("guided") else row["transfer"][1]
                        state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"],
                            session_id=stop["session_id"], activity_id=activity_id, text=response)
                    elif stop["action"] == "respond_to_checkpoint":
                        seen_checkpoints.add(stop["node_id"])
                        def field_names(value):
                            if isinstance(value, dict):
                                return set(value) | set().union(*(field_names(v) for v in value.values()))
                            if isinstance(value, list):
                                return set().union(*(field_names(v) for v in value))
                            return set()
                        visible = field_names(stop["learner_view"])
                        for private_field in ("answer_key", "model_answer", "explanation", "transcript"):
                            self.assertNotIn(private_field, visible)
                        index = int(stop["node_id"].rsplit("-", 1)[1]) - 1
                        scene = CHECKPOINT_SCENES[name][index]
                        task_id = stop["task_id"]
                        conditions = copy.deepcopy(CONDITIONS)
                        fields = {}
                        if task_id.endswith("-reading"):
                            answer = "; ".join(value for _, value in scene["questions"])
                        elif task_id.endswith("-language"):
                            answer = ("check; label; a replacement; the alternative condition; the end of a continuing period" if name == "garden" else
                                      "possibility; a contrast; a reason; the speaker's meaning; the partner's actual point")
                        elif name == "garden":
                            answer = "; ".join(value for _, value in scene["audio_questions"])
                            conditions.update(audio_delivered=True, transcript_exposed=False)
                        else:
                            # These are explicit fictional learner/rater fixtures.
                            # No synthetic teaching clip is labelled learner audio.
                            answer = ("I see why you think she expects no one. She might still be hopeful because she leaves the porch lamp on. What does the lamp suggest to you?" if index == 0 else
                                      "I see why walking home suggests giving up. He might be leaving a gift because the radio is repaired and labelled for Mara. What makes walking home more important than the label?")
                            fields["audio_ref"] = "fictional-original-audio-evidence:" + stop["assessment_id"]
                            conditions.update(audio_observed=True)
                        raw = {"type": "assessment_response", "learner_id": state["learner_id"], "goal_id": state["active_goal_id"],
                               "plan_id": stop["plan_id"], "assessment_id": stop["assessment_id"], "task_id": task_id,
                               "text": answer, "conditions": conditions, **fields,
                               "evidence_ref": "fictional-first-checkpoint-answer:" + task_id, "occurred_at": host.next_time(state)}
                        if fields:
                            host.performance_evidence[raw["evidence_ref"]] = {
                                "original_input_sha256": teaching_orchestrator.digest(raw),
                                "reviewer": "explicit-fictional-independent-rater",
                                "dimensions": {dimension: 3 for dimension in DIMENSIONS},
                                "rationale": "The separately declared fictional rater observed intelligible original speech, fair acknowledgment, an accurate scene clue and a connected question; each dimension met level three."}
                        actual_inputs.append(copy.deepcopy(raw))
                        state = apply_event(state, teaching_orchestrator.consume_input(state, raw, checkpoint_hash(state)))
                    elif stop["action"] == "resume_when_available" and stop.get("pause_reason") == "session_time_limit":
                        self.assertFalse(stop["visit_budget"]["actual_learning_minutes_inferred"])
                        state = self.user_input(seed, state, "continue_learning", text="Fictional learner: I am ready to begin the next fifteen-minute study visit.")
                    elif stop["action"] == "wait_for_scheduled_check":
                        self.assertEqual(name + "-checkpoint-2", stop["node_id"])
                        self.assertFalse(any(a["kind"] == "final" for a in state["goal_assessment_attempts"]))
                        unchanged = copy.deepcopy(state)
                        before_release = (datetime.fromisoformat(stop["available_at"]) - timedelta(seconds=1)).isoformat()
                        still_waiting = teaching_orchestrator.next_step(state, media_root=self.media_root, at=before_release)
                        self.assertEqual("wait_for_scheduled_check", still_waiting["action"])
                        self.assertEqual(unchanged, state)
                        # Advance only this explicit simulation clock. Neither the
                        # engine nor the provider manufactures a future answer.
                        host.clock_at = stop["available_at"]
                        waited_for_retention = True
                    elif stop["action"] in {"course_complete", "course_completed", "goal_completed", "review_course_results"}:
                        break
                    else:
                        self.fail("Automatic lifecycle stopped at an unsupported learner/host boundary: " + json.dumps(stop, ensure_ascii=False))
                    result = self.run_host(state, host)
                else:
                    self.fail("The bounded full course did not terminate after its actual responses")
                final = result["state"]
                self.assertEqual({name + "-lesson-1", name + "-lesson-2", name + "-lesson-3"}, seen_lessons)
                self.assertEqual({name + "-checkpoint-1", name + "-checkpoint-2"}, seen_checkpoints)
                self.assertTrue(waited_for_retention)
                self.assertEqual("goal_completed", result["stop"]["action"])
                self.assertEqual("graduated", final["status"])
                self.assertEqual(baseline, final["goal_assessment_attempts"][:len(baseline)])
                self.assertEqual(6, len(actual_inputs))
                reviewed = [attempt for attempt in final["goal_assessment_attempts"] if attempt["kind"] in {"stage", "final"}]
                self.assertEqual(6, len(reviewed))
                for raw in actual_inputs:
                    attempt = next(a for a in reviewed if a["responses"][0]["evidence_ref"] == raw["evidence_ref"])
                    self.assertEqual(raw["text"], attempt["responses"][0]["original_response"])
                    self.assertEqual(raw["conditions"], attempt["responses"][0]["conditions"])
                    self.assertEqual(raw["occurred_at"], attempt["occurred_at"])
                report = goal_assessment.report_for_state(final)
                self.assertTrue(report["required_tasks_complete"])
                self.assertEqual(100.0 if name == "garden" else 85.0, report["score_pct"])
                self.assertEqual(100.0, report["coverage_pct"])
                self.assertEqual(5, curriculum_runtime.curriculum_metrics(final, at=final["updated_at"])["completed_lessons"])

    def test_needs_support_automatically_authors_and_enrolls_complete_bounded_replacement(self):
        seed, _, result = self.start_course("garden")
        state, stop = result["state"], result["stop"]
        source_packet = copy.deepcopy(state["teaching_lessons"][0])
        host = RevisionFictionalHost(seed, self.media_root, "support", source_packet)
        state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                activity_id=stop["position"]["current_activity_id"], text="Ravi signs in first.")
        result = self.run_host(state, host)
        state, stop = result["state"], result["stop"]
        wrong = "Jo locks the shed first. Kim opens the gate first."
        state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                activity_id=stop["position"]["current_activity_id"], text=wrong)
        result = self.run_host(state, host)
        self.assertEqual("respond_to_repair", result["stop"]["action"])
        state, stop = result["state"], result["stop"]
        state = self.user_input(seed, state, "repair_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                activity_id=stop["position"]["current_activity_id"], text="Jo counts the tools first. Kim calls the driver first.")
        result = self.run_host(state, host)
        self.assertEqual("accept_complete_course", result["stop"]["action"])
        state, stop = result["state"], result["stop"]
        failed_review = next(e for e in state["education_events"] if e.get("type") == "node_review" and e.get("status") == "needs_support")
        self.assertEqual("garden-node-1", failed_review["node_id"])
        self.assertEqual(86, stop["reviewable_course"]["planned_minutes"])
        self.assertEqual(12, sum(stop["reviewable_course"]["nodes"][0]["budget"].values()))
        ready = teaching_orchestrator.readiness(state, stop["course_id"], media_root=self.media_root)
        self.assertTrue(ready["materials_ready"])
        self.assertEqual(5, len(ready["coverage"]))
        source_history = {field: copy.deepcopy(state.get(field, [])) for field in ("goal_versions", "goal_assessment_attempts", "teaching_sessions", "lesson_events")}
        state = self.user_input(seed, state, "course_acceptance", course_id=stop["course_id"], course_sha256=stop["course_sha256"],
                                text="Fictional learner: I accept the twelve-minute repair and the complete remaining course shown here.")
        result = self.run_host(state, host)
        if result["stop"]["action"] == "resume_when_available":
            state = self.user_input(seed, result["state"], "continue_learning", text="Fictional learner: I can begin a new study visit for the repair.")
            result = self.run_host(state, host)
        state = result["state"]
        self.assertEqual("respond_to_activity", result["stop"]["action"])
        self.assertEqual("garden-support-lesson-1", result["stop"]["lesson_id"])
        self.assertEqual("garden-support-course-1", state["active_teaching_course_id"])
        self.assertEqual("garden-goal-1", state["active_goal_id"])
        for field, rows in source_history.items():
            self.assertEqual(rows, state.get(field, [])[:len(rows)], field)
        source_sessions = [s for s in state["teaching_sessions"] if s["payload"]["lesson_id"] == "garden-lesson-1"]
        self.assertTrue(any(e.get("text") == wrong for e in source_sessions[-1]["payload"]["events"]))
        self.assertEqual(3, len([p for p in state["teaching_lessons"] if p["course_id"] == state["active_teaching_course_id"]]))
        self.assertEqual([], state["observations"])

    def test_saved_policy_adds_support_without_reasking_and_then_returns_to_the_original_next_lesson(self):
        seed, _, result = self.start_course("garden")
        state, stop = result["state"], result["stop"]
        source_packet = copy.deepcopy(state["teaching_lessons"][0])
        at = FictionalHost(seed, self.media_root).next_time(state)
        policy_spec = {"id": "garden-real-fixture-support-policy", "occurred_at": at, "accepted_at": at,
                       "acceptance_ref": "fictional-learner-statement:You-may-add-up-to-twelve-minutes-of-targeted-support-without-asking-again",
                       "allowed_actions": ["targeted_practice", "recheck"], "max_added_minutes": 12}
        state = apply_event(state, adaptive_learning.policy(state, policy_spec, checkpoint_hash(state)))
        policy = state["adaptation_policies"][-1]
        host = RevisionFictionalHost(seed, self.media_root, "support", source_packet, policy=policy)
        for kind, text in (("learner_response", "Ravi signs in first."),
                           ("learner_response", "Jo locks the shed first. Kim opens the gate first."),
                           ("repair_response", "Jo counts the tools first. Kim calls the driver first.")):
            state = self.user_input(seed, state, kind, lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                    activity_id=stop["position"]["current_activity_id"], text=text)
            result = self.run_host(state, host)
            self.assertNotEqual("accept_complete_course", result["stop"]["action"], "A valid saved support policy must be exercised automatically")
            if result["stop"]["action"] == "resume_when_available":
                result = self.run_host(self.user_input(seed, result["state"], "continue_learning", text="Fictional learner: I am ready for the next study visit."), host)
            state, stop = result["state"], result["stop"]
        self.assertEqual("respond_to_activity", stop["action"])
        self.assertEqual("garden-support-lesson-1", stop["lesson_id"])
        support_course = next(c for c in state["teaching_courses"] if c["id"] == state["active_teaching_course_id"])
        self.assertEqual("policy", support_course["acceptance"]["authorization_kind"])
        self.assertEqual(policy["acceptance_ref"], support_course["acceptance"]["evidence_ref"])
        self.assertEqual(policy["accepted_at"], support_course["acceptance"]["original_policy_accepted_at"])
        self.assertFalse(any(e.get("action") == "learner_input" and e["input"].get("type") == "course_acceptance" and
                             e["input"].get("course_id") == support_course["id"] for e in state["education_events"]))
        revision = next(e for e in state["adaptation_events"] if e.get("kind") == "revision" and e.get("policy_id") == policy["id"])
        self.assertEqual(12, revision["added_minutes"])
        self.assertTrue(teaching_orchestrator.readiness(state, media_root=self.media_root)["materials_ready"])
        for answer in ("Dana numbers the cards first.", "Mo packs the labels first. Tia checks the count first."):
            state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                    activity_id=stop["position"]["current_activity_id"], text=answer)
            result = self.run_host(state, host)
            if result["stop"]["action"] == "resume_when_available":
                result = self.run_host(self.user_input(seed, result["state"], "continue_learning", text="Fictional learner: I can continue with the next planned lesson."), host)
            state, stop = result["state"], result["stop"]
        self.assertEqual("respond_to_activity", stop["action"])
        self.assertEqual("garden-support-lesson-2", stop["lesson_id"])
        active = next(c for c in state["teaching_courses"] if c["id"] == state["active_teaching_course_id"])
        self.assertEqual("garden-lesson-2", active["curriculum_node_map"]["garden-node-2"]["lesson_id"])
        self.assertEqual(1, sum(o["kind"] == "author_course_revision" for o in host.calls))
        self.assertEqual(1, len([e for e in state["adaptation_events"] if e.get("kind") == "revision" and e.get("policy_id") == policy["id"]]))
        self.assertEqual([], state["observations"])
        self.assertEqual(seed["state"]["goal_assessment_attempts"], state["goal_assessment_attempts"])

    def test_changed_goal_builds_all_new_materials_and_carries_compatible_half_lesson(self):
        seed, _, result = self.start_course("garden")
        state = result["state"]
        source_packet = copy.deepcopy(state["teaching_lessons"][0])
        source_snapshot = copy.deepcopy(state["teaching_sessions"][-1])
        source_history = {field: copy.deepcopy(state.get(field, [])) for field in ("goal_versions", "goal_assessment_attempts", "teaching_lessons", "teaching_courses", "teaching_sessions")}
        host = RevisionFictionalHost(seed, self.media_root, "changed_goal", source_packet)
        state = self.user_input(seed, state, "goal_change", text="Fictional learner: change my goal to seed-exchange pickup instructions and show me the reviewed new scope.")
        result = self.run_host(state, host)
        self.assertEqual("accept_goal_change", result["stop"]["action"])
        proposal = result["stop"]["proposal"]
        state = self.user_input(seed, result["state"], "goal_change_acceptance", proposal_id=proposal["id"], proposal_sha256=proposal["definition_sha256"],
                                text="Fictional learner: I accept that seed-exchange target and its stated time commitment.")
        result = self.run_host(state, host)
        original_new_answers = {}
        for _ in range(3):
            state, stop = result["state"], result["stop"]
            self.assertEqual("respond_to_diagnostic", stop["action"])
            self.assertTrue(stop["learner_view"]["prompt"])
            task_id = stop["task_id"]
            conditions = copy.deepcopy(CONDITIONS)
            if task_id.endswith("-reading"):
                answer = "Rina; counts the packets; filled envelopes; three; the covered porch"
            elif task_id.endswith("-main"):
                answer = "two forty; the west window; the delivery is delayed; a numbered ticket; the gate"
                conditions.update(audio_delivered=True, transcript_exposed=False)
            else:
                answer = "earlier; later; Tuesday; no; noon"
            original_new_answers[task_id] = answer
            state = self.user_input(seed, state, "assessment_response", plan_id=stop["plan_id"], assessment_id=stop["assessment_id"],
                                    task_id=task_id, text=answer, conditions=conditions)
            result = self.run_host(state, host)
        self.assertEqual("accept_complete_course", result["stop"]["action"])
        state, stop = result["state"], result["stop"]
        self.assertEqual(72.0, goal_assessment.report_for_state(state)["score_pct"])
        self.assertTrue(teaching_orchestrator.readiness(state, stop["course_id"], media_root=self.media_root)["materials_ready"])
        self.assertEqual(5, len(teaching_orchestrator.readiness(state, stop["course_id"], media_root=self.media_root)["coverage"]))
        state = self.user_input(seed, state, "course_acceptance", course_id=stop["course_id"], course_sha256=stop["course_sha256"],
                                text="Fictional learner: I accept the complete seed-exchange course, preserving the compatible language instruction already begun.")
        result = self.run_host(state, host)
        if result["stop"]["action"] == "resume_when_available":
            result = self.run_host(self.user_input(seed, result["state"], "continue_learning", text="Fictional learner: I can resume the compatible half-lesson in a new visit."), host)
        state, stop = result["state"], result["stop"]
        self.assertEqual("respond_to_activity", stop["action"])
        self.assertEqual("seedexchange-lesson-1", stop["lesson_id"])
        self.assertEqual("garden-lesson-1-guided", stop["position"]["current_activity_id"])
        self.assertEqual("garden-goal-2", state["active_goal_id"])
        self.assertEqual("seedexchange-course-1", state["active_teaching_course_id"])
        for field, rows in source_history.items():
            self.assertEqual(rows, state.get(field, [])[:len(rows)], field)
        carried = next(s for s in state["teaching_sessions"] if s["payload"].get("carry_forward") and s["payload"]["lesson_id"] == "seedexchange-lesson-1")
        self.assertEqual(source_snapshot["payload"]["events"], carried["payload"]["events"])
        self.assertFalse(carried["payload"]["carry_forward"]["target_achievement_transferred"])
        self.assertFalse(any(o["kind"] == "deliver_teaching" and o["node_id"] == "seedexchange-node-1" for o in host.calls))
        self.assertEqual(3, len([p for p in state["teaching_lessons"] if p["course_id"] == "seedexchange-course-1"]))
        self.assertEqual([], state["observations"])
        new_attempts = [a for a in state["goal_assessment_attempts"] if a["goal_id"] == "garden-goal-2"]
        self.assertEqual(3, len(new_attempts))
        for attempt in new_attempts:
            row = attempt["responses"][0]
            self.assertEqual(original_new_answers[row["task_id"]], row["original_response"])
        for answer in ("Ravi signs in first.", "Jo counts the tools first. Kim calls the driver first."):
            state = self.user_input(seed, state, "learner_response", lesson_id=stop["lesson_id"], session_id=stop["session_id"],
                                    activity_id=stop["position"]["current_activity_id"], text=answer)
            result = self.run_host(state, host)
            if result["stop"]["action"] == "resume_when_available":
                result = self.run_host(self.user_input(seed, result["state"], "continue_learning", text="Fictional learner: I can continue with the next seed-exchange study visit."), host)
            state, stop = result["state"], result["stop"]
        self.assertEqual("respond_to_activity", stop["action"])
        self.assertEqual("seedexchange-lesson-2", stop["lesson_id"])
        self.assertTrue(any("seed library" in p["input"]["content"] for p in state["teaching_lessons"] if p["id"] == stop["lesson_id"]))


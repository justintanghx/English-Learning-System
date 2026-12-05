# Assessment quality review

## Contents

1. Use and limits
2. Commands and states
3. Review record
4. Listening and performance preparation
5. Private reports and preserved history

## 1. Use and limits

Use `scripts/assessment_quality.py` alongside [the assessment protocol](assessment.md), before administering a new scored form and when reviewing a saved form. Keep the original form, key, response record and checkpoint unchanged. Save a separate review in the learner's private archive; never publish real answers or assessment keys in the repository.

The tool checks IDs, blueprint coverage, score maxima, recorded-score arithmetic, original-byte hashes, review chronology and whether the stated evidence is present. The reviewer must still solve and examine the material, consider alternatives and ambiguity, and check actual recordings. `qa=true` or a field saying `independent=true` does not prove that activity occurred. This is not a calibrated item bank, CEFR score conversion, or independent educational validation.

For an old form, use `retrospective` and the actual review time. Preserve unknown conditions as unknown. Missing historic paperwork does not invalidate every answer or require repeating the whole diagnostic. Review confirmed defects separately, explain their impact, and keep original and revised interpretations distinguishable.

## 2. Commands and states

From the skill directory:

```sh
python3 scripts/assessment_quality.py inspect --form FROZEN_FORM.json --responses ORIGINAL_EVENT.json
python3 scripts/assessment_quality.py review --form FROZEN_FORM.json --record REVIEW.json --checkpoint ORIGINAL_CHECKPOINT.json
```

A review can take `--responses ORIGINAL_EVENT.json` explicitly. Otherwise the matching `form_id` is located in `diagnostic.blocks` or `assessments` in the supplied checkpoint. More than one matching record requires an explicit choice for the CLI; the report refuses an ambiguous match. Recorded form hashes, where present, must match the reviewed original bytes.

| Result | Meaning and next action |
|---|---|
| `structure_checked` | Inspection found no structural/arithmetic error; semantic answers have not been checked by the program. |
| `recorded_review_complete` | The supplied review records the required checks without unresolved findings. This is a record-completeness result, not independent certification. |
| `needs_review` | Retain the original result and show the evidence gap or disagreement. Complete the relevant check or use a targeted new task; do not substitute zero or invent evidence. |
| `invalid` | Binding, structural, arithmetic or chronology error. Correct the review/input selection before presenting it as a matching review. Never alter a frozen original merely to pass. |

CLI exit code is `2` for `invalid`; all other states return `0`. Always read `status` and `pending`; exit code zero does not mean every quality question is resolved. No command writes input files or awards mastery.

For a newly prepared scored task, complete applicable missing checks before presenting it. Existing valid available-domain teaching can continue while an audio channel or a specific disputed task remains pending.

## 3. Review record

Use schema `english-assessment-quality/1`; [the fictional example](../assets/assessment-quality.example.json) illustrates the fields. Replace example values with actual observations; it is not a real audit record.

- `review_id`, timezone-aware `reviewed_at`, `review_type`: `pre_administration` or `retrospective`.
- `reviewer`: `id`, `kind` (`ai` or `human`), and `model` for AI. Describe the actual reviewer; do not call a repeated first-rater pass independent.
- `form`: `form_id`, `file_sha256`, computed from the downloaded original bytes, not reserialized JSON.
- For retrospective reports, `checkpoint`: `learner_id`, integer `revision`, and original-byte `file_sha256`. It must match the displayed checkpoint exactly.
- `conditions_review`: `status` (`checked`, `needs_review`, `unverified`) and `basis`. Describe what was observed and what was merely recorded by someone else.
- `item_reviews`: one row per frozen item/task ID. `decision` is `supported`, `needs_review`, `defective`, or `unverified`; `basis` explains the reason, `evidence_refs` points to the source/answer/response; `ambiguity` is `checked`, `concern`, or `unverified`; `scoring` is `supported`, `disputed`, `not_reviewed`, or `not_applicable`. For unresolved findings, record `next_action`.
- `limitations`: nonempty list of actual review boundaries. Do not claim observed independence, unseen materials, a second rater, or verified audio without evidence.

Before a new form is frozen, have a reviewer solve a learner-only copy without the key or expected scores when feasible. Preserve that first result before comparing it with the proposed key. Review each item's actual construct, source support, acceptable alternative readings, critical facts and nuisance knowledge; a function or difficulty label is a design claim until supported. Check distractor plausibility and answer-position patterns without imposing an unvalidated numerical balance threshold. Record whether materials are authored simulations or traceable external sources. Keep assessment keys and complete model answers out of the learner view until the scored block ends. A separate AI pass is useful quality control, not evidence of calibrated reliability or different-model agreement.

For comprehension short answers, judge preserved meaning and acceptable variants under the frozen construct, not exact string equality. An apparently unexpected response may be valid; record a disagreement and evidence-based correction proposal without overwriting the original score. A declared total can be arithmetically correct even when an item's scoring is disputed.

A retrospective review must not predate the recorded response; a pre-administration review after recorded responses is rejected. The program only compares recorded timestamps; it cannot prove those timestamps were truthfully recorded.

## 4. Listening and performance preparation

Before listening administration, record one `audio_checks` row per `source_id`:

```json
{"source_id":"FICTIONAL-A1","audio_ref":"private-recording-reference",
 "reviewer_id":"actual-reviewer","evidence_ref":"actual-playback-check-reference",
 "script_match":"matched","playable":true,"checked_at":"2026-01-01T09:00:00+00:00"}
```

These are a fictional shape example, not usable evidence. Evidence times cannot be later than the review time. Missing historic times remain pending; a retrospective preparation cannot be relabeled as pre-administration. Play the actual file, check its content against the private script, and record the real result and time. After administration, record `conditions.audio_delivered=true` and `conditions.transcript_exposed=false` only if true. An available script or a `qa.actual_audio_verified` boolean alone does not pass this review.

For speaking/writing, add `performance_preparation` rows by `task_id`:

- `prepared_at`: actual timezone-aware time when the task rubric and examples were prepared; missing historic dates stay pending. `rubric_ref` and `dimension_descriptors` for the four canonical keys `task`, `delivery`, `organization`, `language`; descriptors must fit that specific task.
- `anchors`: examples with `source_kind` (`authored_illustration`, `published_reference`, `consented_real_work`), `source_ref`, `modality`, and `supported_dimensions`. Mark AI-authored examples as illustrations, never externally calibrated standards. For speaking `delivery`, require an audio example with `modality=audio` and `audio_ref`; text examples support only text-evidenced dimensions.
- `review_plan`: `second_pass=true`, `disagreement_policy=reconcile_or_new_task`. Give a separate reviewer the raw task, rubric and response without the first score when available; otherwise disclose the same-rater second pass.
- When actual responses exist, record two `ratings`, each with `rater_id`, actual timezone-aware `rated_at`, `evidence_ref`, and four-key `scores`. Identify model/version in the linked rating evidence. When claiming `review_kind=independent_blind_review`, use distinct rater identities and `blind_to_first_score=true` on the second record.
- Any dimension difference greater than one band or crossing the 3/4 boundary needs `resolution.method=evidence_based_reconciliation` or `fresh_comparable_task`, with `evidence_ref`. Arithmetic averaging does not resolve the disagreement.

Saved performance responses must retain the original answer or its specific evidence reference, actual conditions, validity/exposure status and assessment time; missing evidence stays pending. Ratings cannot predate that response. Speaking response records must retain actual observable audio references for a complete `delivery` score. A transcript can support a limited text-level review; keep unavailable acoustic dimensions null. Prepare the rubric and example interpretation before answers, and collect actual performance and review evidence afterward.

## 5. Private reports and preserved history

Attach one `--quality-review` and one `--quality-form` for each review when rendering through `learning_engine.py`. Reports require precise form and checkpoint bindings, refuse duplicate or mismatched inputs, and show only safe summary counts, review dates, review type and unresolved status. Item answers, assessor scripts, evidence quotations and raw response text are not exported into the quality summary.

`recorded_review_complete` does not change an assessment score or a mastery state. `needs_review` does not mean zero ability. Keep unresolved interpretations visible and route the next teaching decision to the relevant evidence; do not launch a new full diagnostic merely because an older form lacks one of these review records.

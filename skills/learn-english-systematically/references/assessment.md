# Assessment protocol · 1.0.0

## Goal-driven extension in teaching version 1.4.0

For a **new** goal, read [goal-assessment.md](goal-assessment.md) first. Declare observable target tasks, conditions, criteria, task sampling and weights before scored responses. A new formal goal may opt into `assessment_mode: goal_referenced_v1`; this uses its declared goal-task plan, rather than requiring the same generic item counts for travel, professional reading, academic writing and every other purpose. The fixed counts below remain the versioned comprehensive blueprint and the contract for existing sealed goals/forms. Do not migrate an in-progress assessment by silently changing its questions or denominator.

Always report work actually assessed: original points and maxima, an available-evidence goal-weighted score when weights exist, coverage of the full target, and concrete learning needs. Missing oral evidence does not prevent a reading/writing/listening result. Separately state whether all required criteria have been assessed and met. The goal score describes performance on the declared tasks; it is not course completion, retained mastery, a universal proficiency score, or an externally certified grade. Historical proposed weights may be used for an explicitly labelled planning summary without rewriting original grades.

Add an actual vocabulary instrument using [vocabulary-assessment.md](vocabulary-assessment.md) when vocabulary quantity is requested or needed. The bundled core-word sampling route and imported full VST route measure named constructs with different units. Do not replace measurement with a claim that no instrument exists, or substitute a material-frequency audit for a learner test.

## Contents

1. Scope and scientific limits
2. First-use sequence and routing
3. Fixed assessment blueprints
4. Form generation, freezing and administration
5. Audio and missing-data rules
6. Scoring rubrics and mastery
7. Comparison, dashboards and goal changes
8. AI review and evidence records
9. Sources

## 1. Scope and scientific limits

Use this protocol with [the test blueprint](../assets/assessment-blueprint.json) and [the assessor's specimen bank](../assets/item-specimens.json). This is a CEFR-descriptor-referenced, criterion-based **instructional diagnostic and goal-verification system**. It is not a validated standardized examination, a CEFR certification, or an IELTS/TOEFL score predictor.

Evidence supports matching assessment to purpose, sufficient sampling, transparent criteria, repeated evidence, feedback used to change teaching, and checking transfer and retention. **The counts, routing cutoffs, 80% threshold, 3/4 rubric threshold and elapsed 7 × 24-hour interval below are versioned design defaults. Research does not establish them as universally optimal or sufficient to guarantee a particular accuracy.** Do not call the bank calibrated, calculate an invented reliability coefficient, or assign a numerical confidence probability from AI self-confidence.

CEFR provides descriptors and proficiency profiles, not permission to convert arbitrary quiz percentages to A1–C2. A descriptor tag is an author judgement about the intended task. Claims of validated CEFR linkage require standard-setting and validation evidence absent from this personal system. Report provisional, skill-specific descriptor evidence and its conditions. Do not infer the user's broad proficiency from previous casual conversation.

The framework and decision logic stay stable during a learner's goal version. Content, task topics and scaffolding can adapt within that logic. Changing a threshold, rubric or aggregation rule requires a new assessment version and an explicit comparison break.

## 2. First-use sequence and routing

1. Establish the overall purpose, finite real-world outcomes, available weekly time, desired date, and usable text/audio modalities. A desired deadline is a planning constraint, not evidence that the goal can be achieved in that time.
2. Translate the purpose into a versioned goal contract. Specify audience, situation, task, assistance allowed, success criteria, critical facts, evidence modality, weight and required/optional status for each atomic outcome. Freeze the contract before progress is calculated.
3. Explain in plain language that the diagnostic is for teaching decisions, may be split, and uses AI-assisted assessment. Give one unscored format example. Automatically begin the next feasible diagnostic item after the goal is established; do not ask again whether the user wants the promised test.
4. Administer the 12-item unscored routing screen. Routing results never enter the composite or certify mastery. Use its six language items and six short-reading items separately; do not infer listening or speaking from written screening.
5. Select an entry difficulty for each skill, using the screen, the user's self-report and an initial unscored sample in that modality. If no useful evidence exists, start with an accessible everyday A1–A2-oriented task, not a difficult task selected to expose failure. Self-report is a starting suggestion only.
6. For a six-item routing set: 0–2 successful responses suggests an easier adjacent task set; 3–4 suggests the current range; 5–6 suggests an adjacent harder check. Permit at most two routing adjustments in a sitting. These are heuristic routing rules, not IRT/CAT and not CEFR cut scores. A changed reading route does not change the speaking route.
7. Administer the formal blueprint in four resumable blocks. After each block and on resumption, reconcile submitted answers, the saved next block and the first unanswered, unexposed item. Briefly explain the next step and directly administer the next feasible required diagnostic item after the form checks; do not ask the learner to choose between continuing the agreed diagnostic and optional remediation. Respect the exceptions in step 8. If floor/ceiling effects or conflicting samples remain, add a small tagged confirmation set or a new performance task. Keep these separate from the frozen form; do not silently change its denominator. An unresolved boundary remains a range or `insufficient_evidence`.
8. Freeze the baseline after the scheduled diagnostic, distinguishing complete, partial and technically unavailable components. A single baseline success is **provisional**, not stable mastery. When a required modality is unavailable, complete other feasible required diagnostic components first. If no remaining required component can currently be administered, teaching may proceed from available evidence while the baseline remains incomplete; record the actual obstruction and precise resume point. Respect explicit requests to pause, change the activity or ask a specific question, as well as fatigue and time limits. Preserve submitted answers, keep practice and corrected repeats outside independent baseline evidence, and resume remaining diagnostics when conditions permit.

Before testing, show `not_assessed`, not a synthetic score. As soon as requested results or a completed diagnostic block exist, report their actual scores and useful implications. At diagnostic handoff, explain the goal score, coverage, strengths, gaps and resulting course decisions before teaching. A missing component cannot justify withholding completed results; saving a baseline or displaying completion alone is not report delivery.

## 3. Fixed assessment blueprints

### Initial diagnostic

| Component | Quantity | Coverage | Typical duration |
|---|---:|---|---:|
| Unscored routing | 12 short items | 6 language + 6 reading | 5–8 minutes |
| Language support | 24 scored items | 6 contextual vocabulary, 6 collocation/chunks, 8 grammar, 4 pragmatics | 12–16 minutes |
| Reading | 4 texts × 5 items = 20 | different purposes and genres; gist, detail, reference/cohesion, inference/intent, action/synthesis | 15–20 minutes |
| Listening | 4 audio sources × 5 items = 20 | different speakers/functions; gist, detail, relations, intent, action | 15–20 minutes |
| Speaking | 3 performance tasks | short presentation, genuine interaction, information mediation | 10–15 minutes |
| Writing | 2 performance tasks | functional message, explanation or synthesis | 15–25 minutes |

Formal total: **64 objective/short-answer items plus five performance tasks**. The 12 routing items are additional and unscored. Estimated 70–95 minutes is a scheduling estimate; novices, accessibility needs and topic complexity can change it. Use four blocks: language support; reading; listening; speaking and writing. Split the final block further when needed. Never impose a long single sitting simply to preserve a timetable.

For initial language items use four easier, sixteen core and four stretch items. For reading/listening use one easier source, two core and one stretch source, with five items each. These are author-labelled difficulty strata, not empirically calibrated bands. Record exact strata. At the lowest level, adapt intended inference to simple contextual meaning; record the adaptation and do not pretend it samples advanced inference.

The five source-task functions need not each be a multiple-choice item. Use a mixture of selection, short answers, matching and reconstruction where it suits the construct. Do not overcount recognition as independent production. If a source cannot support five clear items without triviality or answer dependence, replace it during QA.

Speaking task types:

- S1: explain or recount familiar information, with limited preparation and no model answer.
- S2: information-gap interaction requiring the learner to initiate, respond, clarify and agree a next step. Freeze the interlocutor facts and four to six natural follow-up opportunities; do not supply the answer through the questions.
- S3: relay a short source accurately to a specified recipient. If the source is written, score mediation and oral production; do not count it as listening. Tag dual-skill tasks explicitly and avoid duplicating their weight in the composite.

Writing task types:

- W1: a practical message with three or four required information points.
- W2: an explanation, comparison, short report or summary requiring organisation and audience fit.

Length/time constraints are set by the selected descriptor range and then frozen per form. Indicative length bands: A1-oriented W1 15–30 words/W2 40–60; A2–B1-oriented W1 40–60/W2 100–140; B2+ tasks require appropriately longer or denser text. These are task design cues, not CEFR official word limits. A shorter complete response can still meet the task; do not grade word count as proficiency.

### Formative lesson checks

Use a small number of checks suited to the lesson budget, plus changed-context application after teaching. New-content lessons start with comprehensible input, necessary vocabulary, explanation and a worked model; they do not open with an untaught question set. Retrieval at the start is reserved for previously taught content. Record prompts and assistance. A supported answer is valuable learning evidence but not an independent mastery pass. Use feedback to change teaching and provide a repair opportunity before moving to unrelated new questions.

### Stage review

- 12 language-support items: vocabulary/chunks 6, grammar/pragmatics 6.
- Reading: 2 sources × 4 items = 8.
- Listening: 2 sources × 4 items = 8.
- Speaking: 2 tasks, including interaction and one selected presentation/mediation task.
- Writing: 1 task.
- Total: **28 objective/short-answer items plus three performance tasks**, normally 35–50 minutes, split when needed.

Build approximately 50% of scoring opportunities around current-stage outcomes, 30% around cumulative learned outcomes, and 20% around transfer to unfamiliar material. Allocate integer counts before administration and record actual proportions; never claim that every tiny form has exact percentages. All transfer tasks must still assess taught or prerequisite capabilities rather than surprise knowledge. A first-stage cumulative category refers to prerequisites confirmed in the initial diagnostic.

### Delayed retention check

Default 168–336 elapsed hours (7–14 × 24 hours) after a stage's first success: 6–10 cumulative retrieval items plus at least one new-context performance task, targeted to the outcomes being verified. This sample does not by itself verify every outcome of a large stage. Preserve untested outcomes as pending. For mastery credit, the two successful evidence occasions must be at least 168 fully elapsed hours (7 × 24 hours) apart; a delayed test conducted sooner can guide teaching but cannot satisfy that rule.

### Final assessment

For a comprehensive goal, use **the same 64-objective-plus-five-performance blueprint** as the full diagnostic, with new materials at the frozen **target task difficulty** and the final goal's conditions. Initial routing may have selected easier tasks, so initial and final raw percentages are not automatically comparable. Present fixed-outcome attainment and descriptor evidence across the whole programme; compare raw task scores only when the conditions and blueprint support it.

For a newly frozen specialized goal, record `required_assessment_domains` before teaching or final assessment. It must include language support, every positive-weight skill and every skill used by a required goal outcome. Each included domain retains its full original blueprint count, rubric and evidence rules; zero weight alone never waives an outcome's required evidence. An explicit reading-only scope can therefore require `language` and `reading`. Legacy frozen goals without this field retain the complete five-domain requirement. Preserve their digest and old test meaning; a changed scope requires a new goal version. Label the result as completion of that specialized goal, not comprehensive English proficiency.

Final exit requires all required goal outcomes to have verified mastery evidence, all critical final tasks to pass, and a delayed successful verification of required outcomes. A sample final test cannot manufacture missing evidence for an untested outcome. After a failed exit check, give a specific bounded remediation plan; the curriculum policy determines its maximum cycles. Do not automatically append endless stages.

## 4. Form generation, freezing and administration

The bundled specimens are a **small original demonstration bank**, not enough to administer all full forms and not a standardized item bank. When more items are needed, generate original items to the JSON specifications. Do not reproduce copyrighted live exam material.

Before showing any scored task:

1. Create a unique `form_id`, blueprint/version, intended descriptor range, outcome map, complete materials, audio plan, questions, answer key, acceptable variants, score maxima, critical facts, performance rubric, difficulty labels and allowed assistance.
2. QA the assembled form against the blueprint: exact counts, construct coverage, correct answers, no unintended ambiguity, accessibility, source-to-question alignment, cueing and answer leakage. Solve objective items without the supplied key in a second pass where possible, then reconcile before freezing. For listening, QA the **actual playable recording** against the script; a script alone is not a ready listening test.
3. Freeze the form and private assessor key in a persistent assessment record, with version or content hash. Freezing means a recoverable pre-response snapshot, not merely saying that it is frozen. Keys are withheld during the assessment, not kept in a secret system against the learner; they may be shared afterward.
4. Build the learner view from an allowlist: show only current task instructions, the stem, options if present, the reading text when applicable, and any declared response conditions. Present verified audio separately for listening. For information-gap tasks show only the learner’s role and the partner’s next natural turn. Keep keys, accepted answer variants, assessor scripts, interlocutor facts, task-specific anchors, critical-fact lists and model responses out of learner-facing chat, downloads and dashboards while the form is active. Present only the current learner-facing material and questions. Save actual responses and conditions as the learner proceeds. Do not adapt the correct answer after seeing the learner's response.
5. If the learner has already seen the answer/model, or has practiced the exact item, mark it `exposed` and exclude it from independent baseline/mastery evidence. Produce and QA a new same-specification item. Same specification does not establish statistical equivalence.
6. If an item is defective, preserve its original record, mark it `invalid`, explain the correction briefly, and administer a replacement matched to the frozen specification. Recompute explicitly; never silently change the denominator.

If no audio channel is available, freeze and administer the complete available-domain subset with audio explicitly pending. Freeze and check the missing audio supplement against the same blueprint before its first administration. When recovering a paused form, retain each submitted answer and resume at its first unanswered, unexposed item. If a persistent pre-response snapshot cannot be stored even as a learner-controlled separate file, offer practice or unscored routing, and resume formal scoring when it can be frozen.

Keep diagnostic, practice, stage and final exposure lists. Obtain independent responses before corrective instruction; while a formal form is active, feedback must not cue remaining scored items. A corrected repeat is practice and cannot replace the original result. Formal or delayed checks must not be immediately preceded by teaching their target answers or expressions and then labelled unsupported retention. In ordinary lessons, give correctness feedback, acceptable answers, reasons and repair opportunities; test-key restrictions must not suppress classroom teaching. Stop for fatigue or interruption, preserve completed responses, and resume unexposed items later. Record changes to time/conditions that affect comparison.

## 5. Audio and missing-data rules

Listening requires actual heard audio. Hide transcripts/captions until the response is submitted. Predeclare playback count and speed; allow the same count on comparable forms. A transcript read silently measures reading. If the platform cannot play audio, set listening to `null` with `not_assessed_audio_unavailable`; complete other components and queue a genuine audio session.

Speaking pronunciation, prosody, pausing and acoustic fluency require accessible raw audio. A text transcription permits content/language assessment only. Typed conversation is written interaction. Both may be used for learning, but neither is a complete speaking assessment. If audio was heard live but cannot be archived, record that limitation; another AI must not claim to have independently listened to it. ASR errors are not automatically pronunciation errors, and successful ASR is not proof of clear pronunciation.

Distinguish learner nonperformance from technical absence. A valid administered task with an explicit inability to respond can score zero; a task not administered, unavailable audio, interruption or corrupt evidence is `null`. Never turn missing values into zero to calculate an average, and never redistribute missing skill weights to make an incomplete overall score look complete.

## 6. Scoring rubrics and mastery

### Objective and short-answer scoring

Use the frozen answer key and per-item rule (normally 0/1; explicitly defined partial credit when needed). Accept meaning-equivalent correct short responses. For comprehension, do not deduct for minor spelling/grammar that does not alter the intended meaning unless language accuracy was explicitly part of the construct. Critical facts, such as who does what, negation, quantity, date or price, must be labelled before administration.

### Universal task-relative 0–4 anchors

| Score | Meaning within the specified task, difficulty and conditions |
|---:|---|
| 0 | A valid attempt provides no relevant scorable communication, or the learner cannot respond. Technical absence is null. |
| 1 | Core information is missing/wrong; substantial support is required; the task is not accomplished. |
| 2 | Partial accomplishment; important information or control is unreliable; noticeable support or clarification is needed. |
| 3 | The task is independently accomplished under the stated conditions; minor errors do not obstruct essential meaning. |
| 4 | The task is accomplished consistently, clearly and appropriately, including relevant variation or follow-up. |

All recorded performance dimensions use exactly four canonical keys: `task`, `delivery`, `organization`, `language`. The same keys apply to speaking and writing; their modality-specific meanings are fixed below.

| Canonical key | 口语含义 | 写作含义 |
|---|---|---|
| `task` | 任务达成、信息准确与完整 | 任务达成、信息准确与完整 |
| `delivery` | 可理解性与流利表达；必须有可听原始音频 | 语域、语气与受众适合度 |
| `organization` | 陈述组织与连贯；互动任务还含轮次、回应与澄清 | 信息组织、衔接与连贯 |
| `language` | 词汇语块和语法资源及控制 | 词汇语块和语法资源及控制 |

Define task-specific behavioral evidence under these fixed keys before administration. Interaction is required for interactive tasks; do not award it from a monologue. If acoustics are unavailable, speaking `delivery=null` and no complete speaking score is issued. Pronunciation targets comprehensibility, not a native accent. A spoken-transcript anchor may support text-level content/language judgments but cannot supply delivery evidence.

An accurate, concise written response can outperform an unnecessarily elaborate one. Do not reward obscure vocabulary, accent prestige, verbosity, or knowledge unrelated to the language target.

For a complete formal performance task, score all four dimensions and calculate `(task + delivery + organization + language) / 16 * 100`; any missing required formal dimension makes the task score null. An atomic goal uses its frozen `required_dimensions` and checks every required dimension separately for mastery. This internal 0–100 value is a target-task performance index, not a universal proficiency or CEFR score. Averaging cannot hide a failed required dimension.

### Atomic-outcome mastery gate

An atomic outcome is `retention_verified` only when **all** conditions hold:

- Two successful independent evidence occasions target that same outcome and its specified target conditions.
- The occasions use distinct, previously unpracticed task materials and genuinely different contexts, with different task_fingerprint and context_id values, and are separated by at least 168 fully elapsed hours (7 × 24 hours).
- No unallowed cue, translation, model answer or AI completion assisted the scored performance. Record ordinary goal-permitted tools separately; an outcome intended to be tool-free cannot be verified with tools.
- For an objective evidence occasion: score ratio is at least 0.80 and all predeclared critical facts are correct. Use at least five meaningful scored opportunities where objective scoring is used to certify the outcome; for receptive constructs sample more than one stimulus when feasible. A single correct guessed item is insufficient.
- For a performance evidence occasion: every required dimension is at least 3/4 and there is no critical meaning-changing error.
- If the outcome requires both receptive and productive evidence, both gates are satisfied. A vocabulary recognition result cannot substitute for speaking evidence.
- Required raw evidence and conditions are available, the item is valid/unexposed, and there is no unresolved scoring dispute.

A first success, including at baseline, is `provisional`. Practice can show improvement but does not manufacture a mastery pass. A later **valid, reviewed failure under the required conditions** sets the current outcome status to `not_met` (需补强); subsequent evidence must again accumulate two qualifying successes separated by at least 168 fully elapsed hours. Preserve every earlier response, passed assessment and historical achievement. This current-status rule does not mean that one failure proves permanent forgetting. An unresolved scoring dispute or unclear testing conditions creates `needs_review` (待复核), not a confirmed failure; resolve it through evidence review or a fresh comparable task before judging. Due-for-review is a scheduling status, not automatically a failed ability score, and time elapsed alone never erases achievement.

## 7. Comparison, dashboards and goal changes

Freeze goal weights before scored assessment. For a full general profile, the illustrative default performance composite weights listening, reading, speaking and writing equally at 0.25 each; language-support results remain visible as diagnostics rather than being double-counted. Use a different explicit goal-derived weight vector only before administration. These weights are design choices, not research-established weights. Any capability deliberately outside the goal has weight zero, with that scope visible. It must not disappear merely because its score is unavailable.

Compute the official target-performance composite only when every positive-weight component has a valid complete score. Otherwise display `null` and assessed coverage. An optional observed-components summary must be separately labelled partial and must not resemble the official composite. Never substitute previous scores for missing current scores without an explicit date label.

### Learner-facing diagnostic handoff

Explain these results in language the learner understands; do not merely link a dashboard or announce that the assessment is complete:

| Report item | Required explanation |
|---|---|
| Overall result | The composite, frozen weights and scale, or the exact reason it cannot yet be calculated; distinguish assessment coverage from score. |
| Five domains | Language support, reading, listening, speaking and writing: actual scored results, maxima or valid normalized scores, date and conditions. Show missing, invalid or out-of-scope domains explicitly; none is a synthetic zero. |
| Strengths and gaps | What the learner actually did successfully or struggled with, linked to original responses; explain the most important correction and its teaching consequence. |
| Teaching placement | A provisional, skill-specific interpretation against identified CEFR descriptors and observed task conditions. Intended task difficulty is not an automatically awarded learner level; this is not certification or an external-exam equivalence. |
| Vocabulary | Name the independent vocabulary instrument, version, construct and units if actually administered; otherwise state “not separately measured.” Explain useful observed vocabulary gaps without inventing a total. |
| Course implications | Why the first units address these gaps, how they serve the agreed real-world outcomes, and which evidence remains pending. |

Preserve original responses and scores. Report commentary may use the optional, read-only `diagnostic.interpretation`: `review_status` (`reviewed` or `single_rater_disclosed`), nonempty `reviewer`, timezone-aware `reviewed_at`, and `skills[]` with `domain`, `summary`, `strengths[]`, `gaps[]`, `evidence_refs[]`, optional `descriptor_refs[]` and `descriptor_comment`. Evidence references must bind to existing IDs/references in this diagnostic. A descriptor comment requires its descriptor sources. This annotation does not change any score, weight, validity decision or mastery result; use the normal explicit revision path for confirmed scoring defects. `learning_engine.py render` consumes reviewed, bound commentary and identifies missing interpretation; it does not generate a level or a vocabulary measurement.

### Choosing a supplemental vocabulary diagnostic

The initial language-support items and personal word list are not a vocabulary-size test. Do not extrapolate from their accuracy, number of unknown words or an improvised mini-quiz. Keep any supplemental diagnostic separate from the frozen baseline, and do not repeat that baseline or delay feasible teaching while waiting for a vocabulary estimate.

- To locate gaps across word-frequency bands, use an appropriate documented VLT/updated VLT version and report the bands; its “levels” are frequency bands, not CEFR levels. Nation's current resource page recommends VLT for EFL learners below approximately 5,000 words and suitable bilingual versions where English definitions would obscure the construct.
- To estimate total written receptive vocabulary, use a suitable complete VST version under its documented conditions. Apply only that version's scoring and unit, usually word families; do not transplant its multiplier to self-authored or truncated samples. Written receptive size does not establish listening vocabulary, productive use or overall reading ability.
- Record tool/version, date, tested coverage, modality, assistance and unit. Word families, lemmas and distinct spellings are different counts. Report limitations; do not invent precision, confidence intervals or a direct word-count-to-CEFR conversion. Check the source's permission terms before reproducing its materials.

### Progress and comparisons

Verified goal attainment = `100 * sum(weights of retention_verified outcomes) / sum(all in-scope outcome weights)`. Untested outcomes have no verified contribution but remain `unknown`, not zero ability. Display evidence coverage alongside attainment. Stage attainment uses the same formula over the frozen stage subset. Course completion uses completed planned units/total planned units and is a separate metric.

Compare raw scores only within an adequately matched task/blueprint/difficulty/modality/assistance/rubric version. A shared blueprint is useful procedural consistency, **not proof of psychometric equating**. Label small changes descriptively; do not claim statistical significance. Do not graph 85% on A1-oriented tasks and 70% on B1-oriented tasks as a 15-point loss.

Use the canonical atomic-outcome states `missing` (未测或无可用证据), `not_met` (有效测试未达标、需补强), `provisional` (初步成功), `retention_verified` (延迟与迁移验证通过), and `needs_review` (评分争议或条件待核) with counts and dates. They are not probabilities. No invented confidence intervals, SEM, IRT theta, percentile rank, word-count-to-CEFR conversion or test-score equivalence.

A goal change creates a new goal version and denominator. Keep the old goal, baseline and achievements. Carry evidence forward only where the outcome, difficulty and conditions still match; otherwise mark revalidation needed. Display a version change in charts rather than silently rewriting the past.

## 8. AI review and evidence records

For baseline, stage-critical and final performance tasks: score against the fixed rubric with cited response evidence, then conduct a second review. When an independent agent/rater is available, give it the raw task, response and rubric without the first rating. More than one band of disagreement in a required dimension, or any disagreement that changes pass/fail, triggers reconciliation or a fresh task; do not hide it by averaging. Two agreeing AI raters are not empirical proof of reliability.

Calibrate interpretation using the original anchor examples before a new rater/model begins. Written speaking anchors cannot calibrate phonology or temporal fluency. Preserve model/rater and rubric versions. For a high-stakes external need, recommend an appropriately validated examination or qualified human assessment; the instructional programme can continue meanwhile.

Every assessment event stores: unique IDs; learner and goal version; framework/blueprint/form versions; task/outcome IDs; intended descriptor tags; source/material/audio references; private pre-response key reference; raw response; timestamp/timezone; assistance and preparation; actual playback/transcript exposure; item validity/exposure; all dimension scores including nulls; critical-fact results; scorer identity/version; review/dispute status; evidence status; and the reason for any missing component. Preserve originals when a score is revised.

### Executable quality records

Use [assessment quality checks](assessment-quality.md) before a new scored form and for retrospective reviews of existing forms. The separate record binds the original form and, for a completed diagnostic, the checkpoint bytes. Record the actual review time; do not relabel a retrospective review as pre-administration QA. The checker validates structure, coverage, arithmetic and record bindings. A recorded reviewer judgment is not machine-observed independence, calibrated difficulty or proof of validity. Keep missing evidence and disputed judgments visible; preserve frozen originals and use the existing explicit revision process for confirmed defects.

## 9. Sources

These support principles and boundaries, not the specific numerical defaults selected above. Core sources were reviewed on 2026-11-30; vocabulary references were checked on 2026-12-06.

- International Language Testing Association (2024). *Guidelines for Practice*. Sections 4.1–4.3 and 4.6 cover purpose, sampling, reporting, consistency and equivalence; Section 5 covers classroom assessment and actionable feedback. https://www.iltaonline.com/page/ILTAGuidelinesforPractice2024 ; official PDF: https://cdn.ymaws.com/www.iltaonline.com/resource/resmgr/docs/guidelines_for_practice/ilta_guidelines_2024.pdf
- Council of Europe (2020). *CEFR Companion Volume* and descriptor resources. Descriptors support skill profiles rather than arbitrary percentage-to-level conversion. https://www.coe.int/en/web/common-european-framework-reference-languages/cefr-descriptors ; https://www.coe.int/en/web/common-european-framework-reference-languages/cefr-companion-volume-and-its-language-versions
- Council of Europe (2009). *Relating Language Examinations to the CEFR: A Manual*. Standard setting and validation are needed for a defensible linkage. https://www.coe.int/en/web/common-european-framework-reference-languages/relating-examinations-to-the-cefr
- Cambridge English. *Quality and accountability*. Demonstrates the empirical nature of reliability, rater agreement and standard error of measurement; these statistics cannot be borrowed for this unvalidated personal diagnostic. https://www.cambridgeenglish.org/research/academic/quality/
- Ofqual (2026-01-14). *Principles of AI use in marking*. Working paper on validity, transparency and limits of AI assessment; cited for evaluation principles, not as regulatory rules for personal learning. https://www.gov.uk/government/publications/principles-of-ai-use-in-marking/principles-of-ai-use-in-marking
- Pan, S. C., & Rickard, T. C. (2018). *Transfer of test-enhanced learning: Meta-analytic review and synthesis*. Psychological Bulletin, 144, 710–756. doi:10.1037/bul0000151. Transfer depends on conditions; repeated old-item success cannot establish new-context competence. Author-hosted paper: https://rickardlab.ucsd.edu/pdf/PR_2018.pdf
- Victoria University of Wellington / Paul Nation. *Vocabulary tests* and *The Vocabulary Size Test: Information and specifications* (2012). Instrument selection, frequency bands versus total written receptive size, units and limits: https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/vocabulary-tests ; https://www.wgtn.ac.nz/lals/media/files/2012/november/vocabulary-size-test-information-and-specifications.pdf
- Webb, S., Sasao, Y., & Ballance, O. (2017). *The updated vocabulary levels test: Developing and validating two new forms of the VLT*. Frequency-band interpretation: https://doi.org/10.1075/itl.168.1.02web

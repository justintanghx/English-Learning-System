# Memory, feedback, learning load, and motivation

## Contents

1. Evidence and limits
2. Learning records and mastery states
3. Fixed review scheduler
4. Feedback and voice practice
5. Load, interleaving, and motivation
6. Return after interruption and course completion
7. Sources

## 1. Evidence and limits

Use retrieval, spaced practice, informative feedback, appropriate scaffolding, and self-regulation as stable principles. Adapt materials and support according to observed performance. A stable method does not require identical lesson lengths, difficulty, or review dates for every learner.

The strongest applicable findings are:

- **Retrieval practice:** attempt to recall or use the language before revealing the answer. Repeated retrieval after initial success can improve delayed retention. Broad evidence is strong, with direct foreign-language vocabulary experiments, but word-pair recall is not evidence of conversational competence. [S1, S2]
- **Spacing:** distribute encounters across time. A second-language meta-analysis supports spacing, but does not establish one universally optimal schedule; equal and expanding spacing were statistically equivalent in that analysis. The desired retention period and observed forgetting matter. [S3, S4]
- **Feedback:** explain the relevant error and the next useful action, then obtain a new learner attempt. Oral corrective feedback has supportive L2 evidence; its effect depends on context. More feedback, interruption, or praise is not automatically better feedback. [S5, S6]
- **Cognitive load:** provide examples and limited, relevant guidance for unfamiliar complex tasks; gradually remove support as competence grows. Excess guidance can become redundant for a more experienced learner. [S7]
- **Interleaving:** use contrasting practice to distinguish related structures or task types once the learner understands their basics. The effect depends on materials; a meta-analysis found a blocking advantage for word materials. Do not randomize every new word list and call that a proven improvement. [S8]
- **Self-regulation:** integrate brief planning, monitoring, and reflection into instruction. L2 intervention evidence is promising, but publication bias, limited subgroup evidence, and self-report measures limit precise claims. [S9]
- **Motivation and anxiety:** provide meaningful choice, achievable challenges, concrete evidence of competence, and low-risk attempts. Anxiety and L2 achievement are associated; this does not establish a simple one-way causal explanation or justify scoring personality as language ability. [S10, S11]

A 2026 classroom meta-analysis continues to support retrieval, distributed, and interleaved practice while emphasizing context and boundary conditions. Its population is primary and secondary education; its effect sizes must not be presented as expected gains for an individual adult English learner. [S12]

**All numeric scheduling, retry, and workload defaults below are transparent design rules, not scientifically established universal constants.** Keep the rules consistent within the method version. Adjust only the inputs permitted by the rules, or explicitly version a change to the method. Never advertise these settings as the optimal forgetting curve.

## 2. Learning records and mastery states

### Two independent records

For each lexical item, phrase, or form, maintain at least two tracks:

- `recognition`: understands a meaning or function from a presented written/spoken form.
- `production`: independently retrieves and uses an appropriate form from an intention, meaning, or communicative situation.

Store modality separately: `written`, `audio`, or `spoken`. Written recognition is not evidence of auditory recognition. Correct multiple-choice recognition must not automatically promote production. Reading aloud a displayed answer, copying, shadowing, and immediately repeating a model are supported practice, not independent production.

Each attempt must retain:

```text
item_id; track; modality; occurred_at; learner_timezone;
prompt_id; prompt_or_secure_reference; raw_response_or_reference;
first_attempt; hints_used; answer_visible; feedback_given;
grade; evidence_type; actual_gap_days; review_level_before;
review_level_after; next_due_at; evaluator; method_version
```

Use `evidence_type` values such as `independent_first_attempt`, `assisted_attempt`, `repaired_attempt`, `delayed_attempt`, and `transfer_attempt`. Preserve the original response before correcting it. Keep later repairs as separate events. Do not rewrite earlier scores or create missed review events retroactively.

Grade each review as:

| Grade | Observable meaning | Scheduling interpretation |
|---|---|---|
| 0 | Wrong, absent, or unable to retrieve | Relearn and return to the shortest interval |
| 1 | Correct only after a hint, model, answer exposure, or material help | Supported success; no independent mastery credit |
| 2 | Independently correct and adequate for the defined prompt | Eligible for a delayed promotion if the actual interval qualifies |
| 3 | Independently correct and meets the explicitly defined fluency/context requirement | Same maximum one-step promotion; richer evidence, not permission to skip intervals |

Do not infer response latency from text message timestamps or claim grade 3 for speech fluency without usable audio or reliable timing. An acceptable alternative expression is correct if it fulfills the prompt; a reference sentence is not the only permissible answer.

### Mastery states

| State | Entry evidence |
|---|---|
| `unseen` | No relevant learning or performance event |
| `introduced` | Encountered or explained; no independent success yet |
| `retrievable` | At least one qualifying independent success on this track |
| `retained` | Independent success after an actual gap of at least 7 days since the last logged direct practice or answer exposure on this track |
| `transfer_confirmed` | At least two independent successes in distinct, previously unpractised contexts; for production, the learner must construct the response |
| `maintenance` | Required retention and transfer evidence for this item is complete and the active course permits lower-frequency review |
| `needs_repair` | Recent evidence reveals a meaningful gap; retain the earlier history and record the specific repair need |

The 7-day and two-context requirements are design defaults. `retained` and `transfer_confirmed` describe different evidence, so retain both flags and their dates even if one display label is used. A new error does not erase past achievement; it creates a current repair flag and changes the next action.

These item states do not gate every subsequent lesson. Keep activity completion, readiness for a specific dependent task, and formally confirmed mastery separate. Readiness may permit continued learning with appropriate support; it does not create independent mastery credit. A prerequisite that still needs support blocks its dependent branch, not unrelated available lessons. See [adaptive teaching](adaptive-teaching.md) for the evidence and continuity records.

An item's state is **not** a CEFR level, a course objective pass, or a contribution to overall goal completion by itself. Objective mastery must come from the separately specified task rubric, coverage, independence, and retention requirements. Knowing a word supports a task; it does not prove the task has been mastered.

## 3. Fixed review scheduler

Before scheduling in a new runtime, run `python scripts/runtime_checks.py --timezone LEARNER_TIMEZONE` and `python scripts/review_scheduler.py --selftest`. A missing IANA database is an environment issue; keep the original track and install the runtime's required `tzdata` package or repair its database. Do not label the learner's otherwise unverified time zone invalid or claim a schedule was saved. Existing tracks with an explicit schema other than `"1.0"` are rejected without mutation; unknown fields and historical events remain intact. The main state validator also checks track identity and basic history structure. Current interval rules below are unchanged.

### Parameters and meaning

Use `INTERVAL_DAYS = [1, 3, 7, 14, 30, 60]` as the default expanding ladder. `review_level` is an integer from 0 through 5 and identifies the next required interval. Intervals are measured from the last **actual logged direct practice or answer exposure for the relevant track**, not from the date a review was planned.

Initialize a newly taught track with `review_level = 0`, `last_direct_practice_at = now`, and `next_due_at = now + 1 day`. Keep `last_promotion_local_date`, `retry_pending`, and all attempt events. Calculate elapsed time from timestamps; use the learner's time zone for the same-calendar-day promotion guard. Do not count unknown incidental encounters outside the recorded learning process as observed exposures.

Before updating `last_direct_practice_at`, compute:

```text
actual_gap_days = (attempt_time - last_direct_practice_at) / 86400 seconds
required_gap_days = INTERVAL_DAYS[review_level]
interval_qualified = actual_gap_days >= required_gap_days
same_promotion_day = local_date(attempt_time) == last_promotion_local_date
```

If timestamps or exposure history are unavailable, record `actual_gap_days = null`; do not claim delayed evidence or interval qualification. A scheduled due date is insufficient evidence that time actually elapsed without a logged intervention.

### Transition rules

1. **Grade 0:** preserve the failure; briefly reteach; set `review_level = 0`, `retry_pending = true`, and `next_due_at = actual_event_time + 1 day`. A later same-session repair remains an assisted/repaired event.
2. **Grade 1:** preserve the assisted attempt; lower `review_level` by one, with a floor of 0; set `retry_pending = true` and `next_due_at = actual_event_time + 1 day`. An assisted response cannot establish delayed independent retention.
3. **Grade 2 or 3 with a qualifying actual interval and no promotion on that local date:** advance by exactly one level, with a ceiling of 5; clear `retry_pending`; record the promotion date; schedule the next review from the actual event time using the new level's interval.
4. **Grade 2 or 3 before the required interval, including a short retry:** retain the level; clear `retry_pending` when the response is independent; record practice success without a delayed promotion; schedule the full current-level interval from this actual practice event. Early rehearsal is useful practice but resets the observed gap for a later retention claim.
5. **No same-day multi-promotion:** never advance more than one level for the same item and track on one learner-local date. Ten repetitions today cannot substitute for ten spaced successes.
6. **At the 60-day ceiling:** a qualifying independent success stays at level 5. Further review is at most one 60-day maintenance interval and only when maintenance is active. Do not create an obligation after course graduation.
7. **Overdue review:** assess the response when the learner actually returns. Use its actual interval and grade. Never penalize lateness alone, reset mastery merely for missing a date, or invent a successful review on the old due date.
8. **Cross-track exposure:** if a session reveals the answer to a production prompt, record that exposure on production as well as any recognition practice. Pure recognition success does not create production success. Keep the two schedules independent.

The scheduler determines the next practice time. It does not estimate a calibrated probability of recall. Do not display a percentage such as "92% memory stability" without a validated fitted model and supporting data.

### Queue and workload

Use the session's recorded `review_budget_minutes`. When no budget exists, use approximately one quarter of the lesson time, capped at 10 minutes; this is a planning default, not an optimal-dose claim. A very short lesson may consist entirely of a small complete review-and-use cycle.

Sort due items by: active essential objective, recent failure/assistance, due date, then item ID for stable ties. Maintain rotation so one repeatedly difficult item cannot exclude all other essential items. Estimate queue duration from the learner's recent observed review durations; if unavailable, use a clearly labelled planning estimate and update it after observation.

- When estimated due work exceeds this session's review budget, reduce new lexical/form introductions to zero except language indispensable for the current objective task.
- If the backlog would exceed two planned review budgets, stop adding optional items; reprioritize essential items, archive optional items, and simplify the next lesson's new content. Never silently enlarge the course goal or demand an unlimited catch-up session.
- Record actual minutes where available; otherwise record unknown, not fabricated precision.
- A newly noticed word enters `candidate` material until its relevance and review capacity justify active scheduling. Do not turn every unknown word into compulsory homework.
- Review dates are stored tasks. They do not imply that an external reminder or background automation has been created.

## 4. Feedback and voice practice

### Fixed correction protocol

Use: **capture original attempt → identify relevant issue → prompt self-repair → explain if needed → obtain a new attempt → vary the context → schedule delayed retrieval**.

1. Judge communicative success separately from grammar, vocabulary, pronunciation, and register.
2. During fluency practice, let the learner complete the turn unless meaning breaks down or an essential task condition is lost. During accuracy practice, address the target form promptly.
3. Prioritize one to three high-impact issues per feedback turn. This is a load-management default; do not list every possible stylistic improvement.
4. Offer a sufficiently clear self-repair prompt. If the learner cannot repair, provide the correct form and a concise explanation, then ask for a complete new response.
5. Give an unfamiliar but comparable short prompt to check whether the learner can use the change. Do not count parroting the corrected sentence as transfer.
6. Praise observable performance or useful strategy, not fixed talent, personality, or effort assumed from the transcript.
7. In assessments, follow the assessment protocol: do not coach, expose keys, or give corrective feedback before the scored response set is complete. Subsequent feedback is teaching and must not retroactively improve the original assessment score.

### Voice-specific handling

- Obtain usable original audio for auditory judgments. A transcript cannot establish pronunciation, stress, intonation, pausing, listening comprehension, or spoken fluency.
- ASR text is a fallible aid; disagreement with the transcript is not automatically a pronunciation error. Flag uncertain audio, request a fresh brief sample when necessary, and withhold unsupported scores.
- Prioritize intelligibility and task success. Do not equate a non-native accent with failure or demand accent elimination unless the learner explicitly selects a narrower pronunciation target.
- For a recurring sound, stress, or rhythm issue, provide one clear model and one focused cue; practise a short example, then a new phrase and independent communicative response.
- Distinguish reading aloud, imitation, and shadowing from spontaneous speech. These are useful practice modes, but they supply different evidence.
- For listening practice, use audio first when listening is the target. Reveal transcripts as a later support; record transcript-assisted attempts separately. Do not label reading a transcript as a listening test.
- If the environment cannot present or inspect audio reliably, teach the available components and mark the unavailable ones `not_assessed`; do not substitute text and retain the old audio labels.
- Store source/audio references only through the learner's authorized storage workflow. Never claim a recording is saved unless the storage write is confirmed.

## 5. Load, interleaving, and motivation

### Adaptive difficulty under stable rules

Use the latest two to three comparable independent attempts, where available, as one source of context. This is a planning heuristic, not a requirement to make the learner fail repeatedly before receiving help. Respond to a clear material problem or an explicit time constraint immediately; use a brief, low-burden probe only when its result would change the teaching decision:

- Repeated inability to complete: reduce simultaneous new elements, shorten the input, supply a worked example or a limited scaffold, and retry with a new prompt.
- Completion with substantial help: keep task difficulty broadly stable while gradually withdrawing help.
- Stable independent success across contexts: increase one principal challenge dimension, such as information length, time constraint, unfamiliar topic, or listening variety.

Change one major difficulty dimension at a time when possible. Record the change so a later score difference is interpretable. A harder task can yield a lower raw score despite learning; do not describe such a comparison as decline without matched conditions.

Before changing the future course, distinguish access or audio failure, missing background knowledge, unfamiliar words or structures, auditory decoding, supported success without independent production, insufficient fluency, an essential prerequisite gap, and temporary workload. Do not diagnose a global low ability from one failed exercise. Do not keep repeating an ineffective explanation. Select a concrete support, obtain a new attempt, and record what changed and what remains uncertain. Supported success informs teaching; formal assessment evidence keeps its original conditions.

For an explicit request such as “fifteen minutes each time from now on”, update the session constraint now and schedule the unfinished activities across further sessions. Keep the logical lesson ID and cursor. A shorter session does not by itself reduce the weekly budget, change the goal, or prove that more total learning work is needed. Re-entry and retrieval may create additional work, so two short sessions are not automatically identical to one longer session. Update a longer-range forecast only with its assumptions disclosed. Spacing individual language encounters and reducing an entire programme's intensity are different interventions. [S3, S14]

Use the accepted adaptive policy for routine scaffolding, future reordering and bounded extra practice. The teacher chooses the next pedagogically appropriate action and explains it briefly; the learner supplies constraints, feedback and decisions about material tradeoffs. Within authorized limits, do not ask the learner to approve each teaching move or to choose the professional sequence. A change to outcome standards, scope, expenditure, the accepted time ceiling or a firm deadline requires a concrete revised proposal. Never silently weaken a mastery criterion to preserve an attractive progress display.

For each material adaptation, append its trigger and evidence, specific diagnosis and uncertainty, support tried, affected unfinished activities, old/new budget, authority, planned review point and exact next activity. Append the follow-up result rather than rewriting the original decision: `resolved`, `still_needs_support` or `inconclusive` must be based on observed work. Keep the original response, hint conditions and failed approaches so another AI does not repeat a failed intervention. Course planning forecasts and adaptation outcomes cannot manufacture assessment scores. Executable commands and archive fields are specified in [adaptive teaching](adaptive-teaching.md).

Provide initial blocked examples when a category is unfamiliar. Interleave already introduced, related alternatives to train discrimination, such as past versus present reference or different ways of requesting clarification. Avoid mixing unrelated tasks merely for variety. Do not label switching between unrelated subjects as the demonstrated interleaving effect.

### Brief self-regulation loop

At the beginning, make the available time and one achievable task explicit. During difficulty, identify the likely source—sound recognition, lexical access, structure, or task understanding—before choosing a strategy. At the end, record what the learner independently accomplished and the next concrete action.

Invite concise feedback about usefulness, workload and comprehension at meaningful points. Asking whether a pace is sustainable is legitimate learner participation; asking the learner to invent the next stage after every assessment is not a substitute for a teacher-led curriculum. Official adult curriculum and formative-assessment guidance supports responsive planning, while a complete course map keeps the intended destination visible. [S15, S16]

Allow a choice of topic within the same assessed objective. Keep scores and corrections predictable. Treat mistakes as diagnostic information. Optional ratings of effort, confidence, or difficulty may guide support but must not enter the language ability score.

Do not prescribe teaching by a visual/auditory/kinesthetic learning-style label; evidence does not establish the matching hypothesis. Respect accessibility needs and preferences while selecting modalities required by the target skill. [S13]

Do not use streak loss, guilt, public ranking, or endless escalating goals as the primary motivation system. Show evidence-backed change and the finite remaining work. Do not claim that low anxiety alone produces proficiency or diagnose psychological conditions from learning behavior.

## 6. Return after interruption and course completion

After a gap of at least 14 days, or an interruption that makes the evidence stale for the planned next task, begin with a small return check: three to five representative retrieval items plus one brief task from the current stage, within available modalities. These counts are design defaults. Select both a recently taught essential item and an earlier essential item; use independent first attempts. This check guides resumption and is not a replacement for the formal stage assessment.

Keep baseline and historical records unchanged. Resume at the nearest supported task level; do not automatically restart the course or grant assumed retention. Use the normal scheduler for actual item results. If the task check exposes broader uncertainty, trigger the assessment protocol's targeted verification rather than fabricating a new overall level.

Keep core objectives, optional expansion, and maintenance distinct. An interesting new word cannot silently increase the denominator of goal completion. At the planned course boundary, report demonstrated attainment and specific remaining gaps. Any remedial block must have an explicit finite scope and exit criterion under the course-planning protocol; do not silently continue forever.

Once the agreed goal is achieved, close that goal with its evidence. Offer maintenance or a new goal as optional separate modes. Never make indefinite review a condition for recognizing the already completed course.

## 7. Sources

These sources justify principles and their limitations, not the exact implementation constants above. Consult the linked original sources when making a new substantive claim. Do not convert study effect sizes into promised percentage gains in an individual's learning efficiency.

- **S1.** Dunlosky, J., et al. (2013). *Improving Students' Learning With Effective Learning Techniques*. https://doi.org/10.1177/1529100612453266
- **S2.** Karpicke, J. D., & Roediger, H. L. (2008). *The Critical Importance of Retrieval for Learning*. https://doi.org/10.1126/science.1152408 ; author copy: https://psychnet.wustl.edu/memory/wp-content/uploads/2018/04/Karpicke-Roediger-2008_Sci.pdf
- **S3.** Kim, S. K., & Webb, S. (2022). *The Effects of Spaced Practice on Second Language Learning: A Meta-Analysis*. https://doi.org/10.1111/lang.12479
- **S4.** Cepeda, N. J., et al. (2008). *Spacing Effects in Learning: A Temporal Ridgeline of Optimal Retention*. https://doi.org/10.1111/j.1467-9280.2008.02209.x
- **S5.** Lyster, R., & Saito, K. (2010). *Oral Feedback in Classroom SLA: A Meta-Analysis*. https://doi.org/10.1017/S0272263109990520 ; author copy: https://kazuyasaito.net/SSLA2010.pdf
- **S6.** Wisniewski, B., Zierer, K., & Hattie, J. (2020). *The Power of Feedback Revisited*. https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2019.03087/full
- **S7.** Sweller, J., van Merrienboer, J. J. G., & Paas, F. (2019). *Cognitive Architecture and Instructional Design: 20 Years Later*. https://link.springer.com/article/10.1007/s10648-019-09465-5
- **S8.** Brunmair, M., & Richter, T. (2019). *Similarity Matters: A Meta-Analysis of Interleaved Learning and Its Moderators*. https://doi.org/10.1037/bul0000209 ; abstract: https://pubmed.ncbi.nlm.nih.gov/31556629/
- **S9.** Chen, J. (2022). *The Effectiveness of Self-Regulated Learning Interventions on L2 Learning Achievement, Strategy Employment and Self-Efficacy*. https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2022.1021101/full
- **S10.** Teimouri, Y., Goetze, J., & Plonsky, L. (2019). *Second Language Anxiety and Achievement: A Meta-Analysis*. https://doi.org/10.1017/S0272263118000311
- **S11.** Bureau, J. S., et al. (2022). *Pathways to Student Motivation*. https://doi.org/10.3102/00346543211042426 ; full text: https://pmc.ncbi.nlm.nih.gov/articles/PMC8935530/
- **S12.** Ruitenburg, S. K., et al. (2026). *A Meta-Analysis of the Effectiveness and Boundary Conditions of Retrieval Practice, Distributed Practice, and Interleaved Practice in Authentic School Classrooms*. Published 29 October 2026. https://link.springer.com/article/10.1007/s10648-026-10225-5
- **S13.** Pashler, H., et al. (2008). *Learning Styles: Concepts and Evidence*. https://doi.org/10.1111/j.1539-6053.2009.01038.x ; society page: https://www.psychologicalscience.org/journals/pspi/j.1539-6053.2009.01038.x/
- **S14.** Serrano, R. (2022). *A state-of-the-art review of distribution-of-practice effects on L2 learning*. https://pressto.amu.edu.pl/ssllt/article/view/35602
- **S15.** Council of Europe. *Curriculum: adult migrant language education*. https://www.coe.int/en/web/lang-migrants/curriculum ; transferable planning principles, not an identical prescription for every occupational course.
- **S16.** British Council TeachingEnglish. *Assessment for learning*. https://www.teachingenglish.org.uk/professional-development/teachers/assessing-learning/assessment-learning ; professional guidance, not an experimental validation of this software.

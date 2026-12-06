# Rebuilt independent acceptance — passed

**413 of 413 assertions passed across 221 public CLI invocations. No failures remain in these two suites.**

This acceptance was newly reconstructed after the previous scratch harness was lost. It does not claim
byte-identical reproduction of that historical harness, and it does not reuse historical assertion counts.
All inputs are synthetic. The runner imports no repository unit-test helper and modifies no implementation.

## Executed suites

| Suite | Public CLI invocations | Passed assertions | Failed assertions |
|---|---:|---:|---:|
| Formal final-assessment applicability | 183 | 305 | 0 |
| Thirty-minute lesson delivered in fifteen-minute sessions | 38 | 108 | 0 |
| Total | 221 | 413 | 0 |

The commands actually generated proposal, acceptance, revocation and schedule deltas; restored them using
archive manifests and raw checkpoint hashes; read the successor checkpoints back; replayed the same events;
calculated metrics; and rendered HTML reports. Expected rejection commands are included in invocation counts.

## Source integrity

The before/after snapshots from both suites are identical for all **12 Python runtime scripts**. Manuals and
other documentation are outside this specifically declared runtime-source stability check. Every runtime
SHA-256 is recorded in the companion JSON.

The final `goal_management.py` source is bound to SHA-256:

`a7ee1725cd29b311832820f5c2480d948bfff93ff578a04e79365eff2f65ffb5`

Earlier receipts for 372 and 382 assertions remain separately preserved as intermediate evidence. They are
not attributed to this final source snapshot. The counts above come exclusively from this final execution.

## Formal final-assessment applicability

A compatible stage/unit restructure can use an explicitly reviewed historical final as graduation evidence.
The report and metrics expose the original source. The original assessment and form remain unchanged; a new
baseline, current composite score or score gain is not manufactured. Merely proposing a change leaves the
accepted goal, curriculum and existing facts unchanged. An equivalent restructure without the explicit
final reference does not inherit graduation.

| Scenario | Graduation ready | Applicability status |
|---|---|---|
| Accepted identical-standard restructure | true | reused |
| Equivalent restructure without explicit final reference | false | missing |
| Earlier ineligible final at the same timestamp, followed by the original passing source final | true | reused |
| Later acceptance with unchanged facts | true | reused |
| Subsequent valid failure under current goal | false | later_failure |
| Subsequent disputed observation under current goal | false | needs_review |
| Subsequent valid failure under source goal | false | later_failure |
| Late-appended source failure occurring exactly at the original final time | false | later_failure |
| Subsequent ineligible final under current goal | false | current_final_not_eligible |
| Subsequent ineligible final under source goal | false | superseded |
| Subsequent disputed final under source goal | false | needs_review |
| Explicit reference revocation | false | revoked |
| Source assessment withdrawal | false | withdrawn |
| Changed capability standard | false | missing |
| Rollback without implicit final inheritance | false | missing |
| Fresh explicit review after restoring the earlier direction | true | reused |

The public CLI also rejected missing/invalid reviews, wrong original-record or comparison digests, a review
predating the final, a baseline offered as a final, changed modality or assessment scope, and original finals
that were incomplete, disputed, nonindependent, had a failed capstone or lacked comparison specifications.
A new learning fact made the old proposal stale. A withdrawn source could not be reused. Time passing alone
was not treated as an invented fixed expiry rule.

Current-goal and source-goal subsequent failures were both tested. Later disputed or ineligible finals cannot
be hidden by the old successful reference. Revocation and withdrawal append facts while retaining the old
assessment and accepted reference history. Rollback alone gives no implicit final credit; a subsequent valid
structure review can explicitly reference the compatible original final again.

### Two distinct same-timestamp boundaries

The negative control appended a valid source-goal observation failure after reference acceptance, recording
its occurrence at exactly the original final's timestamp. Archive restore and validation remained valid.
Graduation correctly became `false`, with status `later_failure`; the original assessment, reference history
and actual minutes stayed unchanged.

The positive control placed an ineligible final before the original passing source final in the same
assessment array, with identical timestamps. The two original form hashes were different and checked against
actual file bytes. The passing source record was unchanged. Native selection still gave its original score
of 100 and graduation eligibility; the later explicit reference succeeded with status `reused`. The new goal's
baseline and current composite scores remained empty. The earlier array item was not mislabelled as a
subsequent final that superseded the passing source.

## Thirty-minute lesson and exact continuation

The frozen logical lesson remains **30 minutes**: a four-minute `act-video`, a six-minute `act-output`, and
twenty minutes of splittable practice. Its original thirty-minute schedule snapshot remains intact.

The runner saved and restored the actual synthetic four-minute video activity with the `act-output`
breakpoint. It changed future session capacity to **15 minutes**, retained the known weekly budget, and
scheduled only the unfinished 26 minutes. The completed video was not scheduled again.

After readback, the runner recorded only the six-minute output activity. Accumulated actual time became
**10 minutes**, including after repeated archive replay and despite a separate session index. The breakpoint
advanced to practice. The logical lesson remained unfinished. A refreshed schedule placed the remaining
**20 minutes** into **15 + 5 minute** sessions, and the final report agreed.

The original goal and course contract, baseline **70**, current score **100**, original forms, responses,
observations and activity evidence were retained. Schedule changes added no assessment records or mastery
observations. Local archive restore and readback correctly remained `pending_sync`; no cloud save or external
account operation was performed or claimed.

## Evidence

`REBUILT_INDEPENDENT_ACCEPTANCE.json` contains the fresh counts, scenario outcomes, source fingerprints,
harness fingerprints and digests of detailed command/check logs. It omits learner identifiers, original
answers and absolute local paths. Detailed reproducible synthetic inputs and checkpoints remain in the two
run directories. These suites verify the specified software behavior, not instructional effectiveness.

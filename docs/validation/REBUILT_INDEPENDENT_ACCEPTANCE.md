# Rebuilt independent acceptance — passed

**413 of 413 assertions passed across 221 public CLI invocations on canonical `59902`. No failures remain in these two suites.**

Receipt evaluated at **2026-12-06T01:53:39Z** (**2026-12-06 09:53:39 Asia/Shanghai**), using the new execution records in
`tools/acceptance/run-01` and `tools/acceptance/session-run-01`.

The public standalone harness was independently reconstructed after the previous scratch harness was lost.
The counts here come from this new execution of that harness; they do not reuse prior results or claim
byte-identical reproduction of the lost historical harness. All inputs are synthetic. The runner imports no
repository unit-test helper, and no runtime implementation was modified during either run.

## Executed suites

| Suite | Run directory | Public CLI invocations | Passed assertions | Failed assertions |
|---|---|---:|---:|---:|
| Formal final-assessment applicability | `tools/acceptance/run-01` | 183 | 305 | 0 |
| Thirty-minute lesson delivered in fifteen-minute sessions | `tools/acceptance/session-run-01` | 38 | 108 | 0 |
| Total | | 221 | 413 | 0 |

Both saved summaries report `passed` and `source_snapshot_stable: true`. Counts were checked against the
individual check records and command logs. The commands generated proposal, acceptance, revocation and
schedule deltas; restored them using archive manifests and raw checkpoint hashes; read the successor
checkpoints back; replayed the same events; calculated metrics; and rendered HTML reports. Expected rejection
commands are included in the invocation counts.

## Source integrity and canonical binding

The canonical source SHA-256 is:

`59902fffb0becb46b80c76fc09f96f671ebb2a662b8d10153fcfe706c08b3149`

Its recorded source Git tree is `d584dd3d52794cdb92ab3ed7494153761d98fc69`. The freeze manifest contains **32 canonical
files**. Their hashes were checked against the current files while compiling this receipt. The before/after
snapshots from both suites are identical for all **12 Python runtime scripts**, and match the runtime entries
in that canonical manifest. Manuals and other documentation are outside the runtime stability check; the
separate canonical comparison above does not claim they were monitored throughout execution.

The four runtime files changed by the unfinished-optional-work correction are bound to:

| Script | SHA-256 |
|---|---|
| `curriculum_runtime.py` | `fcc2782eec9913beb262fc9bc6d572653b6ac2596dda77e2b8381114e6d26020` |
| `adaptive_learning.py` | `4f3c07cab3944147f7361fef2ddea3b7a2bb875a8eddc79799b9d206ffa25e88` |
| `goal_management.py` | `3c4a1749d3bc0d32cd2a71b2a239831a769e154303c684077c01868630d07c8d` |
| `learning_dashboard.py` | `2883a2db69d9fb1b0ada5907c1ad2c42d80856b592086653a86f9443c9b7aa89` |

All 12 runtime fingerprints, the freeze-manifest digest and the harness fingerprints are recorded in the
companion JSON. The earlier `e398` candidate receipt remains under
[history/candidate-e398](history/candidate-e398/REBUILT_INDEPENDENT_ACCEPTANCE.md). Its evidence is historical;
the results below are derived from the new `59902` execution. This receipt covers these two CLI suites;
the separate regression, installation and optional-work-specific checks are recorded elsewhere.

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

## Evidence and reproduction

[REBUILT_INDEPENDENT_ACCEPTANCE.json](REBUILT_INDEPENDENT_ACCEPTANCE.json) records the current counts,
scenario outcomes, canonical binding, all runtime fingerprints, public harness fingerprints, and fresh
SHA-256 digests of each suite's summary, checks, findings, command log and source snapshots. It also records
the metric-file digests behind the scenario table and the short-session scenario result. Learner identifiers,
original answers and absolute local paths are omitted from this published receipt.

The executable public harness is in [tools/acceptance](../../tools/acceptance). From the repository root:

```bash
python3 -B tools/acceptance/final_applicability_acceptance.py --repository .
python3 -B tools/acceptance/short_session_continuity_acceptance.py --repository .
```

Each invocation creates a new numbered run directory. The detailed synthetic inputs, checkpoints and logs
for this receipt remain in `tools/acceptance/run-01` and `tools/acceptance/session-run-01`; their hashes are
bound above. These suites verify the specified software behavior, not instructional effectiveness.

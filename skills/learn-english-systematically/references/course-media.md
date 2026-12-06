# Media for every authored lesson and listening checkpoint

`scripts/course_media.py` produces, verifies, caches and restores actual media for arbitrary authored course packets. It has no travel/office/academic identifier whitelist. The host can batch all lesson, practice and review packets in a finite course, then produce every separate listening stimulus before sealing its checkpoint. New goals and new learners use the same packet contract.

## Production contract

`prepare_lesson(lesson, cache_root, engine="auto")` accepts a complete `english-teaching-lesson/1` packet and returns an `english-course-media-result/1` result. A ready result contains a bound copy in `packet`, `media` entries, the original packet SHA-256, a canonical production-request SHA-256, a byte-verified object receipt and actual files. The original lesson is never rewritten. The media entries satisfy `teaching_design`'s local media schema and retain exact file SHA-256, byte count, duration, rights and attribution.

Each lesson must explicitly declare `media_rights` (`original`, `permission`, `public_domain` or `open_license`) and attribution, or the host must supply those arguments from actual authorization. `media_narration`, when provided, is the lesson's authored English speech. Otherwise the producer derives English passages from the actual input, language forms/meaning/examples/usage, explanation and worked model. Chinese explanations remain in `written_support` and the complete lesson packet; an English-only voice does not pretend to pronounce them. Long narration must be split into suitable lesson packets. The current bounded renderer accepts at most 12 cards and 15 minutes per object.

Local production uses the existing FFmpeg/Flite renderer to make:

- `lesson.mp4`: English teaching cards with actual video and speech tracks;
- `narration.wav`: independently playable, nonsilent 16-bit PCM speech;
- `captions-en.vtt`: English teaching captions;
- `media-receipt.json`: the canonical request, source rights, exact file inventory, hashes and duration.

These files are synthetic teaching demonstrations. Readiness records do not claim learner playback, pronunciation approval, learner answers, competence or saved learning progress. Explicit learner actions and actual assessment evidence remain separate.

`prepare_bundle(payload, cache_root)` walks every entry in `payload.examples`, every `example.spec.lessons` (or `example.lessons`) packet and every `example.checkpoint_forms` packet. It returns a complete batch manifest with per-packet status. No fixed topic or number of lessons is assumed. A missing capability leaves the affected result pending; it does not create an empty successful file or mark the course ready.

## Separate assessment audio

`prepare_checkpoint(packet, cache_root)` supports `stimulus_specs` on the packet or its tasks. Each listening task's `input.media_ids` or `input.media_id` must match an authored stimulus specification. A stimulus has its own stable `id`, `purpose: "assessment"`, `language: "en"`, original English `narration`, explicit `rights` and `transcript_hidden_during_attempt: true`.

The assessment producer whitelists these stimulus fields. It does not copy the task's answer key, model answer, scoring rubric or explanation into the production request or audio. Each result contains **only `stimulus.wav` and a private receipt**; it has no annotated teaching video or subtitle file. The exact stimulus ID becomes the checkpoint media ID. The host presents the ordinary learner checkpoint view, which omits transcripts and reviewer material. A media archive contains private production requests and must not be handed to a learner as an unseen test resource.

The returned checkpoint is a new candidate with actual media bindings. Its old `definition_sha256`, if present, is removed so the orchestrator must freeze the final bytes. Never replace an active or archived frozen form with this candidate; use it only during new-form authoring or an explicit new version.

## Cache, portable archive and honest verification

Objects live at `objects/<request_sha256>/`. The content key includes purpose, renderer version, speech/visual specification, rights and written teaching support. Packet/goal/user identities are separate bindings, allowing identical authorized material to be reused without confusing one learner's lesson or progress with another's. A changed teaching explanation, narration or rights declaration produces a different content key. Existing object bytes are immutable; corruption is an error, not permission to silently replace an object.

`export_bundle(manifest, cache_root, new_zip)` preserves actual files, requests, packet bindings and receipts. `import_bundle(zip, new_cache_root)` restores to a new directory, checks bounded paths and sizes, rejects symlinks/duplicate/unreferenced members, and verifies every referenced object and result. All media bytes round-trip unchanged. The default limits are 32 MiB per member, 128 MiB total uncompressed data and 2,048 members. Split larger courses across archives instead of embedding unbounded video in skill source.

Restoration does not need FFmpeg. `verify_media_entry(entry, media_root)` checks the real byte hashes, request binding, rights, transcript, duration and file inventory; reads actual PCM WAV samples to reject silence; and parses MP4 audio/video track handlers, sample tables and chunk offsets into encoded media bytes. It reports `live_codec_probe: false` and `live_codec_decode: false` in that portable path. Audible evidence comes from the actual companion PCM WAV, identified by `audible_source`. Local production additionally runs FFprobe and decodes the MP4 audio with FFmpeg, rejecting empty or silent decoded speech. Neither path claims learner playback or a full linguistic pronunciation review.

The host should compare each generic-media entry's `content_request_sha256` with `lesson_request(actual_lesson)["request_sha256"]` before accepting a `produce_media` result. This prevents a real video for another lesson from satisfying the current work order. The orchestrator separately binds its work result to the precise learner, goal, course, node and source context.

An exported ZIP is portable, not automatically durable. Save it and its SHA-256 in the learner-authorized persistent location or durable course resource store, record that storage receipt and retrieval reference in the course production record, and restore it in future windows. A local file path or `cloud_sync: "not_attempted"` is not a cloud persistence claim. Original packets, requests and prepared media remain usable after a host change; new lessons can append new objects without changing historical records.

## Hosts without a local renderer

With `engine="none"`, an existing verified object is reused. If it is absent, the result is `pending` with `media: []` and an exact `produce_course_media` work order. The host can restore a saved archive, use an actually available authorized media-generation tool, or run the local renderer where supported. The module does not add paid services, require an API key, assume a tool exists, or fabricate completed media when synthesis is unavailable.

`handle_work_order(order, cache_root)` accepts the orchestrator's `produce_media` order, a checkpoint authoring context with an actual `checkpoint`, or the exact pending `produce_course_media` request. It returns the produced payload, original work-order SHA and status. For a lesson the payload includes `lesson_id`, `media` and the full media result. This is a payload for the host's real review process; the function does not invent the orchestrator's quality-review evidence or learner consent.

If an available host media tool produces the files, `accept_host_media(request, produced_directory, cache_root, producer=..., evidence_ref=..., narration_matches_request=True)` admits them only after receiving the exact `request.json`, required real media files and explicit content-review evidence. It independently inspects their bytes, streams, duration and PCM samples. Missing files, silent audio, changed requests, unexpected assessment subtitles and an absent review remain blockers. `synthetic` must truthfully identify the source of the audio. Keep assessment requests and review evidence private.

## Commands

```sh
python scripts/course_media.py batch --source authored-courses.json --cache course-media-cache --out prepared-courses.json
python scripts/course_media.py lesson --source lesson.json --cache course-media-cache --out prepared-lesson.json
python scripts/course_media.py checkpoint --source checkpoint.json --cache course-media-cache --out prepared-checkpoint.json
python scripts/course_media.py work-order --source work-order.json --cache course-media-cache --out media-work-payload.json
python scripts/course_media.py export --manifest prepared-courses.json --cache course-media-cache --out new-course-media.zip
python scripts/course_media.py import --source new-course-media.zip --out-dir restored-course-media
python scripts/course_media.py accept-host --request request.json --produced-dir actual-host-files --cache course-media-cache --out accepted-host-media.json --producer actual-tool-name --evidence-ref actual-review-reference --reviewed-narration --speech-source synthetic
```

All output JSON and ZIP paths must be new. These commands produce material and verifiable receipts; they do not write learner archives, alter frozen exams, create assessment grades, start external services or mark storage synchronization complete.

#!/usr/bin/env python3
"""Produce and preserve media for arbitrary authored course packets.

Teaching uses the existing FFmpeg/Flite composer. Assessment stimuli use a
separate audio-only path. Content-addressed objects can be exported as a
bounded portable archive and reused without synthesis dependencies. Missing
capabilities produce explicit host work orders, never fabricated ready files.
"""
from __future__ import annotations

import argparse
import array
import copy
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
import zipfile

import teaching_design
import teaching_media

REQUEST_SCHEMA = "english-course-media-request/1"
RESULT_SCHEMA = "english-course-media-result/1"
BUNDLE_SCHEMA = "english-course-media-bundle/1"
VERSION = "1.0.0"
RIGHTS = {"original", "permission", "public_domain", "open_license"}
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_BUNDLE_BYTES = 128 * 1024 * 1024
MAX_BUNDLE_FILES = 2048
HASH = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")


class MediaError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise MediaError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _safe_relative(value):
    return (isinstance(value, str) and value and "\\" not in value and ":" not in value
            and not value.startswith("/") and all(p not in {"", ".", ".."} for p in value.split("/")))


def _safe_root(path):
    path = Path(path).expanduser().absolute()
    require(not any(p.is_symlink() for p in (path, *path.parents)), "media root must not traverse symlinks")
    return path


def _new_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def _english(value):
    """Retain full English spans; Chinese explanations stay in written support."""
    if not _text(value):
        return ""
    spans = re.split(r"[\u3400-\u9fff\u3000-\u303f]+", value)
    return " ".join(s.strip(" \n\t:：;；,，()（）") for s in spans
                    if len(re.findall(r"[A-Za-z]+", s)) >= 2)


def _cards(text, limit=270):
    words, cards, current = text.split(), [], []
    for word in words:
        require(len(word) <= limit, "narration contains an unrenderable long token")
        if current and len(" ".join([*current, word])) > limit:
            cards.append(" ".join(current)); current = []
        current.append(word)
    if current:
        cards.append(" ".join(current))
    require(cards and len(cards) <= 12, "split long material into bounded lesson packets (at most 12 media scenes)")
    return cards


def lesson_request(lesson, *, rights=None, attribution=None):
    errors = teaching_design.validate_lesson(lesson)
    require(not errors, "; ".join(errors))
    rights = rights or lesson.get("media_rights") or lesson.get("input", {}).get("rights")
    require(rights in RIGHTS, "explicit adaptation rights are required for this lesson's media")
    attribution = attribution or lesson.get("media_attribution") or lesson["input"]["source_note"]
    require(_text(attribution), "media attribution is required")
    explicit = lesson.get("media_narration")
    if explicit is not None:
        require(_text(explicit) and not re.search(r"[\u3400-\u9fff]", explicit),
                "media_narration must be actual English narration; retain Chinese in written support")
        narration = explicit.strip()
        narration_source = "authored_media_narration"
    else:
        parts = [_english(lesson["input"]["content"])]
        for point in lesson["language_points"]:
            form = point["form"] if re.search(r"[A-Za-z]", point["form"]) and not re.search(r"[\u3400-\u9fff]", point["form"]) else ""
            parts.append(" ".join(x for x in (form, _english(point["meaning"]), _english(point["example"]), _english(point["usage_note"])) if x))
        parts.extend((_english(lesson["explanation"]), _english(lesson["worked_model"]["answer"])))
        narration = "\n\n".join(x for x in parts if x)
        narration_source = "derived_from_authored_input_language_explanation_model"
    require(_text(narration) and re.search(r"[A-Za-z]", narration), "author actual English narration for this lesson")
    support = {key: copy.deepcopy(lesson[key]) for key in
               ("title", "objective", "why_this_lesson", "input", "language_points", "explanation", "worked_model", "review_prompt")}
    explanation = lesson["explanation"]
    require(len(explanation) <= 2400, "split the written explanation into a shorter lesson packet")
    cards = _cards(narration)
    # The composer renders English cards; complete bilingual source sections
    # remain attached as written support and in the unchanged teaching packet.
    spec = {"schema": teaching_media.SCHEMA, "id": "course-media", "purpose": "teaching",
            "title": lesson["title"], "objective": lesson["objective"], "rights": rights,
            "attribution": attribution, "language": "en", "speed": lesson.get("media_speed", .9),
            "scenes": [{"heading": "Teaching model " + str(i + 1), "screen_text": text,
                        "narration": text, "explanation": explanation} for i, text in enumerate(cards)]}
    require(not teaching_media.validate(spec), "; ".join(teaching_media.validate(spec)))
    content = {"schema": REQUEST_SCHEMA, "producer_version": VERSION, "purpose": "teaching",
               "specification": spec, "written_support": support, "narration_source": narration_source,
               "transcript_visibility": "teaching", "required_streams": ["audio", "video"]}
    return {**content, "request_sha256": digest(content),
            "binding": {key: lesson[key] for key in ("id", "course_id", "goal_id", "node_id")},
            "source_packet_sha256": digest(lesson)}


def stimulus_request(packet, stimulus, *, attribution=None):
    require(isinstance(packet, dict) and _text(packet.get("id")), "assessment packet identity is required")
    require(isinstance(stimulus, dict) and ID.fullmatch(str(stimulus.get("id", ""))), "stimulus needs a safe stable id")
    require(stimulus.get("purpose") == "assessment" and stimulus.get("language") == "en",
            "assessment stimuli need purpose assessment and English narration")
    require(stimulus.get("transcript_hidden_during_attempt") is True, "assessment transcript must be withheld during the attempt")
    require(stimulus.get("rights") in RIGHTS, "assessment adaptation rights are required")
    narration = stimulus.get("narration")
    require(_text(narration) and len(narration) <= 12000 and re.search(r"[A-Za-z]", narration)
            and not re.search(r"[\u3400-\u9fff]", narration), "provide bounded English stimulus narration, without answers or teaching commentary")
    rate = stimulus.get("speed", .9)
    require(type(rate) in (int, float) and math.isfinite(rate) and .65 <= rate <= 1.2, "stimulus speed is outside supported range")
    spec = {"id": stimulus["id"], "purpose": "assessment", "language": "en", "narration": narration,
            "rights": stimulus["rights"], "attribution": attribution or stimulus.get("attribution") or "Original authored assessment stimulus",
            "speed": rate, "transcript_hidden_during_attempt": True}
    # No answer key, model answer, scoring rubric or explanatory subtitle is
    # admitted into the synthesis specification or learner-facing audio file.
    content = {"schema": REQUEST_SCHEMA, "producer_version": VERSION, "purpose": "assessment",
               "specification": {key: value for key, value in spec.items() if key != "id"},
               "transcript_visibility": "teacher_only", "required_streams": ["audio"]}
    return {**content, "request_sha256": digest(content),
            "binding": {"id": stimulus["id"], "packet_id": packet["id"],
                        **{key: packet[key] for key in ("course_id", "goal_id", "node_id") if key in packet}},
            "source_packet_sha256": digest(packet)}


def _request_content(request):
    return {key: value for key, value in request.items() if key not in {"request_sha256", "binding", "source_packet_sha256"}}


def validate_request(request):
    require(isinstance(request, dict) and request.get("schema") == REQUEST_SCHEMA, "unsupported course media request")
    require(request.get("producer_version") == VERSION and request.get("purpose") in {"teaching", "assessment"}, "unsupported producer or purpose")
    require(HASH.fullmatch(str(request.get("request_sha256", ""))) and digest(_request_content(request)) == request["request_sha256"], "media request content changed")
    require(HASH.fullmatch(str(request.get("source_packet_sha256", ""))), "media request must bind its original packet")
    require(isinstance(request.get("binding"), dict) and ID.fullmatch(str(request["binding"].get("id", ""))), "media request needs an exact safe packet/stimulus binding")
    spec = request.get("specification", {})
    if request["purpose"] == "teaching":
        require(not teaching_media.validate(spec), "; ".join(teaching_media.validate(spec)))
        require(request.get("transcript_visibility") == "teaching" and request.get("required_streams") == ["audio", "video"], "teaching request streams/visibility changed")
    else:
        require(set(spec) == {"purpose", "language", "narration", "rights", "attribution", "speed", "transcript_hidden_during_attempt"}, "assessment synthesis specification must contain only stimulus fields")
        require(spec.get("purpose") == "assessment" and spec.get("language") == "en" and spec.get("rights") in RIGHTS
                and spec.get("transcript_hidden_during_attempt") is True and _text(spec.get("narration"))
                and len(spec["narration"]) <= 12000 and re.search(r"[A-Za-z]", spec["narration"])
                and not re.search(r"[\u3400-\u9fff]", spec["narration"])
                and _text(spec.get("attribution")), "invalid assessment-only narration")
        rate = spec.get("speed")
        require(type(rate) in (int, float) and math.isfinite(rate) and .65 <= rate <= 1.2, "invalid assessment speech speed")
        require(request.get("transcript_visibility") == "teacher_only" and request.get("required_streams") == ["audio"], "assessment must stay audio-only with hidden transcript")
    return request


def _wav_info(path):
    with wave.open(str(path), "rb") as source:
        require(source.getcomptype() == "NONE" and source.getsampwidth() == 2, "portable audio must be 16-bit PCM WAV")
        channels, rate, frames = source.getnchannels(), source.getframerate(), source.getnframes()
        raw = source.readframes(frames)
    require(channels in (1, 2) and rate > 0 and frames > 0 and len(raw) == frames * channels * 2, "audio PCM is empty or truncated")
    samples = array.array("h"); samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()
    peak = max((abs(value) for value in samples), default=0)
    require(peak > 8, "silent PCM is not an audible demonstration")
    return {"streams": ["audio"], "duration_seconds": frames / rate, "audible_pcm": True,
            "pcm_peak": peak, "sample_rate": rate, "channels": channels}


def _mp4_streams(path):
    """Inspect real ISO BMFF track handlers without claiming codec decoding."""
    raw = Path(path).read_bytes()
    require(len(raw) >= 16 and raw[4:8] == b"ftyp", "video is not an ISO BMFF MP4 file")
    streams, media_ranges, chunk_offsets, sample_counts = set(), [], [], []
    def walk(start, end, depth=0):
        require(depth <= 8, "media container nesting exceeds limit")
        cursor = start
        while cursor < end:
            require(cursor + 8 <= end, "truncated MP4 box")
            size, kind = struct.unpack_from(">I4s", raw, cursor); header = 8
            if size == 1:
                require(cursor + 16 <= end, "truncated extended MP4 box")
                size = struct.unpack_from(">Q", raw, cursor + 8)[0]; header = 16
            elif size == 0:
                size = end - cursor
            require(size >= header and cursor + size <= end, "invalid MP4 box extent")
            if kind in {b"moov", b"trak", b"mdia", b"minf", b"stbl"}:
                walk(cursor + header, cursor + size, depth + 1)
            elif kind == b"hdlr":
                require(size >= header + 12, "truncated MP4 handler")
                handler = raw[cursor + header + 8:cursor + header + 12]
                if handler == b"vide": streams.add("video")
                if handler == b"soun": streams.add("audio")
            elif kind == b"mdat":
                require(size > header + 32, "MP4 has no encoded media payload")
                media_ranges.append((cursor + header, cursor + size))
            elif kind == b"stsz":
                require(size >= header + 12, "truncated MP4 sample sizes")
                sample_size, count = struct.unpack_from(">II", raw, cursor + header + 4)
                require(count > 0 and (sample_size > 0 or size == header + 12 + count * 4), "empty or malformed MP4 sample table")
                sample_counts.append(count)
            elif kind in {b"stco", b"co64"}:
                require(size >= header + 8, "truncated MP4 chunk offsets")
                count = struct.unpack_from(">I", raw, cursor + header + 4)[0]
                width, code = (4, ">I") if kind == b"stco" else (8, ">Q")
                require(count > 0 and size == header + 8 + count * width, "empty or malformed MP4 chunk offsets")
                chunk_offsets.extend(struct.unpack_from(code, raw, cursor + header + 8 + i * width)[0] for i in range(count))
            cursor += size
    walk(0, len(raw))
    require({"audio", "video"} <= streams, "MP4 lacks actual audio/video track headers")
    require(media_ranges and len(sample_counts) >= 2 and chunk_offsets
            and all(any(start <= offset < end for start, end in media_ranges) for offset in chunk_offsets),
            "MP4 track samples do not reference actual encoded media bytes")
    return sorted(streams)


def _object_path(cache_root, request_sha256):
    require(HASH.fullmatch(str(request_sha256)), "invalid content-addressed object hash")
    return _safe_root(cache_root) / "objects" / request_sha256


def _verify_captions(path, request, duration):
    value = path.read_text(encoding="utf-8")
    require(value.startswith("WEBVTT\n"), "invalid teaching captions")
    text, last_end = [], 0.0
    def seconds(stamp):
        parts = stamp.split(":")
        require(len(parts) == 3, "captions need explicit hour/minute/second timing")
        hour, minute, second = int(parts[0]), int(parts[1]), float(parts[2])
        require(hour >= 0 and 0 <= minute < 60 and 0 <= second < 60, "invalid caption timestamp")
        return hour * 3600 + minute * 60 + second
    for block in value.strip().split("\n\n")[1:]:
        lines = block.splitlines()
        index = next((i for i, line in enumerate(lines) if " --> " in line), None)
        require(index is not None and index + 1 < len(lines), "caption cue is missing text or timing")
        timing = lines[index].split(" --> ")
        require(len(timing) == 2, "malformed caption interval")
        start, end = seconds(timing[0]), seconds(timing[1].split()[0])
        require(start >= last_end - .002 and end > start and end <= duration + .15, "caption timing does not fit actual speech duration")
        last_end = end
        text.append(html.unescape(" ".join(lines[index + 1:])))
    actual = " ".join(" ".join(text).split())
    expected = " ".join(" ".join(s["narration"] for s in request["specification"]["scenes"]).split())
    require(actual == expected, "teaching captions do not match the exact requested narration")


def _verify_object(path, expected_sha=None, *, live_probe=False):
    path = _safe_root(path)
    receipt_path = path / "media-receipt.json"
    require(receipt_path.is_file() and not receipt_path.is_symlink(), "media object receipt is missing")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    require(receipt.get("schema") == "english-course-media-object/1" and HASH.fullmatch(str(receipt.get("request_sha256", ""))), "invalid media object receipt")
    if expected_sha is not None:
        require(receipt["request_sha256"] == expected_sha, "object request binding differs")
    request = receipt.get("request")
    require(isinstance(request, dict) and digest(request) == receipt["request_sha256"], "cached production request changed")
    validate_request({**request, "request_sha256": receipt["request_sha256"], "source_packet_sha256": "0" * 64, "binding": {"id": "cache-validation"}})
    require(receipt.get("purpose") == request.get("purpose"), "cached media purpose changed")
    files = receipt.get("files")
    require(isinstance(files, dict) and files, "media object inventory is empty")
    expected = set(files) | {"media-receipt.json"}
    require({p.name for p in path.iterdir()} == expected, "media object inventory changed")
    for name, info in files.items():
        require(_safe_relative(name) and "/" not in name and isinstance(info, dict), "unsafe media object member")
        member = path / name
        require(member.is_file() and not member.is_symlink() and 0 < member.stat().st_size <= MAX_FILE_BYTES,
                "missing, unsafe or oversized media object member")
        require(member.stat().st_size == info.get("bytes") and file_hash(member) == info.get("sha256"), "media object byte fingerprint mismatch: " + name)
    audio_name = "narration.wav" if receipt["purpose"] == "teaching" else "stimulus.wav"
    require(audio_name in files, "portable nonsilent PCM proof is required")
    audio = _wav_info(path / audio_name)
    require(type(receipt.get("duration_seconds")) in (int, float) and math.isfinite(receipt["duration_seconds"])
            and 0 < receipt["duration_seconds"] <= 900
            and abs(receipt["duration_seconds"] - audio["duration_seconds"]) < .15,
            "declared duration does not match actual PCM samples")
    verification = {"method": "verified_content_bytes_container_and_pcm", "audio": audio,
                    "live_codec_probe": False, "live_codec_decode": False,
                    "audible_source": audio_name, "learner_playback_confirmed": False}
    if receipt["purpose"] == "teaching":
        require(set(files) == {"lesson.mp4", "narration.wav", "captions-en.vtt"}, "teaching object must contain only video, PCM audio and captions")
        verification["video_streams"] = _mp4_streams(path / "lesson.mp4")
        _verify_captions(path / "captions-en.vtt", request, audio["duration_seconds"])
        if live_probe:
            require(shutil.which("ffprobe"), "ffprobe is unavailable for live codec verification")
            result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path / "lesson.mp4")], capture_output=True, text=True, timeout=30)
            require(result.returncode == 0, "ffprobe cannot decode the produced video")
            probe = json.loads(result.stdout)
            require({"audio", "video"} <= {s.get("codec_type") for s in probe.get("streams", [])}, "live probe lacks audio/video streams")
            verification.update(live_codec_probe=True, duration_seconds=float(probe["format"]["duration"]))
            require(abs(verification["duration_seconds"] - audio["duration_seconds"]) < .15, "video and portable audio durations differ")
            require(shutil.which("ffmpeg"), "ffmpeg is unavailable for live codec decoding")
            decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path / "lesson.mp4"), "-map", "0:a:0", "-t", "900", "-f", "s16le", "-ar", "8000", "-ac", "1", "pipe:1"], capture_output=True, timeout=45)
            require(decoded.returncode == 0 and decoded.stdout, "MP4 audio failed actual decoding")
            samples = array.array("h"); samples.frombytes(decoded.stdout)
            if sys.byteorder != "little": samples.byteswap()
            require(max((abs(x) for x in samples), default=0) > 8, "MP4 audio stream is silent")
            verification["live_codec_decode"] = True
    else:
        require(set(files) == {"stimulus.wav"}, "assessment objects must not carry video, subtitles or answer material")
    return receipt, verification


def _pending(request, reason):
    return {"schema": RESULT_SCHEMA, "purpose": request["purpose"], "status": "pending",
            "request_sha256": request["request_sha256"], "source_packet_sha256": request["source_packet_sha256"],
            "binding": copy.deepcopy(request["binding"]), "media": [], "reason": reason,
            "work_order": {"kind": "produce_course_media", "request": copy.deepcopy(request),
                "allowed_routes": ["restore_verified_portable_bundle", "available_host_media_tool", "local_ffmpeg_flite"],
                "required_outputs": ["lesson.mp4", "narration.wav", "captions-en.vtt"] if request["purpose"] == "teaching" else ["stimulus.wav"],
                "requirements": ["Return actual authorized media bytes and the exact narration request.",
                                 "Do not infer playback, learner ability, cloud persistence or successful synthesis.",
                                 "Assessment output must be audio only; keep transcript, keys and explanations teacher-only."]},
            "learner_data_accessed": False, "cloud_sync": "not_attempted"}


def _bind_result(request, cache_root, receipt, verification, action):
    rel = "objects/" + request["request_sha256"] + "/"
    spec = request["specification"]
    transcript = "\n".join(s["narration"] for s in spec["scenes"]) if request["purpose"] == "teaching" else spec["narration"]
    media = []
    pairs = [("video", "lesson.mp4"), ("audio", "narration.wav")] if request["purpose"] == "teaching" else [("audio", "stimulus.wav")]
    for kind, filename in pairs:
        identity = ("CM-" + digest([request["binding"]["id"], kind])[:24]
                    if request["purpose"] == "teaching" else request["binding"]["id"])
        info = receipt["files"][filename]
        media.append({"id": identity, "kind": kind,
            "source": {"kind": "local", "path": rel + filename, "rights": spec["rights"], "attribution": spec["attribution"]},
            "sha256": info["sha256"], "bytes": info["bytes"], "duration_seconds": receipt["duration_seconds"],
            "transcript": transcript, "required_for": [], "purpose": request["purpose"],
            "transcript_hidden_during_attempt": request["purpose"] == "assessment",
            "content_request_sha256": request["request_sha256"], "object_receipt_path": rel + "media-receipt.json",
            "synthetic": receipt.get("synthetic", True), "learner_playback_confirmed": False})
    return {"schema": RESULT_SCHEMA, "purpose": request["purpose"], "status": "ready", "action": action,
            "request_sha256": request["request_sha256"], "source_packet_sha256": request["source_packet_sha256"],
            "binding": copy.deepcopy(request["binding"]), "media": media, "verification": verification,
            "receipt": {"path": rel + "media-receipt.json", "sha256": file_hash(_object_path(cache_root, request["request_sha256"]) / "media-receipt.json")},
            "pronunciation_review": "pending", "learner_playback_confirmed": False,
            "learner_data_accessed": False, "cloud_sync": "not_attempted"}


def _audio_build(spec, target):
    with tempfile.TemporaryDirectory(prefix="course-assessment-audio-") as temporary:
        work = Path(temporary)
        (work / "stimulus.txt").write_text(spec["narration"], encoding="utf-8")
        result = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
            "flite=textfile=stimulus.txt:voice=slt", "-af", "atempo=" + str(spec["speed"]),
            "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", "stimulus.wav"],
            cwd=work, capture_output=True, text=True, timeout=180)
        require(result.returncode == 0, "assessment audio generation failed: " + result.stderr[-1000:])
        info = _wav_info(work / "stimulus.wav")
        require(info["duration_seconds"] <= 900, "assessment stimulus exceeds the bounded duration")
        target.mkdir()
        shutil.copyfile(work / "stimulus.wav", target / "stimulus.wav")
    return info["duration_seconds"]


def build_media_request(request, cache_root, *, engine="auto"):
    validate_request(request)
    require(engine in {"auto", "ffmpeg", "none"}, "engine must be auto, ffmpeg or none")
    target = _object_path(cache_root, request["request_sha256"])
    if target.exists():
        receipt, verification = _verify_object(target, request["request_sha256"])
        return _bind_result(request, cache_root, receipt, verification, "reused")
    if engine == "none":
        return _pending(request, "No prepared object is available and local synthesis is disabled; fulfill the host work order.")
    try:
        capabilities = teaching_media.capabilities()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return _pending(request, "Local media capability check failed: " + str(error))
    needed = ("ffmpeg", "ffprobe", "flite", "drawtext", "libx264") if request["purpose"] == "teaching" else ("ffmpeg", "flite")
    if not all(capabilities.get(key) for key in needed):
        return _pending(request, "Required local media capabilities are unavailable: " + ", ".join(key for key in needed if not capabilities.get(key)))
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".course-media-", dir=target.parent) as temporary:
        stage = Path(temporary) / "object"
        if request["purpose"] == "teaching":
            generated = teaching_media.build(request["specification"], stage)
            duration = generated["duration_seconds"]
            # The content object holds the portable playable files. The full
            # bilingual teaching packet stays separately bound in each result.
            for name in ("index.html", "specification.json", "verification.json"):
                (stage / name).unlink()
        else:
            duration = _audio_build(request["specification"], stage)
        files = {p.name: {"sha256": file_hash(p), "bytes": p.stat().st_size} for p in sorted(stage.iterdir())}
        receipt = {"schema": "english-course-media-object/1", "producer_version": VERSION,
                   "purpose": request["purpose"], "request_sha256": request["request_sha256"],
                   "request": _request_content(request), "files": files, "duration_seconds": duration,
                   "engine": "FFmpeg / Flite slt", "synthetic": True,
                   "created_at": datetime.now(timezone.utc).isoformat(),
                   "pronunciation_review": "pending", "learner_playback_confirmed": False}
        _new_json(stage / "media-receipt.json", receipt)
        receipt, verification = _verify_object(stage, request["request_sha256"], live_probe=request["purpose"] == "teaching")
        require(not target.exists(), "a media object appeared concurrently; verify it on the next attempt")
        stage.rename(target)
    return _bind_result(request, cache_root, receipt, verification, "created")


def prepare_lesson(lesson, cache_root, *, engine="auto", rights=None, attribution=None):
    request = lesson_request(lesson, rights=rights, attribution=attribution)
    result = build_media_request(request, cache_root, engine=engine)
    packet = copy.deepcopy(lesson)
    # Preserve explicit production authorization in the prepared candidate, so
    # a later host can reproduce its request without remembering CLI flags.
    packet["media_rights"] = request["specification"]["rights"]
    packet["media_attribution"] = request["specification"]["attribution"]
    if result["status"] == "ready":
        packet["media"] = copy.deepcopy(result["media"])
        for entry in packet["media"]:
            entry["required_for"] = [a["id"] for a in packet["activities"] if a.get("requires_audio") is True]
    result["packet"] = packet
    return result


def accept_host_media(request, produced_directory, cache_root, *, producer, evidence_ref,
                      narration_matches_request, synthetic=True):
    """Accept actual host-generated bytes after explicit content review.

    No service is invoked and no successful synthesis is inferred. The host
    must provide the exact request.json, media files, and a review reference;
    the importer independently inspects bytes, streams and PCM samples.
    """
    validate_request(request)
    require(_text(producer) and _text(evidence_ref) and narration_matches_request is True,
            "host production needs a named producer and actual narration-review evidence")
    require(type(synthetic) is bool, "host output must declare whether speech is synthetic")
    source = _safe_root(produced_directory)
    names = {"lesson.mp4", "narration.wav", "captions-en.vtt"} if request["purpose"] == "teaching" else {"stimulus.wav"}
    require(source.is_dir() and {p.name for p in source.iterdir()} == names | {"request.json"},
            "host delivery must contain the exact request and only the required actual media files")
    for name in names | {"request.json"}:
        path = source / name
        require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= MAX_FILE_BYTES,
                "host delivery member is missing, unsafe or oversized")
    require(json.loads((source / "request.json").read_text(encoding="utf-8")) == request,
            "host delivery was generated for a different request")
    target = _object_path(cache_root, request["request_sha256"])
    if target.exists():
        receipt, verified = _verify_object(target, request["request_sha256"])
        require(all(file_hash(source / name) == receipt["files"][name]["sha256"] for name in names),
                "a different output already occupies this immutable content object")
        return _bind_result(request, cache_root, receipt, verified, "reused")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".course-host-media-", dir=target.parent) as temporary:
        stage = Path(temporary) / "object"; stage.mkdir()
        for name in names: shutil.copyfile(source / name, stage / name)
        audio_name = "narration.wav" if request["purpose"] == "teaching" else "stimulus.wav"
        duration = _wav_info(stage / audio_name)["duration_seconds"]
        receipt = {"schema": "english-course-media-object/1", "producer_version": VERSION,
                   "purpose": request["purpose"], "request_sha256": request["request_sha256"],
                   "request": _request_content(request), "duration_seconds": duration,
                   "files": {name: {"sha256": file_hash(stage / name), "bytes": (stage / name).stat().st_size} for name in sorted(names)},
                   "engine": producer, "synthetic": synthetic, "created_at": datetime.now(timezone.utc).isoformat(),
                   "host_content_review": {"narration_matches_request": True, "evidence_ref": evidence_ref},
                   "pronunciation_review": "pending", "learner_playback_confirmed": False}
        _new_json(stage / "media-receipt.json", receipt)
        live = request["purpose"] == "teaching" and bool(shutil.which("ffprobe") and shutil.which("ffmpeg"))
        receipt, verified = _verify_object(stage, request["request_sha256"], live_probe=live)
        require(not target.exists(), "host media object appeared concurrently")
        stage.rename(target)
    return _bind_result(request, cache_root, receipt, verified, "accepted_host_bytes")


def prepare_checkpoint(packet, cache_root, *, engine="auto", attribution=None):
    require(isinstance(packet, dict) and isinstance(packet.get("tasks"), list), "checkpoint packet with actual tasks is required")
    stimuli = list(packet.get("stimulus_specs", []))
    for task in packet["tasks"]:
        stimuli.extend(task.get("stimulus_specs", []))
    unique = {}
    for spec in stimuli:
        require(isinstance(spec, dict) and _text(spec.get("id")), "malformed assessment stimulus")
        require(spec["id"] not in unique or unique[spec["id"]] == spec, "conflicting repeated assessment stimulus id")
        unique[spec["id"]] = spec
    required = set()
    for task in packet["tasks"]:
        if task.get("domain") == "listening":
            source = task.get("input", {})
            require(source.get("media_ids") or source.get("media_id"), "listening tasks must identify actual stimulus media")
            required.update(source.get("media_ids", []))
            if source.get("media_id"): required.add(source["media_id"])
    require(required <= set(unique), "a listening task has no authored stimulus specification")
    results = [build_media_request(stimulus_request(packet, spec, attribution=attribution), cache_root, engine=engine)
               for spec in unique.values()]
    updated = copy.deepcopy(packet)
    ids = set(unique)
    updated["media"] = [m for m in updated.get("media", []) if m.get("id") not in ids]
    updated["media"].extend(copy.deepcopy(m) for result in results if result["status"] == "ready" for m in result["media"])
    # This is a newly prepared private candidate. Never rewrite a previously
    # frozen form's definition hash; the orchestrator freezes its final bytes.
    updated.pop("definition_sha256", None)
    return {"schema": RESULT_SCHEMA, "purpose": "assessment", "status": "ready" if all(r["status"] == "ready" for r in results) else "pending",
            "source_packet_sha256": digest(packet), "packet": updated, "results": results,
            "learner_view_contains_transcript": False, "learner_playback_confirmed": False}


def verify_media_entry(entry, media_root):
    """Reverify portable actual files, not a free-standing success assertion."""
    require(isinstance(entry, dict) and _safe_relative(entry.get("source", {}).get("path")), "unsafe media entry")
    request_sha = entry.get("content_request_sha256")
    obj = _object_path(media_root, request_sha)
    receipt, verified = _verify_object(obj, request_sha)
    path = _safe_root(media_root) / entry["source"]["path"]
    require(path.parent == obj and path.name in receipt["files"], "entry is not in its verified content object")
    require(file_hash(path) == entry.get("sha256") and receipt["purpose"] == entry.get("purpose"), "entry binding differs from verified media")
    require(path.name in {"lesson.mp4", "narration.wav", "stimulus.wav"}, "a subtitle/receipt is not playable media")
    require(entry.get("bytes") == receipt["files"][path.name]["bytes"]
            and type(entry.get("duration_seconds")) in (int, float)
            and abs(entry["duration_seconds"] - receipt["duration_seconds"]) < .15,
            "media entry byte count/duration differs from actual files")
    streams = set(verified["video_streams"]) if path.suffix == ".mp4" else {"audio"}
    require(entry.get("kind") in streams, "declared kind is absent from actual file")
    spec = receipt["request"]["specification"]
    transcript = "\n".join(scene["narration"] for scene in spec["scenes"]) if receipt["purpose"] == "teaching" else spec["narration"]
    require(entry["source"].get("rights") == spec["rights"] and entry["source"].get("attribution") == spec["attribution"]
            and entry.get("transcript") == transcript, "entry rights, attribution or transcript changed")
    require(entry.get("transcript_hidden_during_attempt") is (receipt["purpose"] == "assessment"), "transcript visibility changed")
    return {"streams": sorted(streams), "audible": True, "audible_pcm": True,
            "pcm_peak": verified["audio"]["pcm_peak"], "sample_rate": verified["audio"]["sample_rate"],
            "channels": verified["audio"]["channels"], **verified}


def handle_work_order(order, cache_root, *, engine="auto", rights=None, attribution=None):
    if isinstance(order, dict) and order.get("kind") == "produce_course_media":
        result = build_media_request(order.get("request"), cache_root, engine=engine)
        return {"status": result["status"], "order_sha256": digest(order), "payload": result,
                "review_required": True, "work_order": result.get("work_order")}
    require(isinstance(order, dict) and isinstance(order.get("context"), dict), "host work order needs context")
    if order.get("kind") == "produce_media":
        result = prepare_lesson(order["context"]["lesson"], cache_root, engine=engine, rights=rights, attribution=attribution)
        return {"status": result["status"], "order_sha256": digest(order),
                "payload": {"lesson_id": order["context"]["lesson"]["id"], "media": result["media"], "media_result": result},
                "review_required": True, "work_order": result.get("work_order")}
    if order.get("kind") in {"produce_assessment_media", "author_checkpoint"} and order["context"].get("checkpoint"):
        result = prepare_checkpoint(order["context"]["checkpoint"], cache_root, engine=engine, attribution=attribution)
        return {"status": result["status"], "order_sha256": digest(order), "payload": {"checkpoint": result["packet"], "media_result": result}}
    raise MediaError("this order needs authoring or review before media production can run")


def prepare_bundle(payload, cache_root, *, engine="auto", rights=None, attribution=None):
    """Process every supplied lesson and checkpoint, without a topic whitelist."""
    require(isinstance(payload, dict) and isinstance(payload.get("examples"), list), "batch payload needs examples")
    result = {"schema": BUNDLE_SCHEMA, "producer_version": VERSION, "source_sha256": digest(payload), "examples": []}
    for example in payload["examples"]:
        require(isinstance(example, dict) and _text(example.get("id")), "batch example needs an identity")
        lessons = example.get("spec", example).get("lessons", [])
        require(isinstance(lessons, list), "batch lessons must be an array")
        row = {"id": example["id"], "lessons": [], "checkpoints": []}
        for lesson in lessons:
            row["lessons"].append(prepare_lesson(lesson, cache_root, engine=engine, rights=rights, attribution=attribution))
        for packet in example.get("checkpoint_forms", []):
            row["checkpoints"].append(prepare_checkpoint(packet, cache_root, engine=engine, attribution=attribution))
        result["examples"].append(row)
    statuses = [item["status"] for row in result["examples"] for field in ("lessons", "checkpoints") for item in row[field]]
    result["status"] = "ready" if statuses and all(status == "ready" for status in statuses) else "pending"
    result["counts"] = {"lessons": sum(len(row["lessons"]) for row in result["examples"]),
                        "checkpoints": sum(len(row["checkpoints"]) for row in result["examples"])}
    result["cloud_sync"] = "not_attempted"
    return result


def _object_hashes(value):
    result = set()
    if isinstance(value, dict):
        if value.get("schema") == RESULT_SCHEMA and value.get("status") == "ready" and HASH.fullmatch(str(value.get("request_sha256", ""))):
            result.add(value["request_sha256"])
        for item in value.values(): result.update(_object_hashes(item))
    elif isinstance(value, list):
        for item in value: result.update(_object_hashes(item))
    return result


def _verify_manifest_media(manifest, cache_root):
    """Bind each portable result to the real object, including its captions."""
    def walk(value):
        if isinstance(value, dict):
            if value.get("schema") == RESULT_SCHEMA and value.get("status") == "ready" and "request_sha256" in value:
                require(HASH.fullmatch(str(value.get("source_packet_sha256", ""))), "result source fingerprint is missing")
                binding = value.get("binding", {})
                require(ID.fullmatch(str(binding.get("id", ""))), "result packet binding is missing")
                expected_kinds = {"audio", "video"} if value.get("purpose") == "teaching" else {"audio"}
                entries = value.get("media", [])
                require(len(entries) == len(expected_kinds) and {m.get("kind") for m in entries} == expected_kinds, "result media inventory is incomplete")
                for media in entries:
                    expected_id = "CM-" + digest([binding["id"], media["kind"]])[:24] if value["purpose"] == "teaching" else binding["id"]
                    require(media.get("content_request_sha256") == value["request_sha256"] and media.get("id") == expected_id, "result points to another media request or packet")
                    verify_media_entry(media, cache_root)
                receipt_path = _object_path(cache_root, value["request_sha256"]) / "media-receipt.json"
                require(value.get("receipt", {}).get("sha256") == file_hash(receipt_path), "portable result receipt fingerprint differs")
            for child in value.values(): walk(child)
        elif isinstance(value, list):
            for child in value: walk(child)
    walk(manifest)


def export_bundle(manifest, cache_root, destination):
    require(manifest.get("schema") == BUNDLE_SCHEMA, "portable export requires a batch manifest")
    _verify_manifest_media(manifest, cache_root)
    files = {"course-media.json": json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"}
    for sha in sorted(_object_hashes(manifest)):
        obj = _object_path(cache_root, sha)
        _verify_object(obj, sha)
        for file in sorted(obj.iterdir()): files["objects/" + sha + "/" + file.name] = file.read_bytes()
    require(len(files) <= MAX_BUNDLE_FILES and sum(map(len, files.values())) <= MAX_BUNDLE_BYTES, "portable archive exceeds the bounded size or member count")
    destination = _safe_root(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    require(not destination.exists(), "choose a new portable archive path")
    with zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, raw in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3; info.external_attr = 0o100600 << 16
            archive.writestr(info, raw)
    return {"status": "exported", "files": len(files), "objects": len(_object_hashes(manifest)),
            "bytes": destination.stat().st_size, "sha256": file_hash(destination),
            "contains_private_assessment_material": True, "cloud_persistence": "not_verified"}


def import_bundle(source, destination):
    destination = _safe_root(destination)
    require(not destination.exists(), "restore into a new cache directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        require(len(entries) <= MAX_BUNDLE_FILES and sum(info.file_size for info in entries) <= MAX_BUNDLE_BYTES, "portable archive exceeds restoration limits")
        names = [info.filename for info in entries]
        require(len(names) == len(set(names)) and "course-media.json" in names, "portable archive has duplicates or no manifest")
        for info in entries:
            require(_safe_relative(info.filename) and not info.is_dir() and info.file_size <= MAX_FILE_BYTES
                    and (info.external_attr >> 16) & 0o170000 != 0o120000, "unsafe or oversized portable archive member")
        manifest = json.loads(archive.read("course-media.json"))
        require(manifest.get("schema") == BUNDLE_SCHEMA, "unsupported portable course media manifest")
        hashes = _object_hashes(manifest)
        require(all(name == "course-media.json" or (len(PurePosixPath(name).parts) == 3 and name.split("/")[0] == "objects" and name.split("/")[1] in hashes) for name in names), "archive contains unreferenced members")
        with tempfile.TemporaryDirectory(prefix=".course-media-restore-", dir=destination.parent) as temporary:
            stage = Path(temporary) / "cache"; stage.mkdir()
            for info in entries:
                path = stage / info.filename; path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as f: f.write(archive.read(info))
            for sha in hashes: _verify_object(stage / "objects" / sha, sha)
            _verify_manifest_media(manifest, stage)
            require(not destination.exists(), "restore destination appeared concurrently")
            stage.rename(destination)
    return {"status": "restored", "objects": len(hashes), "files": len(names),
            "source_sha256": file_hash(source), "external_engine_used": False, "learner_playback_confirmed": False,
            "manifest": manifest}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("lesson", "checkpoint", "batch", "work-order"):
        item = sub.add_parser(command); item.add_argument("--source", required=True, type=Path)
        item.add_argument("--cache", required=True, type=Path); item.add_argument("--out", required=True, type=Path)
        item.add_argument("--engine", choices=("auto", "ffmpeg", "none"), default="auto")
        item.add_argument("--rights", choices=sorted(RIGHTS)); item.add_argument("--attribution")
    item = sub.add_parser("export"); item.add_argument("--manifest", required=True, type=Path)
    item.add_argument("--cache", required=True, type=Path); item.add_argument("--out", required=True, type=Path)
    item = sub.add_parser("import"); item.add_argument("--source", required=True, type=Path); item.add_argument("--out-dir", required=True, type=Path)
    item = sub.add_parser("accept-host"); item.add_argument("--request", required=True, type=Path)
    item.add_argument("--produced-dir", required=True, type=Path); item.add_argument("--cache", required=True, type=Path)
    item.add_argument("--out", required=True, type=Path); item.add_argument("--producer", required=True)
    item.add_argument("--evidence-ref", required=True); item.add_argument("--reviewed-narration", required=True, action="store_true")
    item.add_argument("--speech-source", required=True, choices=("synthetic", "recorded"))
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export_bundle(json.loads(args.manifest.read_text()), args.cache, args.out)
        elif args.command == "import":
            result = import_bundle(args.source, args.out_dir); result.pop("manifest", None)
        elif args.command == "accept-host":
            result = accept_host_media(json.loads(args.request.read_text(encoding="utf-8")), args.produced_dir, args.cache,
                                       producer=args.producer, evidence_ref=args.evidence_ref,
                                       narration_matches_request=args.reviewed_narration, synthetic=args.speech_source == "synthetic")
            _new_json(args.out, result)
            result = {"status": result["status"], "out": str(args.out), "cloud_sync": "not_attempted"}
        else:
            payload = json.loads(args.source.read_text(encoding="utf-8"))
            if args.command == "checkpoint":
                result = prepare_checkpoint(payload, args.cache, engine=args.engine, attribution=args.attribution)
            else:
                operation = {"lesson": prepare_lesson, "batch": prepare_bundle, "work-order": handle_work_order}[args.command]
                result = operation(payload, args.cache, engine=args.engine, rights=args.rights, attribution=args.attribution)
            _new_json(args.out, result)
            result = {"status": result["status"], "out": str(args.out), "counts": result.get("counts"), "cloud_sync": "not_attempted"}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)); return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, ensure_ascii=False), file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())

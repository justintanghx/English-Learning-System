#!/usr/bin/env python3
"""Create original English teaching audio and captioned video with local FFmpeg.

No network, account, API key, installation, or learner-record mutation. The
optional external engine is FFmpeg built with libflite, drawtext, and libx264.
Generated synthetic speech is teaching material, never a learner recording.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import wave

SCHEMA = "english-teaching-media/1"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
BUNDLE = Path(__file__).resolve().parents[1] / "assets" / "teaching-media-bundle.json"


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def validate(spec):
    if not isinstance(spec, dict):
        return ["media specification must be an object"]
    errors = []
    if spec.get("schema") != SCHEMA:
        errors.append("unsupported teaching media schema")
    if not isinstance(spec.get("id"), str) or not ID.fullmatch(spec["id"]):
        errors.append("id must be a stable safe identifier")
    for key in ("title", "objective", "attribution"):
        if not isinstance(spec.get(key), str) or not spec[key].strip():
            errors.append(key + " is required")
    if spec.get("purpose") != "teaching":
        errors.append("this composer creates teaching material; keep examination forms separate")
    if spec.get("rights") not in ("original", "permission", "public_domain", "open_license"):
        errors.append("rights must authorize a narrated adaptation, not merely a link")
    if spec.get("language") != "en":
        errors.append("the bundled synthesis route supports English narration only")
    rate = spec.get("speed", 0.9)
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not math.isfinite(rate) or not .65 <= rate <= 1.2:
        errors.append("speed must be between 0.65 and 1.2")
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 12:
        errors.append("provide 1 to 12 short teaching scenes")
        return errors
    for i, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"scene {i + 1} must be an object")
            continue
        for key in ("heading", "screen_text", "narration", "explanation"):
            value = scene.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > 2400:
                errors.append(f"scene {i + 1}: {key} needs 1–2400 characters")
        # Libflite does not implement multilingual synthesis. Do not emit a
        # meaningless sound file while calling it a Chinese explanation.
        narration = scene.get("narration", "")
        if isinstance(narration, str) and (not re.search(r"[A-Za-z]", narration) or re.search(r"[\u3400-\u9fff]", narration)):
            errors.append(f"scene {i + 1}: narration must be English; use explanation for Chinese support")
        screen = scene.get("screen_text", "")
        if isinstance(screen, str) and len(screen) > 420:
            errors.append(f"scene {i + 1}: screen_text is too long for a legible card")
    return errors


def _run(command, cwd=None):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=180)
    if result.returncode:
        raise ValueError("media engine failed: " + result.stderr[-1800:])
    return result.stdout


def capabilities():
    found = {name: shutil.which(name) is not None for name in ("ffmpeg", "ffprobe")}
    filters = _run(["ffmpeg", "-hide_banner", "-filters"]) if found["ffmpeg"] else ""
    encoders = _run(["ffmpeg", "-hide_banner", "-encoders"]) if found["ffmpeg"] else ""
    return {"engine": "FFmpeg / Flite", **found,
            "flite": " flite " in filters, "drawtext": " drawtext " in filters,
            "libx264": "libx264" in encoders, "network_required": False,
            "quality": "synthetic English; pronunciation and pedagogical suitability require review"}


def _stamp(t):
    milliseconds = round(t * 1000)
    seconds, ms = divmod(milliseconds, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02}.{ms:03}"


def _vtt(cues):
    return "WEBVTT\n\n" + "\n\n".join(
        f"{i + 1}\n{_stamp(c['start'])} --> {_stamp(c['end'])}\n{html.escape(c['text'])}"
        for i, c in enumerate(cues)) + "\n"


def _player(spec, raw, captions, receipt):
    media_url = "data:video/mp4;base64," + base64.b64encode(raw).decode()
    caption_url = "data:text/vtt;base64," + base64.b64encode(captions.encode()).decode()
    sections = "".join(
        f'<section><h2>{i + 1}. {html.escape(scene["heading"])}</h2>'
        f'<p>{html.escape(scene["explanation"])}</p><blockquote>{html.escape(scene["screen_text"])}</blockquote>'
        f'<details><summary>英文声音文字稿</summary><p>{html.escape(scene["narration"])}</p></details></section>'
        for i, scene in enumerate(spec["scenes"]))
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(spec['title'])}</title><style>body{{font:18px/1.8 system-ui,sans-serif;background:#f3f6f8;color:#152c40;max-width:900px;margin:auto;padding:24px}}h1{{line-height:1.3}}video{{width:100%;border-radius:14px}}section{{background:white;padding:22px;margin:20px 0;border-radius:14px}}blockquote{{white-space:pre-wrap;border-left:4px solid #157f85;margin:0;padding:12px 20px}}small{{color:#53697b}}details{{margin-top:16px}}@media(prefers-reduced-motion:reduce){{*{{scroll-behavior:auto}}}}</style>
<h1>{html.escape(spec['title'])}</h1><p>{html.escape(spec['objective'])}</p>
<p>先阅读下方讲解，再听示范；可暂停、重复播放和打开字幕。此材料没有计分，不会因观看自动记录掌握。</p>
<video controls preload="metadata"><source src="{media_url}" type="video/mp4"><track kind="captions" srclang="en" label="English" src="{caption_url}"></video>
<small>原创教学材料 · Flite 合成英语声音 · {receipt['duration_seconds']:.1f} 秒。设备播放需由学习者实际确认。</small>
{sections}<p><small>{html.escape(spec['attribution'])}</small></p></html>'''


def bundled_examples(path=None):
    """Read portable original media; no synthesis dependency or network needed."""
    bundle = json.loads(Path(path or BUNDLE).read_text(encoding="utf-8"))
    if bundle.get("schema") != "english-teaching-media-bundle/1" or not isinstance(bundle.get("examples"), list):
        raise ValueError("invalid bundled media schema")
    result = {}
    for row in bundle["examples"]:
        identity = row.get("id")
        if not isinstance(identity, str) or not ID.fullmatch(identity) or identity in result:
            raise ValueError("bundled example needs a unique safe id")
        if validate(row.get("specification")):
            raise ValueError("bundled media specification is invalid")
        try:
            raw = base64.b64decode(row["video_base64"], validate=True)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("invalid bundled media encoding") from exc
        if len(raw) > 16 * 1024 * 1024 or len(raw) != row.get("bytes") or hashlib.sha256(raw).hexdigest() != row.get("sha256"):
            raise ValueError("bundled media byte fingerprint mismatch")
        receipt = row.get("verification", {})
        if receipt.get("sha256") != row["sha256"] or receipt.get("spec_sha256") != digest(row["specification"]):
            raise ValueError("bundled media does not match its generation receipt")
        if not isinstance(row.get("captions"), str) or not row["captions"].startswith("WEBVTT\n"):
            raise ValueError("bundled media captions are missing")
        result[identity] = {**row, "raw": raw}
    return result


def extract_example(identity, destination):
    rows = bundled_examples()
    if identity not in rows:
        raise ValueError("unknown bundled media id")
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("choose a new output directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    row = rows[identity]
    spec, receipt = row["specification"], row["verification"]
    with tempfile.TemporaryDirectory(prefix=".media-extract-", dir=destination.parent) as temporary:
        stage = Path(temporary) / "ready"
        stage.mkdir()
        files = {"lesson.mp4": row["raw"], "captions-en.vtt": row["captions"].encode(),
                 "specification.json": (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode(),
                 "verification.json": (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode(),
                 "index.html": _player(spec, row["raw"], row["captions"], receipt).encode()}
        for name, raw in files.items():
            (stage / name).write_bytes(raw)
        if destination.exists():
            raise ValueError("output directory appeared during extraction")
        stage.rename(destination)
    return {"id": identity, "directory": str(destination), "sha256": row["sha256"],
            "contains_audio_and_video": True, "network_used": False,
            "learner_playback_confirmed": False, "source": "verified original bundled teaching example"}


def build(spec, destination):
    errors = validate(spec)
    if errors:
        raise ValueError("; ".join(errors))
    cap = capabilities()
    if not all(cap.get(k) for k in ("ffmpeg", "ffprobe", "flite", "drawtext", "libx264")):
        raise ValueError("optional media engine is unavailable; supply playable licensed media or an actual host audio tool")
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("choose a new output directory; source and existing media are not overwritten")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Build all outputs privately and publish the directory only after stream
    # checks. Relative safe temporary filenames avoid filter-path injection.
    with tempfile.TemporaryDirectory(prefix="english-media-") as temporary:
        work = Path(temporary)
        cues, boundaries, samples, cursor = [], [], [], 0.0
        for i, scene in enumerate(spec["scenes"]):
            name = f"voice-{i}"
            (work / (name + ".txt")).write_text(scene["narration"], encoding="utf-8")
            _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                  f"flite=textfile={name}.txt:voice=slt", "-af", f"atempo={spec.get('speed', .9)}",
                  "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", name + ".wav"], work)
            with wave.open(str(work / (name + ".wav")), "rb") as wav:
                raw = wav.readframes(wav.getnframes())
                length = wav.getnframes() / wav.getframerate()
            if not raw or length <= 0:
                raise ValueError("speech synthesis produced no audio")
            cues.append({"start": cursor, "end": cursor + length, "text": scene["narration"]})
            samples.extend([raw, b"\0\0" * 24000])
            boundaries.append((cursor, cursor + length + 1))
            cursor += length + 1
        if cursor > 900:
            raise ValueError("split long teaching media into segments under 15 minutes")
        with wave.open(str(work / "narration.wav"), "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            wav.writeframes(b"".join(samples))
        visual = []
        for i, (scene, (start, end)) in enumerate(zip(spec["scenes"], boundaries)):
            for part, value, y, size, color in (
                ("heading", scene["heading"], 60, 30, "86f2da"),
                ("body", scene["screen_text"], 145, 28, "f2f8ff")):
                text_file = f"scene-{i}-{part}.txt"
                width = 48 if part == "body" else 48
                wrapped = "\n".join(textwrap.fill(line, width) for line in value.splitlines())
                if len(wrapped.splitlines()) > (8 if part == "body" else 2):
                    raise ValueError("shorten the card or split it into another scene")
                (work / text_file).write_text(wrapped, encoding="utf-8")
                visual.append(f"drawtext=textfile={text_file}:expansion=none:x=55:y={y}:fontsize={size}:fontcolor=0x{color}:line_spacing=12:enable='gte(t,{start})*lt(t,{end})'")
        (work / "label.txt").write_text("SYNTHETIC ENGLISH | TEACHING MODEL | PAUSE & REPLAY", encoding="utf-8")
        visual.append("drawtext=textfile=label.txt:expansion=none:x=55:y=495:fontsize=16:fontcolor=0xa7c0d1")
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
              f"color=c=0x112335:s=960x540:r=20:d={cursor:.5f}", "-i", "narration.wav",
              "-vf", ",".join(visual), "-t", f"{cursor:.5f}", "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "lesson.mp4"], work)
        probe = json.loads(_run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", "lesson.mp4"], work))
        types = {s["codec_type"] for s in probe["streams"]}
        if not {"audio", "video"} <= types:
            raise ValueError("rendered lesson needs real video and audio streams")
        raw = (work / "lesson.mp4").read_bytes()
        audio_raw = (work / "narration.wav").read_bytes()
        receipt = {"schema": "english-teaching-media-receipt/1", "media_id": spec["id"],
                   "spec_sha256": digest(spec), "sha256": hashlib.sha256(raw).hexdigest(),
                   "audio_sha256": hashlib.sha256(audio_raw).hexdigest(), "bytes": len(raw),
                   "duration_seconds": float(probe["format"]["duration"]),
                   "engine": "FFmpeg / Flite slt", "synthetic": True,
                   "checked_at": datetime.now(timezone.utc).isoformat(),
                   "checks": ["specification", "nonempty synthesized PCM", "audio and video stream presence", "SHA-256"],
                   "learner_playback_confirmed": False, "pronunciation_review": "pending",
                   "learner_data_accessed": False, "cloud_sync": "not_attempted", "segments": boundaries}
        captions = _vtt(cues)
        with tempfile.TemporaryDirectory(prefix=".media-publish-", dir=destination.parent) as staging:
            stage = Path(staging) / "ready"
            stage.mkdir()
            for filename, data in (("lesson.mp4", raw), ("narration.wav", audio_raw),
                                   ("captions-en.vtt", captions.encode()),
                                   ("index.html", _player(spec, raw, captions, receipt).encode()),
                                   ("specification.json", (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode()),
                                   ("verification.json", (json.dumps(receipt, indent=2) + "\n").encode())):
                (stage / filename).write_bytes(data)
            if destination.exists():
                raise ValueError("output directory appeared during rendering")
            stage.rename(destination)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("capabilities")
    sub.add_parser("selftest")
    sub.add_parser("examples")
    extract = sub.add_parser("extract")
    extract.add_argument("--id", required=True)
    extract.add_argument("--out-dir", required=True, type=Path)
    create = sub.add_parser("build")
    create.add_argument("--spec", required=True, type=Path)
    create.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "capabilities":
            result = capabilities()
        elif args.command == "selftest":
            examples = bundled_examples()
            result = {"status": "passed", "bundled_media_checked": len(examples), "external_synthesis_tested": False}
        elif args.command == "examples":
            result = [{"id": k, "title": v["specification"]["title"], "duration_seconds": v["verification"]["duration_seconds"],
                       "sha256": v["sha256"]} for k, v in bundled_examples().items()]
        elif args.command == "extract":
            result = extract_example(args.id, args.out_dir)
        else:
            spec = json.loads(args.spec.read_text(encoding="utf-8"))
            result = build(spec, args.out_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

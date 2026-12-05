#!/usr/bin/env python3
"""Build the original, fictional 60-second teaching demo without a paid service.

Optional maintainer utility: requires ffmpeg with flite, drawtext and libx264,
plus ffprobe. The installed lesson_media renderer itself needs only Python.
The resulting MP4, VTT, JSON and self-contained HTML are shareable public demo
artifacts. They are never a learner's course or an assessment form.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/learn-english-systematically/scripts"))
import lesson_media

SCENES = [
    ("NOTICE THE CHANGE", "WEDNESDAY\n2:00 PM\nLIBRARY", "THURSDAY\n3:30 PM\nLIBRARY", [
        "Mia has a meeting at the library on Wednesday at two o'clock.",
        "A message changes the plan. Can we move our meeting to Thursday at three thirty?",
        "The day and time change. The place stays the same.",
    ]),
    ("CHECK THE KEY FACTS", "DAY\nTIME\nPLACE", "CHECK\nCLARIFY\nCONFIRM", [
        "Before you reply, check three facts. The day, the time, and the place.",
        "Thursday. Three thirty. The library.",
        "If anything is unclear, ask a short question. Do you mean three thirty in the afternoon?",
    ]),
    ("CONFIRM THE NEW PLAN", "NEW DAY\nNEW TIME\nSAME PLACE", "CLEAR REPLY\nSHARED PLAN\nREADY", [
        "Now confirm the complete plan. Thursday at three thirty works for me.",
        "See you at the library. Your reply repeats the new day and time.",
        "Both people can catch a mistake. Pause the video and create your own reply.",
    ]),
]


def run(args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:])
    return result.stdout


def filter_path(path):
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "'\\''")


def build(out):
    if out.exists():
        raise ValueError("output directory already exists; choose a fresh output path")
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(name):
            raise ValueError(f"optional demo builder requires {name}")
    filters = run(["ffmpeg", "-hide_banner", "-filters"])
    if "flite" not in filters or "drawtext" not in filters:
        raise ValueError("optional demo builder requires ffmpeg flite and drawtext filters")
    out.mkdir(parents=True)
    spec = json.loads((ROOT / "skills/learn-english-systematically/assets/video-lesson.example.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="english-video-demo-") as td:
        temp = Path(td)
        samples, cues, boundaries, params = [], [], [], None
        cursor = 0.0
        for index, (_, _, _, sentences) in enumerate(SCENES):
            start = cursor
            for j, sentence in enumerate(sentences):
                text_file = temp / f"voice-{index}-{j}.txt"
                audio_file = temp / f"voice-{index}-{j}.wav"
                text_file.write_text(sentence, encoding="utf-8")
                run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                     f"flite=textfile='{filter_path(text_file)}':voice=slt", "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(audio_file)])
                with wave.open(str(audio_file), "rb") as wav:
                    params = wav.getparams()
                    raw = wav.readframes(wav.getnframes())
                    duration = wav.getnframes() / wav.getframerate()
                samples.append(raw)
                cues.append({"start": cursor, "end": cursor + duration, "text": sentence})
                cursor += duration
                pause = 0.3 if j < len(sentences) - 1 else 1.15
                samples.append(b"\0\0" * round(24000 * pause))
                cursor += pause
            boundaries.append((start, cursor))
        joined = temp / "narration.wav"
        with wave.open(str(joined), "wb") as wav:
            wav.setparams(params)
            wav.writeframes(b"".join(samples))
        # Fix the demonstration to exactly 60 s; this is a demo design choice.
        target = 60.0
        factor = cursor / target
        if not 0.5 <= factor <= 2:
            raise ValueError("unexpected narration duration; refusing excessive time stretching")
        captions = [{"start": round(c["start"] / factor, 3), "end": round(c["end"] / factor, 3), "text": c["text"]} for c in cues]
        for segment, (start, end) in zip(spec["segments"], boundaries):
            segment["start"], segment["end"] = round(start / factor, 3), round(end / factor, 3)
        spec["segments"][-1]["end"] = target
        spec["duration_seconds"] = target
        spec["captions"] = captions
        font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        font_option = f"fontfile='{filter_path(font)}':" if font.exists() else ""
        visual = ["drawgrid=width=80:height=80:thickness=1:color=0x26364b@0.25",
                  "drawbox=x=62:y=58:w=1156:h=594:color=0x142238:t=fill",
                  "drawbox=x=63:y=59:w=1154:h=592:color=0x34536a:t=2"]
        def text(value, x, y, size, color="e8f4ff", enable=None):
            name = temp / f"text-{len(visual)}.txt"
            name.write_text(value, encoding="utf-8")
            expr = f"drawtext={font_option}textfile='{filter_path(name)}':x={x}:y={y}:fontsize={size}:fontcolor=0x{color}:line_spacing=22"
            if enable:
                expr += f":enable='{enable}'"
            visual.append(expr)
        text("ENGLISH LEARNING STUDIO", 106, 91, 21, "72e6d2")
        text("ORIGINAL FICTIONAL LESSON  /  SYNTHETIC ENGLISH NARRATION", 106, 608, 15, "93a9c5")
        text("Pause. Recall. Use it.", 106, 550, 23, "93a9c5")
        for (title, left, right, _), segment in zip(SCENES, spec["segments"]):
            enable = f"gte(t,{segment['start']})*lt(t,{segment['end']})"
            text(title, 106, 149, 38, enable=enable)
            visual.extend([f"drawbox=x=106:y=230:w=470:h=265:color=0x0b1628:t=fill:enable='{enable}'",
                           f"drawbox=x=652:y=230:w=470:h=265:color=0x173a43:t=fill:enable='{enable}'"])
            text(left, 140, 268, 34, "b8c8df", enable)
            text(right, 687, 268, 34, "86f2da", enable)
            text(">", 603, 327, 34, "72e6d2", enable)
        visual.append("drawbox=x=106:y=580:w=1016:h=3:color=0x40546b:t=fill")
        text("|", "106+1016*t/60", 565, 24, "72e6d2")
        video = out / "meeting-change.mp4"
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x080f1c:s=1280x720:r=24:d=60",
             "-i", str(joined), "-vf", ",".join(visual), "-af", f"atempo={factor:.9f},apad", "-t", "60",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
             "-movflags", "+faststart", str(video)])
        probe = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]))
        if not any(s["codec_type"] == "video" for s in probe["streams"]) or not any(s["codec_type"] == "audio" for s in probe["streams"]):
            raise ValueError("demo must contain actual video and audio streams")
        spec["source"]["sha256"] = hashlib.sha256(video.read_bytes()).hexdigest()
        spec["source"]["access"] = {"status": "available", "checked_at": datetime.now(timezone.utc).isoformat(), "method": "local ffprobe and SHA-256"}
        spec["example_note"] = "Original fictional 60-second teaching demo. Synthetic narration is not a human speaker or a learner recording. This is not the user's personal course or a frozen assessment form."
        (out / "lesson.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out / "captions-en.vtt").write_text(lesson_media.captions_vtt(spec), encoding="utf-8")
        (out / "index.html").write_text(lesson_media.render(spec, out), encoding="utf-8")
        receipt = {"fictional": True, "duration_seconds": float(probe["format"]["duration"]), "video_codec": next(s["codec_name"] for s in probe["streams"] if s["codec_type"] == "video"),
                   "audio_codec": next(s["codec_name"] for s in probe["streams"] if s["codec_type"] == "audio"), "sha256": spec["source"]["sha256"],
                   "bytes": video.stat().st_size, "narration": "Flite slt synthetic English", "cloud_sync": "not_attempted", "learner_archive": "not_accessed"}
        (out / "verification.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.out_dir.resolve())
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

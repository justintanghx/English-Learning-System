# A playable teaching-video example / 可播放的视频教学示例

This original fictional example demonstrates a 60-second micro-lesson about confirming a changed meeting. It is not a learner's personalised course, and it contains no real learner answers or assessment forms.

这个原创虚构示例使用 60 秒微视频演示如何确认约定变化。它不是用户的正式课程，也不包含真实学习档案或封存测评题。

## What is demonstrated / 展示内容

- A real MP4 with H.264 video and AAC audio; the English voice is synthetic Flite narration.
- Three meaningful segments, optional English captions, a transcript, pauses for retrieval, and a different practice situation for transfer.
- A portable HTML player with no external scripts or automatic network saving.
- First answers and later attempts retained separately; repeat exports use session revisions.
- A teacher-reviewed draft can become a normal `checkpoint_delta`, bound to the learner, frozen curriculum, lesson, activity, original prompts and media bytes. Playback never produces an automatic mastery score.

实际视频有 H.264 画面和 AAC 音轨，英语声音为 Flite 合成声音。三段示范配有可开关英文字幕、文字稿、暂停回忆题和变式练习。独立 HTML 播放器不加载外部脚本，也不自动上传个人回答。教师复核后，记录通过同一档案链路保存；播放完成不会自动增加能力掌握率。

## Deliverables / 交付文件

Release assets contain `english-learning-video-demo.html` (the self-contained player) and `english-learning-video-demo.mp4` (the video). The small source specification, captions and verification record are kept here. `lesson.json` references `meeting-change.mp4`; place the released MP4 under that name to reproduce the player from the specification.

发布附件中的 `english-learning-video-demo.html` 是独立播放器，`english-learning-video-demo.mp4` 是视频。这里保留小型教学规范、字幕和核验记录。若从规范重新生成播放器，将视频按 `lesson.json` 指定的 `meeting-change.mp4` 名称放到同一目录。

Video SHA-256: `77ce664a763ca6d4891eacb466b5f346d562e8b7f3a190f546fa312a44c6766c`.

## Rebuild / 复现

The optional maintainer utility requires FFmpeg with `flite`, `drawtext`, `libx264`, plus FFprobe. It uses no paid generation service. The installed lesson player and review converter require only Python's standard library and the accompanying English skill scripts.

```bash
python tools/build_video_demo.py --out-dir artifacts/video-demo
```

Use a fresh output directory. The tool writes the MP4, a standalone player, exact subtitle timings, the teaching JSON and a stream/hash verification record. Generated media hashes can differ between FFmpeg or voice-library versions; check the resulting record instead of assuming identical binaries.

播放器与复核方法见 [视频与语音课程协议](../../../skills/learn-english-systematically/references/multimodal.md)。

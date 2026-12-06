"""Export the installed English teaching materials to a new local directory."""

import argparse
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
MODULES = (
    "references/pedagogy.md",
    "references/curriculum.md",
    "references/adaptive-teaching.md",
    "references/goal-management.md",
    "references/multimodal.md",
    "references/voice-sessions.md",
    "references/assessment.md",
    "references/assessment-quality.md",
    "references/memory-and-feedback.md",
    "references/data-contract.md",
    "references/cloud-handoff.md",
)
PACK_FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    *MODULES,
    "assets/assessment-blueprint.json",
    "assets/item-specimens.json",
    "assets/assessment-quality.example.json",
    "assets/video-lesson.example.json",
    "assets/voice-session.example.json",
    "assets/dashboard-template.html",
    "assets/icon.svg",
    "scripts/learning_engine.py",
    "scripts/assessment_quality.py",
    "scripts/learning_dashboard.py",
    "scripts/review_scheduler.py",
    "scripts/runtime_checks.py",
    "scripts/learning_archive.py",
    "scripts/curriculum_runtime.py",
    "scripts/adaptive_learning.py",
    "scripts/goal_management.py",
    "scripts/lesson_media.py",
    "scripts/voice_bridge.py",
    "scripts/export_handoff.py",
)
ENTRY = """# 系统英语学习 · 跨 AI 续学入口

教学协议版本为 {version}。本目录收录教学规则、测评蓝图、教师用样题、评分与复习工具。个人学习进度请从学习者另行指定的档案读取。

1. 打开 `SYSTEM_PROTOCOL.md` 阅读完整教学规则。支持技能目录的应用也可从 `SKILL.md` 进入，各章节在 `references/` 中可单独查阅。
2. 学习者已指定档案时，按交接章节核对该档案的索引、当前检查点和未合并事件，再接着学习。离线时可以读取学习者提供的最新状态，并清楚标记本次保存状态。
3. 新学习者先说明想用英语完成的任务和每周可用时间。首次测评一次只呈现当前小批题目，教师应将样题答案与学习者看到的试卷分开。
4. 需要核对本教学包文件时，使用 `protocol-files.json` 中的 SHA-256。学习档案继续使用原有索引和检查点。`scripts/` 中的 Python 工具可供具备本地执行能力的宿主按需使用。

可直接对下一位老师说：

> 请使用这套英语学习协议。已有学习档案时，请先告诉我当前目标、已有证据和下一步，再从上次停下的位置继续。首次使用时，先帮我明确目标，再进行分段初测。
"""


def build_pack():
    files = {}
    for name in PACK_FILES:
        source = ROOT / name
        if source.resolve(strict=True) != source or not source.is_file():
            raise ValueError(f"教学资源须为安装目录中的普通文件：{name}")
        files[name] = source.read_bytes()

    blueprint = json.loads(files["assets/assessment-blueprint.json"])
    version = blueprint["protocol_version"]
    if not isinstance(version, str) or not version:
        raise ValueError("测评蓝图缺少教学协议版本。")
    sections = [f"# 系统英语学习 · 教学协议 {version}\n"]
    for name in ("SKILL.md", *MODULES):
        sections.append(f"## 来源文件 `{name}`\n\n" + files[name].decode().strip())
    files["SYSTEM_PROTOCOL.md"] = ("\n\n---\n\n".join(sections) + "\n").encode()
    entry = ENTRY.format(version=version).encode()
    indexed_files = {**files, "START_HERE.md": entry}
    index = {
        "protocol_version": version,
        "entrypoint": "START_HERE.md",
        "files": {
            name: {"file_sha256": sha256(data).hexdigest(), "bytes": len(data)}
            for name, data in sorted(indexed_files.items())
        },
    }
    files["protocol-files.json"] = (json.dumps(index, indent=2, ensure_ascii=False) + "\n").encode()
    files["START_HERE.md"] = entry
    return files


def export(destination):
    # Resolve only the parent. An existing target, including a symlink, must
    # always fail the exclusive mkdir below.
    destination = destination.expanduser()
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination.is_relative_to(ROOT):
        raise ValueError("请选择技能安装目录以外的新目录。")
    files = build_pack()
    destination.mkdir(mode=0o700)
    created_files = []
    created_dirs = [destination]
    try:
        for name, data in files.items():
            path = destination / name
            if path.parent not in created_dirs:
                path.parent.mkdir()
                created_dirs.append(path.parent)
            with path.open("xb") as output:
                created_files.append(path)
                output.write(data)
    except BaseException:
        # Roll back only paths created by this operation. Leave any concurrent
        # additions untouched, including files in a partially written folder.
        for path in reversed(created_files):
            path.unlink(missing_ok=True)
        for path in reversed(created_dirs):
            try:
                path.rmdir()
            except OSError:
                pass
        raise
    return destination / "START_HERE.md"


def main():
    parser = argparse.ArgumentParser(description="将当前教学规则导出到一个新建的本地目录。")
    parser.add_argument("destination", type=Path, help="新目录路径，父目录须已存在")
    args = parser.parse_args()
    try:
        entry = export(args.destination)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"未完成导出：{error}\n")
    print(f"已导出教学包。续学入口为 {entry}")


if __name__ == "__main__":
    main()

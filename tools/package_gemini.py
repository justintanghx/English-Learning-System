#!/usr/bin/env python3
"""Build Gemini Chat/Task packages from a canonical English skill, without editing it.

Only the platform entry is adapted; the teaching references and assets retain
their source bytes. The source layout is explicit so private or unrelated files
cannot accidentally enter a deployment package. Output ZIPs are deterministic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
import zipfile


NAME = "learn-english-systematically"
TEACHING_FILES = (
    "assets/assessment-blueprint.json",
    "assets/item-specimens.json",
    "references/assessment.md",
    "references/cloud-handoff.md",
    "references/curriculum.md",
    "references/data-contract.md",
    "references/memory-and-feedback.md",
    "references/pedagogy.md",
)
SOURCE_FILES = (
    "SKILL.md", "agents/openai.yaml", "assets/icon.svg",
    "assets/dashboard-template.html", *TEACHING_FILES,
    "scripts/learning_engine.py", "scripts/learning_dashboard.py",
    "scripts/runtime_checks.py", "scripts/learning_archive.py",
    "scripts/export_handoff.py", "scripts/review_scheduler.py",
)
CACHE_PATTERN = re.compile(
    r"scripts/__pycache__/(?:"
    + "|".join(re.escape(Path(name).stem) for name in SOURCE_FILES if name.startswith("scripts/"))
    + r")\.[A-Za-z0-9_-]+(?:\.opt-[0-2])?\.pyc\Z"
)
CHAT_ADAPTER = """
## Gemini 普通聊天适配

本包用于 Gemini Chat，提供 {version} 教学指令、完整教学手册、测评蓝图和题型锚样，仅包含 Markdown 与 JSON 教学资料，不附带可执行脚本。遵循下方教学规则和配套资料开展目标确认、分块测评、课程、反馈、复习及文字进度报告。通过所选技能的资源入口按文件名读取资料；引用资源无法读取时明确报告缺失文件，不猜测内容。

需要 Python 校验、自动恢复检查点、精确计算、复习排程、生成 HTML 仪表板或导出教学包时，改用 Gemini Task 中的 `learn-english-systematically-full`。手册中的 `scripts/` 路径和命令描述完整版工具，本聊天包没有这些执行文件，不声称已运行。完整版的工具功能可根据[存档与交接](references/cloud-handoff.md)等原版资料解释；只有实际执行后才能报告执行结果。

已有学习者继续原目标、原试卷和原档案，不因切换或更新技能重置学习。只在当前已授权且实际具备读写能力的连接器范围内操作学习档案，并按存档手册读回核对；不能读取档案时，从学习者提供的检查点继续并说明来源。不能保存时，输出可复制的本次增量、未同步状态和下一项任务，不把对话记忆当作持久保存，不声称已写入 Google Drive。音频无法实际播放或核验时，按原规则保留听力或语音待测。

发布版原始入口逐字节保存在 [release-entry.md](references/release-entry.md)，供版本对照；其中完整工具命令仅适用于含脚本的完整版，不改变本聊天适配范围。
"""
CHAT_TOOLS = """
## 需要工具时的交接

普通聊天使用上述原版教学规则和六份手册；将需要执行的校验、计算、恢复、排程或仪表板请求交给已安装的 `learn-english-systematically-full`，在 Gemini Task 中运行。交接前保留当前学习者、目标版本、检查点来源、未同步增量及下一项任务。工具请求不等于重新建档；现有学习者从同一份已授权档案继续。完整命令与工具说明见发布版 [release-entry.md](references/release-entry.md)。
"""
FULL_ADAPTER = """## 在 Gemini Task 中运行完整版

在任务的远程电脑中运行附带的 Python 3 脚本。通过已选技能的资源入口查阅配套文件，保留 `agents/`、`assets/`、`references/`、`scripts/` 的相对路径。优先使用技能已提供的文件目录。若文件需要从技能资料转入任务工作区，按原相对路径完整物化后再执行。

这个技能以独立名称注册，方便与普通聊天教学版并存。发布版原始入口全文及字节存于 [release-entry.md](references/release-entry.md)。对要求与 GitHub 发布版完全一致的导出或验收，在独立的临时目录中复制教学包，把该原文件按原字节保存为该目录的 `SKILL.md`，并保留其余 17 个原文件及路径；从这个临时目录运行原版脚本。临时输出目录放在技能目录之外。引用资料时，文件名可用于在技能资料中查找。实际执行失败时报告具体文件、步骤和错误。学习过程中读写哪一份档案，由学习者指定。

"""


def build_packages(source: Path, output: Path) -> list[dict]:
    source, output = source.resolve(), output.resolve()
    if source == output or source in output.parents or output in source.parents:
        raise ValueError("Output must be separate from the source directory and its ancestors.")
    paths = [p for p in source.rglob("*") if p.is_file()]
    actual = {
        p.relative_to(source).as_posix() for p in paths
        if not CACHE_PATTERN.fullmatch(p.relative_to(source).as_posix())
    }
    expected = set(SOURCE_FILES)
    if actual != expected or any(p.is_symlink() for p in paths):
        raise ValueError(f"Unexpected source layout: missing={sorted(expected-actual)}, extra={sorted(actual-expected)}; symlinks are unsupported.")
    originals = {name: (source / name).read_bytes() for name in SOURCE_FILES}
    entry = originals["SKILL.md"].decode("utf-8")
    version_match = re.search(r"正式安装版 (\d+\.\d+\.\d+)。", entry)
    if not version_match or entry.count("\n## 本地计算和交接工具\n") != 1:
        raise ValueError("Canonical version or tools section could not be identified.")
    version = version_match.group(1)
    front, body = entry.split("\n---\n", 1)
    if f"name: {NAME}\n" not in front + "\n" or not front.startswith("---\n"):
        raise ValueError("Canonical skill name/frontmatter does not match.")
    heading = "\n# 系统英语学习\n"
    if body.count(heading) != 1 or body.count("## 找到今天的入口\n") != 1:
        raise ValueError("Canonical teaching entry could not be identified.")
    core = body.split("\n## 本地计算和交接工具\n", 1)[0]
    chat_body = core.replace(heading, heading + CHAT_ADAPTER.format(version=version), 1) + CHAT_TOOLS
    chat_front = front.replace("description: ", f"description: Gemini 普通聊天教学版 {version}。", 1)
    chat = {name: originals[name] for name in TEACHING_FILES}
    chat["SKILL.md"] = (chat_front + "\n---\n" + chat_body).encode("utf-8")
    chat["references/release-entry.md"] = originals["SKILL.md"]
    full_front = (
        f"---\nname: {NAME}-full\n"
        f"description: 在 Gemini Task 中执行系统英语学习 {version} 完整版。用于明确指定完整版、运行原版 Python 建档或校验学习档案、恢复检查点与学习事件、计算进度和复习日期、生成 HTML 仪表板、导出跨 AI 教学包；也可按完整教学协议上课。"
    )
    full = dict(originals)
    full["SKILL.md"] = (full_front + "\n---\n" + body.replace("## 找到今天的入口\n", FULL_ADAPTER + "## 找到今天的入口\n", 1)).encode("utf-8")
    full["references/release-entry.md"] = originals["SKILL.md"]
    packages = [
        (f"{NAME}-{version}-gemini-chat.zip", chat),
        (f"{NAME}-full-{version}.zip", full),
    ]
    for _, files in packages:
        if any(files[name] != originals[name] for name in TEACHING_FILES):
            raise ValueError("Teaching reference bytes changed.")
        if files["references/release-entry.md"] != originals["SKILL.md"]:
            raise ValueError("Original entry bytes changed.")
        for target in re.findall(r"\]\(([^)]+)\)", files["SKILL.md"].decode("utf-8")):
            if not target.startswith(("https://", "http://", "#")) and target not in files:
                raise ValueError(f"Missing entry reference: {target}")
    if any(Path(name).suffix not in {".md", ".json"} for name in chat):
        raise ValueError("Chat package contains a non-teaching file type.")
    for name in TEACHING_FILES:
        if name.endswith(".json"):
            json.loads(originals[name])
    output.mkdir(parents=True, exist_ok=True)
    if any((output / filename).exists() for filename, _ in packages):
        raise ValueError("Refusing to overwrite existing packages; choose a fresh output directory.")
    results = []
    for filename, files in packages:
        destination = output / filename
        with zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name in sorted(files):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, files[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(destination) as archive:
            if archive.testzip() is not None or any(archive.read(name) != content for name, content in files.items()):
                raise ValueError(f"ZIP readback mismatch: {filename}")
        results.append({"path": str(destination), "files": len(files), "bytes": destination.stat().st_size, "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()})
    if any((source / name).read_bytes() != content for name, content in originals.items()):
        raise ValueError("Source changed during packaging.")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Canonical 18-file English skill directory")
    parser.add_argument("--out-dir", type=Path, required=True, help="Separate directory for the two new ZIP files")
    args = parser.parse_args()
    try:
        result = build_packages(args.source, args.out_dir)
    except (ValueError, OSError, UnicodeError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Packaging failed: {exc}\n")
    print(json.dumps({"packages": result, "teaching_files_preserved": len(TEACHING_FILES)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

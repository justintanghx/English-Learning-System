#!/usr/bin/env python3
"""Build Gemini Chat/Task packages from a canonical English skill, without editing it.

The platform entry and runtime recovery overlay are adapted; original teaching
files retain their source bytes. Explicit layouts exclude private or unrelated
files. Output ZIPs are deterministic.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from pathlib import Path
import zipfile
import zlib


NAME = "learn-english-systematically"
DEPLOYMENT_RELEASE = "2026.12.06.3"
TEACHING_VERSION = "1.4.0"
CANONICAL_SHA256 = "364a8a7b98cf01b8d1b65f6397d0cfc78f62702f44cbca5648a6ae2a475fa174"
TOOLS_ROOT = Path(__file__).resolve().parent
TEACHING_FILES = (
    "assets/assessment-blueprint.json",
    "assets/item-specimens.json",
    "assets/assessment-quality.example.json",
    "assets/video-lesson.example.json",
    "assets/voice-session.example.json",
    "assets/teaching-scenarios.example.json",
    "assets/teaching-enrollment.example.json",
    "assets/teaching-lifecycle.example.json",
    "assets/teaching-media-bundle.json",
    "assets/vocabulary-ngsl-1.2.json",
    "assets/vocabulary-ngsl-chat-forms.json",
    "assets/vocabulary-instruments.json",
    "references/assessment.md",
    "references/assessment-quality.md",
    "references/cloud-handoff.md",
    "references/curriculum.md",
    "references/adaptive-teaching.md",
    "references/goal-management.md",
    "references/goal-assessment.md",
    "references/teaching-design.md",
    "references/teaching-orchestration.md",
    "references/course-media.md",
    "references/vocabulary-assessment.md",
    "references/multimodal.md",
    "references/voice-sessions.md",
    "references/data-contract.md",
    "references/memory-and-feedback.md",
    "references/pedagogy.md",
)
SOURCE_FILES = (
    "SKILL.md", "agents/openai.yaml", "assets/icon.svg",
    "assets/dashboard-template.html", *TEACHING_FILES,
    "scripts/learning_engine.py", "scripts/learning_dashboard.py",
    "scripts/assessment_quality.py",
    "scripts/curriculum_runtime.py", "scripts/lesson_media.py", "scripts/voice_bridge.py",
    "scripts/adaptive_learning.py",
    "scripts/goal_management.py",
    "scripts/goal_assessment.py", "scripts/teaching_design.py",
    "scripts/teaching_media.py", "scripts/vocabulary_assessment.py",
    "scripts/education_platform.py", "scripts/course_enrollment.py",
    "scripts/teaching_orchestrator.py", "scripts/course_media.py",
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

教学版本 {version}；Gemini 部署版本 {deployment_release}。开始或继续学习时，先按[启动与续学恢复](references/runtime-recovery.md)确认当前档案来源和实际保存能力。普通 Chat 不运行启动器，也不能把 Task 的历史自测回执当成本轮已检查；需要程序工具时交给完整版，由它执行当前环境检查。

档案配置了私有同步器时，按[Drive 同步](references/drive-sync.md)提交不可变请求并核对回执；同步器是唯一主指针发布者。安装本包不等于已连接 MCP、授权脚本或启用后台同步。

本包用于 Gemini Chat，提供 {version} 教学指令、完整教学手册、目标测评与教案示例、测评蓝图和题型锚样，以及 NGSL 原词表、冻结聊天抽样卷、测量工具目录和原创有声微课数据。仅包含 Markdown 与 JSON 教学资料，不附带可执行脚本。遵循下方教学规则和配套资料开展目标确认、分块测评、成绩与差距解释、讲解示范、练习反馈、复习及文字进度报告。词汇测量使用已冻结的聊天试卷，保留原答与待复核项目；不能把词频或未完成抽样当作个人词汇量。微课 JSON 含完整媒体字节；需要提取为可播放文件或进行程序评分时交给完整版，实际播放仍须确认。通过所选技能的资源入口按文件名读取资料；引用资源无法读取时明确报告缺失文件，不猜测内容。

需要 Python 校验、自动恢复检查点、精确计算、复习排程、生成 HTML 仪表板或导出教学包时，改用 Gemini Task 中的 `learn-english-systematically-full`。手册中的 `scripts/` 路径和命令描述完整版工具，本聊天包没有这些执行文件，不声称已运行。完整版的工具功能可根据[存档与交接](references/cloud-handoff.md)等原版资料解释；只有实际执行后才能报告执行结果。

已有学习者继续原目标、原试卷和原档案，不因切换或更新技能重置学习。只在当前已授权且实际具备读写能力的连接器范围内操作学习档案，并按存档手册读回核对；不能读取档案时，从学习者提供的检查点继续并说明来源。不能保存时，输出可复制的本次增量、未同步状态和下一项任务，不把对话记忆当作持久保存，不声称已写入 Google Drive。音频无法实际播放或核验时，按原规则保留听力或语音待测。

发布版原始入口逐字节保存在 [release-entry.md](references/release-entry.md)，供版本对照；其中完整工具命令仅适用于含脚本的完整版，不改变本聊天适配范围。
"""
CHAT_TOOLS = """
## 需要工具时的交接

普通聊天使用上述原版教学规则和配套手册；将需要执行的校验、计算、恢复、排程或仪表板请求交给已安装的 `learn-english-systematically-full`，在 Gemini Task 中运行。交接前保留当前学习者、目标版本、检查点来源、未同步增量及下一项任务。工具请求不等于重新建档；现有学习者从同一份已授权档案继续。完整命令与工具说明见发布版 [release-entry.md](references/release-entry.md)。
"""
FULL_ADAPTER = """## 在 Gemini Task 中运行完整版

教学版本 {version}；Gemini 部署版本 {deployment_release}。在开始或继续课程、换窗口、恢复环境、更新技能或调用程序工具前，先读[启动与续学恢复](references/runtime-recovery.md)，再实际执行随包的[启动器](scripts/gemini_runtime.py)。不得只凭记忆或历史回执宣称本轮工具可用。

档案保存按[Drive 同步](references/drive-sync.md)核对当前宿主工具和该学习者的同步配置。配置为 Apps Script 发布时只提交队列，不直写 manifest；没有实际激活与成功回执时不得声称自动同步已部署。

使用当前 Task 可执行的 Python 3.10+，自动选择与技能源、个人档案分离的私有工作目录；用户不必手工决定技术目录。通过已选技能的资源入口取得完整原字节文件，保留相对路径，优先直接复制/下载资源；不能用摘要、截断内容或模型补写代替文件。执行：

```text
python3 scripts/gemini_runtime.py prepare --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE
python3 scripts/gemini_runtime.py run --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE --tool learning_engine -- validate STATE_COPY.json
```

`FULL_SOURCE` 为本完整包目录或对应 ZIP；`LEARNER_TIMEZONE` 来自原档案。时区尚未确认时可用 UTC 仅做技术检查并明确未确认，复习日期必须采用已确认的学员时区。启动器验证资源指纹、重建自有隔离副本，使用随包 IANA 数据运行工具；不会联网安装包或改动全局 Python。后续所有原工具命令统一经 `run --tool TOOL -- 原参数` 调用，每次重新检查源和执行副本，防止直接脚本绕过恢复过程。原工具表仍说明工具语义，调用时必须经过此入口。

运行环境成功只表示程序可执行，学习档案状态另行核验。已有学习者须从原授权位置读取最新 manifest、其指向的检查点和未合并事件，通过 `run --tool learning_archive -- inspect ...` 核对身份、原字节哈希和事件，再按原交接协议恢复。只有首次学习者才可建新档；不得为修复环境重建学员或重做已完成测试。课末写回和读回核验必须分别实际执行；只在工作目录生成文件时仍为未同步。

技能资源或 Python 不可取得、档案权限不足、文件校验不通过时，准确报告缺项；能按已验检查点进行的独立教学可继续并交付未同步增量，不能报告完整恢复或云端已保存。语音和云盘能力分别按当前宿主核验。

发布版原始入口全文及字节存于 [release-entry.md](references/release-entry.md)。启动器恢复的 canonical 目录保留清单列出的全部原版文件及原指纹，导出和程序运行使用这个受控副本。教学、测评、评分和个人档案格式均保持原版兼容。

"""


def tree_digest(files: dict[str, bytes]) -> str:
    fingerprint = hashlib.sha256()
    for name in sorted(files):
        path, data = name.encode("utf-8"), files[name]
        fingerprint.update(len(path).to_bytes(8, "big") + path + len(data).to_bytes(8, "big") + data)
    return fingerprint.hexdigest()


def deployment_resources() -> dict[str, bytes]:
    sources = {
        "scripts/gemini_runtime.py": TOOLS_ROOT / "gemini_runtime.py",
        "assets/timezone-data.json": TOOLS_ROOT / "gemini_assets/timezone-data.json",
        "references/runtime-recovery.md": TOOLS_ROOT / "gemini_assets/runtime-recovery.md",
        "references/drive-sync.md": TOOLS_ROOT / "gemini_assets/drive-sync.md",
    }
    result = {}
    for name, path in sources.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or unsafe deployment resource: {name}")
        result[name] = path.read_bytes()
    timezone_raw = result["assets/timezone-data.json"]
    timezone = json.loads(timezone_raw)
    if (timezone.get("schema"), timezone.get("distribution"), timezone.get("version"), timezone.get("iana_version")) != (1, "tzdata", "2026.6", "2026f"):
        raise ValueError("Unexpected pinned timezone bundle")
    # Keep the repository's audited, readable source data unchanged. Gemini
    # receives a smaller text resource; the runtime decodes data, never code.
    compact = {
        "schema": 1,
        "encoding": "zlib+base64",
        "uncompressed_bytes": len(timezone_raw),
        "uncompressed_sha256": hashlib.sha256(timezone_raw).hexdigest(),
        "data_base64": base64.b64encode(zlib.compress(timezone_raw, level=9)).decode("ascii"),
        "distribution": timezone["distribution"],
        "version": timezone["version"],
        "iana_version": timezone["iana_version"],
        "source_url": timezone["source_url"],
        "licenses": timezone["licenses"],
    }
    result["assets/timezone-data.json"] = (json.dumps(compact, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return result


def read_canonical_source(source: Path) -> dict[str, bytes]:
    """Read the exact allowlisted source, including every teaching asset.

    Fingerprint inspection intentionally does not approve or update a release
    pin; build_packages still requires the separately reviewed canonical hash.
    """
    source = source.resolve()
    paths = [p for p in source.rglob("*") if p.is_file()]
    actual = {
        p.relative_to(source).as_posix() for p in paths
        if not CACHE_PATTERN.fullmatch(p.relative_to(source).as_posix())
    }
    expected = set(SOURCE_FILES)
    if actual != expected or any(p.is_symlink() for p in paths):
        raise ValueError(f"Unexpected source layout: missing={sorted(expected-actual)}, extra={sorted(actual-expected)}; symlinks are unsupported.")
    return {name: (source / name).read_bytes() for name in SOURCE_FILES}


def source_metadata(source: Path) -> dict:
    originals = read_canonical_source(source)
    match = re.search(r"正式安装版 (\d+\.\d+\.\d+)。", originals["SKILL.md"].decode("utf-8"))
    if not match:
        raise ValueError("Canonical teaching version could not be identified.")
    return {"teaching_version": match.group(1), "deployment_release": DEPLOYMENT_RELEASE,
            "canonical_sha256": tree_digest(originals), "canonical_files": len(originals),
            "teaching_files": len(TEACHING_FILES), "chat_files": len(TEACHING_FILES) + 4,
            "full_files": len(originals) + 6}


def build_packages(source: Path, output: Path) -> list[dict]:
    source, output = source.resolve(), output.resolve()
    if source == output or source in output.parents or output in source.parents:
        raise ValueError("Output must be separate from the source directory and its ancestors.")
    originals = read_canonical_source(source)
    if tree_digest(originals) != CANONICAL_SHA256:
        raise ValueError("Canonical source fingerprint differs from the pinned teaching source")
    runtime_resources = deployment_resources()
    entry = originals["SKILL.md"].decode("utf-8")
    version_match = re.search(r"正式安装版 (\d+\.\d+\.\d+)。", entry)
    if not version_match or entry.count("\n## 本地计算和交接工具\n") != 1:
        raise ValueError("Canonical version or tools section could not be identified.")
    version = version_match.group(1)
    if version != TEACHING_VERSION:
        raise ValueError("Canonical teaching version differs from the supported release.")
    front, body = entry.split("\n---\n", 1)
    if f"name: {NAME}\n" not in front + "\n" or not front.startswith("---\n"):
        raise ValueError("Canonical skill name/frontmatter does not match.")
    heading = "\n# 系统英语学习\n"
    if body.count(heading) != 1 or body.count("## 找到今天的入口\n") != 1:
        raise ValueError("Canonical teaching entry could not be identified.")
    core = body.split("\n## 本地计算和交接工具\n", 1)[0]
    chat_body = core.replace(heading, heading + CHAT_ADAPTER.format(version=version, deployment_release=DEPLOYMENT_RELEASE), 1) + CHAT_TOOLS
    chat_front = front.replace("description: ", f"description: Gemini 普通聊天教学版 {version}，部署 {DEPLOYMENT_RELEASE}。", 1)
    chat = {name: originals[name] for name in TEACHING_FILES}
    chat["SKILL.md"] = (chat_front + "\n---\n" + chat_body).encode("utf-8")
    chat["references/release-entry.md"] = originals["SKILL.md"]
    chat["references/runtime-recovery.md"] = runtime_resources["references/runtime-recovery.md"]
    chat["references/drive-sync.md"] = runtime_resources["references/drive-sync.md"]
    full_front = (
        f"---\nname: {NAME}-full\n"
        f"description: 在 Gemini Task 中执行系统英语学习 {version} 完整版，部署 {DEPLOYMENT_RELEASE}。用于继续英语学习、换窗口续学、启动自检和环境恢复，以及校验学习档案、恢复检查点与事件、计算进度和复习日期、生成仪表板及导出；也可按完整教学协议上课。"
    )
    full = dict(originals)
    full["SKILL.md"] = (full_front + "\n---\n" + body.replace("## 找到今天的入口\n", FULL_ADAPTER.format(version=version, deployment_release=DEPLOYMENT_RELEASE) + "## 找到今天的入口\n", 1)).encode("utf-8")
    full["references/release-entry.md"] = originals["SKILL.md"]
    full.update(runtime_resources)
    manifest = {
        "schema": 1, "deployment_release": DEPLOYMENT_RELEASE, "teaching_version": version,
        "canonical_sha256": CANONICAL_SHA256,
        "canonical_file_count": len(originals), "package_file_count": len(full) + 1,
        "canonical_files": {name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(originals.items())},
        "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(full.items())},
    }
    full["assets/runtime-integrity.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    packages = [
        (f"{NAME}-{version}-gemini-chat-{DEPLOYMENT_RELEASE}.zip", chat),
        (f"{NAME}-full-{version}-{DEPLOYMENT_RELEASE}.zip", full),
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
        results.append({"path": str(destination), "files": len(files), "bytes": destination.stat().st_size,
                        "teaching_version": version, "deployment_release": DEPLOYMENT_RELEASE,
                        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()})
    if any((source / name).read_bytes() != content for name, content in originals.items()):
        raise ValueError("Source changed during packaging.")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Canonical English skill directory")
    parser.add_argument("--out-dir", type=Path, help="Separate directory for the two new ZIP files")
    parser.add_argument("--inspect-source", action="store_true", help="Report candidate source fingerprint and exact counts without building or approving it")
    args = parser.parse_args()
    if args.inspect_source == (args.out_dir is not None):
        parser.error("Choose exactly one of --inspect-source or --out-dir.")
    try:
        result = ({"source": source_metadata(args.source)} if args.inspect_source else
                  {"packages": build_packages(args.source, args.out_dir),
                   "teaching_files_preserved": len(TEACHING_FILES)})
    except (ValueError, OSError, UnicodeError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Packaging failed: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

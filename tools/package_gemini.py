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
DEPLOYMENT_RELEASE = "2026.12.06.4"
TEACHING_VERSION = "1.4.1"
CANONICAL_SHA256 = "8e1960e6ad8c6969245d02e9c74c765487d90de351e39fe6e9a1eddbbfa6bacd"
TOOLS_ROOT = Path(__file__).resolve().parent
TEACHING_FILES = (
    "references/efficient-execution.md",
    "references/teaching-contract.md",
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
    "scripts/vocabulary_archive.py", "scripts/learning_context.py",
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

教学 {version}，部署 {deployment_release}。仅加载下面的当前任务入口及相应手册；完整资源仍在包内，不全文读取词库、媒体编码或SYSTEM_PROTOCOL。原规则入口保存在[release-entry.md](references/release-entry.md)。

Chat没有Python执行器。按冻结聊天卷施测并真实审阅；需要精确计算、媒体提取或归档时接续已安装的Full Task，不重测已答内容。先按[启动与续学](references/runtime-recovery.md)核对实际能力；私有存档使用[Drive同步](references/drive-sync.md)的原链路。未读回前保留待同步，不把历史Task回执当本轮运行。
"""
CHAT_TOOLS = """
## 需要工具时的交接

把同一学习者、当前检查点、已答原文和下一项活动交给 `learn-english-systematically-full`。长资料保留文件与索引，按需读取当前证据；不可用摘要代替语义评分所需原答。
"""
FULL_ADAPTER = """## 在 Gemini Task 中运行完整版

教学 {version}，部署 {deployment_release}。直接使用已挂载的Full目录或原字节ZIP，程序复制、解压并核验；不要通过模型逐文件读写源码、词表或媒体base64。首次按[启动与续学](references/runtime-recovery.md)定位已有私有运行目录，统一调用：

```text
python3 scripts/gemini_runtime.py prepare --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE
python3 scripts/gemini_runtime.py run --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE --tool learning_context -- context --state STATE.json --purpose vocabulary
```

实际任务决定purpose；普通续学省略整个`--purpose vocabulary`参数。每次仍核验源包与运行字节；17项自测仅在首次或绑定变化时运行，复用时明确标cached，完整回执留文件。排错才用`--details`或`--refresh-selftests`。

既有档案和云保存沿[Drive同步](references/drive-sync.md)核对；新建事件、候选检查点、唯一发布者与读回不变。词汇收答和归档走精简执行的批次命令，不手写快照schema。成功运行不等于云端已存。支持文件仍保持完整原字节；[release-entry.md](references/release-entry.md)供版本核对，不在每日授课时重复加载。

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

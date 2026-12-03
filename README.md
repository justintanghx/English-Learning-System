![English Learning Hub · 英语学习系统](docs/visuals/cover.svg)

[![系统英语学习，技能版本 1.1.0](docs/visuals/english.svg)](skills/learn-english-systematically/SKILL.md) [![跨端续学，查看档案交接指南](docs/visuals/handoff.svg)](skills/learn-english-systematically/references/cloud-handoff.md) [![首版验收，5 个英语自测入口](docs/visuals/validation.svg)](docs/VALIDATION.md)

# English Learning Hub · 系统英语学习

这里专注英语学习：教学技能、听说读写训练、测评、复习和跨设备续学。当前的**系统英语学习**会先确定你想用英语完成什么，再根据听说读写的实际表现安排课程、复习和阶段测评。正式技能名为 `learn-english-systematically`，安装组合为 `english`。

| 版本对象 | 当前版本 | 本次变化 |
| --- | --- | --- |
| 仓库与部署工具 | `2026.12.03.1` | 英语专用命名、旧安装兼容及升级评估 |
| 英语教学技能 | `1.1.0` | 16 个原版文件逐字节保留 |
| 教学协议 / 测评蓝图 / 档案结构 | `1.0.1` / `1.0.0` / `1.0` | 保持现有规则 |

[本次版本说明](docs/releases/2026.12.03.1.md) · [升级必要性与优先级评估](docs/UPGRADE_ASSESSMENT.md)

## 选一句开始今天的学习

| 你现在的情况 | 可以直接对 AI 说 |
| --- | --- |
| 第一次学习 | 我的目标是在生活和工作会议中自然表达。先确认我每周能投入的时间和语音条件，再从第一小组初测开始，每次等我回答。 |
| 今天继续上课 | 用系统英语学习读取我上次的检查点，告诉我上次停在哪里，然后开始今天的第一项练习。 |
| 换了电脑或老师 | 用同一份学习档案恢复目标、已完成的题目和下一步。从上次未完成的地方接着教。 |

## 换 AI 时，课程怎么接上

<p align="center"><img src="docs/visuals/resuming-lessons.svg" width="790" alt="新 AI 从英语学习仓库载入教学协议，从授权的学习档案恢复进度。课后把本次作答和下一步写回同一档案。"></p>

| 新设备需要取得什么 | 从哪里读取 |
| --- | --- |
| 教学方法、测评蓝图、量表和复习规则 | 本仓固定版本。当前技能为 **1.1.0**，教学协议为 **1.0.1**。[教学入口](skills/learn-english-systematically/SKILL.md) |
| 你的目标、已答题目、当前进度和下次任务 | 你指定并授权的同一份学习档案。先读 `manifest.json`、最新检查点和尚未合并的学习事件。[档案恢复方法](skills/learn-english-systematically/references/cloud-handoff.md) |

只有文字条件时，可以先做文字练习。需要听辨或口头表达的部分，等具备语音条件时再实测。

## 第一次安装或换设备

给当前 AI 这个私有仓库的读取权限。想在这台电脑随时使用，选当前用户安装。想让技能只出现在个人学习工作区，选项目专用安装。

> 请从私有仓库 `justintanghx/English-Learning-Hub` 的 `main` 读取部署说明，安装 `english` 组合，先运行 verify，告诉我识别到的技能和版本，再运行 selftest。使用当前用户范围。如果我已有学习档案，请读取 manifest 指向的检查点及未合并学习事件，核对学员身份后从断点续学。首次学习则先和我确定目标。

<details>
<summary><strong>手动安装与校验</strong></summary>

使用有权限的 Git 客户端克隆仓库，或下载固定版本 ZIP，解压到本地。教学工具使用 Python 标准库，建议 Python 3.12。[当前发布版本](https://github.com/justintanghx/English-Learning-Hub/releases) · [1.1.0 教学技能的原始发布快照](https://github.com/justintanghx/English-Learning-Hub/tree/403b9486236669a7ce44a5d925df4a0e7baebe83)

以下是以 Antigravity 当前用户身份安装的命令，在含有 `catalog.json` 的仓库根目录运行。

```powershell
python tools/skillhub.py install --agent antigravity --profile english --apply
python tools/skillhub.py verify --agent antigravity --profile english
python tools/skillhub.py selftest --agent antigravity --profile english
```

如果专门为一个已有的个人学习文件夹部署，可在以上三条命令中都加上 `--project "E:\Learning\English"`，将示例换成自己的学习目录。Codex、Antigravity、Gemini CLI、Claude Code 的参数和目录参见[部署说明](docs/BOOTSTRAP.md)。

</details>

<details>
<summary><strong>新 AI 只支持附件时，导出可携带的教学包</strong></summary>

在仓库根目录运行下面的命令，目标须为尚未创建的目录。将导出的教学包和最新学习检查点一起交给新 AI，请它先读 `START_HERE.md`，再从检查点继续。

```text
python skills/learn-english-systematically/scripts/export_handoff.py "../English-Teaching-Pack"
```

</details>

新增英语学习技能时，将完整目录放在 `skills/<正式技能名>/` 下，并在本仓目录登记 `personal` 作用域、版本、来源指纹、组合及验收命令。每位学习者的目标、作答、评分、录音和云盘凭据存放在其独立授权的学习目录。

[独立安装、更新与回滚](docs/BOOTSTRAP.md) · [首版验收记录](docs/VALIDATION.md) · [英语技能目录](catalog.json)

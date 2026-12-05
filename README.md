<p align="center">
  <img src="docs/visuals/hero.svg" width="100%" alt="English Learning System：以现实目标为方向，连接听、说、读、写的个人英语学习系统。">
</p>

<h1 align="center">从真实目标出发，让英语持续进阶。</h1>

<p align="center">
  目标、测评、课程、复习与学习档案，组成一条可以接续的学习路径。<br>
  每次练习有依据，每次反馈有去处，下次上课接得上。
</p>

<p align="center">
  <a href="#start"><strong>开始学习</strong></a> &nbsp; · &nbsp;
  <a href="docs/BOOTSTRAP.md"><strong>安装与更新</strong></a> &nbsp; · &nbsp;
  <a href="docs/USE_WITH_AI.md"><strong>分享与跨 AI 使用</strong></a> &nbsp; · &nbsp;
  <a href="https://github.com/justintanghx/English-Learning-System/releases/latest"><strong>正式版本</strong></a> &nbsp; · &nbsp;
  <a href="docs/releases/2026.12.05.3.md"><strong>查看版本验收</strong></a>
</p>

<p align="center"><sub>教学技能 1.1.2 &nbsp; / &nbsp; 英语专用仓库 &nbsp; / &nbsp; 个人学习档案独立保存</sub></p>

**当前版本为 `2026.12.05.3`，包含私有队列同步与交互学习报告。** 账号连接和私人部署需分别配置，更新仓库不会自动更新 Gemini。固定发行入口与实际验收范围见下方说明，以及[发布与验收记录](docs/releases/2026.12.05.3.md)。

---

<a id="start"></a>

### 本轮：同步与测评质量

**本轮 [私有 Apps Script 同步方案](tools/apps-script-sync/README.md)已通过完整链路验收：Gemini 上传增量 → 后台发布原 manifest → 核对回执 → 新会话恢复。** 独立虚构档案由 Gemini 实际上传，定时执行将修订从 2 发布至 3；相同请求重投后手动运行同一核心，确认零追加写入；全新 Gemini Task 在未给定预期修订或哈希的情况下，独立读取云盘恢复成功。验收触发器已清理，生产后台保留唯一的 15 分钟触发器；真实学习档案未因虚构验收改变。

原版 166 项本地测试及所列源码提交的 Windows / Ubuntu CI、Gemini 两技能资源与执行检查、报告图表和动效检查保留；后续 sandbox 隔离入口另有 35 项 Apps Script 测试和独立代码复核。[官方 Drive MCP 接入](tools/drive-mcp-adapter/README.md)保留为可选路径，当前 Gemini 返回“This MCP server is not yet supported.”，连接未建立，不是所选私有队列方案的依赖。教学依据见[教学测评有效性审查](docs/ASSESSMENT_VALIDITY_REVIEW.md)，逐项状态见[本轮验收](docs/releases/2026.12.05.3.md)。其他使用者仍须独立配置自己的账号与私人档案。

## 01 / 开始今天的学习

把技能安装到你使用的 AI，授权它读取自己的学习档案，然后选一句开始。正式技能名为 **`learn-english-systematically`**，安装组合为 **`english`**。

| 你现在的情况 | 直接对 AI 说 |
| --- | --- |
| **第一次开始** | 我的目标是在生活和工作会议中自然表达。先确认我每周能投入的时间和语音条件，再从第一小组初测开始，每次等我回答。 |
| **继续上次课程** | 用系统英语学习读取我的最新档案和未合并记录，核对上次停在哪里，然后开始今天的第一项练习。 |
| **换电脑或换 AI** | 使用同一份学习档案，恢复目标、已完成题目和下一步，从上次未完成的地方接着教。 |

## 02 / 让学习形成闭环

<p align="center">
  <img src="docs/visuals/learning-loop.gif" width="100%" alt="学习闭环概念动效：光点依次经过目标、测评、练习、复习和迁移，表示每次学习与下一次相连。">
</p>

<p align="center"><sub>学习过程示意，不代表个人成绩或实时进度。<a href="docs/visuals/learning-loop-still.png">查看静态版本</a></sub></p>

| 系统环节 | 学习时发生什么 |
| --- | --- |
| **目标与能力证据** | 从真实使用场景确定目标，通过必要的测评了解当前表现，按证据安排起点。 |
| **听说读写训练** | 围绕目标组织输入、理解和表达任务；需要听辨或口头表达的部分使用实际语音条件验证。 |
| **反馈与间隔复习** | 将本次错误、提示和表现写入学习记录，安排后续回忆、复练与迁移。 |
| **阶段测评与调整** | 按既定协议检查阶段成果，区分最近有效分项成绩与尚未完成的测评，再调整后续课程。 |

[教学入口](skills/learn-english-systematically/SKILL.md) · [教学方法](skills/learn-english-systematically/references/pedagogy.md) · [课程编排](skills/learn-english-systematically/references/curriculum.md) · [测评规则](skills/learn-english-systematically/references/assessment.md)

## 03 / 换一个窗口，也接得上

**教学规则和个人进展分别保存。** 本仓提供可安装、可核验的技能；你的目标、作答、评分、复习历史和下一步，保存在你指定并授权的学习档案中。

| 接续需要什么 | 读取哪里 |
| --- | --- |
| 教学方法、测评蓝图、量表与复习规则 | 本仓已发布的完整技能目录。 |
| 学员身份、当前目标、学习断点与新记录 | 最新 `manifest.json`、其指向的检查点，以及尚未合并的学习事件。 |
| 本次课程结束后的保存结果 | 新记录写回同一档案后，重新读取核对，再报告已保存。 |

维护版 1.1.2 保持已有教学协议和档案格式兼容，补齐云盘内容替换能力检查、独立保存回执和学习报告展示。更新时保留原始作答、已封存目标、试卷与历史评分；继续课程前仍需核对实际档案。多个 AI 轮流接续时，按单写者方式更新。

[档案交接与恢复](skills/learn-english-systematically/references/cloud-handoff.md) · [数据约定](skills/learn-english-systematically/references/data-contract.md)

## 04 / 带到你常用的 AI

**教学系统可以跨 AI 使用，完整功能取决于平台的资源读取、Python 执行与私人档案读写能力。** [分享与跨 AI 使用指南](docs/USE_WITH_AI.md)列出账号入口、安装方式和实际验收边界；每位学习者建立自己的私人档案，分享系统时不分享个人进度。

| 使用方式 | 从这里开始 |
| --- | --- |
| **ChatGPT** | 有 Skills 入口时按账号与工作区支持的方式导入单项技能；只有文件上传时使用可携带教学包。完整执行与保存能力另行核验。 |
| **Gemini 网页端** | `2026.12.05.3` 的 Full / Chat 均已保存启用；Full 通过 24 文件核验、程序运行和私人档案只读检查，Chat 通过指定资源读取。Full 的独立虚构增量已完成实际上传、定时原 ID 发布、回执核验、重复提交零写入及新 Task 恢复；详见[本轮验收](docs/releases/2026.12.05.3.md)。现有连接无需原 ID 内容更新工具，官方 MCP 仍为未连接的可选路径。[生成、替换与续学](docs/BOOTSTRAP.md#gemini-apps) |
| **Codex / Antigravity / Gemini CLI / Claude Code** | 使用仓库安装器，安装后运行 `verify` 与 `selftest`。[部署说明](docs/BOOTSTRAP.md) |
| **豆包** | 官方已提供 Skills／插件和桌面 CLI 接入路径；本仓尚未完成豆包插件包装与宿主验收。普通聊天能读取附件时可先使用教学资料。[能力与条件](docs/USE_WITH_AI.md#compatibility) |
| **只支持文件附件的 AI** | 导出可携带教学包，让 AI 先读取 `START_HERE.md`；接续已有学习时另行提供自己的档案。上传全仓 ZIP 不等于原生安装。 |

GitHub 发布不会自动替另一平台更新已安装的技能。脚本执行、语音与云盘读写能力，以实际使用平台为准。

分享给新使用者时，提供[固定发行 v2026.12.05.3](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.05.3)及其部署说明，并记录 tag 对应提交。其他版本见[正式发行列表](https://github.com/justintanghx/English-Learning-System/releases)。每位学习者建立自己的私人档案、授权与同步配置；公开教学包不包含个人学习数据。

Gemini 部署版本 **2026.12.05.3** 与教学技能 **1.1.2** 分别标识。Task 入口在工具运行前核对包内资源，复用或恢复独立工作副本和所需时区数据，并重新执行 7 项自检；再读取原学习档案，核对目标、断点与未同步增量。原始字节读取、新建文件、按原 ID 替换内容分别检查；启用 Apps Script 队列模式后，宿主只提交增量，由一个私有脚本发布主指针。配置未知或未收到可核验成功回执时，保留待同步状态。

发行版已通过 **166 项本地测试**及隔离安装、导出验证，源码提交 `ef2202fc69b6dec7059b0be6800da781151bd102` 的 Windows / Ubuntu CI 均通过。新版 Full 在无附件新 Task 中核对 24 个文件、23 个清单资源及 18 个教学源，**4 条验收命令均退出 0**；普通 Chat 独立读取指定教学与同步资料。后续 Full 完成私人档案原字节核验，虚构报告完成桌面 1280、手机 390 和窄屏 360 CSS 像素检查。既有续学入口维护保留学习指针、修订、检查点、原答案与评分。

后续维护提交 `6bcf7a7a420c9be407d00e27f20853b986c7340c` 只为 Apps Script 增加隔离验收入口及相关测试、说明；原生产处理函数与发布核心逐字保留，35 项 Apps Script 测试和独立复核通过。Gemini 虚构档案的定时发布、读回、重投零写入、新会话恢复和验收触发器清理均已完成，证据按[宿主记录](docs/validation/SYNC_HOST_2026-12-05.json)逐项登记。真实学习档案原字节未因本次虚构验收改变，生产后台已启用；首次真实学习队列发布仍未观察，不为技术验收新增真实学习记录。此维护不替换已有发行 tag 或 ZIP。结果与包指纹见[发布与验收说明](docs/releases/2026.12.05.3.md)，[2026.12.05.2](docs/releases/2026.12.05.2.md)与[2026.12.04.1](docs/releases/2026.12.04.1.md)保留为历史记录。

<details>
<summary><strong>让当前 AI 完成安装</strong></summary>

让当前 AI 能读取本仓；仓库仍为私有时，先提供必要的只读授权，然后发送：

> 请从仓库 `justintanghx/English-Learning-System` 的固定正式版本读取部署说明，先确认当前平台支持的安装与执行方式。支持仓库安装器时，安装 `english` 组合，使用当前用户范围，运行 verify 并报告实际技能和版本，再运行 selftest；其他平台按其 Skill 导入或教学资料方式使用。如果我已有学习档案，请读取最新 manifest、其指向的检查点及未合并事件，核对学员身份后从断点续学。首次学习则先和我确定目标，并建立独立的私人档案。

纯聊天产品若有技能导入入口，可按其要求导入；只有文件上传时使用可携带教学包。Gemini 网页端按[部署说明](docs/BOOTSTRAP.md#gemini-apps)生成对应包并更新原技能，再核对实际入口和资源。两个包的根层都直接包含 `SKILL.md`；需要程序工具时使用 Full Task，并以该包本轮宿主验收为准。

</details>

<details>
<summary><strong>手动安装与校验</strong></summary>

使用 Git 客户端克隆本仓，或从 [Releases](https://github.com/justintanghx/English-Learning-System/releases) 下载固定版本 ZIP 并解压；仓库仍为私有时，先授权读取。建议 Python 3.12；Windows 或缺少 IANA 时区数据的环境需安装 `tzdata`。

以下以 Antigravity 当前用户范围为例，在仓库根目录执行：

```powershell
python tools/skillhub.py install --agent antigravity --profile english --apply
python tools/skillhub.py verify --agent antigravity --profile english
python tools/skillhub.py selftest --agent antigravity --profile english
```

如果只为一个个人学习文件夹部署，在以上三条命令中都加上 `--project "E:\Learning\English"`，并将路径换成自己的目录。其他环境的参数见[部署说明](docs/BOOTSTRAP.md)。

</details>

<details>
<summary><strong>导出可携带的教学包</strong></summary>

在仓库根目录运行，目标须为尚未创建的目录：

```text
python skills/learn-english-systematically/scripts/export_handoff.py "../English-Teaching-Pack"
```

分享给新学习者时只提供教学包。自己换 AI 接续时，另行提供最新 manifest、其指向的检查点及未合并事件，或授权读取自己的私人学习空间。教学包不自动包含个人档案，也不传递云盘权限。具体步骤见[跨 AI 使用指南](docs/USE_WITH_AI.md#portable-pack)。

</details>

## 05 / 版本与可信记录

| 版本对象 | 当前版本 | 说明 |
| --- | --- | --- |
| 仓库 / Gemini 部署版本 | **2026.12.05.3** | 私有 Apps Script 队列在独立虚构档案中通过完整链路验收，真实配置已启用；官方 MCP 为可选未连接路径。 |
| 英语教学技能 | **1.1.2** | 云盘能力检查、按原 ID 发布、独立回执与学习报告展示。 |
| 教学协议 / 测评蓝图 / 档案结构 | **1.0.1 / 1.0.0 / 1.0** | 沿用现有规则和兼容范围。 |

历史教学技能 1.1.1 完成的 **59 项回归测试、7 项安装自测**及 Windows / Linux 验证保留在原验收记录。1.1.2 的源码和资源指纹已改变，须使用本轮结果；实际教学仍以学习者表现和当前平台能力为依据。

本次同步改进的测试范围和宿主状态单独记录在[发布说明](docs/releases/2026.12.05.3.md)，不改变原教学规则或学习档案格式。

[最新正式发行](https://github.com/justintanghx/English-Learning-System/releases/latest) · [本轮同步更新](docs/releases/2026.12.05.3.md) · [历史保存与报告更新](docs/releases/2026.12.05.2.md) · [历史启动恢复更新](docs/releases/2026.12.04.1.md) · [仓库更名](docs/releases/2026.12.03.5.md) · [1.1.1 验收记录](docs/VALIDATION_1.1.1.md) · [自动验证](https://github.com/justintanghx/English-Learning-System/actions/workflows/validate.yml)

---

**专注学习，按需维护。** 本仓只收录英语相关技能、教学资源与工具。后续维护由真实的续学、记录或教学问题触发；每位学习者的目标、答案、成绩、录音和凭据保存在其独立授权的位置。

<p align="center"><sub><a href="catalog.json">技能目录</a> &nbsp; · &nbsp; <a href="docs/BOOTSTRAP.md">更新与回滚</a> &nbsp; · &nbsp; <a href="docs/UPGRADE_ASSESSMENT.md">历史升级评估</a></sub></p>

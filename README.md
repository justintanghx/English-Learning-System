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
  <a href="docs/releases/2026.12.05.4.md"><strong>查看版本验收</strong></a>
</p>

<p align="center"><sub>教学技能 1.1.3 &nbsp; / &nbsp; 英语专用仓库 &nbsp; / &nbsp; 个人学习档案独立保存</sub></p>

**本页对应部署版本 `2026.12.05.4`，新增可追溯的测评质量审查与报告摘要。** 审查与原学习档案分别保存，继续沿用原有教学协议、评分规则和学习断点。账号连接和私人部署需分别配置，更新仓库不会自动更新其他 AI 中的技能。

**本轮已通过 216 项本地测试、Gemini 原技能更新及无附件新会话验收。** Full 实际运行质量检查与报告，并拒绝错误检查点绑定；Chat 实际读取新版教学和审查资料。报告通过静态与渲染检查，本轮未重新完成桌面、窄屏及打印的浏览器实测。CI、正式发布状态、固定提交与包指纹见[本轮发布与验收记录](docs/releases/2026.12.05.4.md)。

---

<a id="start"></a>

## 01 / 开始今天的学习

把技能安装到你使用的 AI，授权它读取自己的学习档案，然后选一句开始。正式技能名为 **`learn-english-systematically`**，安装组合为 **`english`**。

| 你现在的情况 | 直接对 AI 说 |
| --- | --- |
| **第一次开始** | 我的目标是在生活和工作会议中自然表达。先确认我每周能投入的时间和语音条件，再从第一小组初测开始，每次等我回答。 |
| **继续上次课程** | 用系统英语学习读取我的最新档案、未合并记录和适用的私人质量审查，核对上次停在哪里，然后开始今天的第一项练习。 |
| **换电脑或换 AI** | 使用同一份学习档案，恢复目标、已完成题目、适用的审查结论和下一步，从上次未完成的地方接着教。 |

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

### 让测评结论有可核对的依据

教学技能 **1.1.3** 增加独立的[测评质量审查](skills/learn-english-systematically/references/assessment-quality.md)。工具检查试卷结构、蓝图覆盖、原记录算术、原卷与检查点的原始字节绑定，以及审查时间和证据是否齐备。听力需要真实音频检查；口语和写作需要四维量表、适用锚样与二次评分证据。

这些检查帮助发现需要复核的地方。题意是否成立、替代答案是否合理、评分解释是否有证据，仍由审查者实际阅读、作答或听音后判断；程序不自动完成语义裁决，也不据此修改旧题、答案、分数或掌握门槛。旧卷缺少审查记录时，保留未知条件，按具体问题补证据或安排有针对性的任务，不要求重做全部初测。

私人报告可附上与当前检查点严格匹配的质量摘要，只显示审查状态、日期和安全的汇总信息。质量摘要不输出原作答、答案键或私人证据链接。原有动态图表、动效开关、无 JavaScript 静态阅读、减少动效偏好及打印样式继续保留；报告展示的是生成时的档案，不会自行实时刷新。

## 03 / 换一个窗口，也接得上

**教学规则和个人进展分别保存。** 本仓提供可安装、可核验的技能；你的目标、作答、评分、复习历史和下一步，保存在你指定并授权的学习档案中。

| 接续需要什么 | 读取哪里 |
| --- | --- |
| 教学方法、测评蓝图、量表与复习规则 | 本仓已发布的完整技能目录。 |
| 学员身份、当前目标、学习断点与新记录 | 最新 `manifest.json`、其指向的检查点，以及尚未合并的学习事件。 |
| 已审查的歧义、漏判与证据限制 | 私人 `START_HERE.md` 或 manifest 指向的独立质量索引及适用审查记录；核对原卷和绑定的检查点。 |
| 本次课程结束后的保存结果 | 新记录写回同一档案后，重新读取核对，再报告实际保存状态。 |

更新时保留原始作答、已封存目标、试卷与历史评分；独立审查不覆盖主档。多个 AI 轮流接续时，按单写者方式更新。已启用[私有 Apps Script 队列](tools/apps-script-sync/README.md)时，宿主提交增量，由唯一发布者更新原 manifest，并核验匹配回执。该方案的独立虚构完整链路已在[上一轮验收](docs/releases/2026.12.05.3.md)通过；本轮沿用既有桥接核心和唯一的 15 分钟生产触发器，不重复声称已完成新的云端端到端验收。归档为异步过程，未核验成功回执时仍说明等待归档。

[档案交接与恢复](skills/learn-english-systematically/references/cloud-handoff.md) · [数据约定](skills/learn-english-systematically/references/data-contract.md)

## 04 / 带到你常用的 AI

**教学系统可以跨 AI 使用，完整功能取决于平台的资源读取、Python 执行与私人档案读写能力。** [分享与跨 AI 使用指南](docs/USE_WITH_AI.md)列出账号入口、安装方式和实际验收边界；每位学习者建立自己的私人档案，分享系统时只分享教学资源。

| 使用方式 | 从这里开始 |
| --- | --- |
| **ChatGPT** | 有 Skills 入口时按账号与工作区支持的方式导入单项技能；只有文件上传时使用可携带教学包。完整执行与保存能力另行核验。 |
| **Gemini 网页端** | 本版 Full 27 文件与 Chat 14 文件已在维护账号更新启用，并通过无附件新会话验收。Full 实际执行质量工具与报告；Chat 读取教学与审查资料。其他账号仍须自行安装并授权私人档案。[本轮验收](docs/releases/2026.12.05.4.md) · [生成、替换与续学](docs/BOOTSTRAP.md#gemini-apps) |
| **Codex / Antigravity / Gemini CLI / Claude Code** | 使用仓库安装器，安装后运行 `verify` 与 `selftest`。[部署说明](docs/BOOTSTRAP.md) |
| **豆包** | 平台入口与本仓适配状态见[能力与条件](docs/USE_WITH_AI.md#compatibility)；普通聊天能读取附件时可先使用教学资料。 |
| **只支持文件附件的 AI** | 导出可携带教学包，让 AI 先读取 `START_HERE.md`；接续已有学习时另行提供自己的档案。上传全仓 ZIP 不等于原生安装。 |

Gemini 部署版本 **2026.12.05.4** 与教学技能 **1.1.3** 分别标识。Full 在执行允许的六个工具入口前核对包内资源、准备独立工作副本和时区数据；每次 `prepare` 与 `run` 重新运行 **7 项自检**。随后读取原学习档案、未同步增量与适用质量索引。程序可运行不等于已取得语音或云盘权限。

[官方 Drive MCP 接入](tools/drive-mcp-adapter/README.md)仍是可选且未连接的路径，现有私有队列方案不依赖它。本轮没有引入新的收费服务。GitHub 发布不会自动替另一平台更新技能；分享时选择[固定发行 v2026.12.05.4](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.05.4)，核对正式发布状态与对应提交。其他版本见[发行列表](https://github.com/justintanghx/English-Learning-System/releases)。

<details>
<summary><strong>让当前 AI 完成安装</strong></summary>

让当前 AI 能读取本仓；仓库仍为私有时，先提供必要的只读授权，然后发送：

> 请从仓库 `justintanghx/English-Learning-System` 的固定正式版本读取部署说明，先确认当前平台支持的安装与执行方式。支持仓库安装器时，安装 `english` 组合，使用当前用户范围，运行 verify 并报告实际技能和版本，再运行 selftest；其他平台按其 Skill 导入或教学资料方式使用。如果我已有学习档案，请读取最新 manifest、其指向的检查点、未合并事件及私人入口指向的适用质量审查，核对学员身份后从断点续学。首次学习则先和我确定目标，并建立独立的私人档案。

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

分享给新学习者时只提供教学包。自己换 AI 接续时，另行提供最新 manifest、其指向的检查点、未合并事件及适用质量索引，或授权读取自己的私人学习空间。教学包不自动包含个人档案，也不传递云盘权限。具体步骤见[跨 AI 使用指南](docs/USE_WITH_AI.md#portable-pack)。

</details>

## 05 / 版本与可信记录

| 版本对象 | 当前版本 | 说明 |
| --- | --- | --- |
| 仓库 / Gemini 部署版本 | **2026.12.05.4** | 打包、运行入口和报告加入独立测评质量审查；Full 27 文件，Chat 14 文件。 |
| 英语教学技能 | **1.1.3** | 21 个正式源文件；新增质量检查工具、审查手册与虚构示例。 |
| 教学协议 / 测评蓝图 / 档案结构 | **1.0.1 / 1.0.0 / 1.0** | 沿用现有规则和兼容范围，不更改旧题、原评分或掌握门槛。 |

本版源文件和资源指纹已经改变，验收结论须绑定本版具体提交与包。历史安装、同步及报告验收保留在原记录；软件通过检查不等于题目已完成教育测量校准，也不代表所有 AI 账号具有同样能力。

[本轮测评质量更新](docs/releases/2026.12.05.4.md) · [历史完整同步验收](docs/releases/2026.12.05.3.md) · [历史保存与报告更新](docs/releases/2026.12.05.2.md) · [1.1.1 验收记录](docs/VALIDATION_1.1.1.md) · [自动验证](https://github.com/justintanghx/English-Learning-System/actions/workflows/validate.yml)

---

**专注学习，按需维护。** 本仓只收录英语相关技能、教学资源与工具。后续维护由真实的续学、记录或教学问题触发；每位学习者的目标、答案、成绩、录音、审查证据和凭据保存在其独立授权的位置。

<p align="center"><sub><a href="catalog.json">技能目录</a> &nbsp; · &nbsp; <a href="docs/BOOTSTRAP.md">更新与回滚</a> &nbsp; · &nbsp; <a href="docs/UPGRADE_ASSESSMENT.md">历史升级评估</a></sub></p>

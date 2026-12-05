# 分享与跨 AI 使用

**适用版本：英语教学技能 1.1.3、Gemini 部署 2026.12.05.4。** 本版加入独立测评质量审查及报告摘要，正式发布状态与具体验收证据见[本轮记录](releases/2026.12.05.4.md)。源码、本地执行、平台安装和私人档案保存分别核验；平台功能仍取决于使用者的账号、工作区和实际入口。

**本轮已通过 216 项本地测试、Gemini 原技能更新及无附件新会话验收。** Full 实际执行质量工具与报告，Chat 实际读取六份指定资料；报告的本轮静态与渲染检查通过，桌面、窄屏及打印的浏览器实测没有重新执行。CI 与正式发布状态见[本轮记录](releases/2026.12.05.4.md)。每位使用者仍须配置自己的账号、授权和私人档案。

本系统的教学协议、测评资料和 Python 工具可以带到不同 AI。完整使用需要该 AI 读取必要资源、执行工具，并读写学习者自己的持久档案。仅在聊天中提供资料时，可以按教学方法学习；程序计算和自动保存须另行确认。导入 Skill 本身不授予云盘权限。

既有的[Apps Script 私有队列](../tools/apps-script-sync/README.md)已在[上一轮独立虚构档案验收](releases/2026.12.05.3.md)完成 Gemini 上传、定时发布原 manifest、回执核验、相同请求重投零写入及新 Task 恢复。本轮沿用这条路径和唯一的 15 分钟生产触发器，不改桥接核心，也不把历史通过结果写成本版新包已完成端到端验收。[官方 Drive MCP](../tools/drive-mcp-adapter/README.md)仍为可选未连接路径；既有队列不依赖它，本轮不重复尝试该连接，也没有新增收费服务。

## 先选择版本和入口

1. 从[正式发行列表](https://github.com/justintanghx/English-Learning-System/releases)选择已正式发布的固定版本。本版入口为 [v2026.12.05.4](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.05.4)，下载前核对实际发布状态和 tag 对应提交。使用该版本自己的部署说明；`main` 与 `releases/latest` 都会随维护变化。
2. 按下表选择安装或资料使用方式。具有 Skill 入口的平台导入符合其要求的单项技能包；具备代码执行环境的 Agent 可用[仓库安装器](BOOTSTRAP.md)。整个仓库 ZIP 不是所有平台通用的原生安装包。
3. 首次学习时确定自己的目标并建立私人档案；已有学习记录时恢复原档案及适用的私人质量审查。公开源码、安装 Skill 和取得私人档案权限分别处理。

<a id="compatibility"></a>

## 各平台能使用到什么程度

| 平台／入口 | 当前判断 | 使用方式与限制 |
| --- | --- | --- |
| **ChatGPT：有 Skills 入口** | **条件支持** | 按账号的 Skills 入口、工作区权限和执行工具导入完整单项技能，分别验证资源读取、Python 和档案读写。本轮没有新增该入口的端到端验收。 |
| **ChatGPT：只有普通聊天／文件上传** | **教学资料可用，完整执行有条件** | 提供下述可携带协议和必要附件。文件可读不代表脚本可执行，也不代表已安装 Skill 或能自动回写私人档案。 |
| **Gemini Full Task** | **本版账号更新和无附件新 Task 验收通过** | Full 共 27 文件；全部 26 个清单资源及 21 个正式教学源原字节核对通过。实际执行 prepare、建档、校验、质量审查和报告，错误检查点绑定被拒绝。7 项自检通过；本轮宿主试验只使用虚构材料，私人档案与云端同步保持未检查。 |
| **Gemini 普通 Chat** | **本版账号更新和指定资料读取验收通过** | Chat 共 14 个 Markdown / JSON 文件。无附件新 Chat 实际读取入口、质量手册、虚构示例、恢复、交接和同步六份资料；不包含 Python 脚本，本次未执行程序或访问云盘，也未宣称逐项字节校验。 |
| **Codex / Antigravity / Gemini CLI / Claude Code** | **仓库已有安装支持** | 安装器已配置发现目录，安装后运行 `verify` 和 `selftest`。当前设备的 Python、资源与私人档案权限仍需验证；本轮没有在四个平台逐个新增宿主验收。 |
| **豆包普通聊天** | **附件可读时可使用教学资料；完整系统未实测** | 先验证该账号当前入口能否读取协议和所需附件，再开始教学。没有读取、执行和保存证据时，不承诺完整程序功能或自动接续。 |
| **豆包 Skills／插件、桌面 CLI** | **既有接入说明保留，本仓待适配** | 此前官方资料列出的 Skills 插件和桌面 CLI 连接器是独立入口；本仓尚无豆包 `plugin.json`／`com.doubao/cli.json` 适配和宿主验收。接入需满足其包结构、分发与权限要求，GitHub 链接本身不完成安装。 |

各平台的听力、口语训练取决于实际音频条件；同一份技能不保证不同模型的教学表达或语音评价完全相同。账号资格和产品入口可能变化，文末官方资料不能替代本账号实际检查。豆包普通聊天、插件、桌面 CLI 与其他模型 API 的能力不能互相作为验收证明。

## 本轮与历史证据的边界

| 检查层次 | 本轮记录方式 |
| --- | --- |
| 本地源码、安装与导出 | 216 项测试通过，含 158 项仓库 Python 测试、23 项 Drive adapter 测试及 35 项 Apps Script 测试；隔离安装、7 项注册自测和 23 文件便携导出通过。详细记录见[本版验收](releases/2026.12.05.4.md)。 |
| 本版 Gemini 宿主 | 原技能更新、独立管理页核对、无附件新 Full Task 执行和新 Chat 资料读取通过。匿名记录见 [`QUALITY_HOST_2026-12-05.json`](validation/QUALITY_HOST_2026-12-05.json)；这只证明实际受验账号与本版包的已列范围。 |
| CI 与正式发行 | 结果绑定具体源码提交及工作流，当前发布状态集中登记在[本版记录](releases/2026.12.05.4.md)。 |
| 私有队列同步 | [2026.12.05.3](releases/2026.12.05.3.md) 的完整虚构链路与生产配置是既有证据。本轮未修改桥接核心，不新增真实学习记录来制造技术验收。 |
| 其他平台与真实教学效果 | 本版不新增所有平台的安装证明，也不以代码测试声称题库已校准、CEFR 等级映射已验证或实际学习效果已证实。 |

[1.1.1 历史验收](VALIDATION_1.1.1.md)、[2026.12.05.2 保存与报告记录](releases/2026.12.05.2.md)及[2026.12.05.3 同步验收](releases/2026.12.05.3.md)保留在原页，不改写其当时结论。平台运行一次不构成临时工作区会永久保留的保证。

## 跨 AI 接续时携带适用的质量审查

教学技能 1.1.3 的质量工具在原档案旁独立运行。它检查试卷结构、蓝图覆盖、原记录算术、原卷及检查点原始字节哈希、审查时间顺序和必要证据；工具不会自动判断题意、答案语义或测评效度。

| 需要检查的内容 | 接续 AI 应做什么 |
| --- | --- |
| 原卷与原记录 | 使用封存原件及其原始字节，不重新序列化后冒充原哈希，不覆盖旧题、答案键、原作答或评分。 |
| 题意与可接受答案 | 实际阅读或独立作答，比较可接受的替代解释和评分依据；把已确认问题与未决歧义分开记录。 |
| 审查日期 | 记录真实审查时间；事后复核使用 `retrospective`，不把补审写成已经发生的事前审查。 |
| 听力证据 | 核对实际音频可播放、内容与私有脚本相符及真实施测条件。只有文本脚本或布尔标记不足以证明听力条件成立。 |
| 口语与写作 | 保留 `task`、`delivery`、`organization`、`language` 四维描述、适用锚样和二次评分证据；如是同一评分者复核，说明实际情况。口语的声音表现需要实际音频。 |
| 未决问题 | 保留原记录和限制，补必要证据或安排针对性新任务；缺少旧审查文书不等于能力为零，也不要求重做全部初测。 |

新 AI 应先读取私人 `START_HERE.md` 或 manifest 中 `quality_reviews` 指向的独立索引，再读取适用于当前测评的审查记录，核对原卷、学习者及绑定的历史检查点。已确认的漏判或歧义应进入后续教学解释，避免换窗口后重复沿用已知错误。索引不是主档替代物，也不会自动把历史审查绑定改成新修订。

使用工具的 AI 通过 `assessment_quality inspect` 和 `review` 检查输入；Gemini Full 通过统一 runtime 的 `--tool assessment_quality` 调用。只有聊天资料读取能力时，明确说明哪些内容已由实际审阅支持、哪些程序核验未执行。命令参数与运行示例见[部署说明](BOOTSTRAP.md#独立检查测评质量并生成摘要)及[质量审查手册](../skills/learn-english-systematically/references/assessment-quality.md)。

报告可以重复传入 `--quality-form` 与 `--quality-review`，每份审查匹配唯一原卷，并与展示的检查点严格绑定。质量摘要只显示状态、日期和安全汇总，不展示原作答、答案键、私人链接或证据引文；它不改原分数或掌握门槛。报告继续提供动态图表、动效开关、无 JavaScript 静态阅读、减少动效偏好和打印样式，展示生成时的数据，需重新生成才反映后续进度。

<a id="portable-pack"></a>

## 只支持聊天附件时：导出教学包

让有 Python 的环境在选定版本的仓库根目录执行，目标目录须尚不存在，且不能位于技能安装目录内：

```text
python skills/learn-english-systematically/scripts/export_handoff.py "../English-Teaching-Pack"
```

导出包含正式教学资源及以下接续入口；本版便携包共 23 文件：

| 文件 | 用途 |
| --- | --- |
| `START_HERE.md` | 告诉接收 AI 如何开始读取和恢复。 |
| `SYSTEM_PROTOCOL.md` | 合并教学入口与参考手册。 |
| `protocol-files.json` | 记录导出资源及指纹，供支持校验的环境核对。 |

先提供 `START_HERE.md`、`SYSTEM_PROTOCOL.md` 和当前环节需要的原始附件；平台若不能解压 ZIP，就提供它可读取的单个文件，并确认读取结果。缺少的测评资料或脚本应明确报告，不以模型猜测代替。完整资料的分批提供仍须符合平台的文件和上下文限制。

教学包**不包含个人学习档案**。分享给新学习者时提供教学包即可；自己换 AI 继续学习时，另行提供最新 manifest、其指向的检查点、未合并事件及适用的私人质量索引，或授权读取自己的私人学习空间。技能文件不会自动传递网盘权限、录音或聊天历史。

首次使用可发送：

> 请先读取 START_HERE.md、SYSTEM_PROTOCOL.md 和当前任务需要的附件，告诉我实际读到了哪些资源、能否执行 Python、能否持久保存档案。我是新学习者，请先确认我的目标、时间和语音条件，并为我建立独立的私人档案。不能读取、执行或保存的部分请明确说明。

已有档案时可发送：

> 请按系统交接协议读取我授权的最新 manifest、检查点、未合并事件，以及私人入口指向的适用质量审查，核对 learner_id、目标、已完成题目、已确认的复核结论和下一步，从原断点继续。课程结束后保存本次增量并读回核对；若不能回写，请交付可复制或下载的待同步记录。

## 每个人独立保存学习进度

每位学习者使用独立的 `learner_id` 和私人学习空间。不要把原作者或其他学习者的目标、作答、评分、录音、审查证据、凭据及私人目录链接附在共享技能包中，也不要写入仓库、Issue 或 Pull Request。私有质量索引和审查原件留在原授权位置。

换 AI 接续时，保持同一档案身份，恢复 manifest、它指向的检查点、尚未合并的事件及适用审查；不能因更换窗口或运行环境而重置目标、重新建档或重做已完成初测。多个 AI 轮流使用同一档案时，按单写者方式更新。

已启用私有队列的档案，宿主先读取该 hub 中唯一的 `sync-config.json`，核对学习者身份、目录及当前发布模式。`publisher_mode=apps_script` 且 `enabled=true` 时，宿主只提交不可变事件、检查点、候选和请求，由唯一的私有脚本更新原 manifest；具有直接内容更新工具的宿主也遵守此约定。旧聊天窗口在下次保存前重新读取同步配置与手册。后台已安装不等于本次请求已发布。

生产后台按 15 分钟周期检查队列，归档是异步的；触发器受服务配额与授权状态影响，不承诺精确或即时执行。宿主区分下列状态：

| 已核验状态 | 对学习者的说明 |
| --- | --- |
| 原始事件、检查点和请求已上传读回，尚未取得成功回执 | 本次学习记录已保存，正在等待云端归档。 |
| 匹配请求的成功回执、原 manifest 及当前检查点均已核验 | 本次学习进度已完成归档，可以在新对话中恢复。 |
| 请求冲突、权限失败或无法核验上传字节 | 说明具体原因与实际保存位置，保留待同步记录；不要要求重答已经保存的题目。 |

新会话重新读取固定入口、最新 manifest 和未合并事件。临时环境被清空时，从已安装技能重新准备工作目录并恢复外存档案。持久化依据是云盘原字节和回执，聊天上下文或临时目录不能替代它们。质量审查和云端保存回执分别回答测评证据、存储核验问题，不能互相代替。

课程结束后先保全新事件和检查点，再按配置完成请求或发布，并读回核对。缺少连接器或权限时，交付可复制或下载的 `pending_sync` 增量，明确实际保存位置。仅在临时任务磁盘上的记录不能称为已持久保存；环境清除后，未外存的作答不能从技能源码重建。详见[档案交接协议](../skills/learn-english-systematically/references/cloud-handoff.md)。

<a id="sharing"></a>

## 分享链接、原仓写权限与许可

分享时提供[仓库主页](https://github.com/justintanghx/English-Learning-System)、选定的固定 Release 和本指南。仓库仍为私有时，接收者需要合法的读取权限；仓库公开后，普通访问者可以按 GitHub 的功能查看、下载或 fork。**公开可读不会自动授予原仓库的写入权限。** 原仓库的写入和合并仍受其权限与实际规则约束；本文不表示已配置任何分支保护。

fork 是别人控制的独立副本，修改 fork 不会直接改动 `justintanghx/English-Learning-System`。对方可以提出 Pull Request，经原仓库的授权合并流程才会纳入原仓库。公开源码无法阻止别人保存或修改自己的副本；本说明保护边界针对原仓库的写入权限，而非禁止复制的技术措施。参见 [GitHub 个人仓库权限](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/permission-levels-for-a-personal-account-repository)与 [fork 说明](https://docs.github.com/en/pull-requests/get-started/about-forks)。

核验时本仓尚无统一的 `LICENSE`。公开源码不等于已经授予 MIT 等开源许可；本指南不新增这类授权，也不替第三方材料改写许可。GitHub 平台内的查看与 fork 权利按其条款处理，其他使用、修改或再分发范围以适用许可或作者另行授权为准。详见 [GitHub 许可说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)。

使用现有平台、Python 和自己的档案空间即可开始，不必为分享源码另建付费服务。各 AI 的账号资格、免费额度、执行功能及第三方服务费用由平台决定，本指南不承诺所有平台的完整功能均免费，也不要求购买新的订阅。

## 官方说明

以下一手文档于 **2026-12-05** 核对；用于说明平台能力和发现目录，实际入口以使用者当前账号为准。

| 平台 | 官方文档 |
| --- | --- |
| ChatGPT | [Skills 管理与账号范围](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) · [文件上传](https://help.openai.com/en/articles/8555545-uploading-files-and-audio-to-chatgpt) |
| Gemini Apps | [Skills 管理](https://support.google.com/gemini/answer/17094296?hl=en) |
| Codex | [Skill 创建与发现目录](https://learn.chatgpt.com/docs/build-skills) |
| Antigravity | [Skills](https://antigravity.google/docs/skills) |
| Gemini CLI | [Agent Skills](https://geminicli.com/docs/cli/skills/) |
| Claude Code | [Skills](https://code.claude.com/docs/en/skills) |
| 豆包 | [插件、Skills 与 CLI 连接器](https://open.doubao.com/document/plugin-docs-center/getting-started/what-is-plugin) |

[返回首页](../README.md) · [安装与更新](BOOTSTRAP.md) · [本轮版本验收](releases/2026.12.05.4.md)

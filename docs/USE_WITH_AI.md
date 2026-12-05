# 分享与跨 AI 使用

**核验日期：2026-12-05。** 当前源码为英语教学技能 **1.1.2**、Gemini 部署 **2026.12.05.3**，当前状态见[本轮记录](releases/2026.12.05.3.md)。源码或本地验证不等于正式发布，也不代表平台已安装新版。平台功能可能随账号、工作区设置和产品入口变化，官方文档支持某项能力不等于本仓已在该入口完成实测。

本系统的教学协议、测评资料和 Python 工具可以带到不同 AI。完整使用需要该 AI 读取必要资源、执行工具，并读写学习者自己的持久档案。仅在聊天中提供资料时，可以按教学方法学习，程序计算和自动保存须另行确认。

**本轮正式保存方案是 [Apps Script 私有队列同步](../tools/apps-script-sync/README.md)，已在独立虚构档案中完成整条链路验收。** Gemini 通过已有 Drive 连接上传事件、检查点、候选和请求，私有脚本定时更新原 manifest；随后核验匹配回执、新旧检查点，并由一个全新 Gemini Task 独立恢复。相同请求重投后手动执行同一发布核心，确认没有再次写入或增加修订。验收触发器已清理，唯一的生产触发器保持 15 分钟周期；真实档案原字节不因本次虚构验收改变。详见[本轮记录](releases/2026.12.05.3.md)。导入 Skill 本身不授予云盘权限，每次实际学习结束仍须核验本次保存结果。

[官方 Drive MCP 接入](../tools/drive-mcp-adapter/README.md)保留为可选路径。个人 OAuth 客户端、回调与所需 API 已配置，但 Gemini 普通连接和官方 Developer Mode 都在账号授权前返回“This MCP server is not yet supported.”，连接尚未建立。所选私有队列方案不依赖该连接。每位使用者需配置自己的账号、授权和私有部署，下面的单账号实测结果不会自动转移到其他用户。

## 先选择版本和入口

1. 从[正式发行列表](https://github.com/justintanghx/English-Learning-System/releases)选择已正式发布的版本。本轮固定入口是 [v2026.12.05.3](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.05.3)，安装时核对该 tag 的实际提交。下载后使用该版本自己的部署说明，并保留 tag 与提交记录；`main` 和 `releases/latest` 都会随维护变化。
2. 按下表选择安装或资料使用方式。具有 Skill 入口的平台导入符合其要求的单项技能包；具备代码执行环境的 Agent 可用[仓库安装器](BOOTSTRAP.md)。不要把整个仓库 ZIP 当成所有平台通用的原生安装包。
3. 第一次学习时确定自己的目标并建立私人档案；已有学习记录时恢复自己的档案。公开源码、安装 Skill 和取得私人档案权限分别处理。

[`2026.12.05.2` 候选](releases/2026.12.05.2.md)在上一候选基础上更新保存规则和学习报告。上一 [`2026.12.04.1` 候选](releases/2026.12.04.1.md)的 Gemini Full Task 运行与恢复验收是历史记录，不能作为新包已通过的证明。本轮 `2026.12.05.3` 包含这些源码改进，并另行完成本文列明的新资源与云端验收；历史候选的通过或未通过结论不自动继承。

<a id="compatibility"></a>

## 各平台能使用到什么程度

| 平台／入口 | 当前判断 | 使用方式与限制 |
| --- | --- | --- |
| **ChatGPT：有 Skills 入口** | **条件支持** | 官方支持上传 Skill；先确认自己账号的 Skills 入口、工作区权限及执行工具。导入完整单项技能后，分别验证资源读取、Python 和档案读写。本指南未新增该入口的端到端验收。 |
| **ChatGPT：只有普通聊天／文件上传** | **教学资料可用，完整执行有条件** | 提供下述可携带协议和必要附件。文件可读取不代表脚本可执行，也不代表已安装 Skill 或能自动回写私人档案。 |
| **Gemini Full Task** | **资源、程序与虚构档案完整保存链路已实测** | `2026.12.05.3` 已保存启用；无附件新 Task 核对 24 文件、23 个资源哈希及 18 个教学源，prepare / init / validate / render 4 条命令全部退出 0，7 项未缓存自检通过。Gemini 上传独立虚构增量后，经定时 Apps Script 发布原 ID manifest，完成读回、相同请求重投零写入和全新 Task 冷恢复；详见[本轮记录](releases/2026.12.05.3.md)。宿主无需具备原 ID 内容更新工具；它须能创建文件、读取原字节及查询匹配回执。 |
| **Gemini 普通 Chat** | **新版指定资源读取已实测** | `2026.12.05.3` 已保存启用，共 12 文件。无附件的新普通 Chat 实际读取根入口、同步指引、运行恢复与测评资料，并正确解释发布者、待同步、回执及等级限制；不是全部资源字节校验、Python 执行或云盘写回验收。 |
| **Codex / Antigravity / Gemini CLI / Claude Code** | **仓库已有安装支持** | 安装器已配置官方发现目录，安装后运行 `verify` 和 `selftest`。当前设备的 Python、资源与私人档案权限仍需验证；本指南没有在四个平台逐个新增宿主验收。 |
| **豆包普通聊天** | **附件可读时可使用教学资料；完整系统未实测** | 先验证该账号当前入口能否读取协议和所需附件，再开始教学。没有读取、执行和保存证据时，不承诺完整程序功能或自动接续。 |
| **豆包 Skills／插件、桌面 CLI** | **平台已有接入能力，本仓待适配** | 官方提供 Skills 插件和仅桌面端可用的 CLI 连接器；本仓尚无豆包 `plugin.json`／`com.doubao/cli.json` 适配和宿主验收。接入需满足其包结构、分发与权限要求，GitHub 链接本身不完成安装。 |

ChatGPT 的官方 Skills 说明按账号资格、产品入口和工作区设置提供功能；不能承诺每位使用者都有相同入口。豆包的普通聊天、插件和桌面 CLI 是不同入口，火山方舟模型 API 或其他编程产品的能力不能作为普通豆包聊天的验证证据。对应官方资料见文末。

各平台的听力、口语训练仍取决于实际音频条件；同一份技能不保证不同模型的教学表达或语音评价完全相同。档案身份和保存结果必须按同一交接协议核验。

## 历史与本轮验证范围

- 原教学技能 **1.1.1** 的本地回归、安装自测及 Windows / Linux 验证见[原版验收记录](VALIDATION_1.1.1.md)。这些结果不等于所有 AI 宿主均已验收。
- Gemini 部署候选 **2026.12.04.1** 已记录 **85 项本地回归**与 Full Task 的资源、工具和工作副本恢复验收；普通 Chat 的资料读取复测未通过，真实档案云端读写和候选 Windows / Linux CI 仍待完成。以[候选记录](releases/2026.12.04.1.md)为准。
- 教学技能 **1.1.2**、部署候选 **2026.12.05.2** 已完成 115 项本地回归及新版 Full 的无附件 Task 资源核验与 6 条命令执行。Chat 仅确认保存启用及文件清单；本轮宿主测试未访问真实学习档案或 Drive。具体结果以[本轮记录](releases/2026.12.05.2.md)为准，不继承旧版通过结论。
- 部署版本 **2026.12.05.3** 已完成 166 项本地测试、源码提交 `ef2202fc69b6dec7059b0be6800da781151bd102` 的 Windows / Ubuntu CI、新 Full 的无附件 Task 运行及普通 Chat 指定资源读取。后续 Full 通过私人档案只读核验；私有 Apps Script 已授权，初始虚构写回与重复执行通过，真实配置、续学入口维护和生产定时空队列执行通过。桌面及两种手机宽度的虚构报告已完成主要交互检查。对应 CI、资源与包指纹仍绑定原记录。
- 后续维护提交 **`6bcf7a7a420c9be407d00e27f20853b986c7340c`** 增加隔离的通用 sandbox runner 和一次性验收触发器，原生产 handler 与发布核心完整保留；35 项 Apps Script 测试、包括全部 7×7 资源交叉重用拒绝与独立代码复核通过。Gemini 实际上传的虚构增量在后台定时执行中完成修订 2→3，并读回成功回执、原 ID manifest 与检查点。相同原请求重投后，手动同核心运行返回 `writes=0` 与 `already_verified`；全新 Gemini Task 未获预期修订或哈希，仍独立读取并验证档案，恢复修订 3 及两条虚构事件。验收触发器已删除，仅保留原生产触发器。该维护不替换现有 tag、发行 ZIP 或 Gemini Skill 包。
- 官方 MCP 当前仍未连接，不进行同 ID / etag 成功声明；按后续确认的交付范围，它是可选能力，不阻塞所选私有队列方案。首次真实学习队列发布仍未观察，真实学习数据没有被用来制造验收事件。参见[最新记录](releases/2026.12.05.3.md)。
- 本指南新增的是入口与能力说明，没有新增其他平台的实际安装、真实学习档案写回或永久环境保存验收。平台能运行一次，不构成它会永久保留临时工作区的保证。

<a id="portable-pack"></a>

## 只支持聊天附件时：导出教学包

让有 Python 的环境在选定版本的仓库根目录执行，目标目录须尚不存在，且不能位于技能安装目录内：

```text
python skills/learn-english-systematically/scripts/export_handoff.py "../English-Teaching-Pack"
```

导出包含原教学资源，以及三个接续入口文件：

| 文件 | 用途 |
| --- | --- |
| `START_HERE.md` | 告诉接收 AI 如何开始读取和恢复。 |
| `SYSTEM_PROTOCOL.md` | 合并完整教学入口与六份参考手册。 |
| `protocol-files.json` | 记录导出资源及指纹，供支持校验的环境核对。 |

先提供 `START_HERE.md`、`SYSTEM_PROTOCOL.md` 和当前环节需要的原始附件；平台若不能解压 ZIP，就提供它可读取的单个文件，并确认读取结果。缺少的测评资源或脚本应明确报告，不以模型猜测代替。完整资料的分批提供仍须符合平台的文件和上下文限制。

教学包**不包含个人学习档案**。分享给新学习者时提供教学包即可；自己换 AI 继续学习时，另行提供最新 manifest、其指向的检查点和未合并事件，或授权该 AI 读取自己的私人学习空间。技能文件不会自动传递网盘权限、录音或聊天历史。

首次使用可发送：

> 请先读取 START_HERE.md、SYSTEM_PROTOCOL.md 和当前任务需要的附件，告诉我实际读到了哪些资源、能否执行 Python、能否持久保存档案。我是新学习者，请先确认我的目标、时间和语音条件，并为我建立独立的私人档案。不能读取、执行或保存的部分请明确说明。

已有档案时可发送：

> 请按系统交接协议读取我授权的最新 manifest、检查点及未合并事件，核对 learner_id、目标、已完成题目和下一步，从原断点继续。课程结束后保存本次增量并读回核对；若不能回写，请交付可复制或下载的待同步记录。

## 每个人独立保存学习进度

每位学习者使用独立的 `learner_id` 和私人学习空间。不要把原作者或其他学习者的目标、作答、评分、录音、凭据及私人目录链接附在共享技能包中，也不要写入仓库、Issue 或 Pull Request。

换 AI 接续时，保持同一学习者的档案身份，恢复 manifest、它指向的检查点及尚未合并的事件；不能因更换窗口或运行环境而替已有学习者重置目标、重新建档或重做已完成初测。多个 AI 轮流使用同一档案时，按单写者方式更新。

已启用私有队列的档案，宿主须先读取该 hub 中唯一的 `sync-config.json`，核对学习者身份、目录和当前发布模式。`publisher_mode=apps_script` 且 `enabled=true` 时，宿主只提交不可变事件、检查点、候选和请求，由一个私有脚本更新原 manifest；具有直接内容更新工具的宿主也遵守此约定。正在使用的旧聊天窗口，应在下一次保存前重新读取当前同步配置和新版同步手册。后台已安装不等于本次请求已发布，仍须核对请求回执及当前指针。

生产后台按 15 分钟周期检查队列，归档是异步的；触发器受服务配额与授权状态影响，不承诺精确或即时执行。宿主应区分下列结果：

| 已核验状态 | 对学习者的说明 |
| --- | --- |
| 原始事件、检查点和请求已上传读回，尚未取得成功回执 | 本次学习记录已保存，正在等待云端归档。 |
| 匹配请求的成功回执、原 manifest 及当前检查点均已核验 | 本次学习进度已完成归档，可以在新对话中恢复。 |
| 请求冲突、权限失败或无法核验上传字节 | 说明具体原因与实际保存位置，保留待同步记录；不要要求重答已经保存的题目。 |

新会话重新读取固定入口、最新 manifest 和未合并事件；临时云计算机被清空时，从已安装技能重新准备工作目录并恢复外存档案。持久化依据是云盘原字节和回执，聊天上下文或临时运行目录不能替代它们。

课程结束后先保全新事件和检查点，再按协议更新 manifest 并读回核对。缺少连接器或权限时，交付可复制或下载的 `pending_sync` 增量，明确其实际保存位置。只有临时任务磁盘上的记录不能被称为已持久保存；环境清除后，未外存的作答不能从技能源码重建。详见[档案交接协议](../skills/learn-english-systematically/references/cloud-handoff.md)。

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

[返回首页](../README.md) · [安装与更新](BOOTSTRAP.md) · [本轮版本验收](releases/2026.12.05.3.md)

# 安装、验收、发布和回滚

**本页对应部署 `2026.12.06.4` 与教学技能 `1.4.1`。** 当前包由 56 个正式源文件生成：Full 62 文件（完整性清单列出 61 个资源，清单自身另计）、Chat 34 文件。本版按当前任务加载资料，增加批量词汇处理、路由索引和归档准备，复用严格绑定的成功自测回执；保留完整课程、语义评分、音视频、动态调课、目标协商与原始记录。正式发布状态、固定提交、包指纹与实际验收范围见[本轮记录](releases/2026.12.06.4.md)，工程节省的范围见[效率实测](EFFICIENCY.md)。

此前 [1.4.0 / 2026.12.06.3](releases/2026.12.06.3.md) 的诊断报告、正式课讲授反馈、有依据的教学调整、独立预算、半课接续和目标协商保持。完整规则见[课程设计](COURSE_DESIGN.md)、[适应性教学设计](ADAPTIVE_TEACHING.md)和[目标与课程变更研究](GOAL_AND_CURRICULUM_CHANGES.md)；历史版本的验收不替代本版实际结果。
**216 项本地测试、Gemini 原技能更新及无附件新会话验收属于部署 2026.12.05.4 的历史结果。** 当时 Full 完成原字节核验、runtime、质量工具、报告和错误绑定拒绝检查，Chat 实际读取六份指定资料，详见[2026.12.05.4 记录](releases/2026.12.05.4.md)。[2026.12.05.5](releases/2026.12.05.5.md)另记录教师接续规则及对应宿主检查。这些结果不表示 1.4.1 已通过相同验收；本版测试、宿主、CI 与正式发布状态集中登记在[2026.12.06.4 记录](releases/2026.12.06.4.md)。固定发行入口为 [v2026.12.06.4](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.06.4)，使用前核对实际发布状态与对应提交。

本仓库已公开，可直接克隆，也可从选定的固定正式 Release 下载 ZIP 后解压。如使用另行维护的私有副本，先取得该副本的只读授权。下列仓库命令在仓库根目录运行。Git 用于获取版本，安装器只读当前检出内容，支持 Windows、macOS 和 Linux 的 Python 3。建议使用 Python 3.12；Windows 可用 `py -3.12`，macOS 和 Linux 可用 `python3` 代替下文的 `python`。

## 在另一台电脑或另一款 AI 上使用

1. 确认该 AI 能读取选定版本。如使用私有副本，在 GitHub 使用限定到该仓库的只读授权，或通过已授权的 Git 客户端克隆。AI 客户端若有独立云端环境，在实际执行任务的环境中部署。每个代码仓库和每个学习资料目录的授权分别管理。
2. 打开实际要使用的项目或学习文件夹。先运行 `python tools/skillhub.py list`。在下列命令中替换 `AGENT` 和项目路径；本仓英语组合为 `english`。脚本从自己的仓库定位资源，所以也可用脚本绝对路径运行。
3. 先安装，再验收。每台新设备、每个新运行环境或技能版本变化后重跑。重复安装同一版本会显示 `unchanged`。在目标工作区打开新对话，请 AI 显示实际识别到的技能名，再从该技能的 `SKILL.md` 开始。

```text
python tools/skillhub.py install --agent AGENT --profile english --project "项目目录" --apply
python tools/skillhub.py verify --agent AGENT --profile english --project "项目目录"
python tools/skillhub.py selftest --agent AGENT --profile english --project "项目目录"
```

| 使用环境 | AGENT | 项目目录内的安装位置 | 识别方法 |
| --- | --- | --- | --- |
| Codex | `codex` | `.agents/skills/` | 在项目中打开 `/skills` 或输入 `$技能名` |
| Antigravity App / IDE / CLI | `antigravity` | `.agents/skills/` | 新会话请求按技能名执行；App/CLI 也可用 `/技能名` |
| Gemini CLI | `gemini-cli` | `.agents/skills/` | 在项目中运行 `/skills reload` 和 `/skills list` |
| Claude Code | `claude-code` | `.claude/skills/` | 在项目中输入 `/技能名` |

Codex、Antigravity 和 Gemini CLI 在同一个项目目录可共用同一份安装。Claude Code 在该项目下使用自己的发现目录。去掉 `--project` 会安装到当前设备的用户目录，适合希望各项目共同可见的技能。日常区分个人和工作时，优先指定项目目录。可重复给出 `--profile` 或 `--skill`；顺序按组合后单项保留，重复项执行一次。去掉 `--apply` 可预览位置及版本。

纯聊天产品如支持导入技能，可把完整的单项技能目录按产品要求导入。只支持附件时，使用[可携带教学包](USE_WITH_AI.md#portable-pack)，让 AI 从 `START_HERE.md` 进入精简 `SKILL.md` 和当前任务所需资料；`SYSTEM_PROTOCOL.md` 保留作完整参考，不作为每日全文必读入口。上传整个仓库 ZIP 不等于原生安装。涉及脚本、语音或云端档案的任务，还需要当前 AI 提供相应能力；下载文件到个人电脑不会替 AI 的远端执行环境完成部署。

直接使用仓库工具时，Windows 或没有系统 IANA 数据库的 Python 环境先运行 `python -m pip install tzdata`，再执行 selftest；该依赖只提供时区数据，不修改系统时区。下方 Gemini Full 包另附离线时区数据和运行恢复入口。本地 Python 自测不能替代实际宿主的语音、云盘读写和文件权限检查。

平台说明见 [Codex](https://developers.openai.com/codex/skills/)、[Antigravity](https://antigravity.google/docs/skills)、[Gemini CLI](https://geminicli.com/docs/cli/skills/) 和 [Claude Code](https://code.claude.com/docs/en/skills)。

<a id="gemini-apps"></a>

## Gemini 网页端：Chat 与 Task

Gemini 网页端与 Gemini CLI 分别部署。网页端使用同一份教学源生成两个适配包：Chat 提供教学资料，Full 在 Task 中提供完整程序工具。教学版本 **1.4.1** 与部署版本 **2026.12.06.4** 同时写入入口及 ZIP 文件名。本版保留课程、视频、语音、目标协商与教学调整工具，保持主档 1.0、协议 1.0.1 与蓝图 1.0.0，保留已封存目标和原始评分。

| 使用场景 | 技能名称 | 包的内容与边界 |
| --- | --- | --- |
| 对话教学、课程组织、视频／语音教学说明、测评与复习资料阅读 | `learn-english-systematically` | Chat 共 34 个 Markdown / JSON 文件，包含教学与多模态手册、测评蓝图、题型锚样、质量审查及虚构示例、原始入口、同步与环境恢复说明；不附带执行脚本。 |
| 档案恢复、课程执行、视频播放器、语音事件、进度、排程、质量检查及报告 | `learn-english-systematically-full` | Full 共 62 文件，包含 56 个正式源文件及部署适配资源；完整性清单逐项记录另外 61 个文件。使用 Python 的功能须在 Task 实际执行。 |

共享教学参考与素材共 **30 项**。可携带交接包保留全部 **56 个原始文件**，加上协议入口与索引，共 **59 文件**，索引记录其中 58 份载荷；安装目录注册 **24 项自检命令**。这些注册命令与 runtime 的 17 项离线自测分别记账；后者成功回执可在同一完整绑定下复用，不能把缓存复用或重复运行累计成独立测试数量。

### 教师如何默认推进初测

恢复档案并核对已答小块后，教师按既定蓝图和断点组织剩余初测。每个小块完成时，简要说明当前完成情况，接着给出下一可行小块的说明或题目，并等待学习者作答；不把决定下一项常规初测的责任反复交给学习者。学习者要求暂停、明确提出其他安排，或出现真实技术阻塞时，再调整推进方式。

缺少可用音频时，说明听力或口语证据尚缺哪些条件，并先推进当前能够有效完成的其他诊断。文字材料不能充当真实听力，未测项目不能记为零分或已完成，也不因一个模态受阻而重做已完成小块。正式目标确认、原测评条件和评分规则继续沿用既有协议。

### 课程、视频和语音接入

诊断完成或剩余必测模态暂不可进行时，先解释五域成绩、完整综合分或缺项原因、能力画像、词汇测量状态及课程依据。历史诊断在正式目标封存后仍单独展示，不冒充新目标成绩；没有单独词汇测量就不能生成词汇总量。正式教学提供必要词义、完整示范、逐题订正和修正机会，不能以连续题组替代讲授。

随后教师依照[课程设计](COURSE_DESIGN.md)生成完整阶段、单元、课次与活动目录，说明学习目标、具体材料、预期产出、预算和验收路径。学习者接受后封存。旧档案没有详细课次目录时，先按原目标补充并确认课程，不把升级等同于授权重写旧目标。

| 工具 | 本版职责 | 验收重点 |
| --- | --- | --- |
| `curriculum_runtime` | 校验和封存课程，计算课次、预算与活动进度 | 固定摘要、前置要求、完成证据、暂停接续、接受后新版本及历史保留 |
| `lesson_media` | 生成可播放素材与分段任务组成的视频课播放器，保留作答草稿 | 实际素材可播放、字幕与问题可用、草稿回收、教师核对；观看时长不自动增加掌握率 |
| `voice_bridge` | 按宿主实际能力创建语音任务胶囊，将实际逐轮记录转为同一档案的增量 | 实时工具或延后归档路线、学员／课程绑定、音频与转写区别、幂等、并发冲突和中断位置 |

这些操作由有工具的教学代理执行。播放器导出草稿、桥接器生成事件、云端归档成功是不同状态；只有完成原档案的发布与读回核验才报告同步完成。语音代码测试不代替真实麦克风验收，Gemini Task 的工具可用也不自动证明 Gemini Live 继承了同一执行环境。使用者当前宿主的能力探测结果决定实际路线，详见[视频教学](../skills/learn-english-systematically/references/multimodal.md)和[语音接续](../skills/learn-english-systematically/references/voice-sessions.md)。

### 完整示例媒体与无合成工具的恢复

本版另外提供 `full-course-media.zip` 完整示例媒体附件，独立于 Full／Chat 技能安装 ZIP。Full 技能原包保留三个默认有声微课及通用生产器；此附件保存完整三组课程的九节教学／复习课视频、字幕和十五个独立测评声音。取得当前固定发布附件后，经 `run --tool course_media -- import --source full-course-media.zip --out-dir NEW_COURSE_CACHE` 恢复到新目录；后续 `lesson/checkpoint/batch --cache NEW_COURSE_CACHE ...` 逐字节验证并复用对象，不需要 FFmpeg。媒体包内含教师用测评原稿，不能把整个包交给正在做未见测试的学习者。任意新目标、新课文仍须由实际可用的宿主媒体工具生产，或取得该请求的已验证媒体；提取三个默认样例或恢复这批完整示例，均不证明任意新目标已合成成功。

### 生成当前包并替换原技能

在仓库根目录运行以下命令。输出目录须与技能源目录分离，且不能已有同名安装包：

```text
python -B tools/package_gemini.py --source skills/learn-english-systematically --out-dir ../English-Gemini-Pack
```

生成以下两个包：

- `learn-english-systematically-1.4.1-gemini-chat-2026.12.06.4.zip`
- `learn-english-systematically-full-1.4.1-2026.12.06.4.zip`

打包器只读取明确列出的 **56 个正式文件**，再加入本版部署组件；仅忽略 `scripts/__pycache__/` 下已知脚本对应的正常 Python `.pyc` 缓存。缺文件、其他额外文件、链接文件或已存在的输出包都会使打包停止，不把学习者档案或工作区资料带入技能。两包都把正式 `SKILL.md` 原始字节保存在 `references/release-entry.md`，教学参考资料与素材保留源字节。ZIP 使用固定成员顺序与元数据，可在同一运行环境重复生成相同字节。

在 Gemini 的 Customize → Skills 中打开对应原技能，选择 Replace skill，上传相应 ZIP 并保存。[Google 官方说明](https://support.google.com/gemini/answer/17094296?hl=en)也支持上传根目录含 `SKILL.md` 的完整文件夹；若 ZIP 上传失败且当前入口提供文件夹选择，可解压同一已核验包后上传整个技能文件夹。平台还提供 Edit with Gemini 更新方式，实际采用的路径均需回管理页核对保存、启用和完整资源。保留原技能名称，完整工具在 Task 选择 `-full`。上传出错不算更新完成，也不据此删除原技能。GitHub 发布不会替账号内技能更新。

替换后分别在无附件的新 Task 和新普通 Chat 中核对入口版本与实际资源。Full 核对 62 文件、61 个清单资源和 56 个教学源，再实际执行受验工具，检查首次自测与同绑定缓存回执的区别；Chat 按受验任务读取指定资料，说明不能执行 Python。用虚构材料检查目录稳定、课时计算、暂停接续、媒体证据和音频不可用时的安排。验收读取多份资源不构成每次学习全文加载的要求。仅复述版本号、管理页显示文件数量或旧窗口仍能对话，均不足以证明新版完整可用。实际结果登记在[2026.12.06.4 验收记录](releases/2026.12.06.4.md)，以该记录为准；未登记项目仍待验收，账号实测不自动转移到其他使用者。

历史部署 **2026.12.05.4 / 教学 1.1.3** 在维护账号通过 `Edit with Gemini` 更新原有 Full 和 Chat，管理页核对了保存、启用、版本与文件数。其无附件 Full Task 核对全部 26 项资源及 21 项教学源并运行质量审查与报告，无附件 Chat 读取了六份指定资料。匿名记录见 [`QUALITY_HOST_2026-12-05.json`](validation/QUALITY_HOST_2026-12-05.json)。这些检查未访问私人学习档案，不替代 1.4.1 动态教学、目标协商和正式终测适用性机制的宿主验收，也不替代每次学习结束后的保存核验。

### Task 启动检查与工作环境恢复

Full 入口在执行工具前使用 `scripts/gemini_runtime.py`。每次 `prepare` 和 `run` 都核对原包、实际执行字节、Python 解释器与学习者时区，复用有效工作副本或恢复新副本。**17 项离线自检**首次执行，后续仅在 generation、源码、解释器、时区等完整绑定一致且成功回执有效时复用；绑定变化、回执缺失或失败会重新检查。`run` 通过完整性核验及新执行或有效复用的自测后，才调用允许的工具。源可为 Full 包目录或其 ZIP。

默认 CLI 仅返回紧凑可信摘要。`cached=true` 明确表示复用已保存的成功自测，原执行时间和回执位置保留，不声称本轮重跑；`integrity_checked_now=true` 表示本轮实际完整性检查。排错时加 `--details` 显示完整报告，或加 `--refresh-selftests` 强制重跑。Python API 仍返回完整报告。

工作目录须与源分离，使用空目录或该启动器已标识为自有的目录。个人档案、质量审查和报告输出放在独立授权的位置，不放进源包或运行目录。以下路径与前述打包输出对应；检查点须为已取得的原始文件副本，时区使用档案中的实际值：

```text
python -B tools/gemini_runtime.py prepare --source "../English-Gemini-Pack/learn-english-systematically-full-1.4.1-2026.12.06.4.zip" --workspace "../English-Task-Runtime" --timezone Asia/Shanghai
python -B tools/gemini_runtime.py run --source "../English-Gemini-Pack/learn-english-systematically-full-1.4.1-2026.12.06.4.zip" --workspace "../English-Task-Runtime" --timezone Asia/Shanghai --tool learning_engine -- validate "../English-Learner-Copy/checkpoint.json"
```

在 Gemini Task 中，若当前目录为完整的 Full 包目录，可从包内运行：

```text
python3 scripts/gemini_runtime.py prepare --source . --workspace "../English-Task-Runtime" --timezone Asia/Shanghai
python3 scripts/gemini_runtime.py run --source . --workspace "../English-Task-Runtime" --timezone Asia/Shanghai --tool learning_engine -- validate "../English-Learner-Copy/checkpoint.json"
```

由执行 AI 将示例路径替换为当前可读的完整包、私有运行目录和实际档案副本。`--tool` 接受 **21 个入口**：`learning_context`、`vocabulary_archive`、`learning_engine`、`learning_archive`、`runtime_checks`、`review_scheduler`、`export_handoff`、`assessment_quality`、`curriculum_runtime`、`lesson_media`、`voice_bridge`、`adaptive_learning`、`goal_management`、`goal_assessment`、`teaching_design`、`teaching_media`、`vocabulary_assessment`、`education_platform`、`course_enrollment`、`teaching_orchestrator`、`course_media`；`--` 后为相应工具参数。`learning_dashboard.py` 由引擎调用。输出必须位于源包和运行目录之外。一般 `--out` 与 `--out-dir` 使用新路径；`vocabulary_archive prepare/queue-plan` 可重用其同输入、完整校验的不可变输出目录，不能覆盖不同输入或未知文件。`course_media --cache` 也受路径保护，只允许新目录、空目录或可识别的专用媒体缓存，已验证对象按原字节复用，不能把普通档案目录当作缓存。

17 项离线自检包括原来的复习自测、档案工具入口、虚构学员建档、校验、指标、适应性指标、目标管理指标、仪表板和教学包导出；另实际运行目标成绩计算、随包音视频提取、先教后练课堂接续、真实词表测量、新目标课程归档增量、报告到教学路由、全部课程节点的工作单，以及没有合成能力时准确保留的媒体工作单。无需外部网络或模型下载。保存的完整回执逐项报告实际结果；紧凑摘要显示本轮执行或复用状态。完整测试、实际音频质量、真实麦克风和云端存档仍分别验收，不能从自检成功推断。

新 Task 不应直接当作环境被清空的证明；先检查实际资源和运行结果。工作副本缺失时，从仍可读取且通过校验的 Full 包恢复。完整性清单用于发现缺失、意外改动和版本不匹配；可信来源仍须是已安装技能或授权正式发布，清单不是数字签名。

默认先检查宿主时区数据，缺少时改用随包的离线数据，不通过 pip 联网安装。随包数据沿用 `tzdata 2026.6 / IANA 2026f`、598 个区域及完整上游许可；来源见[时区打包器](../tools/bundle_timezones.py)。`assets/timezone-data.json` 继续以压缩 JSON 容器提供，由 Python 标准库解开并校验。需要验收离线恢复时，在 `prepare` 或 `run` 加上 `--timezone-source bundled`，核对回执中的实际来源。

宿主仍须提供 Python 3.10+（建议 3.12）、可读技能资源和可写工作目录。启动器不安装 Python，也不保证平台删除资源或撤销执行权限后仍能运行。恢复源缺失或校验失败时，重新取得已验证包后再继续；单次成功不构成临时环境永久保留的保证。

### 从原档案接续并核验保存

启动检查成功只证明当前工具运行条件，学习进展另行从原档案恢复：

1. 读取授权学习空间的最新 `manifest.json`、它指向的原始检查点、全部未合并事件及本次需要的证据。核对学习者、协议、修订与原文件哈希；如 `START_HERE.md` 或 manifest 的 `quality_reviews` 指向独立质量索引，同时读取适用记录，核对原卷及其绑定的历史检查点。
2. 通过 `run --tool learning_archive -- inspect ...` 核对原件，按协议处理可恢复增量；需要 `restore` 时输出新的检查点。未支持或有冲突的事件保留待核对。已有学习者不重新建档、不重做已完成初测。
3. 核对原目标、已答小块、下一步、已确认的审查结论与本次未同步增量后继续。程序生成的候选文件仍为 `pending_sync`，不因临时任务目录里有文件就报告云端已保存。
4. 保存前读取该学习者的唯一同步配置。`publisher_mode=apps_script` 且 `enabled=true` 时，宿主只提交不可变增量及请求，由已配置的私有脚本发布原 manifest，不绕过队列直写。维护账号的完整虚构链路验收与当时唯一的 15 分钟触发器记录见[2026.12.05.3](releases/2026.12.05.3.md)；本版沿用既有同步配置，历史结果不作为本版新的同步验收。其他学习者须自行授权并核验自己的配置，按[交接协议](../skills/learn-english-systematically/references/cloud-handoff.md)确认实际能力。
5. 上传原字节已经读回、但匹配成功回执尚未出现时，说明“记录已上传，等待归档”。成功回执、原 manifest 和当前检查点都匹配后，才报告本次归档完成。队列是异步处理，15 分钟周期不保证精确执行或实时刷新。
6. 主指针读回后使用独立核验回执；渲染时以 `--verification-receipt` 核对检查点原始字节，独立展示最近保存核验。质量摘要使用下节的独立参数，不能替代云端保存回执。报告与资料镜像另行生成和核对派生视图修订。

运行恢复程序不连接云盘，也不自动同步学习档案。缺少连接器或权限时，交付待同步记录并说明实际保存位置。仅留在临时任务磁盘、未外存或交付的作答，不能从技能源码重建。[官方 Drive MCP](../tools/drive-mcp-adapter/README.md)是可选路径，不是私有队列的依赖；维护账号的历史验收没有接通它，本版也不新增该接入或收费服务。公开教学包不携带维护者的云盘权限、同步配置或触发器；其他学习者须核验自己的连接与额度。

### 独立检查测评质量并生成摘要

在新的计分任务出题前，或复核已经保存的试卷时，按[质量审查手册](../skills/learn-english-systematically/references/assessment-quality.md)准备适用材料。原卷、答案键、原记录及检查点保持原样；根据实际观察另存私人审查记录，使用真实审查日期。旧测评使用 `retrospective`，不把事后补审写成事前审查。

在仓库根目录可使用以下命令。文件名均为通用示例，实际材料只保存在已授权的私人位置：

```text
python skills/learn-english-systematically/scripts/assessment_quality.py inspect --form "../English-Learner-Copy/frozen-form.json" --responses "../English-Learner-Copy/original-responses.json"
python skills/learn-english-systematically/scripts/assessment_quality.py review --form "../English-Learner-Copy/frozen-form.json" --record "../English-Learner-Copy/quality-review.json" --checkpoint "../English-Learner-Copy/checkpoint.json"
python skills/learn-english-systematically/scripts/learning_engine.py render "../English-Learner-Copy/checkpoint.json" --out "../English-Learner-Copy/report-with-quality.html" --quality-form "../English-Learner-Copy/frozen-form.json" --quality-review "../English-Learner-Copy/quality-review.json"
```

`inspect` 的 `--responses` 可选；`review` 可显式提供 `--responses`，否则从提供的检查点中定位匹配记录，有歧义时不能猜选。Gemini Full Task 中通过 `gemini_runtime.py run ... --tool assessment_quality -- inspect ...` 或 `review ...` 调用质量工具；报告仍通过 `--tool learning_engine -- render ...` 生成。每次调用核验实际文件与运行环境，17 项 runtime 自测按前述完整绑定复用或重新执行。

工具核对结构、蓝图、原记录算术、原卷和检查点原始字节 SHA-256、记录时间顺序及必要证据字段。审查者须实际核对题意、可接受替代答案与评分依据；听力须检查真实音频，口语和写作须提供四维量表及二次评分证据。程序不能凭字段为真证明审阅已经发生，也不自动裁定语义或改分。`invalid` 返回退出码 2；其他状态返回 0，但仍须读取 `status` 和 `pending`，退出 0 不代表质量问题全部解决。

多份审查可重复给出 `--quality-form` 和 `--quality-review`，每份审查须有唯一匹配原卷，并严格绑定报告采用的检查点。摘要只显示安全的汇总、日期、审查类型和未决状态，不输出原作答、答案键、证据引文或私人链接。`recorded_review_complete` 表示记录检查齐备，不是独立教育认证；`needs_review` 不等于零能力。原有图表、动效开关、无 JavaScript 静态内容、减少动效偏好与打印样式保留，报告需要重新生成后才反映新档案。

私人入口或 manifest 可指向 `assessment-quality-index.json` 一类独立索引，供下个 AI 找到适用审查；实际文件名和定位由私人档案管理。该索引及审查原件不随公开教学包分发，不把历史结论覆盖回封存试卷、评分或主档。

## 维护一个独立发布版本

- 以目录中 `scope` 规定范围收录技能。维护完整的 `skills/<技能名>/`，保留正式原件及相对路径。运行时只读取本仓的 catalog、技能和安装器。每个设备只需获取当前使用的仓库。
- 在本仓分支上修改。新建或更新目录条目时，登记版本、作用域、来源树版本、验收命令和工作流。用 `python tools/skillhub.py digest 技能名` 取得 SHA-256。来源树可用 `git add -- skills/<技能名>` 后运行 `git write-tree --prefix=skills/<技能名>/` 复核。哈希覆盖脚本、模板和资源的路径与字节。
- 执行 `python -m unittest discover -s tests -v`。从干净目录部署全部受影响组合，运行 verify 和 selftest，核对客户端能发现项目安装。对业务口径或模型变化，另按各技能列出的样例和人工/跨 AI 评价检验实际产物。
- 发布时在本仓独立设置 `catalog.json` 的 `release`，提交并记录完整 commit。发布一个仓库无需升级、授权或更新另一个仓库。代码版本与个人进度、项目账本及 GitHub/Drive 登录分别管理。安装器的升级也由各仓自行验收。
- 新版通过后，在新电脑各自的仓库运行 `git pull --ff-only`，对需要更新的项目重跑 install、verify 和 selftest。直接修改已安装副本会被校验发现；先保存手工改动，合并回正确仓库或将该副本移到备份位置，再安装。

## 回滚一个项目

跨越仓库更名时，先阅读下方的兼容说明；旧安装器可能不认识新仓名，不能直接套用普通回滚步骤。

用本仓**上一个已验收提交**的完整哈希创建独立检出，避免影响当前工作目录和其他正在使用的项目。进入旧检出后，针对同一目标目录运行上面的 install、verify 和 selftest，核对报告的旧版本与哈希。仅切换代码仓库版本时，已部署的项目副本会继续使用原先版本，直至重新安装。

```text
git worktree add --detach "../previous-release" PREVIOUS_COMMIT
```

正常更新会把被替换的完整目录备份到目标发现目录旁的 `.skillhub-backups/`。安装写入失败会撤回本次已切换的目录。设备意外断电后先查看目标与备份，再重新 verify。选择已有验收记录的固定提交供回滚，并保留当前安装的备份。

## 仓库更名与既有安装

仓库规范名称为 `justintanghx/English-Learning-System`，历史名称为 `justintanghx/Personal-Skills` 和 `justintanghx/English-Learning-Hub`，GitHub 仓库 ID 保持 `1478894447`。历史更名发布 `2026.12.03.5` 保留英语技能 `1.1.1` 的全部 18 个文件及原 SHA-256；`personal` 作用域和安装组合 `english` 也保持不变。

新版安装器仅接受目录明确列出的历史仓名，不接受通配符或其他仓库。旧安装凭据未记录 repository ID 时，按明确历史名称和原技能指纹核验；已记录的 ID 若冲突则拒绝。相同技能版本重复安装保持 `unchanged`，旧凭据也保留原字节；真正更新技能时才记录新仓名和稳定 ID。不要手工修改凭据来绕过本地改动检查。

GitHub 对旧仓库网页及 Git 地址提供重定向；建议将已有本地克隆的远程地址更新为：

```text
git remote set-url origin https://github.com/justintanghx/English-Learning-System.git
```

这条命令只更新所处克隆的远程地址；已有克隆的本地目录可以继续叫 `Personal-Skills` 或 `English-Learning-Hub`，安装器按自身所在路径读取资源。其他电脑、AI 平台内已导入的技能和个人学习档案仍独立存在。本仓不会远程替它们更新。Google Drive 学习目录、manifest 中的路径和学习断点无需因仓库更名而迁移。历史更名本身无需重装 Gemini 技能；更新到本页的 1.4.1 / 2026.12.06.4 则须替换对应新包并重新验收。

不要另建占用 `Personal-Skills` 或 `English-Learning-Hub` 旧名称的仓库，以免对应旧地址重定向失效。GitHub Pages 与以仓库名引用的 Actions 有另外的更名限制，见 [GitHub 官方说明](https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository)。

回滚注意：旧版 `2026.12.01.1` 安装器仅认识旧仓名。历史更名发布没有重写旧安装凭据。技能更新并写入新仓名凭据后，回滚必须使用支持历史别名的新安装器和已验收旧技能源，或者恢复已验证的完整安装备份，再用新版安装器核对；不要以删除凭据的方式强行覆盖。安装器的目录回滚不等于学习档案格式回滚。

## 更新技能时保留学习连续性

学习档案按学习者的独立 learner ID 和授权位置读取。开始前恢复 manifest、其指向的不可变检查点、未合并学习事件及当前测试断点；若私人入口或 manifest 指向独立质量索引，同时恢复适用于本次任务的审查记录。只读取仪表板、便利镜像或对话摘要不足以确认最新学习进度。

教学技能 1.4.1 保持主档 1.0、协议 1.0.1 和蓝图 1.0.0，并保留质量审查与教师接续功能。课程计划、课次事件与语音片段使用可选的独立扩展，旧档案不因缺少新字段被重建。原始作答、已封存目标、试卷、历史评分与复习历史继续沿用，不因升级重做初测。新课程须绑定原目标或经接受的新目标；课程版本升级保留旧目录和实际事件。`learning_archive.py` 核验本地档案与事件，支持无冲突追加；质量工具核对原卷及审查证据，均不承担未知格式的自动迁移。

新建专项目标通过 `required_assessment_domains` 显式冻结必测范围；旧目标缺该字段时仍按旧五域规则执行，不会因升级自动免测。质量审查发现的问题独立记录，已确认的漏判或歧义应影响后续解释和有针对性的练习，不能覆盖封存记录，也不能在下一窗口被忽略。历史审查绑定其原检查点，生成新修订报告时须重新核对适用性，不能直接挪用旧绑定。

升级前后核对目标版本、原作答、评分、复习历史和下一步。安装成功、质量检查通过、云端归档成功分别报告，具体边界见[本轮记录](releases/2026.12.06.4.md)；[1.1.1 历史记录](VALIDATION_1.1.1.md)、[2026.12.05.4 质量与运行验收](releases/2026.12.05.4.md)及[2026.12.05.3 同步验收](releases/2026.12.05.3.md)继续保留。

## 权限

新 AI 的日常使用只需读取本仓，维护者另行授权本仓写入。本仓库已公开，普通访问者不会因此获得原仓库的写入权限；自己的 fork 与原仓库分别管理。如使用私有副本，可在 GitHub App 的 **Only select repositories** 中选择相应仓库，或为每个工作环境配单仓只读凭据。给同一应用勾选多个仓库时，该应用能读取相应各仓。

每位学习者使用独立 `learner_id` 和私人学习空间，项目文件、档案或云盘的权限单独授予。分享教学包时不附带真实学习档案或凭据。仓库内的安装器无需账户令牌，模板内的原始外部链接继续遵循原服务的访问权限。原仓写权限、fork 与当前许可状态见[分享边界](USE_WITH_AI.md#sharing)。

[GitHub 单仓部署密钥](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) · [GitHub 精细授权](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

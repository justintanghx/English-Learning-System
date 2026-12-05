# 安装、验收、发布和回滚

本仓库可单独克隆，也可从仓库的固定正式 Release 下载 ZIP 后解压。仓库仍为私有时，先取得只读授权。下列命令在本仓库根目录运行。Git 用于获取版本，安装器只读当前检出内容，支持 Windows、macOS 和 Linux 的 Python 3。建议使用已实测的 Python 3.12，Windows 也可用 `py -3.12` 代替 `python`，macOS 和 Linux 可用 `python3`。

**本页对应 `2026.12.05.2` 候选源码与教学技能 `1.1.2`。** 本地验证不等于正式 Release，也不代表 Gemini 已安装此包；分别以[本轮候选记录](releases/2026.12.05.2.md)中的实际结果为准。面向新使用者的入口见[分享与跨 AI 使用](USE_WITH_AI.md)。截至 2026-12-05，固定正式版入口仍为 [v2026.12.03.5](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.03.5)。

## 在另一台电脑或另一款 AI 上使用

1. 确认该 AI 能读取选定版本。仓库仍为私有时，在 GitHub 使用限定到单仓的只读授权，或通过已授权的 Git 客户端克隆。AI 客户端若有独立云端环境，在实际执行任务的环境中部署。每个代码仓库和每个项目资料目录的授权分别管理。
2. 打开实际要使用的项目或学习文件夹。先运行 `python tools/skillhub.py list`。在下列命令中替换 `AGENT`、`PROFILE` 和项目路径。脚本从自己的仓库定位资源，所以也可在别处用脚本绝对路径运行。
3. 先安装，再验收。每台新设备、每个新运行环境或技能版本变化后可重跑。重复安装同一版本会显示 `unchanged`。在目标工作区打开新对话，请 AI 显示实际识别到的技能名，再从该技能的 `SKILL.md` 开始。使用组合时，从项目输入依次运行目录里规定的技能，用上一阶段交付物继续。

```text
python tools/skillhub.py install --agent AGENT --profile PROFILE --project "项目目录" --apply
python tools/skillhub.py verify --agent AGENT --profile PROFILE --project "项目目录"
python tools/skillhub.py selftest --agent AGENT --profile PROFILE --project "项目目录"
```

| 使用环境 | AGENT | 项目目录内的安装位置 | 识别方法 |
| --- | --- | --- | --- |
| Codex | `codex` | `.agents/skills/` | 在项目中打开 `/skills` 或输入 `$技能名` |
| Antigravity App / IDE / CLI | `antigravity` | `.agents/skills/` | 新会话请求按技能名执行；App/CLI 也可用 `/技能名` |
| Gemini CLI | `gemini-cli` | `.agents/skills/` | 在项目中运行 `/skills reload` 和 `/skills list` |
| Claude Code | `claude-code` | `.claude/skills/` | 在项目中输入 `/技能名` |

Codex、Antigravity 和 Gemini CLI 在同一个项目目录可共用同一份安装。Claude Code 在该项目下使用自己的发现目录。去掉 `--project` 会改为安装到当前设备的用户目录，适合希望各项目共同可见的技能。日常区分个人和工作时，优先指定项目目录。可重复给出 `--profile` 或 `--skill`；顺序按组合后单项保留，重复项执行一次。去掉 `--apply` 可预览位置及版本。

纯聊天产品如支持导入技能，可把完整的单项技能目录按产品要求导入。只支持附件时，使用[可携带教学包](USE_WITH_AI.md#portable-pack)，让 AI 从 `START_HERE.md` 阅读完整协议和必要资源；上传整个仓库 ZIP 不等于原生安装。涉及脚本、Office 文件、语音或云端档案的任务，还需要当前 AI 提供相应能力。打开网页链接、登录同一个账户、下载文件到个人电脑，分别不会替另一款 AI 的远端执行环境完成部署。

英语技能 1.1.1 新增时区检查和复习自测。直接使用原版安装器时，Windows 或没有系统 IANA 数据库的 Python 环境先运行 `python -m pip install tzdata`，再执行 selftest；该依赖只提供时区数据，不修改系统时区。下方的 Gemini 部署版另附离线时区数据和运行恢复入口。运行中的语音、云盘读写和文件权限须在实际宿主验证；本地 Python 自测不能替代这些能力检查。

平台说明见 [Codex](https://developers.openai.com/codex/skills/)、[Antigravity](https://antigravity.google/docs/skills)、[Gemini CLI](https://geminicli.com/docs/cli/skills/) 和 [Claude Code](https://code.claude.com/docs/en/skills)。

<a id="gemini-apps"></a>

## Gemini 网页端：Chat 与 Task

Gemini 网页端与 Gemini CLI 是两种部署环境。此前网页端实测发现，普通 Chat 无法加载包含执行脚本的技能；因此用同一份教学源生成两种宿主适配包。本节说明部署候选 **2026.12.05.2**，教学技能为 **1.1.2**，补齐保存能力检查与报告展示，不修改目标、测评、评分或复习规则。入口与 ZIP 文件名分别标识教学版和部署版。

本候选的两个技能已保存启用，管理页回读 Full 23 / Chat 11 个文件清单；Full `2026.12.05.2` 已在无附件新 Task 中完成资源核验及 6 条实际命令，全部退出 0。普通 Chat 的新版资料读取尚未验收。具体证据与包指纹见[本轮记录](releases/2026.12.05.2.md)。上一部署候选 `2026.12.04.1` 的结果仍保留为[历史宿主记录](releases/2026.12.04.1.md)。完整工具选择 `learn-english-systematically-full`，安装状态、程序运行和真实档案保存分别核对。

| 使用场景 | 技能名称 | 包的内容与边界 |
| --- | --- | --- |
| 日常对话教学、分块测评、反馈和复习 | `learn-english-systematically` | Chat 教学资料包，共 11 个 Markdown / JSON 文件；包含六份教学手册、测评蓝图、题型锚样、原始入口和环境恢复说明，不附带执行脚本。新版资料读取须重新核验。 |
| Python 档案校验与恢复、进度计算、排程、HTML 仪表板和导出 | `learn-english-systematically-full` | Task 完整包，共 23 个文件；包含原版六个 Python 文件、教学资源、原始入口备份、启动器、资源校验清单、离线时区数据和恢复说明。 |

在仓库根目录运行以下命令。输出目录须与技能源目录分离，且不能已有同名安装包：

```text
python -B tools/package_gemini.py --source skills/learn-english-systematically --out-dir ../English-Gemini-Pack
```

生成以下两包，名称同时包含教学版本 `1.1.2` 和部署版本 `2026.12.05.2`：

- `learn-english-systematically-1.1.2-gemini-chat-2026.12.05.2.zip`
- `learn-english-systematically-full-1.1.2-2026.12.05.2.zip`

打包器从原技能源中只读取明确的 18 个正式文件，再加入本版部署组件；仅忽略 `scripts/__pycache__/` 下已知脚本对应的正常 Python `.pyc` 缓存。遇到缺文件、其他额外文件、链接文件或已存在的输出包时拒绝继续，不会把学习者档案或工作区其他资料带入技能。两包均将原始 `SKILL.md` 按原字节保存在 `references/release-entry.md`，八份教学手册与测评资料保留原始字节。ZIP 使用固定成员顺序与元数据，可在同一运行环境重复生成相同字节。

在 Gemini 的 Customize → Skills 中打开对应原技能，选择 Replace skill，上传相应 ZIP 并保存；若该入口返回通用更新错误，可使用平台提供的 Edit with Gemini 在 Task 中读取对应 ZIP 并更新原技能，再回管理页面核对保存和启用状态。保留原技能名称；完整工具在 Task 选择 `-full`，普通 Chat 待新版资料读取验收通过后再使用。此次保存规则与报告更新需要教学版 `1.1.2`、部署版 `2026.12.05.2` 的对应包，旧包不会随仓库更新。更新后重新选择技能，核对实际入口、部署版本和资源；不要仅凭模型复述版本号判断更新成功。

### Task 启动检查与工作环境恢复

Full 入口在执行原工具前使用 `scripts/gemini_runtime.py`。`prepare` 核对源包完整性，复用有效的独立工作副本，或在副本缺失、损坏时恢复新副本，再检查当前 Python 与学习者时区。每次 `prepare` 和 `run` 都真实运行 7 项轻量自检，不缓存自测结果；`run` 准备成功后才调用明确允许的原版工具。源可为 Full 包目录或其 ZIP。工作目录须与源分离，使用空目录或该启动器已标识为自有的运行目录；个人档案与输出放在独立授权的位置，不放入源包或运行目录。

在仓库根目录使用同一恢复程序。以下路径与前述打包输出目录对应；`../English-Learner-Copy/checkpoint.json` 须为本次已取得的原检查点副本，`Asia/Shanghai` 使用档案中的实际时区：

```text
python -B tools/gemini_runtime.py prepare --source "../English-Gemini-Pack/learn-english-systematically-full-1.1.2-2026.12.05.2.zip" --workspace "../English-Task-Runtime" --timezone Asia/Shanghai
python -B tools/gemini_runtime.py run --source "../English-Gemini-Pack/learn-english-systematically-full-1.1.2-2026.12.05.2.zip" --workspace "../English-Task-Runtime" --timezone Asia/Shanghai --tool learning_engine -- validate "../English-Learner-Copy/checkpoint.json"
```

在 Gemini Task 中，若当前目录是完整的 Full 包目录，可从包内运行：

```text
python3 scripts/gemini_runtime.py prepare --source . --workspace "../English-Task-Runtime" --timezone Asia/Shanghai
python3 scripts/gemini_runtime.py run --source . --workspace "../English-Task-Runtime" --timezone Asia/Shanghai --tool learning_engine -- validate "../English-Learner-Copy/checkpoint.json"
```

由执行 AI 将示例路径替换为当前可读的完整包、私有运行目录和实际档案副本；无需让学习者重复选择技术目录。`--tool` 仅接受 `learning_engine`、`learning_archive`、`runtime_checks`、`review_scheduler`、`export_handoff` 五个命令入口，`--` 后是该工具的原有参数。`learning_dashboard.py` 由引擎调用，无独立启动选项。需要精确导出原教学包时，使用 `--tool export_handoff -- NEW_DIRECTORY`。所有工具输出都须使用源包与运行目录之外的新路径，已存在的文件或目录会被拒绝覆盖，包括已有仪表板。

7 项自检分别运行复习自测、档案工具入口、虚构学员建档、校验、指标计算、仪表板渲染和教学包导出；每次结果来自当前实际执行。准备回执报告教学/部署版本、资源指纹、运行副本操作、解释器、时区来源及自测结果，同时保留学习档案与云端同步尚未检查的状态。

新的 Task 对话不应直接当作环境被清空的证明；先检查实际资源和运行结果。工作副本缺失时可从仍可读取且通过校验的 Full 包恢复。完整性清单用于发现缺失、意外改动和版本不匹配，可信来源仍须为已安装技能或授权正式发布；清单不是数字签名。

默认先检查宿主时区数据，缺少时改用随包的离线数据，不通过 pip 联网安装。随包数据来自 `tzdata 2026.6 / IANA 2026f`，含 598 个区域和完整上游许可；维护来源与生成工具见[时区打包器](../tools/bundle_timezones.py)。Full 包中的 `assets/timezone-data.json` 使用 zlib 压缩后以 base64 放入 JSON 容器，将这一个资源文件从原数据的 558,932 字节封装为 192,009 字节；启动器使用 Python 标准库解开，再校验原数据并准备时区。新包大小和指纹见[本轮记录](releases/2026.12.05.2.md)，不能沿用旧 ZIP 的值。仓库原始时区数据、区域内容与许可保持原样，不引入新的运行依赖。

需要明确验收离线恢复时，在 `prepare` 或 `run` 加上 `--timezone-source bundled`，并核对回执中的实际来源。宿主仍须提供 Python 3.10+（建议已验证的 3.12）、可读取的技能资源和可写工作目录；启动器不会安装 Python，也不保证平台删除资源或失去执行权限后仍能运行。恢复源缺失或校验失败时，报告原因，重新取得已验证包后再继续。

### 从原档案接续并核验保存

启动检查成功只证明当前工具运行条件，学习进展另行从原档案恢复：

1. 读取已授权学习空间的最新 `manifest.json`、它指向的原始检查点、全部未合并事件及本次需要的证据。核对学习者、协议、修订号与原文件哈希，不以仪表板或对话记忆代替。
2. 通过统一入口 `run --tool learning_archive -- inspect ...` 核对原件，按已有协议处理可恢复增量；需要 `restore` 时输出新的检查点。未支持或有冲突的事件保留待核对。已有学习者不重新建档、不重做已完成初测。
3. 核对原目标、已答小块、下一步及本次未同步增量后继续学习。程序恢复的候选文件仍为 `pending_sync`，不能因为在任务电脑上生成文件就报告云端已保存。
4. 保存时按[存档与交接](../skills/learn-english-systematically/references/cloud-handoff.md)分别检查原始字节读取、新建和按原 ID 替换内容能力，先保全事件和新检查点，再比较最新 manifest、按原 ID 发布指针并读回核对。若内容已归档而仅缺指针替换能力，保留候选与原文件 ID，标“记录已归档，指针待发布”；不新建同名 manifest，不重做已保存小块。
5. 主指针读回后生成独立回执，渲染时使用 `--verification-receipt` 核对检查点原始字节并显示最近核验结果；不修改不可变检查点中的历史保存字段。报告与资料镜像更新后单独核对派生视图修订，主档已保存但报告未刷新时分别说明。读前/写后核验不能替代服务端原子条件写入。

运行恢复程序不连接云盘、不自动同步学习档案。只有实际完成云端写入与读回核对后才能报告已保存。若新增作答只留在临时任务磁盘且没有外存或交付副本，环境清除后无法凭技能源重新生成这些作答。

例如，已按原文件字节取得 manifest、检查点和全部事件后，可在仓库根目录运行以下核对命令。`LEARNER_ID` 必须来自已确认的学习空间，输出使用尚未存在的新文件名：

```text
python -B tools/gemini_runtime.py run --source "../English-Gemini-Pack/learn-english-systematically-full-1.1.2-2026.12.05.2.zip" --workspace "../English-Task-Runtime" --timezone Asia/Shanghai --tool learning_archive -- inspect --manifest "../English-Learner-Copy/manifest.json" --checkpoint "../English-Learner-Copy/checkpoint.json" --events "../English-Learner-Copy/events" --expected-learner LEARNER_ID --out "../English-Learner-Copy/resume-bundle.json"
```

两个入口设计上共用同一份已授权学习档案。使用新版 Full 前核对本轮包与运行结果，Chat 资料读取通过后再使用 Chat 入口。云盘读写、音频、程序执行和持久保存分别以宿主实际能力为准。不能读写档案时使用学习者提供的检查点，并输出未同步增量；不能执行工具时明确说明，不能把对话文本当成程序运行或云端保存证明。既有学习者不重新建档、不重做已完成的初测。

本版 Full 宿主验收已通过：从账号已保存资源取得原字节，核对完整性清单与 canonical 指纹，在 Linux / Python 3.11.2 中执行新目录 `prepare`，再经统一入口运行虚构 `init`、`validate`、`metrics`、`render` 和 `render --help`。本次没有访问真实学习档案或 Drive，不能把虚构报告生成当作私人档案保存。

另核对当次 Task 的云盘工具：可读取原始字节并新建文件，但更新工具只接受文件 ID、标题及父目录等元数据，未提供内容替换参数。因此该环境仍应保留“记录已归档，指针待发布”，不能承诺自动覆盖 manifest。普通 Chat 读取、真实档案保存、浏览器视觉及当前 CI 的边界见[本轮发布记录](releases/2026.12.05.2.md)。当次测试成功不构成平台永久保存任务环境的保证。官方入口操作见 [Gemini Skills 管理说明](https://support.google.com/gemini/answer/17094296)。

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

正常更新会把被替换的完整目录备份到目标发现目录旁的 `.skillhub-backups/`。安装写入失败会撤回本次已切换的目录。设备意外断电后先查看目标与备份，再重新 verify。首次发布暂无更早的正式版本；保留本次验收的提交供以后回滚。

## 仓库更名与既有安装

仓库规范名称为 `justintanghx/English-Learning-System`，历史名称为 `justintanghx/Personal-Skills` 和 `justintanghx/English-Learning-Hub`，GitHub 仓库 ID 保持 `1478894447`。更名发布 `2026.12.03.5` 保留英语技能 `1.1.1` 的全部 18 个文件及原 SHA-256；`personal` 作用域和安装组合 `english` 也保持不变。

新版安装器仅接受目录明确列出的历史仓名，不接受通配符或其他仓库。旧安装凭据未记录 repository ID 时，按明确历史名称和原技能指纹核验；已记录的 ID 若冲突则拒绝。相同技能版本重复安装保持 `unchanged`，旧凭据也保留原字节；真正更新技能时才记录新仓名和稳定 ID。不要手工修改凭据来绕过本地改动检查。

GitHub 对旧仓库网页及 Git 地址提供重定向；建议将已有本地克隆的远程地址更新为：

```text
git remote set-url origin https://github.com/justintanghx/English-Learning-System.git
```

这条命令只更新所处克隆的远程地址；已有克隆的本地目录可以继续叫 `Personal-Skills` 或 `English-Learning-Hub`，安装器按自身所在路径读取资源。其他电脑、AI 平台内已导入的技能和个人学习档案仍独立存在。本仓不会远程替它们更新。Google Drive 学习目录、manifest 中的路径和学习断点无需因仓库更名而迁移。已安装 1.1.1 的 Gemini Chat / Task 技能也无需为本次更名重装。

不要另建占用 `Personal-Skills` 或 `English-Learning-Hub` 旧名称的仓库，以免对应旧地址重定向失效。GitHub Pages 与以仓库名引用的 Actions 有另外的更名限制，见 [GitHub 官方说明](https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository)。

回滚注意：旧版 `2026.12.01.1` 安装器仅认识旧仓名。当前更名发布没有重写旧安装凭据；既有旧安装可以继续使用。将来技能更新并写入新仓名凭据后，回滚必须使用支持历史别名的新安装器和已验收旧技能源，或者恢复已验证的完整安装备份，再用新版安装器核对；不要以删除凭据的方式强行覆盖。安装器的目录回滚不等于学习档案格式回滚。

## 更新技能时保留学习连续性

学习档案按学习者的独立 learner ID 和授权位置读取。开始前恢复 manifest、其指向的不可变检查点、未合并学习事件及当前测试断点。只读取仪表板或便利镜像不足以确认最新学习进度。

仓库更名版 2026.12.03.1 只更新安装兼容；维护版 2026.12.03.2 将教学技能更新为 1.1.1，保持主档 1.0、协议 1.0.1 和原蓝图。原始作答、已封存目标、试卷和历史评分继续沿用，不重新初测。新增 `learning_archive.py` 核验本地档案与事件，支持明确诊断事件和无冲突追加增量，输出新检查点；云盘写回仍须先保全内容、比较最新 manifest、发布后读回。操作见[技能交接规则](../skills/learn-english-systematically/references/cloud-handoff.md)。它不是未知格式的通用迁移器，也没有跨平台原子锁。

新建专项目标通过 `required_assessment_domains` 显式冻结必测范围；旧目标缺该字段时仍按旧五域规则执行，不会因升级自动免测。维护候选 1.1.2 更新保存能力检查、独立核验回执及报告展示，仍分开显示最近有效分项和进行中的测评。升级前后应核对目标版本、作答、复习历史与下一步，不以安装成功代替续学检查。[本轮候选记录](releases/2026.12.05.2.md)给出当前验证范围；[1.1.1 历史记录](VALIDATION_1.1.1.md)继续保留。

## 权限

新 AI 的日常使用只需读取本仓，维护者另行授权本仓写入。仓库公开时，普通访问者不会因此获得原仓库的写入权限；自己的 fork 与原仓库分别管理。仓库仍为私有时，可在 GitHub App 的 **Only select repositories** 中选择仓库，或为每个工作环境配单仓只读凭据。给同一应用勾选多个仓库时，该应用能读取相应各仓。

每位学习者使用独立 `learner_id` 和私人学习空间，项目文件、档案或云盘的权限单独授予。分享教学包时不附带真实学习档案或凭据。仓库内的安装器无需账户令牌，模板内的原始外部链接继续遵循原服务的访问权限。原仓写权限、fork 与当前许可状态见[分享边界](USE_WITH_AI.md#sharing)。

[GitHub 单仓部署密钥](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) · [GitHub 精细授权](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

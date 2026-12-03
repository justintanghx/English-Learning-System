# 安装、验收、发布和回滚

本仓库可单独克隆，也可从私有仓库页面下载固定版本的 ZIP 后解压。下列命令在本仓库根目录运行。Git 用于获取版本，安装器只读当前检出内容，支持 Windows、macOS 和 Linux 的 Python 3。建议使用已实测的 Python 3.12，Windows 也可用 `py -3.12` 代替 `python`，macOS 和 Linux 可用 `python3`。

## 在另一台电脑或另一款 AI 上使用

1. 给该 AI 当前所需的仓库读取权限。在 GitHub 使用限定到单仓的只读授权，或在该电脑已授权的 Git 客户端克隆。AI 客户端若有独立云端环境，在实际执行任务的环境中部署。每个代码仓库和每个项目资料目录的授权分别管理。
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

纯聊天产品如支持导入技能，可把完整的单项技能目录按产品要求导入。只支持附件时，可让 AI 从目录中的 `SKILL.md` 阅读必要资源。涉及脚本、Office 文件、语音或云端档案的任务，还需要当前 AI 提供相应能力。打开网页链接、登录同一个账户、下载文件到个人电脑，分别不会替另一款 AI 的远端执行环境完成部署。

英语技能 1.1.1 新增时区检查和复习自测。Windows 或没有系统 IANA 数据库的 Python 环境先运行 `python -m pip install tzdata`，再执行 selftest；该依赖只提供时区数据，不修改系统时区。运行中的语音、云盘读写和文件权限须在实际宿主验证；本地 Python 自测不能替代这些能力检查。

平台说明见 [Codex](https://developers.openai.com/codex/skills/)、[Antigravity](https://antigravity.google/docs/skills)、[Gemini CLI](https://geminicli.com/docs/cli/skills/) 和 [Claude Code](https://code.claude.com/docs/en/skills)。

<a id="gemini-apps"></a>

## Gemini 网页端：Chat 与 Task

Gemini 网页端与 Gemini CLI 是两种部署环境。本次网页端实测发现，普通 Chat 无法加载包含执行脚本的技能；因此用同一份正式教学源生成两种宿主适配包。教学技能仍为 1.1.1，不修改目标、测评、评分或复习规则。

| 使用场景 | 技能名称 | 包的内容与边界 |
| --- | --- | --- |
| 日常对话教学、分块测评、反馈和复习 | `learn-english-systematically` | Chat 教学资料包，共 10 个 Markdown / JSON 文件，包含六份教学手册、测评蓝图、题型锚样和原始入口；不附带执行脚本。 |
| Python 档案校验与恢复、进度计算、排程、HTML 仪表板和导出 | `learn-english-systematically-full` | Task 完整包，共 19 个文件，包含原版全部工具及原始入口备份；执行能力须在实际 Task 环境核验。 |

在仓库根目录运行以下命令。输出目录须与技能源目录分离，且不能已有同名安装包：

```text
python -B tools/package_gemini.py --source skills/learn-english-systematically --out-dir ../English-Gemini-Pack
```

生成 `learn-english-systematically-1.1.1-gemini-chat.zip` 和 `learn-english-systematically-full-1.1.1.zip`。打包器只读取明确的 18 个正式源文件，仅忽略 `scripts/__pycache__/` 下已知脚本对应的正常 Python `.pyc` 缓存；遇到缺文件、其他额外文件、链接文件或已存在的输出包时拒绝继续，不会把学习者档案或工作区其他资料带入技能。两包均将原始 `SKILL.md` 按原字节保存在 `references/release-entry.md`，八份教学手册与测评资料保留原始字节。ZIP 使用固定成员顺序与元数据，可在同一运行环境重复生成相同字节。

在 Gemini 的 Customize → Skills 中打开对应原技能，选择 Replace skill，上传相应 ZIP 并保存。保留原技能名称：日常对话选择标准名称，需执行工具时在 Task 中选择 `-full` 名称。更新后重新选择技能，核对实际读取的版本和资源；不要仅凭模型复述版本号判断更新成功。

两个入口均从同一份已授权学习档案接续。Chat 包仍按原规则教学和记录实际表现；需要程序核验时交给 Task 完整包。云盘读写、音频、程序执行和持久保存分别以宿主实际能力为准。不能读写档案时使用学习者提供的检查点，并输出未同步增量；不能执行工具时明确说明，不能把对话文本当成程序运行或云端保存证明。既有学习者不重新建档、不重做已完成的初测。

本地打包校验与 Windows / Linux CI 只验证安装包和脚本边界，不能替代真实 Gemini 会话中的调用与运行核验。官方入口操作见 [Gemini Skills 管理说明](https://support.google.com/gemini/answer/17094296)。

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

仓库规范名称为 `justintanghx/English-Learning-System`，历史名称为 `justintanghx/Personal-Skills` 和 `justintanghx/English-Learning-Hub`，GitHub 仓库 ID 保持 `1478894447`，仍为私有仓库。更名发布 `2026.12.03.5` 保留英语技能 `1.1.1` 的全部 18 个文件及原 SHA-256；`personal` 作用域和安装组合 `english` 也保持不变。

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

新建专项目标通过 `required_assessment_domains` 显式冻结必测范围；旧目标缺该字段时仍按旧五域规则执行，不会因升级自动免测。新版仪表板分开显示最近有效分项和进行中的测评。升级前后应核对目标版本、作答、复习历史与下一步，不以安装成功代替续学检查。[本版验收记录](VALIDATION_1.1.1.md)给出可复跑的测试和整包生命周期命令。

## 权限

新 AI 的日常使用只需对本仓的读取权限。维护者另行授权本仓写入。可在 GitHub App 的 **Only select repositories** 中选择仓库，或为每个工作环境配单仓只读凭据。给同一应用勾选多个仓库时，该应用能读取相应各仓。项目文件、档案或云盘的权限单独授予。仓库内的安装器无需账户令牌，模板内的原始外部链接继续遵循原服务的访问权限。

[GitHub 单仓部署密钥](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) · [GitHub 精细授权](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

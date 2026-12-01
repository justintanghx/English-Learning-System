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

平台说明见 [Codex](https://developers.openai.com/codex/skills/)、[Antigravity](https://antigravity.google/docs/skills)、[Gemini CLI](https://geminicli.com/docs/cli/skills/) 和 [Claude Code](https://code.claude.com/docs/en/skills)。

## 维护一个独立发布版本

- 以目录中 `scope` 规定范围收录技能。维护完整的 `skills/<技能名>/`，保留正式原件及相对路径。运行时只读取本仓的 catalog、技能和安装器。每个设备只需获取当前使用的仓库。
- 在本仓分支上修改。新建或更新目录条目时，登记版本、作用域、来源树版本、验收命令和工作流。用 `python tools/skillhub.py digest 技能名` 取得 SHA-256。来源树可用 `git add -- skills/<技能名>` 后运行 `git write-tree --prefix=skills/<技能名>/` 复核。哈希覆盖脚本、模板和资源的路径与字节。
- 执行 `python -m unittest discover -s tests -v`。从干净目录部署全部受影响组合，运行 verify 和 selftest，核对客户端能发现项目安装。对业务口径或模型变化，另按各技能列出的样例和人工/跨 AI 评价检验实际产物。
- 发布时在本仓独立设置 `catalog.json` 的 `release`，提交并记录完整 commit。发布一个仓库无需升级、授权或更新另一个仓库。代码版本与个人进度、项目账本及 GitHub/Drive 登录分别管理。安装器的升级也由各仓自行验收。
- 新版通过后，在新电脑各自的仓库运行 `git pull --ff-only`，对需要更新的项目重跑 install、verify 和 selftest。直接修改已安装副本会被校验发现；先保存手工改动，合并回正确仓库或将该副本移到备份位置，再安装。

## 回滚一个项目

用本仓**上一个已验收提交**的完整哈希创建独立检出，避免影响当前工作目录和其他正在使用的项目。进入旧检出后，针对同一目标目录运行上面的 install、verify 和 selftest，核对报告的旧版本与哈希。仅切换代码仓库版本时，已部署的项目副本会继续使用原先版本，直至重新安装。

```text
git worktree add --detach "../previous-release" PREVIOUS_COMMIT
```

正常更新会把被替换的完整目录备份到目标发现目录旁的 `.skillhub-backups/`。安装写入失败会撤回本次已切换的目录。设备意外断电后先查看目标与备份，再重新 verify。首次发布暂无更早的正式版本；保留本次验收的提交供以后回滚。

## 权限

新 AI 的日常使用只需对本仓的读取权限。维护者另行授权本仓写入。可在 GitHub App 的 **Only select repositories** 中选择仓库，或为每个工作环境配单仓只读凭据。给同一应用勾选多个仓库时，该应用能读取相应各仓。项目文件、档案或云盘的权限单独授予。仓库内的安装器无需账户令牌，模板内的原始外部链接继续遵循原服务的访问权限。

[GitHub 单仓部署密钥](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) · [GitHub 精细授权](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

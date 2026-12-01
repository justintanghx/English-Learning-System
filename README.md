# Personal-Skills · 个人技能

这里统一维护个人学习和成长技能。当前可用 **系统英语学习 1.1.0**，教学协议为 **1.0.1**。英语技能完整包含测评蓝图、样题、教学方法、复习安排、档案工具和跨 AI 交接入口。本仓可独立克隆、安装、验证及回滚。

## 第一次使用或更换设备

在新电脑或新的 AI 客户端中打开一个**个人学习文件夹**，给该 AI 此私有仓库的读取权限，然后发送下面这条指令。

> 请从我的私有仓库 https://github.com/justintanghx/Personal-Skills 获取稳定版本，按 README 在当前个人学习文件夹安装 english 组合，运行 verify 和 selftest，并告诉我识别到的正式技能名和版本。如果我已指定学习档案，读取同一档案的 manifest 和最新检查点，告诉我上次停在哪里；如果是首次学习，请先和我确定目标，再开始分段初测。

已安装后，可以直接说 **“用系统英语学习继续上次课程”**。首次使用也可以这样说。

> 我的目标是在日常生活和工作会议中自然表达。请先确认我每周能投入的时间和语音条件，再开始第一组初测，每次等我回答后继续。

| 组合 | 正式技能名 | 当前版本 |
| --- | --- | --- |
| `english` | `learn-english-systematically` | 1.1.0 |

## 安装命令

在已登录 GitHub 的 Git 客户端克隆，或从本私有仓库下载并解压 ZIP。示例路径应替换为自己已建的学习目录。当前教学工具只用 Python 标准库，建议 Python 3.12。

```powershell
git clone https://github.com/justintanghx/Personal-Skills.git
cd Personal-Skills
python tools/skillhub.py install --agent antigravity --profile english --project "E:\Learning\English" --apply
python tools/skillhub.py verify --agent antigravity --profile english --project "E:\Learning\English"
python tools/skillhub.py selftest --agent antigravity --profile english --project "E:\Learning\English"
```

Codex、Antigravity、Gemini CLI 和 Claude Code 的安装位置、客户端参数与验收命令在[部署说明](docs/BOOTSTRAP.md)。

## 跨 AI 续学

换设备需要带上两样东西。**教学方法**来自本仓的固定版本，**个人进度**来自你指定的同一份学习档案。新 AI 读取该档案的 `manifest.json`、当前检查点和尚未合并的学习事件，再接续下一步。首次给新 AI 单独授权这个学习目录。已有档案时沿用原档，归档方式以你上次选定的为准。

若新 AI 只支持附件，可在仓库根目录运行下列命令导出完整教学材料，把生成的目录按客户端支持的形式交给新 AI，要求从 `START_HERE.md` 开始，并另外附上最新学习检查点。导出目标须为尚不存在的目录。当前会话只支持文字时，可先用文字任务，口语和听力的实测按可用语音条件安排。

```text
python skills/learn-english-systematically/scripts/export_handoff.py "../English-Teaching-Pack"
```

## 新增个人技能

将完整技能放入 `skills/<正式技能名>/`，在本仓 `catalog.json` 登记 `personal` 作用域、版本、来源指纹、组合和实际验收命令。由本仓维护者独立发布。个人作答、成绩、进度和云盘凭据保存在各自获授权的位置。

[系统英语学习入口](skills/learn-english-systematically/SKILL.md) · [验收、版本更新和回滚](docs/BOOTSTRAP.md) · [正式目录](catalog.json)

[本版实测记录](docs/VALIDATION.md)

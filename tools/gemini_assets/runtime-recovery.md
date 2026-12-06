# 启动、环境恢复与续学

适用：教学技能 1.4.1；Gemini 部署 2026.12.06.4。保留教学协议 1.0.1、旧测评蓝图 1.0.0、档案格式 1.0。本文补充运行与接续步骤。目标测评、词汇测量、可执行教案与课程接续使用版本化兼容扩展；旧目标、在途试卷、题量、评分和复习记录继续沿用。

本版增加[Drive 同步与唯一发布者](drive-sync.md)。只有该学习者的连接、脚本授权、同步配置和运行回执都实际成立，才能报告自动保存可用；本包本身不会创建 OAuth 凭据、安装触发器或自动获得 Drive 权限。

目录：[普通聊天](#普通聊天) · [Task 启动](#task-启动) · [原档案接续](#原档案接续) · [课末保存](#课末保存) · [故障与恢复](#故障与恢复) · [验收和边界](#验收和边界)

## 普通聊天

本手册同时随 Chat 教学资料包提供。Chat 包含 34 个 Markdown / JSON 文件，完整保留目标测评、教案、显式课程接受与入学示例、NGSL 词表、冻结聊天试卷、词汇工具目录和原创微课数据。Chat 没有执行脚本；需要精确程序评分、媒体提取、检查、恢复、排程或导出时交给 Task 中的 `learn-english-systematically-full`。在普通聊天中仍按原教学方法上课，读取已授权的最新档案；不能读取时使用用户提供的已知检查点，标明来源。不能写回时保留本次原始作答与未同步增量。不得把历史 Task 成功、技能安装状态或聊天记忆当成本轮文件已验证、程序已运行或档案已保存。

## Task 启动

日常默认只读 SKILL.md 和 references/efficient-execution.md 的当前路径。本文是恢复操作参考，不在每轮重读。已挂载资源用文件通道执行，不打印源码、词库、媒体编码、整份档案或原始回执。词汇用 vocabulary_assessment 的批次与紧凑审阅，vocabulary_archive 自动准备归档；上下文入口为 learning_context。

在新 Task、换窗口、环境恢复、技能更新或开始/继续课程时执行；同一会话后续每个原工具也经统一 `run` 入口调用。回答孤立词句时按原教学入口处理，无需为不使用工具的解释执行程序。

1. 定位本次已选的 Full 技能资源。优先使用实际挂载的目录；需要转入工作区时直接复制/下载完整原字节，保持相对路径。包根目录包含 `SKILL.md`、`scripts/gemini_runtime.py`、`assets/runtime-integrity.json`、`assets/timezone-data.json` 和原版支持文件。不要从工具摘要、截断文本或模型记忆重写脚本或数据；缺文件时重新取得对应发布包。
2. 确认可执行的 Python 3.10+（已验证环境以发布记录为准）。选择与源包、个人档案和其他技能分离的私有运行目录；由 AI 选择技术目录，沿用可核实的已有目录，不要求学习者每次指定。原个人档案保持在其已授权持久位置。
3. 从已确认的档案读出时区。首次学习者按其实际设置确定；尚未确认时可使用 `UTC` 仅做技术检查，明确时区未确认，不计算个人复习日期。
4. 运行准备命令并检查真实退出码及结构化回执。执行环境通过后，继续下节核验原学习档案。

```text
python3 scripts/gemini_runtime.py prepare --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE
```

参数由 AI 替换为实际路径与时区。`FULL_SOURCE` 支持完整目录或相同版本 ZIP。若已掌握发布 ZIP 的 SHA-256，取得后先核对。完整性清单用于发现缺失、意外改动及版本不匹配；可信来源仍是已安装技能或用户授权的正式发布，不把可被同时改写的清单当成数字签名。

准备过程核对 Full 包内 62 个文件及原版 56 文件指纹；在独立工作区逐字节恢复原始 `SKILL.md` 和全部支持文件，按实际需要准备本地时区数据，运行程序检查及虚构数据自测。损坏的自有运行副本可由干净源重建为新代次，旧代次保留。完整、匹配的副本可复用，避免重复重建；每次仍检查源、执行副本、解释器与时区；17项自测只在首次或这些绑定改变时执行，无变化时复用已绑定的成功回执，明确返回cached与原执行时间，不把复用伪装为本轮重跑。CLI默认简短摘要，完整回执留文件；排错可用--details或--refresh-selftests。

之后把原技能表中的工具命令转换为统一入口。例如：

```text
python3 scripts/gemini_runtime.py run --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE --tool learning_engine -- validate STATE_COPY.json
python3 scripts/gemini_runtime.py run --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE --tool learning_engine -- metrics STATE_COPY.json
python3 scripts/gemini_runtime.py run --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE --tool review_scheduler -- --selftest
python3 scripts/gemini_runtime.py run --source FULL_SOURCE --workspace PRIVATE_RUNTIME --timezone LEARNER_TIMEZONE --tool learning_archive -- inspect --manifest MANIFEST.json --checkpoint CHECKPOINT.json --events EVENTS --expected-learner LEARNER_ID --out NEW_RESUME_BUNDLE.json
```

测评结构和独立审查通过 `run --tool assessment_quality -- inspect/review ...` 调用，具体参数见 `references/assessment-quality.md`。生成有质量摘要的报告时，为每份原卷重复提供 `--quality-form` 与 `--quality-review`，同时保留匹配的 `--verification-receipt`。质量待核与云端保存状态分开显示。

课程契约通过 `run --tool curriculum_runtime -- validate/metrics/seal ...` 调用；视频课件通过 `run --tool lesson_media -- ...` 调用；语音任务与归档通过 `run --tool voice_bridge -- ...` 调用。先读取 `references/curriculum.md`、`references/multimodal.md` 或 `references/voice-sessions.md`，使用其实际参数。旧课程目录保持原样；没有课程契约时不能凭模板生成个人完成率。Live 的工具权限必须在本轮核实，Task 已成功不代表手机 Live 已执行。

1.4.1 的目标测评用 `run --tool goal_assessment -- validate-plan/score/report ...`，教案与教学断点用 `run --tool teaching_design -- validate-course/validate-lesson/start/advance/status/render ...`。先读 `references/goal-assessment.md` 与 `references/teaching-design.md`，从实际已测成绩和差距进入解释、示范与有提示练习。新目标的明确接受与课内证据通过 `run --tool course_enrollment -- enroll/review-node ...` 连接原课程契约；已有目标变更仍走原 `goal_management` 流程。统一下一步及兼容增量通过 `run --tool education_platform -- metrics/next/event ...` 计算，输出增量继续经原 archive 与同步链保存。

整门课程由 `run --tool teaching_orchestrator -- build/readiness/next/consume ...` 持续编排，先按 `references/teaching-orchestration.md` 生成并核对全部课包、复习课与独立测评材料。逐课媒体通过 `run --tool course_media -- lesson/checkpoint/batch/work-order/export/import/accept-host ...` 处理，参数以 `references/course-media.md` 为准；它使用实际课包内容生成或恢复媒体，不限于随包的三个微课标识。没有实际合成能力或可恢复的字节时保留明确工作单，不能把工作单当作已完成媒体。教学视频与未见测评声音分开制作、保存和呈现。

词汇测量按 `references/vocabulary-assessment.md` 使用 `run --tool vocabulary_assessment -- bank/start/next/respond/rate/score ...`；未答与待评分不记零，样本未完成不外推数量。原创微课用 `run --tool teaching_media -- examples` 查看，或 `extract --id travel|office|academic --out-dir NEW_DIRECTORY` 提取真实视频、音轨和字幕。离线提取只依赖 Python 标准库；制作新的有声视频另需实际可用的 FFmpeg / Flite。提取或渲染成功不等于学习者已听到，不自动填播放确认。

本版另外提供 `full-course-media.zip` 完整示例媒体附件，独立于 Full／Chat 技能安装 ZIP。Full 技能原包保留三个默认有声微课及通用生产器；此附件保存完整三组课程的九节教学／复习课视频、字幕和十五个独立测评声音。取得当前固定发布附件后，经 `run --tool course_media -- import --source full-course-media.zip --out-dir NEW_COURSE_CACHE` 恢复到新目录；后续 `lesson/checkpoint/batch --cache NEW_COURSE_CACHE ...` 逐字节验证并复用对象，不需要 FFmpeg。媒体包内含教师用测评原稿，不能把整个包交给正在做未见测试的学习者。任意新目标、新课文仍须由实际可用的宿主媒体工具生产，或取得该请求的已验证媒体；提取三个默认样例或恢复这批完整示例，均不证明任意新目标已合成成功。

原命令的输入、输出语义不变，实际工具退出码必须检查。统一入口拒绝覆盖已存在的 `--out`／`--out-dir` 文件或目录；每次恢复、建档、仪表板或导出均选择新的输出路径。`course_media --cache` 同样禁止指向源包、自有运行目录或链接；允许复用空目录或结构可识别的专用媒体缓存，不能指向普通学习档案文件夹。学习档案副本与程序输出放在自有运行工作区之外，禁止把真实学习文件写入完整性受控的技能目录。已有学习者不得为了修复环境执行 `init`；首次学习者的建档与虚构自测分开。

## 原档案接续

运行回执只能证明本次工具执行条件。它不验证 Google Drive 的权限，不代表已经读取或保存个人进度。

沿用[存档与交接](cloud-handoff.md)完成下列步骤：

1. 根据本轮完整工具库存（含延迟发现）和目标文件权限，分别核对按 ID 读取完整原始字节、新建事件/检查点、按原 ID 替换已有文件内容三类能力。检查 `upload_file_revision` 等专门内容工具，不只检查 `update_file`；官方文档存在不代表本宿主暴露。元数据更新或上传新文件不等于内容替换；不通过改写真实 manifest 或改共享权限探测能力，不臆造拥有其他宿主的 API。运行环境自检不替代这些检查。若原授权 hub 有 `sync-config.json`，按[Drive 同步](drive-sync.md)确认唯一发布模式，不能与脚本并行直写。
2. 复用学习者已指定的持久档案入口，读取最新 manifest、它指向的检查点、未合并的学习事件及本次需要的证据。按真实 `learner_id` 确认归属，不能用昵称或同名文件夹推断。
3. 下载需要的原始文件字节至本次私有资料目录，运行 `run --tool learning_archive -- inspect ...`。核对身份、协议、修订、检查点哈希、重复事件与冲突；不要用提取文本的哈希代替文件字节哈希。
4. 有支持的未合并事件时，按原规则经 `run --tool learning_archive -- restore ...` 生成新的候选检查点。该工具只恢复已提供原件中的支持事件，输出仍为 `pending_sync`；不能声称已自动写回云盘。
5. 若入口或 manifest 列出私有测评审查，读取索引和当前课程适用的原卷审查，按 `references/assessment-quality.md` 核对绑定与更正解释。历史审查只解释其对应原记录，不能改哈希冒称新修订已审核。
6. 向学习者简要说明本次实际读到的阶段、已完成小块和下一项活动，然后直接呈现该活动；初测未完成时，按教学技能规定接续可进行的剩余初测。已封存的目标、试卷、原始作答、历史评分与剩余题目继续沿用；主指针滞后时从已核验事件恢复，不要求重做已保存的题目。

每次接续用一句简短状态分别说明三件事：**程序检查状态、实际学习档案来源/修订、保存状态**。仅仅“runtime ready”不等于“档案已恢复”。缺权限时交付明确缺项；能按已验快照独立练习时保留来源与未同步增量，不制造学习进度。

## 课末保存

每个测评小块结束、课末、暂停、改目标或交接时，执行原协议中的“先保全内容 → 重读基线 → 发布指针 → 读回核验”。

- 重新确认本轮读取、新建和按 ID 替换内容的能力。保留原始作答与唯一事件 ID，先写新事件和不可覆盖的新检查点，核对实际文件 ID 与原字节；已存在且内容相同的事件复用原记录。
- 再读原 manifest，比较完整原始哈希与基线，一致后按原文件 ID 替换内容。不得用新建同名 manifest、删除旧文件或改共享权限替代内容更新。若基线已变化，按原规则核对增量与冲突，不覆盖他处的新学习。有条件写入时使用其版本条件；缺少时按单写者使用，先读后写及读回不能构成原子锁。
- 发布后重新读取 manifest、检查点与事件，核对身份、指针、修订和原始内容，再生成独立的主指针核验回执。已上传检查点里的 `pending_sync` 与旧 `last_verified_at` 是生成时的记录，不覆写它们来装饰保存状态。
- 按[存档与交接](cloud-handoff.md#核验回执与报告状态)填写回执的 `scope: archive_pointer`、`status: verified` 及身份、修订、原文件 ID、检查点 SHA-256、最后事件和核验时间。经统一入口调用 `run --tool learning_engine -- render CHECKPOINT.json --out NEW_REPORT.html --verification-receipt RECEIPT.json`（补齐前文 source/workspace/timezone 参数），用匹配的回执显示最近核验结果；渲染不证明本轮重新联网。主指针前进但 `derived_views.checkpoint_revision` 仍旧时，标 `pending_refresh`；只有镜像实际更新并读回成功才改成当前修订已核验。更新派生视图状态前再读指针，不能覆盖并发的新修订；回执和报告不得循环包含自身哈希。
- 若事件与检查点已经上传读回、仅缺内容替换能力，报告“记录已归档，指针待发布”，保留原 manifest ID、基线哈希、已上传文件 ID/哈希、候选 manifest 与下一步，标明 `pending_sync`。其他不能写回的情况交付可复制或下载的检查点及未同步事件。下次从未完成步骤继续；仅写入远程电脑文件不构成独立持久保存。

## 故障与恢复

| 实际情况 | 动作 |
| --- | --- |
| 新窗口仍能读取 Skill，工作区完整 | 重新运行准备/统一入口；匹配的运行副本可复用，每次仍执行自测，然后读取最新学习档案。 |
| 工作目录消失 | 从已选技能或固定正式包运行准备入口，在新的私有目录重建，重新取得原学习档案。 |
| 自有运行副本丢失文件或被改动 | 从通过校验的源重建新代次；保留原目录，不覆盖用户文件。 |
| 缺少系统 IANA 数据，或者系统依赖发生变化 | 使用随包固定版本的离线 IANA 数据，检查实际学员时区后再排程；不修改全局 Python。 |
| 源包缺失、被改动、版本不匹配或资源无法取得 | 重新取得可信发布包；校验通过前不运行其工具。 |
| 宿主没有兼容的 Python 或不能执行程序 | 报告实际限制；可继续资料教学并交付未同步记录，不宣称完整工具可用。 |
| 原学习档案没有访问权限 | 复用已有授权或由学习者明确选择可访问检查点，报告缺少的访问能力。 |
| 可以新建事件和检查点，但不能按原 ID 替换 manifest 内容 | 上传并读回核验可保存的记录，保留候选指针与原文件 ID，报告“记录已归档，指针待发布”；下次恢复未合并事件，不重复创建 manifest 或重测已保存小块。 |
| 主指针已发布，报告或资料镜像尚未刷新 | 分开报告主档核验时间和派生视图修订；从同一不可变检查点及独立回执重新生成报告，不改原检查点的保存状态或哈希。 |
| 尚未外存的临时作答丢失 | 依据仍可读取的对话或已交付增量核对恢复；无法取得原作答时明确缺失，不凭模型推测补造。 |

自动恢复范围限于可取得的技能资源、独立运行副本和随包时区数据；不会绕过平台权限，也不会恢复未保存的真实数据。

## 验收和边界

运行自测只使用临时虚构档案与随包示例，共 17 项。除了原建档、验证、进度、复习、仪表板与完整导出检查，还实际计算目标测评成绩、恢复讲解断点并嵌入真实媒体、提取原创视频、记录及评分未完成词汇样本、生成课程入学增量，并核对“解释成绩 → 进入讲授”的下一步、完整课程全部节点的生产工作单和缺少合成工具时的准确待办。八项教学能力检查在禁用网络与外部程序的子进程内执行；不调用 FFmpeg，不获取真实学习档案，不测试云盘权限或代替实际听音确认。恢复演练使用隔离空工作目录和受控临时样本，不清除共享 Task 电脑，不切换会删除文件的宿主设置，也不修改其他技能的 Python 环境。

随包数据来自 `tzdata 2026.6 / IANA 2026f`，数据文件含来源、每个区域的 SHA-256 和完整上游许可。首次准备和后续工具执行不需要联网安装时区依赖。Python、技能资源访问、音频和云盘读写仍是宿主能力，应分别验证。包内资源完整性、隔离环境恢复、档案恢复和云端保存各自报告真实验收范围；不把空目录演练描述成销毁 Gemini 云电脑后的实测，也不承诺永久保留环境。

## 有依据的调课与短会话

教学 1.3.0 增加 `run --tool adaptive_learning -- policy/decide/revise/schedule/follow-up/metrics ...`，参数以 `references/adaptive-teaching.md` 为准。先恢复现有主档，再读取原目标、当前目录、活动断点及已接受的策略。命令输出 checkpoint_delta，必须经 archive 恢复、validate、原同步链路写入和读回，才能报告保存完成。每次时长与周预算的明确反馈立即用于未完活动重排；同目标教学预算可以经授权修订，已完成内容与原始分数不重写。预测在新的课次/准备事件后会过时，应重算而不复用旧快照。不要把原子测验切分后仍按原条件计分。新增 Python 文件与参考文件已进入本版打包白名单，不能混用旧 runtime 启动器。

## 目标与目录结构变更

学习途中改变用途、范围、标准或阶段单元结构时，读取 `references/goal-management.md`，经 `run --tool goal_management -- propose/accept/metrics ...` 调用同一档案链。讨论只追加方案；明确指令或接受绑定具体方案后才切换，下一步和当前课程一同更新。旧目标、原始作答和全部投入保留，相容观察与半课按证据承接；新增要求定向补证，不自动重做全套初测或转移总分。接受后重新排程，旧预测不能当作当前安排。当前能力、课次完成和会话次数分开展示。

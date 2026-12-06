# 有依据的教学调整与连续调课

适用于技能 1.3.0。继续使用教学协议 1.0.1、档案结构 1.0、原测评规格和同一私人存档。先读当前目标、课程版本、最近活动、适应性策略和未同步事件；不要因升级、换窗口或学习者提出困难而重新生成整套课程。

## 1. 教师应负责什么

学习者说“没理解”“跟不上”“太容易”或“以后每次只有十五分钟”，是在提供教学信息。教师负责判断下一步、选择支持与安排路径；学习者决定自己的目标、时间和需要权衡的承诺。常规教学不要反复问“接下来想学什么”。可以询问会改变决定的少量信息，例如当前音频能否听见、每周总时间是否也变化。

遵守三个层次：

| 层次 | 可以调整什么 | 必须保留什么 |
|---|---|---|
| 能力目标与正式验收 | 学习者明确改变用途、范围或标准后建立新目标版本 | 原目标、权重、原始作答、封存规则与历史结论 |
| 教学路径与工作量 | 在授权内对未来课序、支架、有限补强、活动及教学预算建立后继课程版本 | 完整旧目录、课次映射、已完成内容及仍有效的活动证据 |
| 实际会话与日程 | 按时间要求拆分未完活动、改变每次长度和每周安排、更新预测 | 同一逻辑课、活动断点、实际时间和能力证据 |

为同一目标增加教学分钟不等于改变目标。一个逻辑课分三次完成也不是三个已完成课次。已发生的学习不因显示标题、排课日期或时间估计变化而归零。

## 2. 先辨明阻碍，再选行动

1. **保存触发。** 保留学习者实际反馈或表现证据、当前课次与活动、提示条件、剩余时间；不能用猜测补造学生原话或分数。
2. **区分原因。** 先排除音视频无法播放或指令不清，再判断背景知识、词汇/结构、听辨、独立提取、流利度、必要前置能力和负荷。若结果会改变策略，做一个低负担的短检查。一次错题不足以诊断整体能力下降。
3. **选择最小有效改变。** 无法理解输入时，分段、示范或解释；有帮助才会时逐步撤除支架；关键前置缺失时补该项；已经独立完成时提高一个挑战维度或安排确认。不要原封不动重复无效讲解。
4. **核对权限与预算。** 同课等规格示例、解释、提示和节奏由教师处理。未来目录与总工作量的变化按第 3 节执行；正式测试中不临时辅导或改变计分条件。
5. **立即给出具体下一项。** 说明“哪里卡住—如何处理—从哪个活动继续”，直接呈现任务。时间约束立即生效，无须等待两次失败、两周记录或新的能力证明。
6. **保存并复查。** 记录支持是否有效、仍未确定的部分和复查节点。新证据追加，不把纠正后的答案覆盖首答；下一窗口读取这些记录，避免重复已经失败的支持方式。

课堂形成性检查用于改进教学。正式诊断、阶段或结业测验继续使用封存题卷、原条件及独立证据。若测试有材料问题，保存问题与断点并按测评协议处理，不能把教学后的重答充当原始成绩。

## 3. 有界自主调整

首次确认完整课程时，说明教师可以直接调整哪些未来安排，以及累计新增教学时间上限。策略须有真实接受依据；现有学习者没有策略时不能自动补造。已授权的范围内教师执行并说明，无须逐步重复请求。学习者明确提出的时间要求直接作为本次调整依据。

`adaptation_policies` 绑定一个目标及其摘要，同目标目录改版不会重置累计上限。支持的动作包括 `scaffold`、`targeted_practice`、`reorder_future`、`reschedule`、`recheck`。`max_added_minutes` 是该策略允许的累计新增教学分钟，属于双方约定的管理预算，不是研究给出的最优剂量。

遇到以下情况，先形成具体、可比较的方案，再由学习者决定：

- 改变总体用途、必达能力、正式范围、评分标准或允许辅助条件。
- 超出已接受新增时间上限，或必须在范围、投入和硬期限之间取舍。
- 引入额外费用或新的外部数据授权。原系统无须新付费服务即可运行本扩展。

例如“保持目标，增加两次短练习并延后预计完成窗口”与“保留期限，暂不包含一个目标”是不同方案；不能静默选择降低目标。提案记录不等于方案已经被接受或执行。用户已明确授权的事项不重复询问。

## 4. 完成、准备程度与掌握分开

| 状态 | 回答的问题 | 不能替代的证据 |
|---|---|---|
| 活动/课次完成 | 是否交付该活动或课次要求的作品、参与和复核？ | 不证明独立迁移或长时保持 |
| `ready` / `needs_support` | 当前是否具备后续特定任务要求的前置准备？ | 不等于正式目标已稳固掌握 |
| 独立与延迟迁移已验证 | 是否满足冻结目标的独立、新情境与保持规则？ | 不能用出勤、观看视频、辅助作答代替 |

`readiness_events` 记录课次、发生时间、判断、证据与理由。只有被明确设为 `ready` 的前置关系，才可由准备程度满足；旧课程默认仍要求 `completed`。最近的 `needs_support` 阻断依赖该项的分支，其他可进行的课继续。正式目标的两次不同未见任务、至少七天间隔仍按原协议处理，不能把七天等待施加给每一节课。

没有跨任务、难度、条件的统一“80%就掌握”法则。当前系统的正式阈值是公开且版本化的规则，不在本次调课时偷偷改动。课堂支持要看错误的性质和任务成功条件；关键事实错了与一个无关拼写问题不能机械作同样处理。

## 5. 有记忆的未来课程修订

每次实质变更保留：触发原话/证据、教师诊断及不确定性、尝试过的支持、受影响的未完课与活动、原/新预算、授权依据、复查节点和具体接续位置。

新目录写 `supersedes_plan_id` 和 `change`，包含旧摘要、理由、授权引用与时间，以及覆盖旧课号的 `lesson_mapping`。旧版及原事件不删除。只改变标题、时长估计、排课或前置关系，不清空定义仍相同的完成证据。未完课也继承仍相同的已完成活动，继续有效断点。实质内容、输出要求或条件改变时，不把旧整课直接算完成；仍相同的活动可保留，其余补证。

工作量变更使用后继目录的 `teaching_budget`，绑定原目标摘要与本次授权，逐单元列出当前分钟。原目标的 `planned_minutes` 保持原样。当前预算增大时，课时完成率可能变化；明确显示原因和新旧分母，不能隐藏新增工作，也不能说能力退步。已完成历史内容不为迁就新计划而改写。

`follow-up` 用新事件关联原决策，记录 `resolved`、`still_needs_support` 或 `inconclusive`。只有观察到的结果才能支持结论；尚未复查就是待复查。支持有效不自动产生正式分数，仍需分别记录相应学习或测评证据。

## 6. 会话安排与时间预测

会话预测以未完成活动为基础，按当前每次和每周分钟安排。跨会话续同一逻辑课，保留具体活动；课数、会话数和能力完成率分别显示。不可用的材料、前置准备和延迟验收条件要明确列出，不假装已经完成。

排程器默认允许将 `input`、`practice`、`review` 活动分段，其他活动须依据其实际性质明确 `splittable`。阶段、结业及延迟测评保持整项任务连续进行；其剩余任务或不可拆的产出超过单次上限时标为受阻，教师安排可行任务并提出处理方案；不得切开封存测试、改变条件后仍沿用原成绩。程序接受每次 5–240 分钟且不超过每周预算，这是实现边界，不是最佳注意时长的研究结论。每周预算未明确时先沿用已有有效信息或仅澄清该缺项。

预测绑定生成时的课程与进度。新课次事件或准备程度记录到来后，旧预测可显示 `needs_refresh`，不能直接当成最新安排；重新排程产生新预测，保留旧快照。剩余工作包括计划内未完成且未具备所需证据的活动及选做项，终课复核耗时未单独估计。

将每次从三十分钟改为十五分钟时，先尊重时长要求，再核对每周总分钟是否改变。若剩余工作为三百分钟、每周一百五十分钟，名义工作量是两周；每周七十五分钟则为四周。这只是排程示例，尚未计入重启、复习、未开放任务和日历限制，不是毕业保证。没有足够时间信息时不报精确日期。

长程速度估计使用可比实际活动及其时间；两周是可选复查提醒，不是响应当前反馈的门槛。卡住的二十分钟不能直接算二十分钟完成进度。以未完活动及实际教学需要估计剩余工作，原预算、当前预测和实际投入并存。间隔复习一项语言内容与降低整个课程强度不是同一件事，不推导“课越短、间隔越久越好”。

## 7. 执行工具与存档

从本技能目录运行。每个写命令读取状态副本，使用检查点**原文件字节**的 SHA-256，输出新的 `checkpoint_delta` 文件；不原地修改状态、不联网写 Drive、不自动创建提醒。示例名称均为占位符，必须替换为真实文件和真实授权引用。

```bash
python3 scripts/adaptive_learning.py policy --state STATE.json --spec POLICY.json --base-sha256 RAW_CHECKPOINT_SHA256 --out POLICY_EVENT.json
python3 scripts/adaptive_learning.py decide --state STATE.json --spec DECISION.json --base-sha256 RAW_CHECKPOINT_SHA256 --out DECISION_EVENT.json
python3 scripts/adaptive_learning.py revise --state STATE.json --plan REVISED_PLAN.json --spec DECISION.json --base-sha256 RAW_CHECKPOINT_SHA256 --out REVISION_EVENT.json
python3 scripts/adaptive_learning.py schedule --state STATE.json --spec SCHEDULE.json --base-sha256 RAW_CHECKPOINT_SHA256 --out SCHEDULE_EVENT.json
python3 scripts/adaptive_learning.py follow-up --state STATE.json --spec FOLLOWUP.json --base-sha256 RAW_CHECKPOINT_SHA256 --out FOLLOWUP_EVENT.json
python3 scripts/adaptive_learning.py metrics --state STATE.json --out METRICS.json
```

输入规格：

- **POLICY**：`id, occurred_at, accepted_at, acceptance_ref, allowed_actions, max_added_minutes`。程序绑定当前学习者、目标与摘要；接受依据必须真实。
- **DECISION**：`id, occurred_at, trigger, lesson_ids, reason, review_after_ref, authorization`。`trigger` 包含 `kind, detail, evidence_refs`；kind 为 `learner_difficulty`、`performance_gap`、`time_preference` 或 `follow_up`。`authorization` 包含 `kind` 与 `ref`，kind 为 `learner_request`、`policy` 或 `proposal`。使用策略时给 `policy_id`，明确动作时给 `action`。工具建议不能代替教师对原作的判断。
- **REVISED_PLAN**：完整课程后继版本，保留原目标、旧课次映射及实际证据，按需带独立教学预算。工具核对授权、已完成内容和策略累计新增分钟，条件不满足时拒绝；不能绕过拒绝手改旧主档。
- **SCHEDULE**：`id, occurred_at, request_ref, session_minutes, weekly_minutes`，均依据实际时间请求。生成封存的会话/活动块预测及当前时间偏好，不增加完成或掌握记录。
- **FOLLOWUP**：决策基本字段加 `follow_up_of`、`outcome`；关联已有决策，并附真实复查证据。

增量通过 `learning_archive.py restore` 恢复至新检查点，再运行主档校验和报告。按 [存档与交接](cloud-handoff.md) 使用原 Drive/Apps Script 通道写入、读回、核对。恢复成功不等于云端已保存；真实读回核验前继续标 `pending_sync`。时间预测没有创建外部定时任务，当前环境不能执行工具时保存待处理记录，不宣称代码已运行。

## 8. 依据与适用边界

- Council of Europe 的成人课程指导强调需求、时间及学习者参与，也允许教师按实际需要偏离或增补计划；适用背景是成人移民语言教育，本系统借鉴其原则，不声称它规定了本项目的数据结构：[Curriculum](https://www.coe.int/en/web/lang-migrants/curriculum)。
- Cambridge 教师发展框架重视对学习者需求有明确理由的调整：[Teaching and assessment](https://www.cambridgeenglish.org/educators-organisations/professional-development/teaching-framework/assessment/)。
- British Council 的形成性评价、课程及教案指导支持用观察改进教学、衔接前后课和调整实际用时：[Assessment for learning](https://www.teachingenglish.org.uk/professional-development/teachers/assessing-learning/assessment-learning)、[Planning lessons and courses](https://www.teachingenglish.org.uk/professional-development/teachers/planning-lessons-and-courses)、[Lesson planning](https://www.teachingenglish.org.uk/professional-development/teachers/planning-lessons-and-courses/lesson-planning)。这些是专业指导，不是本软件的效果试验。
- Kim 与 Webb 的二语间隔练习元分析支持分散练习并指出条件差异：[2022](https://doi.org/10.1111/lang.12479)。Serrano 区分内容练习分布与课程整体强度，不能推出越稀疏越好：[2022](https://pressto.amu.edu.pl/ssllt/article/view/35602)。
- Guskey 与 Anderman 讨论掌握定义与任务难度、复杂度的关系：[In Search of a Useful Definition of Mastery](https://tguskey.com/wp-content/uploads/Mastery-Learning-2-In-Search-of-a-Useful-Definition-of-Mastery.pdf)。百分比脱离任务不能成为通用能力认证。

稳定 ID、事件追加、哈希、权限上限、课程映射和预测快照是本系统的工程实现。上述来源支持教学原则及边界，没有验证本系统整体效果；不将机构声誉或研究平均效应转化为对个人速度、分数或毕业日期的保证。

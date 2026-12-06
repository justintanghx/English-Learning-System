# 学习数据与进度计算

沿用状态格式 `schema_version: "1.0"`、教学协议 `protocol_version: "1.0.1"` 和原测评蓝图 1.0.0。读取真实记录后再计算。在无计算工具的环境按本页公式逐项核对，无法可靠重算的数字标为待计算。

技能 1.4.0 为新目标增加 `assessment_mode: "goal_referenced_v1"`。该模式按[目标测评](goal-assessment.md)在施测前冻结真实目标任务、权重、条件和评分标准；本页的固定 24/20/20/3/2 题量表保留为旧 `assessments` 协议，不能再作为不同目标的唯一课程设计模板。新模式仍使用同一主档、能力观察、课程进度与归档链。目标任务测评的成绩、课堂完成和延迟掌握分别计算。

## 目标、教学与词汇测量的扩展记录（1.4.0）

以下字段经原 `checkpoint_delta` 入口追加，不另建一套同步服务：

| 字段 | 记录用途 |
|---|---|
| `goal_assessment_plans` | 考前封存的目标任务、标准、实际材料摘要和权重。 |
| `goal_assessment_attempts` | 同一轮的实际分块作答、首答、评分及辅助条件。 |
| `goal_assessment_reviews` | 有依据的追加评分复核，保留原始分数与回答。 |
| `teaching_courses`, `teaching_lessons` | 差距到课程节点的对应关系，以及可实际授课的讲解、示范、练习与媒体。 |
| `teaching_sessions` | 带学习者、稳定会话 ID、连续修订号的完整课堂事件快照；旧事件不可覆盖。 |
| `vocabulary_banks`, `vocabulary_sessions` | 私人保存的准确题本及词汇测量首答、评分、条件与暂停点。 |
| `education_events` | 已解释的具体成绩报告，以及有教师依据的节点准备程度复核。 |

`active_teaching_course_id` 是当前课程指针。目标变更清除旧活动指针但保留旧教案、课堂和评分；明确接受新目标后，按新目标设计或审查可继续的内容。相同教学内容的半课接续须保留原课和原会话摘要、有理由的兼容审查与原时间，不能自动移植能力达标。

每个具体课程的 `assessment_basis` 绑定当时已有的原记录前缀和实际复算报告。新课程提交须包含当时全部可用证据；以后补入的回答、评分复核即使实际发生时间更早，也不改写旧课程的设计依据。新证据改变当前报告后，先记录 `education_events.type=course_evidence_review`，说明保留或修订课程的理由；需修订时保存新课程版本并更新指针。课时、顺序或预算同时变化时，按原适应性工具更新其所绑定的课程目录，原课包和半课事件继续保留。

分块成绩交付后仍继续可进行的必需诊断。确有设备限制、学习者暂停或明确先学要求时，以 `assessment_task_status` 保存具体任务的 `blocked / deferred`、原因和依据；恢复时改为 `available`，保留同一轮次与原首答，不把待测项悄悄取消。待评分的原答进入复核，不能要求用户为了填满记录再答一次。

成绩报告先显示 `score_pct`（实际已测目标部分的百分制成绩）、`coverage_pct`（其目标权重覆盖）和逐项补足路径。`earned_target_points / assessed_target_points` 公开分子分母；零分是有效成绩，缺测留空。`required_task_coverage_pct` 单独覆盖零权重必查项目，权重覆盖 100% 不能掩盖它们尚未完成。不同轮次不拼出一个综合分；新建空测评也不遮住最近真实成绩。历史诊断可按已经记录的目标规划权重汇总，必须标明这是回溯的教学规划分，而非假称考前冻结的正式指数。

`goal_assessment.observation_candidates` 只从真实独立作答和明确教师审查产生待归档能力观察；客观题必须有真实机会数，表现任务保留量表维度。来源评分之后更正时，旧派生观察在只读进度视图中失效，原件继续保留。`course_enrollment` 将被接受的新目标、逐节点课程及实际课包接到原 `goal_versions / curriculum_plans / lesson_events / readiness_events`；教过、做完或看过视频均不能自动增加能力达标率。

词汇数量另按[词汇测量](vocabulary-assessment.md)报告构念、单位、词表范围、完成度、抽样区间或原版计分公式。不把材料的词频统计当作用户的词汇量，不把未知词汇数量补成一个 CEFR 等级。

## 状态和初测

- 使用 UTF-8 JSON。固定字段为 `schema_version, protocol_version, learner_id, revision, updated_at, status, profile, active_goal_id, goal_versions, baseline_at, observations, assessments, sessions, learning_items, event_ids, next_actions, sync`。保留已有档案中无法识别的附加字段。时间使用带时区的 ISO 8601，显示采用学习者时区。
- 以 manifest 指向的已核对检查点及其后续有效事件恢复状态。以 `learner-state.json` 和仪表板作为派生视图。新学习者生成独立 ID，分数留空。使用学习者实际语言、称呼和时区。
- 状态包括 `needs_goal, diagnosing, learning, review_required, graduation_pending, graduated, maintenance, archived`。初测分块期间，为已确定的目标意向预留一个唯一 ID，保存意向、难度/权重依据、冻结卷索引、已完成题号、作答、辅助条件与下一小块至事件/检查点附加诊断数据。此时不引用尚未加入 `goal_versions` 的目标作为正式测评外键。转为正式课程时使用同一预留 ID 封存阶段和单元，再把原有首测记录和真实时间绑定到该目标。不得根据初测分高低事后选权重或重写首答。权重或目标情境尚未定下时，先展示分技能证据。
- 每条记录用稳定唯一 ID。相同事件重放只计一次，同 ID 异内容转入冲突处理。时间不足可保留半节课或部分测验，不虚构完成时间。 `baseline_at` 是按目标 ID 索引的真实基线截止时间。

## 目标、试卷与观察

冻结目标含 `id, title, frozen_at, score_weights, atoms, stages, units, remediation_limit, definition_sha256`。四项技能为 `listening, speaking, reading, writing`。四个表现分权重之和等于 1，按实际目标可预先设置某项为 0。每个必达能力条目有唯一 ID、可观察任务、一个主技能、正权重、是否关键、前置条目、检查标准和任务规格；互动或转述作为标签。每阶段列明其条目，每单元记录计划分钟及完成条件。兴趣拓展另列。前置关系无环。

新目标可在冻结前明确 `required_assessment_domains`，其非空唯一值限定为 `language, listening, speaking, reading, writing`，必须包含语言支撑、所有正权重技能及所有必达条目的主技能。综合目标使用全部五域；纯阅读目标可明确为 `["language", "reading"]`。旧固定蓝图模式的各必测域题量、量表和证据条件保持原蓝图；新 `goal_referenced_v1` 模式使用事先冻结并与目标条目一致的任务规格。此字段纳入目标摘要。旧冻结目标缺少该字段时按完整五域执行，不能从零权重反推免测，也不能补字段后重封旧目标；确需改变范围时建立新目标版本并保留旧记录。

用随附引擎的 `seal-goal` 只封存新定义。`definition_sha256` 是目标去掉此字段、键排序、紧凑分隔、UTF-8 非 ASCII 转义关闭的规范 JSON 的 SHA-256。目标能力条目、权重、评分标准或正式范围发生变更时产生新目标 ID。原目标及已封存课程版本不原地修改；未来课序、活动或教学工作量的变更按课程手册保存差异、授权依据和后继课程版本。调整同一目标的教学预算不要求新建能力目标，当前预算通过课程的 `teaching_budget` 独立表达。原始预算、当前预算、预测和实际用时分别保留。

每次能力观察至少保存：

| 字段 | 要求 |
|---|---|
| `id, goal_id, atom_id, occurred_at` | 指向真实目标条目和发生时间。|
| `valid, independent, unseen` | 分别核实作答有效、符合独立作答约定、材料未练。|
| `form_id, task_fingerprint, context_id, evidence_ref` | 绑定冻结任务、实际材料内容哈希、不同交际情境、原始作答或允许保留的实际评分依据。|
| `review_status, rater, rationale` | 记录实际评分者与可复核理由。允许 pending、reviewed、single_rater_disclosed、disputed。单评分者第二遍复核需披露。|
| `checks` | 至少含布尔值 `key_facts_correct, within_allowed_conditions`。用题卷预定的关键事实及辅助条件核实。|
| `correct, total` 或 `dimensions` | 客观条目至少 5 个有效机会，达到预定门槛（最低 80%）。表现条目在每个必要维度达到预定分（最低 3/4）。|
| 音频字段 | 听力须实际播放且作答前隐藏文字，记录 `audio_delivered=true, transcript_exposed=false`。口语须实际听取，记录 `audio_observed=true`。缺音频标待测。|

正式观察仅采用已复核且原始证据充分的独立未见表现。一次成功为 `provisional`。不同材料哈希及实质不同的情境，两次成功相隔至少 7×24 小时才记 `retention_verified`。两次之间及之后若有有效失败，清除当前的连续成功资格，保留历史，再积累两次。争议待复核。题目失效等有据更正用追加事件保留原判；未按预先约定的条件作答（例如得到额外提示）时只留练习记录，不能冲销已证实的能力。无效或缺测不能当作一次失败。哈希不能单独证明两个任务难度相当。

80%、3/4、两次和七天是当前版本的公开规则，不是国际统一的能力等级换算或任何任务通用的“科学达标线”。课程内形成性检查和前置准备程度使用各自明示的任务条件；不能把这些数字强加给每一个教学活动，也不能把有帮助的练习升级成正式独立证据。当前已封存测评继续按原规则处理。

## 原固定蓝图的正式测评记录

每次保留 `id, goal_id, kind, occurred_at, form_id, form_sha256, comparison_key, review_status, responses, performances, rater` 及实际音频条件。`form_sha256` 用真实冻结卷的文件字节计算。正式计分需要 `independent, unseen, within_allowed_conditions` 全为真。

| 测评 | 语言支撑 | 阅读 | 听力 | 口语任务 | 写作任务 |
|---|---:|---:|---:|---:|---:|
| baseline / final | 24 | 20 | 20 | 3 | 2 |
| stage | 12 | 8 | 8 | 2 | 1 |

- 客观题写入 `responses`，含 `item_id, domain, score, max_score, valid, evidence_ref`。domain 为 `language, reading, listening`。按冻结答案键与允许的等价回答评分。
- 表现任务写入 `performances`，含 `task_id, domain, dimensions, valid, evidence_ref`。domain 为 `speaking, writing`。四维 `task, delivery, organization, language` 各 0–4 分。口语 delivery 包含可懂度和流利度，写作 delivery 反映语域/读者适切性。用 assessment.md 的行为锚样。
- 所有题及任务 ID 唯一。某域材料不足、无有效音频或维度缺失时该域留空。记录有理由的替换题关系。题的原始作答、口语限制、无效原因保留在事件中。粗筛、课堂检查和保持测另记。
- `comparison_key` 必含 `blueprint_id, level_by_skill, task_domain, mode, tool_conditions, playback_conditions, rubric_version, scoring_method`。评分者更换时增加 `rater_change` 的 `verified` 及 `anchor_review_ref`。只有同一目标、相同完整比较规格和通过核对的评分条件才能比较；阶段短卷与全卷分数不直接相减。第一次基线没有后测时，不对外宣称取得进步。
- 结业终测使用未练、未作答的新卷，跨目标也须核对是否已曝光。另需 `capstone_pass` 和非空的 `capstone_evidence_refs`；评分者逐项核对本次终测全部预设关键任务后才写入通过判定和对应证据。所有必达条目均已掌握，最近终测完整、目标任务通过，且没有未解决争议或缺项，才结业。历史结业与当前需复习状态分别保留。

## 计算与呈现

| 指标 | 算法 |
|---|---|
| 目标达标率 | 延迟迁移已验证的目标条目权重之和 ÷ 全部冻结条目权重。阶段达标率限定在该阶段条目。|
| 证据覆盖率 / 初步成功覆盖率 | 分别用已有有效观察的权重 / 已初步成功或已延迟验证的权重作分子，分母同上。|
| 课程完成率 / 计划工作量完成率 | 旧单元指标仍按完成单元数及对应冻结分钟计算。有逐课目录时另列 `course_pct`（已通过完成复核课次 ÷ 当前目录课次）和 `course_minutes_pct`（已完成且所需证据齐备的计划活动分钟 ÷ 当前目录计划分钟）；半课可有活动进度，仍不计为已完成课。|
| 分技能测评 | 完整客观域为总得分 ÷ 总满分；每个完整表现任务四维和 ÷ 16，再对本域任务等权平均。语言支撑分单列。|
| 本目标表现指数 | 完整分技能百分制分数乘预先冻结的对应权重后求和；任一正权重项待测时综合留空。|
| 进步值 | 满足比较条件时才计算后测减基线。跨目标版本显示分段。|
| 基线缺口弥合率 | 基线已覆盖全部目标后，在基线明确未达标的条目中计算当前已验证的权重比例。无缺口或基线不全显示 N/A。|

比例乘 100 后显示一位小数；逐项尚未全部达标时舍入上限为 99.9%。空分母显示 N/A；未取得分数显示“待测”。完整报告显示当前目标、四项基线与最近证据、剩余能力和下一步。工具可用时用已安装的 `scripts/learning_engine.py` 执行 validate、metrics 和 render，按实际同步状态展示。

分项的 `skill_scores` 从各域最近一次完整、有效的测评取值，`skill_score_sources` 同时标出测评 ID、类型、时间、题卷、比较规格及复核状态。`current_assessment_skill_scores` 保留最新一轮自身的分域结果，`current_assessment_missing_domains` 列出该轮尚未完整的必测域。`current_score`、`score_change` 继续只按同一轮及原可比性条件计算，不能把不同试卷的最近分项拼成综合分。新建未完成测评不遮住已取得的有效分项；旧成绩并不自动等于本轮成绩。`required_assessment_domains` 与 `assessment_scope_source` 说明目标的必测范围来自旧版完整要求还是显式冻结字段。

技能 1.1.1 保持主档结构 1.0 和协议 1.0.1。未知主档或复习轨道版本拒绝更新，保留原件；不自动降级版本。校验同时核对学习者身份、状态、时区格式及同步字段。`runtime_warnings` 中缺时区数据库属于当前环境缺项，不能把档案误判为损坏，也不能假装复习排程已完成。档案内历史 `verified` 时间只说明过去核验，当前保存必须另行读回。

## 个人资料和课次

- `learning_items` 记录 `id, type, text, meaning, source_session_id, linked_atom_ids, why_selected, examples, recognition, production, evidence_refs`。type 为 word、phrase、sentence、article 或 error。语音问题可作口语 error；保留候选、生词、实际错题的区别。文章配理解问题、产出任务、独立答案页及来源。识别与产出复习按 memory-and-feedback.md 分别追踪。
- `sessions` 记录 `id, goal_id, started_at, ended_at, actual_minutes, status, completed_unit_ids, observation_ids, learning_item_ids, next_action` 及活动分类分钟。短课下次可继续同单元。复习识别正确次数、学习分钟、完成单元数均不直接增加能力达标率。

## 课程与多模态扩展（自技能 1.2.0 起）

旧主档字段与历史摘要保持原状。新正式课程使用可选的 `curriculum_plans`、`active_curriculum_id` 和 `lesson_events`；语音练习使用 `voice_sessions`。没有这些字段的旧档案仍可读取，未设计的课程显示“尚未封存逐课目录”，不能从已有测试数或聊天次数推造课时进度。

`curriculum_plans` 每个版本绑定学习者、冻结目标及其摘要，包含阶段、单元、稳定课次、内容、活动、前置课、预算、完成条件和验收位置。默认逐课计划分钟须与原目标单元预算一致；授权修订可使用绑定同一目标的 `teaching_budget.unit_minutes`。目录及接受/授权记录一起封存；更改保留旧版与明确的差异、原因、权限依据和课次映射，不能伪造逐次接受。程序校验引用、依赖、顺序、预算和摘要；完整结构不代替教师对内容难度与教学质量的判断。精确结构与命令见 [课程编排](curriculum.md)。

`lesson_events` 只追加每次实际完成的活动、证据引用、当次有效分钟与恢复位置。完成条件满足后才能将该课记为完成；重复事件去重，冲突记录阻断。课程完成率按稳定课次数计算，当前工作量完成率按已完成且所需证据齐备的计划活动分钟计算，允许保留半课进度。实际学习分钟另列。能力达成率仍只由原观察与验收规则计算。语音或视频活动使用同一个课次 ID；播放时长、转写字数及讲解时间均不能替代实际学习证据。

`voice_sessions` 记录本轮能力核验、语音任务、实际转写或音频证据来源、暂停位置与归档过程。文字转写不自动成为口语声音证据；桥接工具不自动赋予正式分数。通过原 `checkpoint_delta` 归档，恢复后仍为 `pending_sync`，须由实际云端读回核验确认保存。参考 [语音课程接入](voice-sessions.md) 与 [视频教学](multimodal.md)。

## 适应性教学扩展（技能 1.3.0）

以下字段均为可选扩展，继续使用主档结构 1.0 和同一归档通道。没有这些字段的旧档案仍有效，不自动生成授权、课表、准备程度或学习成绩。

| 字段 | 含义与约束 |
|---|---|
| `adaptation_policies` | 按目标保存的已接受教学调整策略；绑定学习者及目标摘要，列出允许动作和累计新增教学分钟上限。策略跨同目标课程版本有效，不能把课程改版当成预算上限重新开始。 |
| `adaptation_events` | 追加触发原因、证据、教师判断、具体动作、授权引用、受影响课次及复查节点；后续效果用新记录关联原决策。提案不等于已执行。 |
| `planning_forecasts` | 追加基于当前课次和未完活动生成的会话安排、剩余工作预测及时间假设；每次预测封存，不覆盖历史。 |
| `active_forecast_id` | 指向当前有效预测；其依赖的目标和课程必须仍适用。不能用旧预测掩盖后来已经完成的学习或课程变更。 |
| `readiness_events` | 追加具体课次的 `ready` / `needs_support`、发生时间、证据与理由。判断能否进入依赖任务，不能增加正式掌握率。 |

`readiness_events` 的基本字段为 `id, learner_id, goal_id, plan_id, lesson_id, occurred_at, status, evidence_refs, reason`。课程可在 `prerequisite_requirements` 中明确某前置课要求 `ready` 或 `completed`；未声明时保持既有 `completed` 规则。最近有效的 `needs_support` 不被历史完成覆盖，缺口仅阻断依赖分支。改变实质任务时不能无条件移用准备程度。

逻辑课与实际会话分开：课次保持稳定 ID，`lesson_events.session_id` 标记实际会话，同一课可跨多次会话。课表把未完成活动安排到用户给定的 `session_minutes` 和 `weekly_minutes` 中；拆会话不增加已完成课数或能力。实际分钟按原事件去重：`actual_minutes` 为档案内全部课次事件投入，`goal_actual_minutes` 为当前目标跨目录版本投入，`current_plan_actual_minutes` 为当前目录新增投入。剩余工作按未完计划活动及所需证据估计，包含计划内选做项；不等于原预算减所有已花时间，终课复核耗时未另估。当前教学工作量变化时显示新旧分母和原因，不拼接为无说明的增长曲线。

`scripts/adaptive_learning.py` 提供 `policy`、`decide`、`revise`、`schedule`、`follow-up` 和 `metrics`。写操作以检查点原字节 SHA-256 绑定 `checkpoint_delta`，输出增量文件，不原地修改主档，也不自动写云盘。先通过 `learning_archive.py restore` 与主档校验，再按原 Drive/Apps Script 同步流程写回并读回核验；在此之前保持真实的 `pending_sync`。结构示例、命令及授权边界见 [适应性教学](adaptive-teaching.md)。

# 学习数据与进度计算

沿用状态格式 `schema_version: "1.0"`、教学协议 `protocol_version: "1.0.1"` 和原测评蓝图 1.0.0。读取真实记录后再计算。在无计算工具的环境按本页公式逐项核对，无法可靠重算的数字标为待计算。

## 状态和初测

- 使用 UTF-8 JSON。固定字段为 `schema_version, protocol_version, learner_id, revision, updated_at, status, profile, active_goal_id, goal_versions, baseline_at, observations, assessments, sessions, learning_items, event_ids, next_actions, sync`。保留已有档案中无法识别的附加字段。时间使用带时区的 ISO 8601，显示采用学习者时区。
- 以 manifest 指向的已核对检查点及其后续有效事件恢复状态。以 `learner-state.json` 和仪表板作为派生视图。新学习者生成独立 ID，分数留空。使用学习者实际语言、称呼和时区。
- 状态包括 `needs_goal, diagnosing, learning, review_required, graduation_pending, graduated, maintenance, archived`。初测分块期间，为已确定的目标意向预留一个唯一 ID，保存意向、难度/权重依据、冻结卷索引、已完成题号、作答、辅助条件与下一小块至事件/检查点附加诊断数据。此时不引用尚未加入 `goal_versions` 的目标作为正式测评外键。转为正式课程时使用同一预留 ID 封存阶段和单元，再把原有首测记录和真实时间绑定到该目标。不得根据初测分高低事后选权重或重写首答。权重或目标情境尚未定下时，先展示分技能证据。
- 每条记录用稳定唯一 ID。相同事件重放只计一次，同 ID 异内容转入冲突处理。时间不足可保留半节课或部分测验，不虚构完成时间。 `baseline_at` 是按目标 ID 索引的真实基线截止时间。

## 目标、试卷与观察

冻结目标含 `id, title, frozen_at, score_weights, atoms, stages, units, remediation_limit, definition_sha256`。四项技能为 `listening, speaking, reading, writing`。四个表现分权重之和等于 1，按实际目标可预先设置某项为 0。每个必达能力条目有唯一 ID、可观察任务、一个主技能、正权重、是否关键、前置条目、检查标准和任务规格；互动或转述作为标签。每阶段列明其条目，每单元记录计划分钟及完成条件。兴趣拓展另列。前置关系无环。

新目标可在冻结前明确 `required_assessment_domains`，其非空唯一值限定为 `language, listening, speaking, reading, writing`，必须包含语言支撑、所有正权重技能及所有必达条目的主技能。综合目标使用全部五域；纯阅读目标可明确为 `["language", "reading"]`。各必测域的题量、量表和证据条件保持原蓝图，不因专项而减少域内题量。此字段纳入目标摘要。旧冻结目标缺少该字段时按完整五域执行，不能从零权重反推免测，也不能补字段后重封旧目标；确需改变范围时建立新目标版本并保留旧记录。

用随附引擎的 `seal-goal` 只封存新定义。`definition_sha256` 是目标去掉此字段、键排序、紧凑分隔、UTF-8 非 ASCII 转义关闭的规范 JSON 的 SHA-256。图表演算分母、任务权重、评分标准或正式范围发生变更时产生新目标 ID。已冻结课程的目录与顺序保持不变；调课或结构变动按课程手册展示差异、记录学习者接受并另存课程版本。时间预测可另存，不能改写原始计划分钟与分母。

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

## 正式测评记录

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
| 课程完成率 / 计划工作量完成率 | 已满足完成条件的去重单元数 ÷ 全部冻结单元数，或用这些单元的计划分钟作同口径计算。|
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

## 课程与多模态扩展（技能 1.2.0）

旧主档字段与历史摘要保持原状。新正式课程使用可选的 `curriculum_plans`、`active_curriculum_id` 和 `lesson_events`；语音练习使用 `voice_sessions`。没有这些字段的旧档案仍可读取，未设计的课程显示“尚未封存逐课目录”，不能从已有测试数或聊天次数推造课时进度。

`curriculum_plans` 每个版本绑定学习者、冻结目标及其摘要，包含阶段、单元、稳定课次、内容、活动、前置课、预算、完成条件和验收位置。逐课计划分钟须与原目标单元预算一致。目录及接受记录一起封存；更改必须保留旧版与明确的差异、原因、接受凭据和课次映射。程序校验引用、依赖、顺序、预算和摘要；完整结构不代替教师对内容难度与教学质量的判断。精确结构与命令见 [课程编排](curriculum.md)。

`lesson_events` 只追加每次实际完成的活动、证据引用、当次有效分钟与恢复位置。完成条件满足后才能将该课记为完成；重复事件去重，冲突记录阻断。课程完成率按稳定课次数计算，工作量完成率按已完成课次的冻结计划分钟计算，实际学习分钟另列。能力达成率仍只由原观察与验收规则计算。语音或视频活动使用同一个课次 ID；播放时长、转写字数及讲解时间均不能替代实际学习证据。

`voice_sessions` 记录本轮能力核验、语音任务、实际转写或音频证据来源、暂停位置与归档过程。文字转写不自动成为口语声音证据；桥接工具不自动赋予正式分数。通过原 `checkpoint_delta` 归档，恢复后仍为 `pending_sync`，须由实际云端读回核验确认保存。参考 [语音课程接入](voice-sessions.md) 与 [视频教学](multimodal.md)。

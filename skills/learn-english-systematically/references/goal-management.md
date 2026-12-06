# 目标与课程协商

适用于学习途中改变用途、目标范围、优先级、期限，或对阶段和单元结构提出调整。与[适应性教学](adaptive-teaching.md)、[课程编排](curriculum.md)和[存档与交接](cloud-handoff.md)共用同一档案。先读取当前目标、目录、原始观察、未完课与未同步增量，复用已知信息。

## 1. 判断本次改什么

| 学习者的要求 | 默认路径 |
|---|---|
| 想讨论另一目标、问“如果改成……会怎样” | 生成影响提案，保留当前生效目标 |
| 每次时长、频率或当次可用时间改变 | `adaptive_learning.py schedule`，目标与逻辑课不变 |
| 保留阶段/单元/能力映射，只改未来课序、材料、活动或有限教学工作量 | `adaptive_learning.py revise`；仍须覆盖全部目标与必要先修 |
| 合并或拆分阶段、单元，重新组织阶段能力集合，能力标准不变 | `goal_management.py`，`change_kind: curriculum_restructure` |
| 改变用途、范围、能力标准、权重或必测范围 | `goal_management.py`，`change_kind: goal_revision` |
| 恢复以前接受过的目标定义 | `goal_management.py`，`change_kind: rollback`，建立新的后继版本 |

当前冻结目标仍包含 `stages`、`units` 和原始 `planned_minutes`。阶段/单元结构重组需要新契约版本；明确说明能力目标可以不变，不因此重做初测。同结构的教学分钟可用独立 `teaching_budget` 修订，不用新建能力目标。不能把“重新组织目录”理解为可以删除尚需覆盖的能力。

初测尚无已接受的目标与课程时，继续原题卷、首答与断点，把改变后的意向追加到诊断记录；正式封存时采用当前明确意向。不要为了调用目标修订工具虚构旧目标、补造接受或重测所有项目。

## 2. 教师负责形成具体方案

先分清“先学工作主题”与“不再需要原主题”，以及教学方式偏好与能力标准。意见具体时直接据此安排；只有缺项会改变方案时，才询问用途、必须完成的任务、投入或期限。学习者决定个人承诺，教师负责必要前置、教学组织及可行路径。

预览至少解释：旧目标与新目标；保留、部分适用、待核实、新增和退出当前范围的能力；可继续的半课；未来目录和剩余工作量变化；时间约束及实际冲突；下一项定向检查。先做好可比较方案，再讨论确需取舍的部分。

“把后续目标改为 X，按 Y 安排执行”可作为真实直接请求的接受依据；不要求重复确认。探索性问法只能产生提案。系统无法验证一段文字是否确为本人表达，教师须使用实际原话或可核对的授权引用，不能生成虚构接受记录。

目标、投入和期限互相冲突时，给出保持范围并延后、增加投入或缩小当前阶段范围等具体选项。不得静默降低标准，也不保证所有条件同时成立。提案可以展示冲突，存在阻断项时不能接受为可执行版本。

## 3. 证据适用性与半课承接

| `mappings.status` | 教师动作 |
|---|---|
| `retained` | 核对能力定义、技能、情境及辅助/时限等条件；引用适用的完整原始观察历史 |
| `partial` | 说明已有基础与新增要求，给具体差距任务，不授予旧证据的达标信用 |
| `needs_check` | 说明不确定性与下一次核实任务，暂不沿用“通过” |
| `new` | 原目标没有对应能力，安排针对性诊断或教学 |
| `out_of_scope` | 退出当前分母，保留旧目标与旧事实，不记为完成或失败 |

程序保守比较能力任务定义，不把相近标题、旧总分或 CEFR 标签视作等价。`retained` 须提供原始 observation ID、完整适用观察历史及教师对情境/条件的复核；不能只选成功记录而遗漏后来的失败和争议。恢复曾退出范围的能力时，可显式引用更早目标中仍相容的完整观察历史，仍须复核其条件与后续证据。程序引用证据，不复制测评记录、成绩或基线；阅读证据不能转换成听力证据，提示后的成功不能转换成独立掌握。

每个新能力有一个适用性决定，所有旧能力都须交代。`partial`、`needs_check`、`new` 的 `evidence_ids` 留空并填写 `next_check`；可在理由中解释已有基础。需要额外正式测评时沿用测评协议，不把课堂练习冒充完整初测或终测。

课程映射覆盖每个当前旧课号。新旧要求仍相容时继承已完成活动与有效断点；内容或条件改变的部分补证。恢复旧目标时，程序还会从该旧目标最近的已接受课程查找未被当前映射覆盖、完整任务语义相同的历史课，接回原活动、证据和断点；若存在多个相容来源或要求发生变化，不自动授予旧完成状态。历史来源须属于同一学习者并绑定原课程指纹，一个来源不能重复授予不同新课，一个新课不能汇集多门旧课的“完成”标签。旧半课不再相关时保留事实并给新的下一步，不伪造完成。实际学习时间按原事件去重，不能因证据复用重复计时。

## 4. 提案、接受与保存

从技能目录运行以下命令。`STATE.json` 为经核对的本地状态副本；每个写命令的 `--base-sha256` 是所用检查点**原文件字节**的摘要。输出为待归档 `checkpoint_delta`，不原地改写主档或联网保存。

```bash
python3 scripts/goal_management.py propose --state STATE.json --spec PROPOSAL.json --base-sha256 RAW_CHECKPOINT_SHA256 --out PROPOSAL_EVENT.json
python3 scripts/goal_management.py metrics --state STATE_WITH_PROPOSAL.json --out GOAL_METRICS.json
python3 scripts/goal_management.py accept --state STATE_WITH_PROPOSAL.json --spec ACCEPTANCE.json --base-sha256 RAW_PROPOSAL_CHECKPOINT_SHA256 --out ACCEPTANCE_EVENT.json
```

先通过 `learning_archive.py restore` 把提案增量恢复为新的状态，再对该状态生成接受增量。已有明确请求可在同一工作流程中连续完成；先归档提案是为了绑定具体方案，不等于再次询问用户。提案产生后如果学习事实、生效目标或承诺变化，重新预览并采用新提案，不覆盖旧记录。

`PROPOSAL.json` 必须包含：

- `id, occurred_at, request_ref, reason, change_kind`；时间须带时区，引用须真实。
- `proposed_goal`：完整新目标草案，使用新 ID，按数据契约保留能力、阶段、单元及原始预算；不填冻结或接受字段。
- `proposed_curriculum`：完整新课程草案，使用新 ID；按课程契约列明全部课次、内容、活动、材料规格、依赖及验收，不填冻结、接受、前版或 `change` 字段。程序在接受时绑定。
- `lesson_mapping`：每个旧 lesson ID 映射到一个新 lesson ID 或 `null`；不能将多门旧课直接映射为同一新课。
- 可选 `historical_lesson_mappings`：每行包含 `from_plan_id, from_plan_sha256, from_lesson_id, to_lesson_id`，用于接回更早版本中完整任务语义相同的课次；来源课程必须早于本提案，不能与当前映射重复使用来源或目标。`rollback` 会为相容且无歧义的历史课自动生成这些映射并展示在影响预览中。
- `mappings`：每行有 `from_atom_id, to_atom_id, status, reason, evidence_ids`；可用 `from_goal_id` 明确引用较早版本的能力，省略时来自当前目标。新增能力的 `from_atom_id` 为 `null`，退出范围的 `to_atom_id` 为 `null`。非保留的新目标行另有 `next_check`。
- `retained` 行另有 `review: {reviewer, reviewed_at, evidence_ref, context_matches: true, conditions_match: true}`。复核须在原观察之后、提案之前；程序生成原观察绑定，不能编造教师已复核。
- 仅纯结构改版可选 `final_applicability`，明确原 Final、两项摘要与实际适用性复核，格式及失效规则见第 7 节。没有该复核，不自动沿用旧 Final 的结业依据。
- `constraints: {session_minutes, weekly_minutes}`，可加 `target_date`（`YYYY-MM-DD`）与 `total_minutes_limit`（本次剩余工作预算上限）。单次 5–240 分钟，每周不少于单次且不超过 10080 分钟；这些是与排程器一致的实现边界，不是推荐课长。沿用已知有效约束，未知时先问缺项，不猜测。
- `rollback` 另填 `rollback_of_goal_id`，完整新草案应采用对应旧目标定义；这会新增版本，不恢复覆盖旧状态。

`ACCEPTANCE.json` 必须包含 `id, occurred_at, accepted_at, proposal_id, proposal_sha256, basis_sha256, authorization_kind, acceptance_ref`。摘要从已归档提案原记录读取，不自行重写；`authorization_kind` 是 `learner_request` 或 `explicit_acceptance`。明确要求变更的原话即可作为前者的依据，不能用教师自拟提案代替。

接受后追加 `goal_versions`、`curriculum_plans` 与 `goal_revisions`，原 `goal_proposals` 保留；当前目标、课程及时间偏好一并更新，旧预测失效，下一步按新范围、可继续课次和缺口重新计算。当前状态转为 `learning`，不继承旧目标的毕业标签。再按适应性教学入口生成当前排程，用同一存档链恢复、保存、读回。旧成绩和会话不迁写到新 ID，原文件与真实音频仍从原证据引用获取。

纯结构改版经过第 7 节的正式 Final 适用性复核后，可由当前能力证据与原 Final 引用重新计算结业资格；这不复制旧毕业标签，也不创建新的初测、成绩或作答。

## 5. 交付给学习者的解释

用短表说明“变化、沿用成果、新增任务、时间影响、接下来做什么”。报告区分当前目标覆盖、课程执行、累计实际投入和历史成就。范围改变后解释分母，不把新旧百分比拼成同一条成长曲线。已花费的时间不是未完成工作的自动抵扣。

运行时的 `workload_weeks` 是剩余计划分钟除以每周分钟；`target_date` 的容量检查使用名义可用时间。两者都不是精确日历承诺，不证明学习效果，也不能排除材料、前置准备、额外支持和延迟验收带来的影响。具体未来会话须再由排程器计算。

例如，从旅游交流转向项目协调会议，先复用已有的数字、时间、澄清与确认能力证据，再检查多人听辨、即时追问和独立汇报的缺口。不得把“能读懂报告”当作“能在会议中独立说明”，也不因新目标要求从头重做已有充分证据的基础项目。

## 6. 依据与实际限制

目标协商参考 [British Council 教学原则](https://www.britishcouncil.org/english-assessment/learning/how-teach)及[商务课程设计](https://www.teachingenglish.org.uk/professional-development/teachers/planning-lessons-and-courses/designing-business-english-0)；需要适配与评价一致参考 [CEFR 课程规划](https://www.coe.int/en/web/common-european-framework-reference-languages/course-planning)；证据用途参考 [Cambridge 评价质量原则](https://www.cambridgeenglish.org/research/academic/quality/)；持续反思与证据保存参考 [European Language Portfolio](https://www.coe.int/en/web/portfolio/the-language-biography)。这些支持教学原则，不为本软件的效果、自动评分或个人达标日期背书。

教师仍须理解学习者意图并核对原作；程序验证结构、引用、兼容条件和记录一致性，不能独立判断真实教学等价。没有工具执行能力时给出同字段的待处理记录并标明未执行；本地恢复成功仍不等于云端已保存。只有实际读回核验后才能报告已保存。

## 7. 正式 Final 的适用性复核

改课程目录不应迫使学员从头重做初测。初测本来就不是毕业判断的硬性前置条件；原始 baseline 与 Final 始终保留在发生时所属的目标下。新目标未做初测时，`baseline_score` 保持空值；没有自身测评记录时，`current_score` 保持空值。引用旧 Final 不填入这些分数，不能复制旧成绩并伪装成新测评。

仅在 `change_kind=curriculum_restructure`，且原 Final 所属目标、改版前当前目标和改版后目标的能力语义、原子权重、评分权重、验收领域及其余评价情境完全相同时，可以在提案里加入 `final_applicability`。目录阶段、单元结构及原子编号可以变化；能力任务、标准、听说读写模态或目标范围不能借此变化。Final 引用也不代替原子能力的掌握证据。

复核必须基于完整、独立、未暴露且已评阅的原 Final，包含有效比较键及通过的综合任务证据。阅读证据不能变成听说证据，内部课程通过也不自动成为 CEFR 或外部考试认证。沿用既有 Final 规则，不增设新的通用百分比通过线。

提案中的对象格式如下，摘要分别对原始 assessment 对象和其完整 `comparison_key` 做规范 JSON 的 SHA-256：

```json
{
  "final_applicability": {
    "source_goal_id": "original-goal",
    "assessment_id": "original-final",
    "assessment_sha256": "完整原始测评的SHA-256",
    "comparison_key_sha256": "原始比较键的SHA-256",
    "review": {
      "reviewer": "实际复核者",
      "reviewed_at": "2026-12-06T10:00:00+08:00",
      "evidence_ref": "可复核的适用性审查记录",
      "scope_matches": true,
      "conditions_match": true
    }
  }
}
```

先完成审查，再生成并展示目标与目录变更提案。只有通过原有 `accept` 接受、且精确绑定提案摘要与当前学习事实后，引用才生效。讨论或未接受的提案不授予资格。提案后新增学习事实、测评或撤销事件会使原预览过期，应重新预览；不要篡改旧提案以消除差异。

### 新事实与撤销

引用只说明旧 Final 在已审查的相同能力合同下仍然适用。在原 Final 同一时刻或之后出现相关的有效独立失败、争议证据，或时间排序在原 Final 之后出现另一份相同能力合同的 Final，会使旧引用不再支持毕业。同刻的失败或争议不能因时间边界被忽略；同刻的多份 Final 沿用原档案顺序。新的当前目标 Final 始终优先：即使它未完成、未通过或需要复核，也不能退回旧通过记录以继续显示毕业。

不设置未经验证的统一失效天数。已接受历史继续有效保存；失效改变的是当前毕业判断，不是删除或改写原始成绩。回退到旧目标也要建立新版本；`rollback` 自身不恢复原毕业结论。若随后只重组目录、完整能力合同仍相同，可重新走明确的 Final 适用性复核；存在撤回来源或后续矛盾事实时，旧 Final 不能借复核恢复有效性。

需要撤销引用时，在 `revoke-final` 的 `--spec` 文件中给出：

```json
{
  "id": "review-revocation-unique-id",
  "occurred_at": "2026-12-06T11:00:00+08:00",
  "kind": "revoke_reference",
  "revision_id": "已接受且含Final引用的修订ID",
  "reason": "实际撤销原因",
  "reviewer": "实际复核者",
  "evidence_ref": "撤销决定依据"
}
```

`revoke_reference` 只撤销指定修订的引用，不改写原目标的成绩。如审查结论是原 Final 本身不能继续作为依据，使用 `kind=withdraw_source`，将 `revision_id` 换成 `assessment_id`。来源撤回同时阻止该原 Final 在原目标及所有引用中继续支持毕业。

```bash
python scripts/goal_management.py revoke-final \
  --state checkpoint.json --spec revoke-review.json \
  --base-sha256 CHECKPOINT_RAW_SHA256 --out revoke-delta.json
```

程序生成普通 `checkpoint_delta`，追加到 `assessment_applicability_events`。继续使用已有增量归档、校验、恢复和云端回读链路。不得复制 assessment、原作、分数或实际分钟；撤销事件绑定完整原测评摘要，引用撤销还绑定已接受修订的摘要。

如果当前 `status=graduated`，且本次事件确实撤销了当前生效的结业依据，同一增量会将当前状态恢复为 `learning`，并保存明确的复核下一步，保证新窗口继续教学。撤销无关历史来源不会降级当前状态；例如当前目标已有自己的合格新 Final 时，撤回旧来源不影响该新 Final。

### 报告口径

`learning_engine metrics` 的 `graduation_assessment_source` 显示原测评 ID、原目标 ID、当前目标 ID、接受修订 ID及原测评时间；不输出私密原作或证据路径。`graduation_assessment_reused` 仅在旧 Final 当前适用时为真。`graduation_applicability_status` 说明依据状态：

| 状态 | 含义 |
| --- | --- |
| `missing` | 当前目标没有可用 Final，也没有生效的引用 |
| `current_goal_final` | 使用当前目标自己的合格 Final |
| `current_final_not_eligible` | 当前目标已有 Final，但条件、完整性或验收未合格 |
| `reused` | 使用已接受且当前仍有效的原 Final 引用 |
| `revoked` | 指定修订的引用已撤销 |
| `withdrawn` | 原 Final 的适用来源已撤回 |
| `superseded` | 原来源之后已有相同能力合同的新 Final，旧引用不能替代 |
| `later_failure` | 出现后续相关的有效独立失败 |
| `needs_review` | 有争议证据，需复核 |
| `incompatible` | 来源缺失、绑定不符、语义不相容或原题暴露等条件不再满足 |

`reused` 仅说明 Final 依据可用；毕业还要求当前目标的每项能力具有充分掌握证据。能力证据不足时应完成局部差距检查，不默认重新做完整初测。

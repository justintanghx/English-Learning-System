# 目标测评、已测成绩与补足路径

## 本页内容

1. 先定义目标要求，再测评与编课
2. 必须交付的成绩和差距报告
3. 计算规则与解释边界
4. 新目标测评规格和作答记录
5. 旧档案与换目标
6. 执行和归档
7. 研究依据

## 1. 先定义目标要求，再测评与编课

不要把测评报告缩减为 CEFR 等级，或因为一项暂时不能测而扣住其他成绩。学习者提出目标后，先把它拆为可观察的现实任务，说明实际需要的语言技能、输入与输出条件、成功标准及重要性。测评检查这些任务以及必要前置能力；教学据此弥补具体缺口。

使用下面的连续对应关系，检查每个环节是否有依据：

| 设计内容 | 必须回答的问题 |
|---|---|
| 现实目标 | 为谁、在哪种情境、完成什么任务？ |
| 能力条目 | 要理解、表达、互动或转述什么？ |
| 验收标准 | 任务量、关键事实、辅助条件、评分维度与要求是什么？ |
| 测评任务 | 哪个真实作答能提供这个条目的证据？ |
| 差距判断 | 已有结果说明哪些已会、哪些不会、哪些还不知道？ |
| 教学节点 | 先讲什么、如何示范、练什么、怎样反馈与复查？ |

旅行沟通、研究展示、职场读写和考试准备使用同一套设计方法，任务材料、技能权重、评价条件和课程顺序随目标变化。不预设某个职业，不把某一位学习者的课程作为所有人的默认课程。

考前建立 `goal_assessment_plans`。教师须审查任务内容和评分规则，再封存规格；程序能检查引用、时间、分母及摘要，不能自动证明测评的效度。目标测评不能靠给普通题改一个目标名称而成立。考试准备须核对该考试官方规格，内部成绩不可冒充外部考试分数。

## 2. 必须交付的成绩和差距报告

诊断结束或暂时没有可继续的项目时，主动交付并解释：

1. **本次已完成部分的成绩**：原始得分、满分、百分制分数、分项成绩。已经取得零分是已测证据；没有音频或没有作答是证据缺口。
2. **这些成绩与目标的关系**：采用什么目标和权重、已测部分覆盖完整目标的多少、哪些目标标准已达到或未达到。缺测不会阻止已测成绩的交付。
3. **优势和具体缺口**：引用实际作答或任务记录，说清哪些条件下能完成，哪里出错，以及可能的原因。区分“目标要求尚未达到”与“这个项目尚未测到”。
4. **补足路径**：把每个已发现的困难连到课程节点、要教的内容、示范、引导练习、反馈订正和检查安排；说明前置依赖及时间预算。
5. **下一步教学**：进入已知缺口的讲解和示范；缺失项目适时补证，不要求重做整套已有诊断。

量化差距不能只写“还差 30 分”。同时说明缺少哪一种任务能力、关键事实、语言形式或声音证据。得分高而关键事实错误时，保留原分数并指出目标尚未达到；不能用平均分掩盖关键错误。实际没有测过词汇量时，应安排独立词汇测评，不从语言支撑题的百分比猜词汇量。

## 3. 计算规则与解释边界

每个目标条目有固定的非负权重，全部条目权重之和必须为正；条目内任务有固定正权重。语言支撑等必查项目可以采用零权重，单列成绩并保留完成要求。任务得分除以该任务满分，再按考前定义的任务和条目权重汇总。所有计算使用未舍入的原始分数，显示时才舍入。

设条目权重为 `w`，该条目任务的相对权重为 `q / Σq`，任务得分率为 `r`，则任务的完整目标权重是 `w × q / Σq`。

| 指标 | 计算与含义 |
|---|---|
| `score_pct` 已测成绩 | 合格已测任务的加权得分 ÷ 已测任务的固定权重之和 × 100。缺测任务不记零。 |
| `coverage_pct` 加权目标证据覆盖 | 已测任务的固定权重之和 ÷ 完整目标权重 × 100。与已测成绩同时报告。 |
| `required_task_coverage_pct` / `required_tasks_complete` | 所有必查任务的已评分数占比及是否全部完成；包括零权重项目。加权覆盖达到 100% 时仍须核对这些项目。 |
| `required_outcomes_met_count` / `required_outcome_count` | 本轮满足全部标准的条目数及全部必查条目数，包括零权重条目。 |
| `earned_target_points` | 已测任务实际取得的加权分，按完整目标 100 分制展示。 |
| `assessed_target_points` | 已测任务对应的完整目标满分。与上一项成对展示，例如“已测部分取得 48.5 / 85 分，折合 57.1 / 100，覆盖目标 85%”。 |
| `full_target_score_pct` | 所有加权任务证据齐备时才给出完整目标测评成绩。其暂空不妨碍 `score_pct` 和分项报告。 |
| `criterion_attainment_pct` | 本轮已完整证实满足条目数值门槛与全部必要检查的目标权重比例。表示已确认的部分，不估计未知部分。 |
| `criterion_not_met_pct` / `criterion_unknown_pct` | 分别表示已有证据未满足标准、尚不能确认标准的目标权重比例。与已确认达标部分一同解释。 |
| `remaining_to_target_points` | 已测条目成绩与预先定义门槛的数值差距，最低为零；必要检查失败仍单独列出。 |

这些是本系统公开的报告规则，不是国际统一换算公式。目标标准可以因目标而不同。不要把 `80%` 等某个数字当成任何任务通用的科学规律，也不要把百分制得分直接换算为 CEFR 等级。

只完成条目的一部分任务时，仍报告已测成绩；该条目状态为 `partial`，不提前认定已经达标。少量有帮助作答可以指导教学，但不作为独立目标证据。声音条件不符合时保留原记录分数及原因，不把文字表现伪装成听说能力。

本轮达到标准与长期保持、迁移掌握分开。本模块不自动增加旧系统的正式掌握率、不自动授予结业，也不改变已冻结的历史标准。

## 4. 新目标测评规格和作答记录

### 封存的目标测评计划

`goal_assessment_plans` 是对象数组。每个计划包含：

| 字段 | 内容 |
|---|---|
| `schema_version` | `"1.0"`。 |
| `id, learner_id, goal_id` | 独立计划 ID、学习者 ID、已知正式目标或诊断预留目标 ID。 |
| `title, target_description` | 学习者可理解的目标名称与实际任务描述。 |
| `frozen_at` | 带时区的真实考前封存时间。不得倒填日期。 |
| `definition_sha256` | 规范 JSON 去掉本字段后计算的 SHA-256，由 `seal-plan` 生成。 |
| `goal_definition_sha256` | 可选；绑定已正式冻结目标时须与其原摘要完全一致。 |
| `outcomes` | 非空能力条目数组。 |

每个条目包含：

- `id, title, domain, weight`：独立 ID、可观察任务、主技能和非负权重。domain 为 `language, reading, writing, listening, speaking`。
- `success_criteria`：`minimum_percent` 和 `required_checks`。数值门槛必须有目标依据；检查列表记录关键事实或其他不能由平均分替代的条件。表现任务可增加 `required_dimensions` 和 `min_dimension_score`，分别列明 `task, delivery, organization, language` 中必须达到门槛的维度。
- `target_conditions`：预先定义的作答条件，须包含 `independent: true`、`unseen: true`、`within_allowed_conditions: true`。其他字段可表示词典、时间或工具要求。听力还须有 `audio_delivered: true` 和 `transcript_exposed: false`；口语须有 `audio_observed: true`。
- `teaching_focus`：出现困难时需要讲解、示范的语言或内容；不是直接向学员发题的指令。
- `tasks`：每项包含全计划唯一的 `id`、正数 `max_score` 和 `weight`、文字 `criterion`、`evidence_requirement`，以及 `form_id`、原始冻结卷的 `form_sha256`。任务中有多个客观作答机会时以 `item_count` 声明实际数量，不能把总分点数当成题数。

每项任务只属于一个主条目，避免相同表现重复贡献权重。综合任务需要评价多个维度时，可在评分卷中分别定义可区分的证据及计分；不要将同一总分重复记入多个条目。题面、答案键和评分锚样仍在冻结试卷中保留，不能把私用答案泄露给正在测评的学习者。

### 不可变的作答块

`goal_assessment_attempts` 是对象数组。每个块包含：

```json
{
  "id": "new-block-id",
  "assessment_id": "one-assessment-run-id",
  "learner_id": "learner-id",
  "goal_id": "goal-id",
  "plan_id": "sealed-plan-id",
  "plan_sha256": "the-actual-sealed-plan-sha256",
  "kind": "baseline",
  "occurred_at": "2026-12-06T10:00:00+08:00",
  "responses": [
    {
      "task_id": "a-task-in-the-plan",
      "score": 6,
      "valid": true,
      "review_status": "single_rater_disclosed",
      "conditions": {"independent": true, "unseen": true, "within_allowed_conditions": true},
      "checks": {"key_facts_correct": false},
      "evidence_ref": "the-actual-original-response-reference",
      "rationale": "Explain which criterion earned or lost points."
    }
  ]
}
```

示例中的引用与摘要须替换成实际值。`kind` 为 `baseline, stage, final, diagnostic`。评分需要 `reviewed` 或 `single_rater_disclosed`；`pending` 和 `disputed` 保留记录但暂不作为已确认目标分数。尚待评分可使用 `score: null`。需要表现维度时，作答行另含 `dimensions`，按实际量表保存各维度分数。

同一轮分块作答使用相同 `assessment_id`，每块使用不同 `id`，只追加新任务，不能重复计入已经回答的 `task_id`。继续补口语时保留先前读写听记录。重新做已接触的同一冻结任务属于练习，不能改换 `assessment_id` 后充当新的独立证据。新一轮正式测评须提供新任务材料与新计划，说明其与旧规格是否可比。

### 评分复核和有据更正

发现教师漏读了答案、误用了规则或某维度需要复核时，不要求学习者为了教师评分错误重新测一次。追加 `goal_assessment_reviews`，保留原答、原分、每次复核和当前有效分。用 `effective_response` 读取当前有效评分及摘要，防止两个复核互相覆盖。

每条复核包含 `id, learner_id, attempt_id, task_id, occurred_at, reviewer, evidence_ref, rationale, review_status`，并提供：

- `source_response_sha256`：原始作答行的规范摘要，绑定实际被复核的原件。
- `prior_effective_sha256`：上一条有效评分的规范摘要，构成顺序明确的复核链。
- `replacement_score`：按同一冻结量表修正的分数；待评分可为 null。
- `replacement_checks`、`replacement_dimensions`：可选的必要检查或维度更正，必须说明理由并引用原作。
- `prior_score`：可选，提供时必须与上一有效分数一致。

`reviewed` 或 `single_rater_disclosed` 的更正用于派生报告；`pending` 或 `disputed` 暂缓该任务的目标证据资格，其余成绩继续显示。复核不能改变实际音频、帮助条件、作答内容或冻结目标，不能把原先有提示的作答改成独立表现。报告同时保留 `original_score` 与所依据的 `review_ids`。

## 5. 旧档案与换目标

已有正式 `assessments` 的档案可以直接报告同一轮的已完成领域加权成绩。沿用旧程序对完整有效分项的检查，保留缺失原因、原评分和原完整综合分。不能拼接不同轮次的阅读和口语制造同一轮总分。新建尚未作答的后续测评不会遮住已取得的成绩。

只有 `diagnostic.blocks` 的旧档案，也必须报告原始成绩。采用原档案中的目标优先级权重汇总时，标为“按目标优先级汇总的已测成绩（规划参考）”，列出原分子、已测分母、覆盖率及权重来源。没有预先冻结的逐目标任务映射时，不补造历史考前计划或具体条目的达标结论。

旧记录没有目标权重时，先展示分域成绩，并可提供明确标注的已完成领域等权描述均值。它不冒充目标权重成绩。只完成语言支撑而目标技能暂未测时，仍报告已完成支撑领域的实际成绩，并明确目标技能覆盖尚为零。

改变目标时建立新目标版本及相应计划。旧目标成绩仍可以查看，但不会直接作为新目标成绩。教师可按[目标与课程协商](goal-management.md)逐项复核可复用证据；新标准或新任务只补其实际缺口。

## 6. 执行和归档

```text
python3 scripts/goal_assessment.py validate-plan --plan PLAN.json
python3 scripts/goal_assessment.py seal-plan --plan NEW_PLAN_DRAFT.json
python3 scripts/goal_assessment.py score --plan PLAN.json --attempt ATTEMPT.json
python3 scripts/goal_assessment.py report --state STATE.json
python3 scripts/goal_assessment.py effective-response --state STATE.json --attempt-id BLOCK_ID --task-id TASK_ID
```

命令把结果输出为 JSON，不改写输入文件。`seal-plan` 只允许封存没有旧摘要的新计划；已经存在的计划不得重封。新结果保存到新的路径，再经原有增量归档和读回核验流程保存。不要把命令输出重定向到旧档案或旧计划文件。

Python 接口为 `validate_plan`、`seal_plan`、`validate_attempt`、`score_attempt`、`validate_state`、`report_for_state`、`effective_response`、`final_eligibility`、`assessment_evidence`、`observation_candidates` 和 `observation_source_valid`。`report_for_state` 给出 `outcomes`、`priorities`、原始证据引用以及下一步教学方向，可由[教学设计](teaching-design.md)绑定具体课程节点。程序不自行编造题目、教学解释或学习者已掌握的内容；教师须交付实际材料。

### 将实际测评证据接入原有能力进度

实际目标测评可以成为原生能力观察的来源，不必让教师把相同成绩再手工抄一遍。先运行 `assessment-evidence` 取回本轮有效证据及 `source_assessment_sha256`，由教师审查它与正式目标条目的对应关系，再用 `observation-candidates` 生成待归档观察：

```text
python3 scripts/goal_assessment.py assessment-evidence --state STATE.json --assessment-id RUN_ID
python3 scripts/goal_assessment.py observation-candidates --state STATE.json --assessment-id RUN_ID --review OBSERVATION_REVIEW.json
```

复核文件包含 `id, reviewer, reviewed_at, evidence_ref, rationale, review_status, source_assessment_sha256`；`scope_matches, conditions_match, criteria_match` 均须为真。`outcomes` 列出实际要转入的 `outcome_id`、实际 `context_id` 和具体 `context_description`。复核必须发生在实际作答之后，并绑定当前有效评分快照。

目标计划须绑定已建立目标的原摘要，条目须与原生能力条目对应。只把完整、独立、未见、条件合格的实际测评证据转入；有帮助练习、文字替代语音、曝光的原卷与待复核评分都不能通过这个入口变成能力。

客观任务须明确 `scoring_unit: "items"`，`item_count` 与 `max_score` 一致。作答保存整数 `correct`、`total` 和同单位 `score`；依据实际作答数合并，不能把“10 分量表”伪造为“做对 10 题”。表现任务使用各项实际量表维度，多个任务对同一维度取最低值，防止较弱表现被平均掩盖。这个保守汇总是本系统的明确管理规则，教师应在设计任务时说明。

生成结果只包含带原始来源的 `observations` 候选，不写档案或云盘。成功和有效失败都如实保留；通过原有增量归档后，继续应用原目标的条件、新情境、不同材料及保持间隔规则。一次成功只贡献一次实际观察，不直接声称稳固掌握。

更正评分后，原观察仍保留在历史中。`observation_source_valid` 核对其对应条目的有效证据和派生分数；评分变化影响的旧派生观察暂不再计入当前掌握，教师重新审查后追加新观察。其他领域后来补测不会使已经核实的阅读观察失效。这个检查应在原生观察被引用到其他目标之前执行，保留跨目标证据引用的原始来源。

### 按目标设计终测的完整接入

新建目标可以明确选择 `assessment_mode: "goal_referenced_v1"`，让终测按该目标的实际任务设计。未声明的旧目标继续沿用原固定蓝图，不能偷偷改变已接受的考试承诺。

该模式的终测资格由 `final_eligibility` 检查。终测计划必须绑定目标的完整原摘要；条目 ID、技能和相对能力权重须与目标对应，覆盖目标要求的所有技能。语言支撑可以作为额外的零权重必查条目。客观任务的实际机会数与门槛不得低于原目标；表现任务保留全部必要维度及其门槛。

计划还须保留 `alignment_review`，含 `reviewer, reviewed_at, evidence_ref, scope_matches, conditions_match, criteria_match`；后三项须为真，审查发生在目标冻结后、试卷计划冻结前。审查者须实际检查材料和评分是否适合目标，不能只填标志。

最新一轮须为 `final`，所有必查条目均满足标准，包括零权重项目；作答须在约定的独立、未见和实际音频条件下。工具跨新计划、不同目标、原生测评和已有诊断记录核对材料摘要。改任务 ID 或计划 ID 不能把已经接触过的同一材料变成新终测。教师仍须核对档案外的练习曝光，哈希检查不替代这项判断。

终测资格与原能力观察的保持、迁移掌握要求独立计算。只有两边均满足才可结业。本模块不因总分较高跳过实际缺口、关键错误或缺失的必查项目。

## 7. 研究依据

欧洲委员会强调依据学习者需要设计“能够做什么”的描述，并使课程规划、教学和评价保持一致；CEFR 本身不替教师规定唯一课程。

- [Council of Europe — Course planning](https://www.coe.int/en/web/common-european-framework-reference-languages/course-planning)

Cambridge 的学习导向评价把目标、课堂活动、证据和后续教学联系起来，强调评价应帮助短期、阶段和长期学习继续进展。

- [Cambridge English — Learning Oriented Assessment](https://www.cambridgeenglish.org/english-research-group/fitness-for-purpose/loa/)

British Council 区分诊断、安置、成就和水平测验，强调量表及评价标准应向学习者说明，形成性反馈要帮助下一步改进。

- [British Council — An introduction to assessment](https://www.teachingenglish.org.uk/professional-development/teachers/assessing-learning/introduction-assessment)
- [British Council — Assessment for learning](https://www.teachingenglish.org.uk/professional-development/teachers/assessing-learning/assessment-learning)

上述资料支持目标、证据和教学相连的原则。本文的数据结构、缺项报告、分块归档及计算公式是本系统的工程与教学管理设计，不声称由这些机构认证。

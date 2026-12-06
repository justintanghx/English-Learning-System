<p align="center">
  <img src="docs/visuals/hero.svg" width="100%" alt="English Learning System：从真实目标出发，连接听、说、读、写与长期学习档案。">
</p>

<h1 align="center">English Learning System</h1>

<p align="center">
  <strong>从真实任务出发，让语言能力持续生长。</strong><br>
  From meaningful tasks to lasting language capability.
</p>

<p align="center">
  研究支持的教学设计 · 可追溯的能力证据 · 可接续的私人学习档案<br>
  Research-informed teaching · Traceable evidence · Portable learning continuity
</p>

<p align="center">
  <a href="#chinese"><strong>中文介绍</strong></a> &nbsp; · &nbsp;
  <a href="#english"><strong>English</strong></a> &nbsp; · &nbsp;
  <a href="#architecture"><strong>实现方式 / Architecture</strong></a> &nbsp; · &nbsp;
  <a href="#start"><strong>开始学习 / Get started</strong></a> &nbsp; · &nbsp;
  <a href="https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.06.4"><strong>正式版本 / Release</strong></a>
</p>

<p align="center"><sub>Teaching skill 1.4.1 &nbsp; / &nbsp; Deployment 2026.12.06.4 &nbsp; / &nbsp; Personal learning records stay separate</sub></p>

---

<a id="chinese"></a>

## 中文 / 把学习目标转化为一条可以执行、验证与接续的路径

**1.4.1 执行效率更新：**按当前任务加载资料，批量收答与语义审阅，程序自动准备词汇归档和同步队列；环境未变化时复用绑定的成功自测，仍核验实际文件。原题量、评分、教学与完整课程要求保持不变。公开基准区分字节、程序调用和平台额度，不声称已经证明整次 Gemini 额度减少 99%。见[效率实测与适用范围](docs/EFFICIENCY.md)。

**English Learning System 是一套面向 AI Agent 的个性化英语学习系统。** 它把需求分析、初始诊断、课程规划、听说读写训练、反馈、间隔复习与阶段验证连接起来，让 AI 能依据同一套教学协议持续组织学习。

项目由三部分共同构成：**可阅读的教学规范、可执行的程序工具，以及独立保存的个人学习档案。** 教学规范说明如何教、如何评；程序处理记录校验、指标计算、复习调度与报告生成；个人档案保存目标、原始表现和下一步。完整执行需要宿主具备相应工具与授权，具体条件见[跨 AI 使用](#portability)。

### 同一套方法，每个人自己的学习路径

使用同一正式版本的学习者，共享教学原则、测评蓝图、评分与证据规则，以及相应安装包中的实现代码。个性化发生在目标、材料和教学安排上。

| 共享的系统基础 | 随学习者调整的内容 |
| --- | --- |
| 从实际任务出发，明确成功标准 | 日常交流、学术学习、职业沟通等具体场景与目标 |
| 先诊断，再确定课程起点与阶段 | 已有能力、优先短板、阶段内容与单元数量 |
| 输入、输出、语言形式与流利度训练相结合 | 材料难度、练习比重、支架程度与每次学习时长 |
| 保留首答、提示、纠正和延迟表现 | 个人词汇、短语、重点句、易错点与复习安排 |
| 用独立表现、保持与迁移证据判断进展 | 每个人的目标达成情况与下一步任务 |

不同 AI 的语言生成与语义判断可能不同；同一套协议和代码提供共同的流程与计算规则，不承诺各平台产生完全相同的回答或学习结果。每位学习者建立自己的身份与私人档案，其他人不会继承仓库维护者的目标、答案或云盘权限。

### 教学设计：以真实运用为方向，以实际表现为依据

系统借鉴国际语言教育与学习科学中的成熟框架和研究成果，并将其落实为可执行的教学要求。[^cefr][^nation][^explicit][^retrieval][^spacing][^feedback][^scaffolding]

| 教育理念 | 在系统中的具体落实 |
| --- | --- |
| **CEFR 行动导向理念** | 把“提高英语”转为可观察的沟通任务，例如读懂安排、澄清条件、说明变化和完成回复；用描述语帮助明确情境、支持条件与成果。[^cefr] |
| **Nation 四类语言活动框架** | 在一个阶段内统筹意义导向输入、意义导向输出、语言形式学习和流利度发展；流利度练习使用相对熟悉的语言。[^nation] |
| **交际任务与显式教学相结合** | 围绕任务提供简短、必要的词汇、搭配、语法或发音说明，通过示例、引导练习和独立表达推进学习。[^explicit] |
| **主动提取** | 先尝试回忆或表达，再揭示提示与答案；区分“认得”“能够主动使用”和“接受帮助后完成”。[^retrieval] |
| **间隔练习与延迟验证** | 把复习分布在时间中，分别观察即时表现、延迟保持和新情境中的运用。[^spacing] |
| **纠错反馈与再次尝试** | 保留原始回答，提供自我修正机会，再用新的相近任务检查改善；根据准确性或流利度目标调整反馈时机。[^feedback] |
| **支架渐退与认知负荷管理** | 初期提供例子、关键词和句框，随表现改善逐步撤除帮助，使学习者承担更多独立理解与表达。[^scaffolding] |

四类活动的分配以课程整体为单位调整；每节课各占 25%、固定复习天数或某个通过比例，都不是普适的教育学常数。项目中的题量、门槛和调度间隔是明确、可版本化的设计规则。

**证据定位：研究支持具体方法，整套产品的学习效果仍需独立验证。** 本系统参考 CEFR 描述语开展教学诊断与目标验收，目前不提供 CEFR 认证，也不把内部测验百分比直接换算成 CEFR 等级，也不声称能够预测 IELTS 或 TOEFL 考试分数。AI 个人辅导亦不能替代行动导向学习中的全部真实社会互动。

[教学方法与研究边界](skills/learn-english-systematically/references/pedagogy.md) · [课程编排](skills/learn-english-systematically/references/curriculum.md) · [测评规则](skills/learn-english-systematically/references/assessment.md) · [记忆与反馈](skills/learn-english-systematically/references/memory-and-feedback.md)

### 从总体目标到每一节课

**正式开课前，先交付一份有终点、有目录、有课时预算的个人课程。** 教师把真实需求与初测证据对应到能力目标，再分解为阶段、单元、课次与活动。每个能力目标都有教学位置和验收路径，每节课都说明学什么、为什么学、交付什么作品，以及如何判断完成。课程设计参考 Cambridge Empower、British Council、Berlitz、EF 等机构公开的课程组织方式，结合前述学习科学原则形成原创内容；具体取舍与一手来源见[课程设计说明](docs/COURSE_DESIGN.md)。

| 学员看到的课程层次 | 保存与跟踪的内容 |
| --- | --- |
| **总目标与能力画像** | 真实任务、成功条件、起点证据、优先缺口与待测部分 |
| **阶段与单元** | 阶段成果、前置要求、固定课次目录与阶段验收节点 |
| **每一节课** | 具体情境、语言要点、材料、活动顺序、预期产出和完成条件 |
| **课时与执行进度** | 每课最低／常规／较保守分钟预算、实际投入、已完成与剩余课次、同口径进度比例 |
| **能力变化** | 独立表现、证据覆盖、延迟保持与迁移；与“上完多少课”分别计算 |

学员接受课程后，目录及摘要封存。新窗口、技能升级或交互方式改变，都从原课程和最近活动接续。教师可以在本课目标内调整解释和支架；改变正式目录时须展示差异、原因及预算影响，接受后另存版本，并保留旧目录与已经完成的记录。后续素材可以按封存规格制作，不能把“素材待制作”说成已经交付，也不能借此随意换课。

**文字、视频、语音围绕同一节课工作。** 视频教学把可播放素材、字幕、分段提问和后续表达任务组织在一起；观看后仍需实际作答与教师核对。语音按当前宿主的能力探测选择实时调用工具，或结束后把实际转写与音频证据交回可执行环境。两条路线共用课程、活动和档案编号，保留中断位置；只有转写时不据此补造听说成绩。播放器和语音桥接器记录学习过程，掌握判断仍走统一证据规则。

[完整课程设计](docs/COURSE_DESIGN.md) · [视频教学](skills/learn-english-systematically/references/multimodal.md) · [语音接续](skills/learn-english-systematically/references/voice-sessions.md)

### 学不会时改变教法，时间改变时重排未来

**课程有完整地图，也能对真实学习情况作出有依据的调整。** 学习者反馈“没理解”“跟不上”时，教师先辨明阻碍，记录实际表现，选择分段、示范、支架渐退或有限补强，并在后续任务中复查效果。学习者改为每次十五分钟时，系统重新分配未完成活动，保持逻辑课编号和有效断点；增加同目标教学时间使用独立预算，无须重建能力目标。

常规支持由教师推进。正式路线变更依据已接受的调整政策或明确新要求执行；超出累计新增时间上限、改变目标标准或出现期限取舍时，先呈现具体方案。旧目录、已学内容、首答、评分与实际投入保留。课堂完成、后续任务准备程度和独立延迟掌握分别计算，预测也不会把耗时当成已经学会。

实现由 `adaptive_learning.py`、课程运行时和原档案发布链路共同承担：保存触发、理由、授权、版本映射、未来课次和复查结果；报告并列展示原预算、当前预算、剩余工作与调整记录。每个预测绑定当时的进度，学习继续后明确提示刷新。形成性评价及有原则的课程调整参考 Cambridge、British Council 与 Council of Europe 的公开指导；研究出处和适用边界见[适应性教学设计](docs/ADAPTIVE_TEACHING.md)。

[教师执行手册](skills/learn-english-systematically/references/adaptive-teaching.md) · [虚构课次演示](docs/demos/adaptive-teaching.html) · [本版验收记录](docs/releases/2026.12.06.4.md)

### 学习中改变总目标或课程结构

学员可以随时提出新的现实用途、优先级或课程想法。教师先把讨论整理成可比较的方案，说明目标、验收条件、保留内容、新增缺口、剩余工作与时间冲突；讨论中的方案不会自动替换当前课程。已有明确的新要求可作为接受依据，无需为相同决定反复征求同意。

接受后，目标与课程成对建立新版本。原始目标、答案、分数、实际投入和课程历史继续保留；新报告说明哪些证据适用于新目标、哪些只支持部分要求、哪些需要补查。缩小目标范围不会删除旧成果，恢复旧方向也通过新版本引用历史，不回退档案指针。正在学习的半课按任务和活动的实际兼容性接续，不能把同一次完成重复计数。

只调整阶段或单元结构、能力与验收条件完全等价时，可经教师复核引用原正式终测判断结业；原卷和成绩仍归属于原目标，不复制成一次新考试。改变标准、技能模态或验收范围时不能借用旧结业资格，撤销或后续不合格证据也会使引用停止生效。既有初测不因改版自动重做，只补新目标真正缺少的证据。

[目标与课程协商研究](docs/GOAL_AND_CURRICULUM_CHANGES.md) · [教师操作规则](skills/learn-english-systematically/references/goal-management.md) · [虚构变更演示](docs/demos/goal-change.html)

### 学习如何形成闭环

<p align="center">
  <img src="docs/visuals/learning-loop.gif" width="100%" alt="学习闭环概念动效：目标、诊断、练习、复习和迁移依次连接。">
</p>

<p align="center"><sub>学习过程示意，不代表个人成绩或实时进度。Concept illustration, not learner data. <a href="docs/visuals/learning-loop-still.png">静态版本 / Still image</a></sub></p>

| 环节 | 系统组织的学习活动 | 留下的依据 |
| --- | --- | --- |
| **需求与诊断** | 确认使用场景、时间和音频条件，分块完成必要初测 | 目标意向、原始回答、作答条件与待补证据 |
| **目标与课程** | 诊断后对应能力目标，交付完整阶段、单元、课次与活动目录 | 接受后封存的课程、预算、材料规格与验收标准 |
| **学习与练习** | 从理解和示例进入引导练习，再逐步独立完成任务 | 首答、帮助程度、反馈、作品与学习材料 |
| **保持与迁移** | 主动回忆、间隔复练，并在新材料、新情境中验证 | 复习历史、延迟表现与迁移证据 |
| **阶段验证与接续** | 按已确定规则评估成果，记录下一步并保存 | 分项结果、学习断点和可恢复的档案 |

**教师负责推进，学习者保有选择权。** 每个测评小块结束后，AI 应核对已交作答与断点，说明安排并直接呈现下一项可进行的任务。仍有可完成的必需初测时，默认继续初测；音频不可用时先安排其他可进行的诊断。学习者可暂停、调整时间或主动提出专项问题，实际阻碍与返回断点须被记录。

### 让进展看得见，也说得清

个人 HTML 报告由已保存的学习档案生成，结合图表、表格、动态展示和可展开明细，解释“完成了什么、哪里已有证据、哪里还需要练习”。报告保留动效开关、减少动效偏好、无 JavaScript 静态阅读和打印样式；展示生成时的快照，需重新生成才反映新进展。

| 展示内容 | 所表达的含义 |
| --- | --- |
| **目标、课程与下一步** | 当前目标、完整目录、阶段与课次位置、课时预算及剩余活动 |
| **分项成绩与趋势** | 最近有效测评结果；趋势比较需要相应可比条件 |
| **掌握与证据覆盖** | 已有合格证据的能力要点，以及尚未验证的部分 |
| **个人学习资料** | 已记录的生词、短语、重点句、文章与易错点 |
| **档案与审查状态** | 保存、待同步及与当前检查点匹配的质量摘要 |

课程完成率、测验正确率、目标达成与长期保持分别呈现。未测能力保留未知状态；卡片展示实际记录，系统不为填满界面而编造学习内容。

[测评质量审查](skills/learn-english-systematically/references/assessment-quality.md)为结论增加可核对的依据：工具检查结构、蓝图覆盖、算术、原卷与检查点字节绑定及必要证据字段；审查者仍须实际阅读或听音，判断题意、替代答案和评分解释。听力与口语判断需要相应真实音频证据。审查结果另行保存，不改写已封存的试题、原始作答和历史分数。

---

<a id="english"></a>

## English / A coherent path from learning goals to demonstrated ability

**1.4.1 execution-efficiency update:** load materials for the current task, batch response recording and reviewed ratings, and prepare vocabulary archive transactions in code. Reuse a successful smoke-test receipt only while its verified runtime binding remains unchanged; check the actual files on every call. Item counts, scoring, feedback and full-course preparation requirements remain intact. The reproducible benchmark measures output bytes and CLI invocations; a 99% reduction in whole-session Gemini quota or model tokens has **not** been verified. See [efficiency measurements and scope](docs/EFFICIENCY.md).

**English Learning System is a personalized English learning system for AI agents.** It connects needs analysis, initial diagnosis, curriculum planning, language practice, feedback, review and progress assessment through a shared teaching protocol.

The implementation brings together **teaching specifications, executable tools and a separate private learning record**. The specifications define instruction and assessment. The tools validate records, calculate progress indicators, schedule reviews and generate reports. The private record preserves the learner's goals, original responses and next step. Full operation depends on the host's execution capabilities and the learner's permissions.

### A shared foundation, an individual curriculum

Learners using the same official release share its teaching principles, assessment blueprints, scoring and evidence rules, and the code included in their deployment package. Their goals, starting points, materials, practice priorities, level of support and review schedules remain individual.

A learner preparing for workplace communication and a learner preparing for everyday conversation therefore follow a common instructional framework while working on different tasks. Records belong to each learner. Sharing the system does not share another person's answers, credentials or cloud access.

Different AI models may generate different explanations and make different semantic judgments. Common specifications and code establish shared procedures and calculations; they do not guarantee identical AI outputs or learning outcomes across platforms.

### Teaching principles and their implementation

The system draws on established language-education frameworks and research on learning and memory. Each principle has a concrete instructional role.

| Foundation | What it means in practice |
| --- | --- |
| **The CEFR's action-oriented approach** | Define observable communication outcomes in meaningful situations, using descriptors to clarify context, support and expected performance. Individual AI practice covers only part of the framework's broader social and collaborative dimension. [^cefr] |
| **Nation's Four Strands** | Plan meaning-focused input, meaning-focused output, language-focused learning and fluency development across a course; use familiar language for fluency practice. [^nation] |
| **Communicative tasks with explicit instruction** | Connect meaningful tasks with focused explanations, examples, guided practice and increasingly independent production. Research on explicit instruction supports this component, rather than validating the entire curriculum. [^explicit] |
| **Retrieval practice** | Ask learners to recall or produce language before revealing help. Keep recognition, independent recall and supported performance distinct. Evidence from vocabulary learning does not establish an equivalent gain in every communicative skill. [^retrieval] |
| **Spaced practice** | Distribute review over time and observe delayed retention as well as immediate performance. Suitable spacing depends on the learning target and retention period. [^spacing] |
| **Corrective feedback** | Preserve the initial response, invite self-correction and check improvement through another task. Feedback timing and form depend on the activity and learner. [^feedback] |
| **Scaffold fading** | Offer models, cues and sentence frames when needed, then reduce support as the learner becomes more capable. [^scaffolding] |

These principles inform a practical sequence: establish needs and collect baseline evidence; define the formal goal and curriculum; teach through input, examples, practice and independent production; revisit learning through retrieval and spaced review; evaluate retention and transfer; save the next step for continuity.

**Research-informed methods and product-level validation are distinct.** The complete system has not yet undergone independent outcome validation. Course allocations, item counts, passing thresholds and review intervals are explicit design choices, not universal scientific constants. A prescribed 25% split in every lesson is not required.

**The tutor owns the default sequence; the learner retains agency.** After each assessment block, the AI should reconcile submitted responses and the saved breakpoint, explain the next step and present the next feasible task. Remaining feasible diagnostic components take priority over optional remediation. If audio is unavailable, proceed with other feasible components. Respect pauses, time limits and explicit learner requests, recording any obstruction and the point of return.

Assessment is criterion-based and references CEFR descriptors. It does not award CEFR certification, provide an externally calibrated proficiency conversion or claim to predict IELTS or TOEFL scores. Practice success, independent performance, delayed retention and transfer to unfamiliar situations remain separate evidence.

### A complete course before the first lesson

**A personal curriculum should make the destination, route and workload visible.** The tutor maps the learner's real tasks and baseline evidence to observable capabilities, then develops stages, units, lessons and ordered activities. Each lesson identifies its situation, language targets, materials, intended output, completion requirements and a time budget. Every capability has a place in instruction and a route to assessment. The [course-design guide](docs/COURSE_DESIGN.md) documents practical choices informed by public course structures from Cambridge Empower, the British Council, Berlitz and EF; these organizations do not endorse or validate this system.

Once accepted, the curriculum is stored with stable identifiers and a frozen definition. New chats, skill upgrades and changes of interaction mode resume that curriculum. Explanations and support can adapt within a lesson. Changes to the formal catalogue require a documented comparison, workload implications and acceptance of a new version; earlier versions and completed work remain available. Future materials may be produced against their frozen specifications, with preparation status stated explicitly.

Progress reporting separates completed and remaining lessons, planned workload, actual activity minutes and capability evidence. A completed lesson does not automatically establish mastery; delayed retention and transfer need their own evidence. Time estimates guide planning and are not a promise of a particular proficiency gain.

**Text, video and voice serve the same lesson.** Video activities combine playable material, captions, segment questions and subsequent language production. Voice uses verified host capabilities: tools run directly when available, or actual conversation evidence returns to an execution-capable environment for reconciliation. Both routes retain the same learner, curriculum, lesson, activity and archive bindings. Interruptions preserve the point of return. Transcripts alone cannot establish listening conditions or pronunciation performance. See [multimedia teaching](skills/learn-english-systematically/references/multimodal.md) and [voice continuity](skills/learn-english-systematically/references/voice-sessions.md).

### A learning record that can explain progress

The personal HTML dashboard combines charts, tables, motion and expandable details. It presents the current goal and next step, valid assessment results, evidence coverage, learning materials, and archive or review status. Course completion, test accuracy and goal attainment are shown separately. Unknown abilities remain unknown, and material cards reflect recorded learning content.

Reports support a motion toggle, reduced-motion preferences, static reading without JavaScript and print styles. Each report is a generated snapshot; it must be regenerated to show later changes.

### Adapt the route while preserving continuity

**An accepted curriculum provides a coherent route and a record of how that route evolves.** When a learner struggles, the tutor diagnoses the specific obstacle, selects a proportionate form of support and checks its effect through a subsequent task. A new time constraint repacks unfinished activities into manageable sessions while retaining lesson identities, completed evidence and the point of return. Additional teaching time can be budgeted under the same capability goal.

The implementation separates stable goals, versioned teaching plans and actual delivery sessions. Accepted adaptation policies bound the tutor's authority and cumulative additional workload; changes beyond those bounds require an explicit decision on concrete alternatives. Immutable adaptation records connect the observed difficulty, action, authorization and follow-up. Course completion, prerequisite readiness and independently demonstrated mastery remain separate.

The dashboard shows original and current budgets, remaining activities, session forecasts and a change history. A forecast becomes visibly outdated after new learning evidence; historical estimates never masquerade as a current promise. These choices draw on formative assessment and principled adaptation, with the professional guidance, research findings and engineering decisions distinguished in the [adaptive-teaching guide](docs/ADAPTIVE_TEACHING.md). The complete software has not undergone independent learning-outcome validation.

Assessment-quality tools check record structure, blueprint coverage, arithmetic, original-file hashes, checkpoint binding and required evidence fields. Reviewers must still examine the actual items, responses and, where relevant, audio. Software checks cannot establish semantic correctness, genuine independence or psychometric validity. Reviews are stored separately from original answers and historical scores.

### Renegotiate goals and curriculum structure

Learners can propose new purposes, priorities or course structures during study. A proposal explains the changed outcome, assessment conditions, reusable work, new gaps, remaining effort and any time conflict. Discussion alone does not activate it; an already explicit learner instruction can authorize the concrete change.

Acceptance creates a new goal and course version together. Original responses, scores, elapsed learning time and historical plans remain intact. Evidence is referenced according to its applicability, and partially completed lessons resume where their actual tasks remain compatible. Returning to an earlier direction creates a new revision rather than moving the archive backward.

For a structure-only revision with equivalent capabilities and assessment conditions, a reviewed reference can support graduation from the original final assessment. It does not create a new score or examination. Changed standards or modalities require new applicability decisions; later failure or withdrawal can invalidate an existing reference. Earlier baseline work is retained, with targeted checks for genuinely missing evidence. See the [research and design](docs/GOAL_AND_CURRICULUM_CHANGES.md) and [operating guide](skills/learn-english-systematically/references/goal-management.md).

### Continuity across sessions

Teaching resources and learner records have separate lifecycles. A new session reads the learner's archive entry point, current checkpoint, unmerged events and applicable quality reviews before resuming. Changing AI hosts requires access to those resources and a check of the new host's capabilities.

The repository supplies recovery and synchronization components; installation alone does not grant cloud permissions or create a working backup. Successful saving requires verification of the written record or a matching synchronization receipt. The architecture and deployment options below make these responsibilities explicit.

---

<a id="architecture"></a>

## 实现方式 / How the system works

完整执行模式由 AI 教学协调、Python 工具与已授权的私人档案共同工作。纯对话模式使用教学资料，程序执行和自动存档能力须另行确认。

In full execution mode, the AI tutor coordinates instruction, Python tools process structured records, and authorized storage preserves continuity. A text-only deployment uses the teaching materials; execution and automatic saving require additional capabilities.

```mermaid
flowchart TB
  P["教学协议 / Teaching protocol"] --> A["AI 教学协调 / AI tutor"]
  G["个人目标与表现 / Goals and performance"] --> A
  A <--> T["Python 工具 / Executable tools"]
  A <-->|"授权读写 / Authorized access"| D["私人档案 / Private archive"]
  T --> R["指标与报告 / Metrics and reports"]
  R --> A
```

| 组成 / Component | 实现职责 / Responsibility |
| --- | --- |
| [教学入口与规范 / Teaching specifications](skills/learn-english-systematically/SKILL.md) | Markdown 教学协议、JSON 测评蓝图与示例，定义教学和评估要求。 / Markdown protocols and JSON blueprints define instruction and assessment. |
| [学习引擎 / Learning engine](skills/learn-english-systematically/scripts/learning_engine.py) | 校验结构、计算分项指标，并调用报告渲染。 / Validate learner data, calculate indicators and invoke report rendering. |
| [课程执行 / Curriculum runtime](skills/learn-english-systematically/scripts/curriculum_runtime.py) | 校验封存目录、课时与依赖，依据活动证据计算课次进度和接续位置。 / Validate the frozen catalogue, workload and prerequisites; derive lesson progress and continuation from recorded activities. |
| [视频教学 / Lesson media](skills/learn-english-systematically/scripts/lesson_media.py) | 校验视频课规格，生成带分段任务与作答记录的教学播放器。 / Validate video-lesson specifications and generate a player with segment tasks and response capture. |
| [语音桥接 / Voice bridge](skills/learn-english-systematically/scripts/voice_bridge.py) | 根据宿主探测选择执行路线，把实际语音活动转为同一档案的追加事件。 / Route by verified host capabilities and reconcile actual voice activity into the shared archive. |
| [复习调度 / Review scheduler](skills/learn-english-systematically/scripts/review_scheduler.py) | 根据已有尝试记录与显式规则安排复习。 / Schedule review from recorded attempts and explicit rules. |
| [教学调整 / Adaptive teaching](skills/learn-english-systematically/scripts/adaptive_learning.py) | 将有证据的教学决定、授权内的未来修订、短会话排程和效果复查转为可恢复事件。 / Turn evidence-led decisions, authorized future revisions, session forecasts and follow-up into recoverable events. |
| [档案工具 / Archive tools](skills/learn-english-systematically/scripts/learning_archive.py) | 检查事件和检查点，支持现有协议内的恢复与无冲突追加。 / Validate events and checkpoints; support recovery and conflict-free appends within the supported protocol. |
| [质量审查 / Assessment quality](skills/learn-english-systematically/scripts/assessment_quality.py) | 检查原卷、记录与审查证据的结构和绑定关系。 / Check the structure and binding of forms, records and review evidence. |
| [可视化 / Dashboard](skills/learn-english-systematically/scripts/learning_dashboard.py) | 从结构化档案生成可离线阅读的 HTML 报告。 / Generate an offline-readable HTML report from structured records. |
| [部署与运行 / Deployment and runtime](tools/gemini_runtime.py) | 每次核对固定版本、文件与运行环境；自检成功回执仅在绑定不变时复用。 / Verify release files and the runtime environment on every call; reuse a successful smoke-test receipt only for the unchanged binding. |

### 存档与同步 / Persistence and synchronization

学习记录采用独立学员身份、追加事件、版本化检查点与可恢复的 `manifest.json` 指针。更新技能和迁移档案分别验证；已封存目标、试卷、原始作答、评分规则和学习断点继续保留。多个 AI 接续时采用单写者更新方式。

Learner identity, append-only events, versioned checkpoints and a recoverable `manifest.json` pointer support continuity. Skill upgrades and record migrations are verified separately. Frozen goals, forms, original responses, scoring rules and breakpoints are preserved, with a single writer coordinating updates.

可按宿主能力选择[私有 Apps Script 队列同步器](tools/apps-script-sync/README.md)或[Drive API / MCP 适配器](tools/drive-mcp-adapter/README.md)。队列方案由宿主提交增量、同步器发布到原档案并生成回执；它是异步流程，收到匹配的成功回执前仍应报告待同步。直接接口须实际验证内容读写能力。两条路径均需学习者自己的授权与配置，公开仓库不携带私人连接。

Depending on host capabilities, use the private Apps Script queue or the Drive API / MCP adapter linked above. Queue submissions are asynchronous and remain pending until a matching success receipt is verified. Direct integrations require actual content-read/write checks. Both paths require the learner's own authorization and configuration.

[档案交接 / Handoff](skills/learn-english-systematically/references/cloud-handoff.md) · [数据约定 / Data contract](skills/learn-english-systematically/references/data-contract.md)

<a id="portability"></a>

## 跨 AI 使用 / Portability and capability boundaries

正式教学源包含 **56 个文件**。Gemini 的两种部署包来自同一份教学源，功能取决于包内容和宿主实际能力。

The canonical teaching source contains **56 files**. Gemini's two deployment packages derive from that source, with capabilities determined by their contents and the host environment.

| 部署方式 / Deployment | 包含内容与条件 / Contents and requirements |
| --- | --- |
| **Gemini Full · 62 files** | 完整教学资源、课程／视频／语音工具与运行适配。程序功能须在支持执行的 Task 中运行，并另行核验音频与档案权限。 / Full teaching resources, curriculum, video and voice tools, and runtime support; requires an execution-capable Task and separate checks for audio and archive access. |
| **Gemini Chat · 34 files** | 教学、课程、视频、语音与审查资料，不含 Python 执行脚本。适用于对话引导与资料阅读，不能据此声称已完成程序校验或自动同步。 / Teaching, curriculum, multimedia and review materials without Python scripts; supports conversational guidance and reading, without implying executable validation or automatic synchronization. |
| **CLI / Agent installation** | 安装器提供 Codex、Antigravity、Gemini CLI、Claude Code 的部署路径，安装后运行 `verify` 与 `selftest`；适配路径不等于每个平台、账号均已实测。 / Installer targets are available for these agents; verify the actual installation and environment. |
| **ChatGPT、豆包及其他 AI / Other hosts** | 按宿主实际开放的技能或附件入口使用；逐项核验读取、执行、音频和存档能力。 / Use the skill or attachment mechanisms actually available, then verify reading, execution, audio and persistence capabilities. |

完整性检查用于发现缺失、意外改动与版本不匹配，不能替代可信来源或宿主验收。当前 Gemini Full 支持 **21 个工具入口**。每次 `prepare` 与 `run` 核验原包、实际执行文件、解释器与时区；**17 项离线自检**首次执行，后续仅在完整绑定一致且成功回执有效时复用，并明确标为 `cached`。绑定变化、回执缺失或失败时重新执行；`--refresh-selftests` 可强制重跑。默认输出紧凑摘要，`--details` 显示完整回执。专项回归、真实麦克风、视频播放及云端保存分别验收。具体安装、打包和已验收范围见[部署说明](docs/BOOTSTRAP.md)、[跨 AI 指南](docs/USE_WITH_AI.md)与[本版发布记录](docs/releases/2026.12.06.4.md)。

Integrity checks detect missing, changed or mismatched resources; they do not replace a trusted source or host verification. Full exposes **21 tool entry points**. Every `prepare` and `run` verifies the original package, executed files, interpreter and time-zone data. The **17 offline smoke checks** run initially; a valid successful receipt may then be reused for the same complete binding, explicitly marked `cached`. Changes, missing receipts or failures require fresh checks; `--refresh-selftests` forces them. The default is a compact summary, with `--details` for the complete receipt. Real microphone interaction, media playback and cloud persistence each require their own acceptance evidence, recorded separately from local software checks.

GitHub 发布不会自动更新已导入其他平台的技能。分享时使用[固定正式版本](https://github.com/justintanghx/English-Learning-System/releases/tag/v2026.12.06.4)，只分享教学资源；个人进展和权限另行管理。所选 AI 与云服务的账号条件、额度和费用由各自平台决定。

A GitHub release does not automatically update skills already imported into another platform. Share a fixed official release and keep learner records and permissions separate. Account availability, quotas and any charges depend on the chosen AI and storage providers.

---

<a id="start"></a>

## 开始学习 / Get started

正式技能名为 **`learn-english-systematically`**，安装组合为 **`english`**。先按[安装与更新说明](docs/BOOTSTRAP.md)选择适合宿主的方式，再让 AI 读取自己的私人档案；首次学习则建立新档案。

The skill is **`learn-english-systematically`**, with the **`english`** installation profile. Follow the installation guide, then provide authorized access to your existing private record or establish a new one.

| 情况 / Situation | 可以直接对 AI 说 / Suggested prompt |
| --- | --- |
| **第一次开始 / First session** | 我的目标是在生活和工作中自然沟通。请确认时间和语音条件，分块进行初测，每次等我回答。 / My goal is to communicate confidently in everyday life and at work. Confirm my availability and audio setup, then guide me through the baseline in small blocks, waiting for each response. |
| **继续学习 / Resume** | 读取我的最新档案、未合并记录和适用审查，核对上次断点，然后带我完成下一项任务。 / Read my latest record, unmerged events and applicable reviews; verify the breakpoint and guide me into the next task. |
| **更换 AI / Change host** | 用同一份私人档案恢复目标和进展，先检查本平台能力，再从已保存断点继续。 / Restore my goals and progress from the same private archive, check this host's capabilities and resume from the saved breakpoint. |

<details>
<summary><strong>让 AI 完成安装 / Ask your AI to install</strong></summary>

> 请从 `justintanghx/English-Learning-System` 的固定正式版本读取部署说明，确认当前平台支持的安装与执行方式。支持安装器时，按当前用户范围安装 `english` 组合，执行 `verify` 和 `selftest` 并报告实际结果；其他平台按其技能或教学资料入口使用。如果已有档案，读取最新 manifest、检查点、未合并事件和适用质量审查，核对学员身份后续学。首次学习则确认目标并建立独立私人档案。

> Read the deployment guide from a fixed official release of `justintanghx/English-Learning-System`. Check this host's capabilities. Where supported, install the `english` profile for the current user, run `verify` and `selftest`, and report the actual results. Otherwise use the host's skill or teaching-material entry point. For an existing learner, verify identity and read the manifest, checkpoint, unmerged events and applicable reviews before resuming. For a new learner, establish goals and a separate private archive.

Gemini 网页端按[专用说明](docs/BOOTSTRAP.md#gemini-apps)选择 Full 或 Chat，更新后核对实际入口与资源。上传全仓 ZIP 不等于原生安装。

For Gemini web, follow the dedicated guide for Full or Chat and verify the installed entry point and resources. Uploading the entire repository ZIP does not itself establish a native skill installation.

</details>

<details>
<summary><strong>手动安装与校验 / Manual installation</strong></summary>

克隆本仓，或下载并解压[固定版本](https://github.com/justintanghx/English-Learning-System/releases)。建议 Python 3.12；Windows 或缺少 IANA 时区数据的环境需安装 `tzdata`。以下以 Antigravity 当前用户范围为例，在仓库根目录执行：

Clone the repository or extract a fixed release. Python 3.12 is recommended; install `tzdata` on Windows or where IANA time-zone data is unavailable. From the repository root, this example installs for the current Antigravity user:

```powershell
python tools/skillhub.py install --agent antigravity --profile english --apply
python tools/skillhub.py verify --agent antigravity --profile english
python tools/skillhub.py selftest --agent antigravity --profile english
```

仅为一个项目部署时，在三条命令中都加 `--project "E:\Learning\English"`，并替换为自己的目录。其他宿主参数见[部署说明](docs/BOOTSTRAP.md)。

For a project-specific installation, add `--project "E:\Learning\English"` to all three commands, replacing the path with your own. See the deployment guide for other targets.

</details>

<details>
<summary><strong>导出教学包 / Export a portable teaching pack</strong></summary>

在仓库根目录执行；目标须为尚未创建的目录。Run from the repository root; the destination must not already exist.

```text
python skills/learn-english-systematically/scripts/export_handoff.py "../English-Teaching-Pack"
```

新学习者只接收教学包。自己换 AI 时，另行提供或授权读取私人档案。教学包不自动包含个人进展，也不传递云盘权限。详见[可携带教学包](docs/USE_WITH_AI.md#portable-pack)。

Share only the teaching pack with a new learner. To continue your own learning elsewhere, separately supply or authorize access to your private archive. The pack does not automatically contain progress or transfer cloud permissions.

</details>

<a id="versions"></a>

## 版本与验证 / Versions and verification

| 版本对象 / Layer | 当前版本 / Version | 范围 / Scope |
| --- | --- | --- |
| 仓库与 Gemini 部署 / Deployment | **2026.12.06.4** | Full 62 files · Chat 34 files |
| 英语教学技能 / Teaching skill | **1.4.1** | 56 canonical source files |
| 教学协议 / Teaching protocol | **1.0.1** | 教学与证据规则 / Instruction and evidence rules |
| 测评蓝图 / Assessment blueprint | **1.0.0** | 测评结构 / Assessment structure |
| 档案结构 / Learner schema | **1.0** | 独立的私人学习记录 / Separate private learner records |

本版减少重复资料加载、逐题程序事务、冗长回执及未变化环境的重复自检，增加批量作答／评分、当前任务索引和词汇归档准备工具。四组固定虚构夹具的程序标准输出字节减少 **44.96%–46.93%**，完整会话与评分报告逐字段相同；这是本地工程结果，不代表整次模型 token 或 Gemini 额度同幅下降，**99% 目标尚未验证**。详见[效率实测](docs/EFFICIENCY.md)及[本版发布记录](docs/releases/2026.12.06.4.md)。

This release reduces repeated loading, per-answer program transactions, verbose receipts and repeated smoke tests in an unchanged environment. It adds batch response and rating APIs, a current-task index and vocabulary archive preparation. Across four fixed fictional fixtures, CLI standard-output bytes decrease by **44.96%–46.93%**, with fieldwise-identical complete sessions and scoring reports. This is a local engineering result, not a measured reduction in whole-session model tokens or Gemini quota; the **99% target remains unverified**. The release record distinguishes local verification from GitHub CI and host installation status.

[1.4.0 / 2026.12.06.3](docs/releases/2026.12.06.3.md) 已提供目标任务、实际成绩与证据覆盖、完整课程、先教后练、词汇数量测量和带声音的课件；本版保留这些功能及动态调课、目标协商、原始回答、评分复核与半课断点。详见[目标课程与教学平台](docs/TEACHING_PLATFORM.md)、[词汇测量](docs/VOCABULARY_MEASUREMENT.md)及[外部引擎](docs/EXTERNAL_ENGINES.md)。软件运行验收不等同于标准化测量认证或长期教学效果验证。

The target assessments, evidence-linked curricula, teaching before practice, vocabulary estimates and voiced media introduced in 1.4.0 remain available, together with adaptive teaching, goal revision, immutable answers, reviewed grade corrections and partial-lesson continuity. Software verification does not establish standardized measurement validity or long-term educational outcomes.

[2026.12.05.5 的教师接续验收](docs/releases/2026.12.05.5.md)及 [2026.12.05.4](docs/releases/2026.12.05.4.md) 的 216 项本地测试与 Gemini 账号验收保留为历史证据；其他账号仍须独立配置与核验。软件验证与教育效果验证分别看待。

Tutor-continuation checks from 2026.12.05.5 and the 216 local tests and Gemini account checks from 2026.12.05.4 remain historical evidence. Other accounts require their own configuration and verification. Software checks and educational outcome validation are separate.

[当前发布记录 / Release record](docs/releases/2026.12.06.4.md) · [历史完整同步验收 / Sync validation](docs/releases/2026.12.05.3.md) · [历史报告更新 / Report update](docs/releases/2026.12.05.2.md) · [自动验证 / CI](https://github.com/justintanghx/English-Learning-System/actions/workflows/validate.yml) · [更新与回滚 / Update and rollback](docs/BOOTSTRAP.md)

<a id="research"></a>

## 教学依据 / Selected educational foundations

以下来源支持相应框架或方法；应用到本项目的具体设计仍需根据学习记录与研究持续检验。

These sources support the relevant frameworks or methods. Their application in this system remains subject to ongoing evaluation.

[^cefr]: Council of Europe. [The action-oriented approach](https://www.coe.int/en/web/common-european-framework-reference-languages/the-action-oriented-approach). Official CEFR guidance on meaningful scenarios, learner agency and communicative activity.

[^nation]: Nation, P. (2007). [The Four Strands](https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/paul-nations-publications/publications/documents/2007-Four-strands.pdf). *Innovation in Language Learning and Teaching, 1*(1), 2–13. [DOI: 10.2167/illt039.0](https://doi.org/10.2167/illt039.0).

[^explicit]: Spada, N., & Tomita, Y. (2010). [Interactions Between Type of Instruction and Type of Language Feature: A Meta-Analysis](https://doi.org/10.1111/j.1467-9922.2010.00562.x). *Language Learning, 60*(2), 263–308.

[^retrieval]: Karpicke, J. D., & Roediger, H. L., III. (2008). [The Critical Importance of Retrieval for Learning](https://doi.org/10.1126/science.1152408). *Science, 319*(5865), 966–968.

[^spacing]: Kim, S. K., & Webb, S. (2022). [The Effects of Spaced Practice on Second Language Learning: A Meta-Analysis](https://doi.org/10.1111/lang.12479). *Language Learning, 72*(1), 269–319.

[^feedback]: Lyster, R., & Saito, K. (2010). [Oral Feedback in Classroom SLA: A Meta-Analysis](https://doi.org/10.1017/S0272263109990520). *Studies in Second Language Acquisition, 32*(2), 265–302.

[^scaffolding]: Sweller, J., van Merriënboer, J. J. G., & Paas, F. (2019). [Cognitive Architecture and Instructional Design: 20 Years Later](https://doi.org/10.1007/s10648-019-09465-5). *Educational Psychology Review, 31*, 261–292.

---

**专注英语，依据实际需要维护。** 本仓收录英语教学技能、资源与工具。个人目标、答案、成绩、录音、审查证据与凭据保存在学习者独立授权的位置。

**Focused on English, maintained around real learning needs.** This repository contains teaching skills, resources and tools. Personal goals, answers, scores, recordings, review evidence and credentials remain in each learner's separately authorized storage.

<p align="center"><sub><a href="catalog.json">技能目录 / Catalog</a> &nbsp; · &nbsp; <a href="docs/USE_WITH_AI.md">分享与使用 / Sharing guide</a> &nbsp; · &nbsp; <a href="docs/UPGRADE_ASSESSMENT.md">历史升级评估 / Upgrade history</a></sub></p>

# 从目标与成绩到可执行教学

## 目录

1. 一份目标怎样生成一份不同的课程
2. 测评、报告、教学与考试的入口
3. 全课程各节点的最低内容
4. 课堂运行、反馈与暂停
5. 程序入口与资料格式
6. 多人、多目标与改版
7. 教育依据与工程边界

## 1. 一份目标怎样生成一份不同的课程

先把用户希望做成的事写成可观察的结果，并固定任务条件、成功标准与权重。使用[目标测评](goal-assessment.md)产生有证据的成绩和逐目标差距，再设计课程。**不能先生成一套通用课名，再把用户职业或兴趣替换进去。**

对每个结果，写清以下关系：

> 用户用途 → 目标任务与条件 → 实际首答及成绩 → 具体困难或证据缺口 → 要教的语言与策略 → 教学活动、示范和练习 → 反馈、修正 → 新情境检查。

一个低分本身不能决定教什么。阅读答错时间，可能是词义、时间关系、找信息方法或题面本身的问题。课程依据须引用原作，并把尚不确定之处写出来。已测成绩与目标覆盖同时显示；缺一个领域不阻止报告已测部分，也不把未测自动当作不会。

按用途决定课程内容与活动比例。例如，酒店短住沟通重在听懂简短安排、提出需求和修复误解；短工作邮件重在读清事实、写出准确承诺；学术写作模块重在论证关系、例子与限定语。其他目标使用同一设计步骤，可有不同的技能组合、材料、节点、评分标准、时长和验收方式。示例不是固定必修目录。

将能力目标与教学工作量分别管理。相同目标可以增加适当补强；缩短单次会话可拆分同一课。改变最终能力、标准、权重或范围时，使用[目标与课程协商](goal-management.md)创建新版本并复核证据适用性。保留旧成绩与完成记录，不要求重复做已经有效完成的初测。

## 2. 测评、报告、教学与考试的入口

| 模式 | 学习者首先收到什么 | 后续动作 |
|---|---|---|
| 已明确说明的初测、节点测或考试 | 目的、作答方式、条件与当前题目；只示范作答格式 | 独立首答、评分与报告；随后解释或教学 |
| 测评完成或暂时无法继续测量 | 已测成绩、对应目标的差距、强项、缺项、具体补足路线 | 解释课程依据，然后进入正式教学 |
| 新授课 | 本课用途、可理解材料、必要词语、明确讲解、完整示范 | 有提示练习 → 具体反馈和修正 → 减少帮助后的新情境使用 |
| 已学内容复习 | 说明正在复习什么；使用已有教学记录 | 可以先提取，随后针对实际问题讲解 |
| 用户明确只要讲解 | 完整回答当前问题并换一种方法解释 | 保存断点，不立即追加新题 |

**本系统对新内容采用先教后练的明确产品规则。** 不以“诊断一下”作为每节新课先出题的常规理由，不把课程改成连续考试。已经约定的独立测评仍需要先保留首答，避免先教出本题答案后又声称测到了独立起点。练习是教学的一部分；先讲过不等于学员已会，教师还须通过引导练习和具体反馈继续教。

## 3. 全课程各节点的最低内容

课程对象 `english-teaching-course/1` 绑定目标测评计划的 ID 与完整定义指纹，至少包括：

- 目标结果清单与其技能领域；不能省略已承诺的结果。
- `learning_needs`：每项实际困难或证据缺口、依据原作、教学重点；区分 `gap`、`unmeasured`、`ready`。
- 有限节点 `nodes`：教学、练习、复习、证据补足或验收；写清目标、前置节点、材料规格和输出。
- 六项时间预算：教学、引导练习、独立练习、反馈、复习、测评。测评须容纳完整的实际作答时间。
- 每个结果都有教学或有证据的免修安排，以及独立检查路径。目录有名字而没有语言内容、材料规格和输出，不算完成教案。
- 实际接受课程的依据；讨论中的方案保持 `draft`，不能补造接受时间。

课程还必须保存 `assessment_basis`。它包含实际设计时的报告快照、报告指纹，以及目标测评计划、原始作答、评分复核、原正式测评和诊断块五个来源数组的当时完整前缀（数量、记录 ID、原字节内容的规范 JSON 指纹）。因此，课程不能只凭自己写的“已会”或一份改造过的报告绕过真实低分。

创建时用 `make_assessment_basis(state, goal_id, captured_at)` 从当时全部可用原始记录生成依据；新课程入档必须通过 `resolve_course_basis(course, state, require_current=True)`。查验历史课程用默认 `require_current=False`：逐条核对保留的来源前缀，再重算历史报告。后追加的旧日期作答或评分复核不会改写当初课程依据。它们会产生 `new_evidence_available`，交由教师复核是否保留或修订后续课程，而不是把历史课程判成损坏。课程保持或修订决定用平台的 `course_evidence_review` 事件记录具体理由、当前报告指纹和下一步。

所有教学、练习和复习节点必须有 `english-teaching-lesson/1` 课包，包含真实输入、词语的当前义项与用法、教师讲解、完整示范与推导、有支持练习、独立迁移、每项可接受答案、理由、修正任务和下次复习点。设计草稿可以暂列材料规格，但正式全课程就绪检查会继续自动生产缺失的后续课；不能把“围绕本课主题提供材料”当作已经备好课。

`media` 引用真实音频或视频时注明来源、许可、时长、文本/字幕和用途。本地素材用原字节 SHA-256 绑定，导出时检查文件与大小；链接素材不自动等于已播放。声音实际可听到后再开展相应活动。文本、浏览器点了播放或视频看完，都不能单独证明听说能力。

## 4. 课堂运行、反馈与暂停

程序记录 `orientation`、`input`、`language`、`explanation`、`model` 五个教学部分是否已交付。它们齐备后才可开始当前新内容练习；这表示教学交付，不表示学员理解。

保留每一项首答，随后提供具体反馈：实际观察、一个可接受完整回答、理由、下一步修正。错误或仍需复核的回答不能只记一个分数后跳到下一组题。需要修正时，先解释，再留修正机会，再检查修正版；重复原答案属于有支持训练。教师可依据具体困难另开补教课包，不能把重做直接升级为正式掌握。

事件顺序示例：

```text
delivered（各教学部分）
show_practice → response → feedback
需要补强：repair → feedback
已具备继续条件：下一项 practice
```

`explanation_only` 保存学员“先讲清楚”的原话并暂停新题；`resume_practice` 记录后来恢复练习的明确请求。会话记录绑定原课包指纹，修改材料时保留旧包并明确迁移断点；不能在同一个会话下悄悄替换内容。

改目标后，若实际教学内容、活动、答案、反馈和媒体完全相同，教师可用 `carry_session` 复核并承接半课。它仅忽略课程、目标、课次、节点和目标条目 ID 的绑定变化，保留原事件及原发生时间，记录源课包、源会话指纹和明确的相容性审查。讲解或活动内容有变化时拒绝整课承接，改为逐活动复核；承接的是学习断点，不是把旧目标成绩或掌握状态复制到新目标。

所有活动完成仅表示本次教学流程完成。模块成绩、当前准备程度、稳固掌握、课程完成和正式结业由各自的证据规则判断，不能由“已展示示范”或“点过下一页”推定。

## 5. 程序入口与资料格式

以下命令不修改输入档案；写命令只创建新输出，不覆盖现有文件。先构造与目标相符的具体内容，再校验；工具不会凭一个总分自动编造教学材料。

```bash
python3 scripts/teaching_design.py basis --state SOURCE_STATE.json --goal-id GOAL --captured-at ACTUAL_ISO_TIME --out BASIS.json
python3 scripts/teaching_design.py validate-course COURSE.json --plan PLAN.json --report REPORT.json
python3 scripts/teaching_design.py course-summary COURSE.json --plan PLAN.json --report REPORT.json
python3 scripts/teaching_design.py validate-lesson LESSON.json
python3 scripts/teaching_design.py start LESSON.json --learner-id LEARNER --out SESSION_1.json
python3 scripts/teaching_design.py advance LESSON.json SESSION_1.json EVENT.json --out SESSION_2.json
python3 scripts/teaching_design.py status LESSON.json SESSION_2.json
python3 scripts/teaching_design.py carry OLD_LESSON.json NEW_LESSON.json SESSION_2.json COMPATIBILITY_REVIEW.json --out CONTINUED_SESSION.json
python3 scripts/teaching_design.py render LESSON.json --learner-id LEARNER --media-root MEDIA_DIRECTORY --out LESSON.html
```

Python API：`make_assessment_basis`、`resolve_course_basis`、`validate_course`、`course_summary`、`validate_lesson`、`start_session`、`apply_event`、`session_status`、`teaching_content_digest`、`carry_session`、`render_lesson`。课程结构校验会对照冻结报告检查需求；可选 `--plan` / `--report` 进一步核对提供的目标和报告。原始来源的真实性还须通过 `resolve_course_basis` 或主平台的档案校验，不能把只验证 JSON 的结果当作完整发布验收。

HTML 是可离线使用的教与练课件：先显示讲解与完整示范；点击后进入练习；先保留原答，再显示精讲和修正区。它不自动评阅开放回答。用户请求继续解释时暂停新题，疑问和修正版供教师核对。

带 `--learner-id` 的 HTML 按“学习者 ID + 课包指纹”保存本机草稿；匿名导出只保留当前页面状态，防止共用课件自动显示另一位学员的旧答案。分享个人课件前应考虑它包含的身份标识与素材。学习草稿不会自行上传或改写正式测评记录；导出后使用既有档案归档链路核对、保存。

`assets/teaching-scenarios.example.json` 提供酒店、办公室读写、学术写作三个完整虚构例子。每例包含目标计划、题目规格、虚构作答、可复算报告、课程和第一课。提取方法：

```bash
python3 scripts/teaching_design.py example travel --kind course --out TRAVEL_COURSE.json
python3 scripts/teaching_design.py example travel --kind lesson --out TRAVEL_LESSON.json
```

`--kind` 还支持 `assessment_plan`、`assessment_form`、`assessment_attempt`、`assessment_report`。这些是示例资料，不能作为真实学习者的成绩、档案、已接受课程或未见试卷直接使用。

### 首次课程接入正式进度

`course_enrollment.py` 将已接受的教学课程编译为原系统的不可变 `goal_versions` 与 `curriculum_plans`，同时保存教学课程、课包和节点映射。它按节点生成有限单元、活动、前置准备程度和预算。底层编译器仍可读取旧版远期 `planned` 合同；正式自动教学入口在编译前必须让所有课包、检查卷和必需媒体完整就绪。初始建档后，暂停、实际投入、课程进度、动态安排以及目标改版使用原有机制。已有目标的完整课程修订由 `bind_existing_course` 自动编译并保留已开始的原生学习活动，不要求学员手工编写迁移映射。

教师提供 `goal`、`assessment_plan`、`course`、`lessons`、`curriculum_id`、实际 `acceptance_ref` / `accepted_at` / `frozen_at` / `occurred_at`，以及操作 `id`。原作尚未入档时可在 `assessment_attempts` 中一并提交。目标必须明确声明能力条目、标准、权重、技能比例、所需测评领域、补强上限与 `assessment_mode: goal_referenced_v1`，编译器不会根据课名或分数猜出这些标准。可选 `stage_groups` 明确各阶段覆盖的节点。

目标条目与测评结果逐项对应；客观题必须声明真实题数与 `scoring_unit: items`，不能把十分制量表的“六分”假装成“十题答对六题”。表现任务须有明确评分维度和门槛。首轮目标计划可能先于正式课程建档，保留其原字节；后续终测须按目标测评协议明确绑定正式目标定义。

```bash
python3 scripts/course_enrollment.py enroll --state STATE.json --spec ENROLLMENT_SPEC.json --base-sha256 EXACT_CHECKPOINT_HASH --out ENROLLMENT_EVENT.json
python3 scripts/course_enrollment.py review-node --state STATE.json --spec NODE_REVIEW.json --base-sha256 EXACT_CHECKPOINT_HASH --out NODE_REVIEW_EVENT.json
```

两个命令都输出标准 `checkpoint_delta`，经现有档案链路提交，不直接覆盖原档案。已有正式目标不能重新走首次 enrollment；改目标、标准或课程范围使用 `goal_management.py`。

节点复核须提供实际课堂快照或对应测评、逐活动证据、教师完成判断、真实用时和唯一时间依据。它分别写入活动完成、`ready` / `needs_support` / `deferred` 准备程度与后续动作。课堂参与完成但独立输出仍有困难时，可记录 `needs_support` 并补教；依赖它的后续活动暂缓，其他分支可以继续。不会由计划分钟数生成实际投入，也不会由课堂完成自动生成成绩或能力掌握。

`assets/teaching-enrollment.example.json` 另提供三份**可直接编译的虚构建档合同**，含明确能力标准、真实结构的题面与规范指纹、虚构作答、课程、首课和接受记录。它与前面的简单教学演示使用独立的评分合同，不能混用分数。以下命令创建新的独立演练目录：

```bash
python3 scripts/course_enrollment.py example office --out-dir FICTIONAL_ENROLLMENT_DEMO
```

目录包含 `checkpoint.initial.json`、`enrollment.spec.json`、`assessment.forms.json` 和已验证的 `enrollment.event.json`；返回值同时给出源检查点的实际 SHA-256。事件尚未提交任何档案。`travel`、`academic` 同样可运行。真实新目标应按同一字段合同重新设计任务、材料、比例、节点和预算，并使用实际证据及接受记录；这些示例不是只能三选一的课程模板。

### 全课程自动生产与连续授课

正式教师入口为 `teaching_orchestrator.py`，详见[全流程教学调度](teaching-orchestration.md)。它按实际目标、报告与课程生成逐节点工作单，消费宿主 AI 的实际结果，再形成原档案链可恢复的增量；工作单不能当成完成结果。教师持续完成可执行工作，不等学员逐次要求生成后续课。

每个教学、练习和复习节点均须有完整课包；每个测评节点须有实际新材料、题面、答案、等级描述量表和施测条件。需要听音的正式检查绑定真实音频，并向学员隐藏私用转写与答案。批量媒体生产使用 `course_media.py`，完整课包演练位于 `assets/teaching-lifecycle.example.json`。已有早期 `teaching-scenarios` 和 `teaching-enrollment` 首课样例只保留作兼容性演示，不代表整套课程已经备齐。

完整备课通过内容审查、课程对应关系校验和实际媒体校验，再进入接受与原子建档。接受后课末自动复核实际课堂快照，分别记录活动完成与继续学习的准备程度，再续下一节点；遇到困难调用补教与版本修订，遇到目标变化重新生产受影响材料。任何环节都保留真实原答，不能生成学员作答、替学员接受目标或由计划值推定实际用时。

## 6. 多人、多目标与改版

每位学习者有独立身份与档案。课程关联明确的目标、测评计划、版本和原作；目标改名或换人不能让原分数自动适用。教案可以复用教学结构，学习记录与分数不能复制给另一位学习者。

任何新目标都重新核对结果、标准、材料范围、技能比例和预算。相容的历史证据可按目标管理协议引用，缺少的新条件补测。改变目录而能力标准不变时可保留目标版本，调整教学路径；改变任务或成功条件则新建目标和测评计划。不要把相同的课名表换一个标题称作个性化课程。

## 7. 教育依据与工程边界

- Council of Europe 的课程规划说明要求把课程内容与学习者需求联系起来，并使规划、教学和评估彼此对齐。本模块的目标—证据—课程绑定是这一原则的工程实现，不是欧洲委员会对本软件的认证。https://www.coe.int/en/web/common-european-framework-reference-languages/course-planning
- Eaquals 的课程与教学大纲设计指南讨论需求、学习困难、结果描述与学校课程的一致性，也举出向学员解释入学诊断弱项和课程依据的机构案例。https://www.eaquals.org/wp-content/uploads/Eaquals-Self-Help-Guide-for-Curriculum-and-Syllabus-Design.pdf
- British Council 介绍 Presentation–Practice–Production，并说明其适用性与局限；它是可用框架之一。此处的先教后练是响应学习者需求的教学约定，不宣称教育领域只认可一种教学顺序。https://www.teachingenglish.org.uk/professional-development/teachers/teaching-knowledge-database/n-p/ppp
- British Council 的反馈资料指出，学习者需要理解正误及原因，反馈也应支持纠正与重新教学。本系统把完整反馈和修正落实为可追踪的课堂步骤。https://www.teachingenglish.org.uk/professional-development/teachers/managing-lesson/conducting-feedback-exercises-and-tasks

结构与顺序校验不能证明讲解已经准确、学习者已经理解或整个产品的教育效果已经获得实验验证。教师仍须核对材料事实、具体作答、媒体质量与实际支持效果，并据此调整下一步。

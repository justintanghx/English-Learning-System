# 全流程教学调度

## 职责与完成标准

`scripts/teaching_orchestrator.py` 把现有目标、测评、教学、课程、媒体和档案模块连接成连续的教师工作流。宿主 AI 根据当前学员的真实目标和原作编写并审阅内容；程序校验对象关系、准备程度、课堂顺序、授权、真实证据和版本，返回现有归档链可以保存的增量。它不需要新增模型服务或 API 密钥。

“自动”表示教师持续完成已经授权、具备条件的工作：设计目标测评，提供并解释实际成绩，编制整套课程，备齐所有材料，授课、反馈、复核节点，更新后续安排，继续下一课。不能把一个工作单、未来材料规格、JSON 成功标记或漂亮目录当成内容已经完成；也不能要求学员逐课指示“现在生成第二课”。学习者仍提供自己的答案、体验、时间限制和实质选择。软件不生成这些事实。

生产完成必须同时满足：

- 每个 `teaching`、`practice`、`review` 节点都有实际课包：可理解输入、当前词义与用法、讲解、完整示范、引导练习、独立应用、可接受答案、理由、修正和复习。
- 每个 `assessment`、`evidence_collection` 节点都有完整实际试卷、输入、具体题目、答案或等级描述量表、参考回答、解释和施测条件。不能只存题数、哈希或“以后生成”。
- 当前媒体政策要求的音视频已经存在，原字节哈希、文件内容和音轨校验通过。正式听力另有真实刺激材料，学员视图不含私用转写和答案。
- 材料经过署名和来源明确的内容审阅；审阅绑定实际返回内容的哈希。结构校验通过不等于课程已被科学证明有效，也不等于学员已经学会。
- 目标、范围和投入已经获得实际接受，或修订准确落在当前目标下明确接受的调整权限内。

## 1. 从任意目标开始

新档案从 `learning_engine.new_state` 开始。教师把学员原话和实际时间条件作为 `goal_request` 输入保存；已有目标使用 `goal_change`，不能覆盖原目标。`next_step` 随后产生 `author_assessment_plan`，由宿主编写实际目标任务、权重、成功条件、评分规则和试卷，先封存再施测。

课程内容不来自固定主题分支。目标可以是日常沟通、阅读专业资料、写邮件、参加考试或其他用途；先明确要完成什么、在何种条件下算成功，再决定需要哪些语言内容、材料、技能比例、课程节点和检查。程序没有把任意新目标替换成酒店、办公室或学术写作示例的路径。

初测按封存题目接续；已经保存的原答先评分，不重复询问。`respond_to_diagnostic` 返回可直接使用的题面、输入和实际媒体，同时隐藏评分材料。旧档若只有试卷指纹，教师收到 `recover_assessment_form`，须恢复完全匹配的原卷；不能临时换一份不同题面还沿用旧分数。

每次有可报告的实际成绩，先交付当前已测分数、覆盖范围、强项、具体差距及补足方法。未测领域另标，不以“还没测口语”等理由扣住已测成绩，也不把缺测直接当作零分或已掌握。需要继续初测时复用断点；条件暂时不具备时，记录实际原因并先教已定位的缺口。

## 2. 整套备课、接受与建档

`author_full_course` 返回新的 `draft` 课程、明确的原生目标标准和课程 ID。课程必须绑定实际 `assessment_basis`：保留设计时来源数组的完整前缀和报告快照，再据此映射每项需要与教学节点。程序不会从一个总分自动猜测完整教案。

`build` 检查全部节点，按缺口连续发出 `author_lesson`、`review_lesson`、`produce_media`、`author_checkpoint` 等工作单。每个工作单绑定学员、目标、课程内容指纹、测评依据、节点和完整上下文；宿主返回真实内容后 `consume_result` 校验再归档。在缺材料时状态保持未完成。

初始生产结果暂存为 `education_events` 内的追加记录。材料全部准备好后，向学习者展示可审阅的范围、投入、节点和变化影响；实际接受经 `course_acceptance` 输入保存。`enroll_complete_course` 一次性调用 `course_enrollment.enroll_course`，写入原生目标、原生课程、全体课包、目录映射和当前指针。不会先归档一份不完整的不可变课程，再为了“补字段”覆盖它。

已有原生目标时，调用 `course_enrollment.bind_existing_course`。教师只负责新的完整教学设计和材料，编译器自动保留已开始的原生课、单元、阶段与完成活动，并建立下一版课程；学员不必手工组装原生迁移映射。遗留的冻结单元仍须覆盖，未完半课必须明确接续。实质目标或标准变化先走目标协商版本流程。

课程修订可引用已有 `adaptation_policies`，但必须明确 `authorization={kind:"policy",ref:实际接受引用}`、`policy_id`、`action`。系统核对当前目标、最新政策、允许动作及真实累计新增分钟。课程记录保留政策原接受时间和实际行使权限时间，不编造新的学员同意。超出权限时不激活课程：保存具体冲突，向学员展示已经备齐的方案与实际影响，由学员接受或要求缩小调整。

## 3. 先教、练习、精讲和复核

正式新授课先依次交付用途、可理解输入、必要语言点、解释和完整示范；交付凭据只证明已经讲过。随后才呈现相应练习，等待真实回答。

教师针对原答指出具体问题，给出完整可接受回答，解释理由和修正方法；错误或尚需确认的回答先修正再进入下一活动。提示后做对记录为有支持表现，独立新情境与保持证据另行记录。普通课堂没有固定“再考一轮”的自动循环。

所有活动完成后，`review_node` 自动要求教师依据实际课堂快照复核。`node_review_bridge` 同时记录课堂事件和继续学习的准备程度，实际时间必须有明确来源，不能直接填入计划分钟数。`needs_support` 优先进入有证据的补强设计，依赖该能力的节点暂缓；符合前置要求的其他分支可以继续。

暂停保存完整课包指纹、事件和当前活动。更改目标或课程后，完全相同的教学内容可以通过 `review_continuation` 审阅，再调用 `carry_session` 承接旧半课。它保留原作、事件和原发生时间，引用两个具体课包和源快照；只承接教学断点，不复制新目标成绩或凭空增加实际学习时间。内容变动则拒绝整课迁移，教师须设计合适的局部承接方案。

## 4. 真正执行时间限制和重新排程

学员的 `time_constraint` 输入立即保存新的单次和每周可用时间。已有原生课程且时间条件完整时，直接调用既有 `adaptive_learning.schedule`；尚在初测或每周预算未明确时先保存已知限制，再收集必要的缺失信息。

接受、课程修订、实际节点进度或时间条件改变后，调度器比较原生课程指纹、进度指纹与当前约束，自动生成并保存新 forecast 和分次安排。预测来自尚未完成的活动，不按“已经多花十分钟”直接扣除剩余任务。拆成更多会话不会改变已完成逻辑课的比例。

运行时还检查本次到访的真实时钟。首次实际教学交付，或学员真实的 `resume` / `continue_learning` 请求，提供会话起点。到达限制后，在下一个新教学环节、活动或正式检查前保存 `visit_pause` 与精确断点，返回 `resume_when_available`。只有学员实际继续请求才能开启下一次到访。可以先完成当前回答必要的反馈及档案处理；不会静默重置时钟继续出新题。

墙钟经过时间仅用于限制这次会话，不作为有效学习分钟，也不作为掌握证据。`at` 参数用于提供真实观察时间或明确的测试时钟；不得向真实档案写入虚构未来学习。

## 5. 检查、保持与结业

未来检查在全课程生产阶段已经有实际不同的新材料。`prepare_checkpoint_plan` 保留原目标全部权重和标准，当前节点仅施测它声明的实际任务；其他目标仍在总分分母中，明确显示缺测或安排在后续节点，不能为了提高分数删掉未测目标。

Final 在冻结前必须有实际对齐审核：范围、条件、标准三项均经复核，保存审核者、依据和时间。不得考完以后补一份对齐声明。正式听力在施测视图中去掉文本，正式口语依赖实际录音或真实观察证据；播放按钮、文字回答不能替代音频事实。

延迟节点的 `release_condition={after_node_id,min_elapsed_hours}` 根据前一节点实际完成时间解锁。示例中的 168 小时用于与现有目标保持规则一致，不是所有教学活动的通行门槛。时间未到返回 `wait_for_scheduled_check`；可先继续独立分支，不生成未来验收结果。

全课程节点结束后，教师自动 `review_course_results`，将实际、已评分且条件相符的目标检查证据桥接到原生掌握记录，重新计算目标结果。只有目标标准、保持和终测均满足时，保存 `status="graduated"` 并返回 `goal_completed`。否则设计剩余差距的有限补强，不以“目录走完”冒充能力达标。

## 6. API 与归档合同

主要入口：

```python
build(state, course_id=None, *, course=None, media_policy=None, media_root=None)
inspect(state, course_id=None, *, media_root=None, media_policy=None)
readiness(state, course_id=None, *, media_root=None, media_policy=None)
next_step(state, learner_input=None, *, media_root=None, media_policy=None, at=None)
consume_result(state, order, result, base_sha256, occurred_at=None, *, media_root=None)
consume_input(state, raw, base_sha256)
consume_system_step(state, step, base_sha256, occurred_at)
drive(state, host_callback, *, base_sha256, occurred_at,
      media_root=None, media_policy=None, max_steps=256)
```

`next_step` 的 `actor` 为 `host`、`system` 或 `learner`。宿主工作包含明确 `work_order`，必须返回 `english-teaching-work-result/1`，绑定完整工作单哈希、学员/目标/课程/节点及真实时间。`review` 包含审核者、依据、实际 payload 的 SHA-256，以及 `alignment`、`explanations`、`answer_accuracy`、`accessible_language` 四项明确复核。模板上的四个勾不能代替实际审阅。

`drive` 接受当前宿主的回调，持续消费所有可执行工作；系统 forecast 和会话停点自行处理。回调返回 `None` 表示宿主尚未执行，不是学生拒绝；返回 `blocked={capability,reason,evidence_ref}` 表示已核实的具体能力阻碍。批次上限返回由宿主继续处理的工作，不把续跑技术任务交给学习者。

`drive` 返回候选 `state`、`events`、逐版 `checkpoints`、实际 `work_orders` 与停止原因，并明确 `archive_written:false`。宿主继续调用现有增量归档、云同步和读回校验，成功后才能说“已存档”。本模块不会私自换档案位置或新增付费服务。完全一致的已归档工作或输入重试是 no-op；同一身份下内容不同则拒绝，后续进度和改目标不会把合法旧重试变成新的操作。

命令行只读查询：

```bash
python3 scripts/teaching_orchestrator.py build --state CHECKPOINT.json --media-root MEDIA_ROOT
python3 scripts/teaching_orchestrator.py inspect --state CHECKPOINT.json --media-root MEDIA_ROOT
python3 scripts/teaching_orchestrator.py readiness --state CHECKPOINT.json --media-root MEDIA_ROOT
python3 scripts/teaching_orchestrator.py next --state CHECKPOINT.json --media-root MEDIA_ROOT --at ACTUAL_ISO_TIME
```

写操作仅创建新的事件文件，不覆盖源检查点；源 SHA-256 必须匹配实际原文件字节：

```bash
python3 scripts/teaching_orchestrator.py consume --state CHECKPOINT.json --order ORDER.json --result RESULT.json --base-sha256 SOURCE_SHA --media-root MEDIA_ROOT --out NEW_EVENT.json
python3 scripts/teaching_orchestrator.py input --state CHECKPOINT.json --input ACTUAL_INPUT.json --base-sha256 SOURCE_SHA --out NEW_INPUT_EVENT.json
python3 scripts/teaching_orchestrator.py system --state CHECKPOINT.json --step SYSTEM_STEP.json --base-sha256 SOURCE_SHA --occurred-at ACTUAL_ISO_TIME --out NEW_SYSTEM_EVENT.json
```

## 7. 媒体与完整虚构演练

`course_media.py` 接受任意实际课包和试卷刺激材料，产出真实音频、带字幕的讲解视频、原始配音与指纹。生成能力可由本地 FFmpeg/Flite 或宿主实际生产接入；缺能力就保留明确未完成状态。便携包可在没有 FFmpeg 的环境里检查实际文件、MP4 轨道/样本和非静音 PCM，不把 JSON 自报成功当成播放验证。媒体还绑定当前课的内容请求指纹，其他课的有效视频不能冒充当前课。

`assets/teaching-lifecycle.example.json` 为三种明确有限的虚构目标准备了 16 个节点、9 份完整课包和 7 份实际检查卷：酒店短住模块 115 分钟、工作读写模块 135 分钟、学术写作模块 180 分钟。每例都有新的延迟 Final，不以首课示例代替全课程。文本资产和生成媒体均不含用户真实学习资料；示例成绩、接受记录和测试时钟不得混入用户档案。

这些是完整有限模块及可执行格式示例，不是整个 CEFR 等级、完整考试培训或某类人生目标的课时保证。其他目标需要宿主依据其真实范围完成完整课程生产；同一 API 对不同学员隔离身份、目标、原作、媒体验证和断点。独立验收使用社区花园与读书会两个额外目标，检验后续课、不同技能比例、真实形状的输入、保持等待、改目标和课程修订，而非只把示例行业词替换一次。

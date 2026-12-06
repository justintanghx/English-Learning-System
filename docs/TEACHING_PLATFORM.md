# 不同目标如何形成不同课程与可执行教学

本模块把目标测评、差距报告、全课程材料生产、实际授课、反馈、节点复核与后续排课连接起来。课程由 AI 依据具体目标与原作设计，程序检查关系、预算、版本与课堂顺序；新内容先有教学、讲解和完整示范，再进入有提示练习、反馈修正和独立使用。

## 已交付的运行能力

| 环节 | 实际能力 |
|---|---|
| 课程设计 | 每个目标都有教学或有依据的免修，以及检查路径；引用目标计划指纹和报告原作 |
| 设计依据 | 冻结实际报告与原始来源前缀并复算；后追加的旧日期记录触发复核，不改写历史设计 |
| 需求处理 | 区分已知困难、尚未测到、已有充分表现；未测不自动变成补课失败 |
| 节点与预算 | 检查前置循环、无安排的困难、漏目标、越过接受预算与测评时间不够 |
| 全课程备课 | 每个教学、练习、复习节点均有实际输入、词义与用法、讲解、完整示范、练习、答案和修正；所有考试节点有实际完整试卷 |
| 自动教师工作 | 宿主 AI 执行内容与评分工作，调度器验证并消费结果，经原链路归档后自动继续；不要求学员催促生成下一课 |
| 全课程媒体 | 任意课包批量生成音频、字幕和视频，按内容指纹缓存并检查实际字节与音轨；正式听力另建不泄露答案的刺激材料 |
| 正式授课 | 教学部分交付前不能发新内容练习；错误未反馈和处理前不能跳下一题 |
| 连续性 | 绑定原课包、保留首答与修正版、显式暂停与恢复，独立记录学习者身份 |
| 正式进度 | 接受后的课程进入既有目标、课程、暂停续学、真实时间和目标改版机制；课堂完成不自动升级为掌握 |
| 离线课件 | 先学后练、精讲、草稿、导出与真实媒体嵌入；不自动判定开放题或掌握 |

`scripts/teaching_design.py` 与主档案接入相互独立：单独运行不联网、不修改真实学习档案，也不会发明课程接受记录。课程交付以已经接受的目标和预算为准。

## 三种不同目标与完整课程材料

| 演示 | 有限模块目标 | 课程安排 | 计划工作量 |
|---|---|---|---:|
| 酒店短住 | 提出房间需求，听懂清楚的早餐起止时间 | 前台词语与请求示范；真实听音补证；澄清与确认；复习；新情境检查；延迟终测 | 115 分钟 |
| 工作读写 | 读清短消息中的截止与承诺，写准确确认 | 时间关系；一句确认到短邮件；条件提取与修正；独立读写检查；延迟终测 | 135 分钟 |
| 学术写作 | 写有观点、相关理由和例子的短段落，修正过度概括 | 完整段落推导；让步与范围；较长首稿及反馈；独立写作与修订检查；延迟终测 | 180 分钟 |

`assets/teaching-lifecycle.example.json` 包含三类目标的 16 个课程节点、9 份完整教学或复习课包、7 份实际检查点试卷。每个课包均有不同内容的词义、讲解、示范、练习、答案与理由，后续课程不以输入规格或“以后生成”占位。新终测使用不同材料，并在此前检查实际完成至少 168 小时后解锁；不会生成未来完成记录。早期简化首课演示继续作为兼容样例保留。时间是这些有限示例模块的设计预算，不是达到整体旅行英语、商务英语、CEFR 等级或官方考试分数的承诺。

酒店例子只测到了口语目标，得到已测部分 30/100，覆盖两项目标权重的 50%；系统仍然给出成绩与可执行教学，听力另安排证据补足。办公室例子两项目标均有观察，成绩 50/100；学术写作例子为 55/100。这些分数均为虚构测试数据，不能写入真实用户档案。

## 自动执行的主入口

`teaching_orchestrator.py next` 返回当前应由教师执行的工作或真正需要学员输入的教学边界；`consume` 校验结果并生成归档增量，`drive` 接受宿主回调，连续执行可完成的教师工作。`build` / `readiness` 检查整套课程逐节点的材料，而非仅检查第一课。程序不预制任意目标的语言内容：宿主 AI 负责实际编写和审阅，程序负责目标绑定、完整性、次序、真实证据及归档；二者共同形成教学执行流程。

学习者更换目标时，复核旧证据的适用性，新增相应测评与课程材料，保留旧目标与成果。常规备课、评分、精讲、复习和后续课由教师自动处理；真实作答、媒体能否听到和实质目标取舍仍来自学习者。媒体生成能力不可用时如实报告具体阻碍，不把一个待办、链接或按钮算成已交付视频。

详细命令和工作结果合同见[全流程教学调度](../skills/learn-english-systematically/references/teaching-orchestration.md)。

## 可运行示例

从技能目录运行，输出文件应为新路径：

```bash
python3 scripts/teaching_design.py example office --kind assessment_plan --out PLAN.json
python3 scripts/teaching_design.py example office --kind assessment_report --out REPORT.json
python3 scripts/teaching_design.py example office --kind course --out COURSE.json
python3 scripts/teaching_design.py example office --kind lesson --out LESSON.json
python3 scripts/teaching_design.py validate-course COURSE.json --plan PLAN.json --report REPORT.json
python3 scripts/teaching_media.py extract --id office --out-dir MEDIA_DIRECTORY/office
python3 scripts/teaching_design.py render LESSON.json --media-root MEDIA_DIRECTORY --out LESSON.html
```

教案中的本地音频和视频需指定 `--media-root` 并核对原字节。没有媒体的文本课件不会伪称已完成听说训练。提供 `--learner-id` 后，本机草稿按学习者与课包分开保存；匿名课件不恢复公共的历史答案。开放任务的答案与理由供学习使用，教师须依据实际回答进一步反馈。

## 任意新目标的正式课程建档

新目标需要明确能力结果、成功条件、技能权重与实际原作，随后由 AI 设计对应的教学路径。`course_enrollment.py enroll` 接收完整的教师目标合同、冻结测评计划、课程接受证据与已备好的实际课包，编译到原有 `goal_versions` / `curriculum_plans`；目标标准由教师提供，程序只检查一致性。它不预设职业、固定课数或四项技能必须平均分配。

另有三份可以直接运行的虚构建档合同，包含显式客观题题数、表现任务量表、目标标准、题面指纹和可追溯成绩。它们与上述简化教学演示各用自己的评分合同：

```bash
python3 scripts/course_enrollment.py example office --out-dir FICTIONAL_ENROLLMENT_DEMO
```

该命令输出虚构源档案、建档合同、题面和已验证的增量事件；不会提交或修改真实学员档案。支持 `travel`、`office`、`academic`，只是展示不同设计，真实新目标通过同一通用合同创建。初始入档之后，可使用既有目标协商机制再改目标；需要保留历史成果与复核新旧标准的适用性。

`review-node` 将有教师复核的实际课堂快照接入原课次进度，明确记录实际分钟数、活动完成、后续准备程度与下一步。有提示后做对、活动已经参与完成和独立稳固掌握继续分别处理；未学会时进入精讲、修正和针对性补强，不能继续无反馈出题，也不必阻塞无关分支。

课程依据由原始作答、评分复核和冻结计划的实际前缀重算。以后追加新表现或补录旧日期记录时，历史依据仍有效，平台要求教师对当前报告作出保留或修订课程的具体决定；不能悄悄以新分数重写旧课程，也不能忽略新证据继续原安排。

## 接入与边界

目标计划或条件变更会使原绑定失效，需要新课程版本与明确的证据复核。已有学员的原分数、录音、作品和学习时间保持原状；课程结构变化不能被报告为能力退步。当前课可暂停在讲解、作答、修正等具体位置，不必为了换窗口重做整课。

课程结构的自动校验不替代教研工作。教师仍负责题目与讲解质量、材料难度、事实与媒体审核、逐条反馈和实际效果判断。具体模式与依据见[技能教学设计手册](../skills/learn-english-systematically/references/teaching-design.md)。

设计依据为 Council of Europe 的[课程规划说明](https://www.coe.int/en/web/common-european-framework-reference-languages/course-planning)、Eaquals 的[课程与大纲设计指南](https://www.eaquals.org/wp-content/uploads/Eaquals-Self-Help-Guide-for-Curriculum-and-Syllabus-Design.pdf)、British Council 的[PPP 框架](https://www.teachingenglish.org.uk/professional-development/teachers/teaching-knowledge-database/n-p/ppp)与[反馈指导](https://www.teachingenglish.org.uk/professional-development/teachers/managing-lesson/conducting-feedback-exercises-and-tasks)。它们支持目标、教学与评价对齐以及适当讲解和反馈；没有认证本软件，也没有证明所有人必须使用同一种教学法。

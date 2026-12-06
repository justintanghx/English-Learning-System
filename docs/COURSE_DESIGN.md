# 从机构课程设计到可执行的个人英语课程

研究核对日期：2026-12-06。适用于教学技能 1.3.0；正式验收以对应发布记录为准。

本系统借鉴公开、可核实的课程组织方式，用原创课程与可执行记录实现。下列机构没有为本项目背书，也没有验证本项目的自动评分、课时预测或整体教学效果。公开机构介绍能够证明其课程如何组织，不能单独证明所有宣传效果。原教材、视频和试卷不复制进本仓。

## 1. 借鉴哪些机构，落实在哪一层

| 公开课程设计 | 值得吸收的优点 | 本系统的具体实现 | 不直接照搬的部分 |
| --- | --- | --- | --- |
| Cambridge **Empower Second Edition** 的单元目录、学习目标、语言输入、交际任务、视频、写作与测评安排 [1][2] | 从每课可观察目标一直对应到学习活动和实际产出；课程进度测试与能力测试职责不同 | 每课保存 `outcome`、语言要点、具体内容、活动、完成条件和验收位置；课程执行进度与能力证据分别计算 | 不复制教材；不继承 Cambridge 的测评校准、CEFR 报告资格或效度结论 |
| British Council 当前缅甸成人课程的固定模块与额外 Flex 课 [3] | 主课程有边界、课次数和稳定学习共同体；额外支持可独立提供 | 完整阶段—单元—课次目录；教师在授权范围内调整支持，实质变化保存差异及后继版本 | 不把一个地区的六节、每节 90 分钟强制用于所有人的个人课程 |
| British Council 巴基斯坦 **myEnglish** 的教师课与指导自学结构 [4] | 学习预算包含课外指导活动，有周节奏、材料与课表 | 单独列明教学、独立练习、复习、测评和补救预算；记录实际有效分钟，报告每周可持续投入 | 其六周模块、12 小时教师课与 38 小时指导活动只是该产品安排，不能推成普遍最优比例 |
| Berlitz **Learning Cycle** 与每课目标—练习—独立使用 [5][6] | 入学需求、起点、课程说明、过程复查、成果测验和后续阶段连贯 | 开课前交付完整路线与课次合同；每课有真实任务和独立输出；教师负责下一步，课后给反馈和明确接续 | 不强制初学者全程禁用母语；不采纳“最有效”等未经本项目独立比较验证的宣传判断 |
| EF English Live 的个性化计划、教师课、情境互动与指导自学组合 [7] | 目标、日程和学习方式共同构成学习计划；多种活动围绕课程执行 | 文字、视频、语音共用课程、活动与档案编号，换模式后续同一课，不建立各自孤立的进度 | AI 角色扮演不能等同真人同伴互动；机构内部等级、证书与学习小时不能当作本系统外部能力认证 |
| Council of Europe **CEFR action-oriented approach** [8] | 从真实交际情境和学习者需求建立目标，任务、课程与评价相互对齐 | 目标先写成在特定条件下能完成的任务，再决定内容、支架、难度与证据 | CEFR 描述项不是随意把正确率换成 A1–C2 的公式 |

### 核对中发现的边界

机构之间没有一套共同的“每级必须多少课、每课固定多少分钟”。同一机构在不同地区和不同产品也可能提供固定模块或自由选课。British Council 的部分 myClass 产品允许自由课序 [9]；这不适合作为本系统的默认方式，因为本项目明确承诺稳定、由教师负责接续的主课程。可选择的专项练习可以保留，但不能无提示改变主课程目录。

EF 的公开页面出现不同课程单元总量和小时口径，因此本项目不采用这些数字作为统一课程分母。机构课程完成证书、其内部等级、CEFR 水平和外部考试分数是不同概念。即使使用同类课程结构，也必须分别验证自己的测量质量。

## 2. 从总目标生成真正可以授课的课程

### 第一步：任务需求与使用环境

教师收集现实用途、沟通对象、材料类型、常见任务、失败后果、可接受辅助、每周时间和音视频条件。复用已有答案，避免重复问卷。职业课程区分语言困难与专业知识困难；需要解释行业内容时明确来源，不把英语课变成未经核实的专业建议。

输出是一份可检验的目标合同，例如“在新情境中识别安排的时间、地点、责任人并完成确认”。仅写“提高商务英语”“达到高级”不足以决定课程内容。

### 第二步：基线与能力画像

读取真实作答、难度、辅助条件、音频条件和不确定性。分清已掌握、一次成功、已测未达标和待测。基线未完成时，默认继续剩余可行测评。已经练过或看过答案的材料不能充作新的独立基线。

能力画像用于确定课程起点、教学支架与重点。它不自动证明一个统一外部等级，也不把阅读能力补成口语或听力能力。

### 第三步：目标—证据—教学的对照表

对每个目标能力条目建立下列对应关系，再安排课程：

| 设计问题 | 必须给出的内容 |
| --- | --- |
| 最终要会什么？ | 可观察的行动、对象、材料、辅助条件和成功标准 |
| 什么能证明会了？ | 未见任务、关键事实、量表、原作、评分依据及延迟验证 |
| 缺少哪些前置能力？ | 支持该任务的词汇、语块、语法、听辨、组织或交际策略 |
| 在哪一课学习？ | 固定阶段、单元和课次编号；已掌握项可安排验证路径 |
| 用什么材料练？ | 具体情境、文本或视频规格、实例、任务提示、预期产出和合法来源 |
| 何时复查？ | 课堂检查、单元检查、阶段验收、保持与迁移、结业节点 |

只列出“听力课、阅读课、口语课”不是完成设计。每个能力都应能追到实际课次与验收路径；每节课也应能说明服务哪个目标，避免填充无关内容。

### 第四步：完整目录与每课教案

先交付完整目录，再开展正式课程。目录包括阶段目标、单元目标、全部课次、初始顺序、前置要求、内容、产出、预算和测评节点。目录中的每个版本均可查；后续根据表现调整未来路径时保留原版和原因。每课至少准备：

1. 一个主要交际结果与具体语言要点。
2. 可理解的输入或示范材料；若素材尚待制作，明确规格、制作状态和替代方案。
3. 从有提示练习到独立输出的活动顺序与用时。
4. 学习者必须实际交付的回答、文字、录音或其他作品。
5. 教师反馈重点、完成标准、复习安排和下一课。
6. 教学材料与未见验收材料的分离。

尚未制作的后续视频可以按已封存规格制作，材料准备过程本身不改写学习目标或课时分母。开始某节课前，其必需材料必须实际可用；链接失效时用同目标、同要求的替代材料，并记录来源变化。

### 第五步：课程接受与封存

学习者看到课程内容、预算和终点，并明确接受后封存。确认可以是正常对话中的“按这个计划开始”，不要求学习者填写技术字段。教师保存接受原话的真实引用；程序不替学习者虚构同意。同时说明可由教师直接调整的范围、累计补强时间上限及需要共同决定的重大变化。已有授权内不反复要求学习者批准常规教学。

`curriculum_runtime.py` 核对目标摘要、阶段与单元映射、全部课次、活动、依赖、预算、媒体规格和完成条件，计算目录摘要。技能升级不会重新生成既有目录。改变目标范围或能力标准建立新目标版本；同一目标需要调整未来教学工作量时，可以建立独立教学预算和后继课程版本，原目标与预算保留。只为旧预算补齐课次细节时仍须保持其总数一致。

## 3. 课时怎么计算

采用“活动预算 → 每课区间 → 单元与阶段 → 总课程 → 每周安排”，而不是先承诺几周达到某级，再反向压缩课程。

每课区间包含最低、常规和较保守分钟数。各活动分钟之和等于常规课时；逐课常规分钟合计与该课程版本适用的单元预算一致。实际投入跨版本按原事件去重累计，AI 等待、视频加载和离开屏幕的时间不自动计为有效学习。

课程主预算包括教学、指导练习、独立产出、反馈、复习和预定测评。可选扩展与有上限的补救单列。每周学习日、每次时长和指导自学共同构成可用预算。明确的时间反馈立即改变后续会话安排；长期学习速度预测则使用可比的实际记录，两周可作复查提醒。原目录、原预算、当前工作量和最新预测同时保留，不能靠修改历史使预测显得准确。

**逻辑课与一次学习会话分别计算。** 一节三十分钟逻辑课可以分两次或更多短会话完成，仍是同一课、同一活动链；已完成活动不丢失。重新进入任务可能需要回忆和启动时间，不能保证两个十五分钟恰好等同一个三十分钟。剩余工作依据尚未完成活动估计，卡住的时间不能直接当作完成量。更完整的调整规则、研究边界与实例见 [适应性教学](ADAPTIVE_TEACHING.md)。

Cambridge 的指导学习小时说明将课堂及受指导学习计入，并强调背景、强度、年龄与课外接触等影响；所列小时是参考范围 [10]。因此，本系统不能用“完成若干分钟”保证升一个 CEFR 等级，也不能把很短的职业专项训练当作整个英语水平的跃迁。

### 一节 30 分钟课的原创示例

以下仅说明设计粒度，不是任何真实学习者的已封存课程或成绩。

**目标：在新的会议改期情境中识别改变的信息，澄清缺项，并给出确认。**

| 环节 | 常规分钟 | 具体内容与学习者产出 |
| --- | ---: | --- |
| 提取与启动 | 3 | 不看笔记说出上次练过的日期和确认表达，发现需要复习的部分 |
| 视频情境 | 4 | 观看短场景，区分原安排与新安排；字幕按教学需要开关 |
| 语言聚焦 | 5 | 比较时间介词、改期语块和请求重复表达，说明哪些信息发生改变 |
| 引导练习 | 6 | 给定人物和安排卡，在有提示时完成澄清与复述 |
| 独立迁移 | 6 | 换日期、地点与目的，在没有完整脚本时完成一次确认 |
| 反馈与自修 | 4 | 保留首答，修正一至三个影响意思的问题，再次表达 |
| 退出检查与归档 | 2 | 保存实际产出、完成活动、待复习项与下一课断点 |

这个课型是本系统的设计示例。不是所有课都强制视频或固定分钟，也不是三十分钟即可证明稳固掌握。正式阶段与结业测评仍遵循已公开的测评规格；它们的时间必须另外真实安排。

## 4. 节点如何闭环

| 节点 | 教师必须完成的动作 | 学习者看到什么 |
| --- | --- | --- |
| 入学与诊断 | 确认任务需求、分域测评、保留缺项与条件 | 起点画像和未完成诊断 |
| 开课前 | 全目录、课时、材料、验收路径；接受后封存 | 清晰的课程全貌与可预期终点 |
| 每课开始 | 读取原课程与最近活动，先续未完成课 | 当前阶段、课次、本课产出 |
| 每课结束 | 原作、反馈、活动完成证据、有效分钟与复习项 | 完成了什么、尚需补什么、下次具体任务 |
| 单元检查 | 找出已学内容的困难并定向练习 | 对哪些内容有把握、哪些需要再练 |
| 阶段与终测 | 用规定的新材料检查能力，记录条件与评分依据 | 同口径的分项表现、能力证据与不确定性 |
| 延迟保持 | 到达规定时间后用不同情境验证 | 即时成功与延迟迁移的区别 |
| 换窗口或语音模式 | 读同一课程摘要和事件，核对未同步内容 | 同一课、同一断点、真实保存状态 |
| 课程调整 | 核对已有授权范围，保存原因、差异、预算及后继版本；重大取舍另作明确决定 | 原目录、当前目录、变更影响与有效断点 |
| 调整后的复查 | 在约定节点观察支持效果，保留仍需补证的部分 | 哪些支持有效、还需怎样处理及下一项任务 |

单元练习后的纠正与重做用于学习；第一次答案仍保留。正式能力判断使用独立、未见、条件符合要求的证据。该区分借鉴了形成性评价与能力测评承担不同职责的做法 [2]，不复制机构试卷或声称拥有其校准尺度。

## 5. 视频和语音是同一课程的交付方式

视频课以可播放素材、字幕、分段问题和后续输出组成；播放器记录作答草稿，教师核对后转换为本课事件。观看次数不会改变能力达标率。

语音使用同一学习者、目标、课程、课次、活动和检查点编号。工具可用时直接执行，工具不可用时保存任务包与实际记录，回到可执行环境再对账。只有文字转写时仅评价有依据的内容，不能补造听力刺激或发音证据。宿主实时能力与完整端到端验收分别报告；具体规则见 [语音接入](../skills/learn-english-systematically/references/voice-sessions.md)。

## 6. 稳定性和质量边界

可以随时改善解释、提供同目标的新例句、按真实困难增加本课练习、替换失效的等规格视频。未来目录、课序和工作量可以在授权范围内有依据地调整，原始承诺和历史成绩保留。已完成且定义仍相同的课与活动继承有效证据；改变显示标题、时长或排课不能清空学习。新要求另取证据，不能用旧整课完成标记冒领。每次调整有原因、授权、预算影响和复查节点。

活动完成、进入后续任务的准备程度、最终稳固掌握分别判断。需要补强的前置项只影响依赖该项的分支；不把正式掌握的七天保持规则套到每一次继续上课。帮助后答对用于调整支架，独立未见表现用于正式能力证据。既不机械照目录推进，也不随意重写目标。

程序可以发现摘要变化、预算不一致、悬空引用、重复事件和未满足的完成条件。程序不能独立证明老师编的内容有教学效度，也不能从一个漂亮目录证明真实学习效果。持续检验应关注未见任务表现、延迟保持、对真实用途的迁移、负荷是否可持续及学习者反馈。必要时使用外部标准化测评或合格教师复核。

## English overview

The course design draws on publicly documented practices from Cambridge Empower, the British Council, Berlitz, EF English Live and the CEFR action-oriented approach. It links needs analysis, observable outcomes, a complete scope and sequence, lesson materials, guided and independent practice, formative feedback, milestone assessment and durable progress records.

The implementation uses versioned curriculum contracts bound to the learner's existing goal. Stages contain units; units contain lessons with language targets, concrete content, activity timings, output requirements and assessment specifications. Append-only lesson events retain actual participation and evidence. Teacher-led adaptations use an accepted policy with a cumulative extra-time ceiling; changes beyond that authority require a concrete learner decision. Future teaching budgets may change without redefining the ability goal. Earlier plans, completed work and valid partial-activity records remain available.

Logical lessons and actual learning sessions are separate. A shorter session resumes the same activity chain; forecasts do not create mastery credit. Activity completion, prerequisite readiness and independently verified retention are distinct states. Video and voice use the same lesson identifiers, while the archive records why an adaptation was made and whether the follow-up evidence supported it. See [Adaptive Teaching](ADAPTIVE_TEACHING.md) for research sources, implementation and boundaries.

Institutional lesson lengths and proficiency scales are not imported as universal standards. Materials are original or lawfully sourced. This project is not endorsed by the institutions, and research-informed instructional choices do not constitute validation of this software's educational outcomes or score-to-CEFR interpretation.

## 来源

1. Cambridge University Press & Assessment. [Empower A2 Student’s Book, official front matter and course map](https://assets.cambridge.org/97811089/65262/frontmatter/9781108965262_frontmatter.pdf).
2. Cambridge University Press & Assessment. [Empower Second Edition Tests: unit progress and mid/end-course competency tests](https://www.cambridge.org/af/files/9016/4271/0074/Empower_2nd_Edition_-_Tests.pdf).
3. British Council Myanmar. [Our programmes and pricing: modules and Flex lessons](https://www.britishcouncil.org.mm/english-courses/adults/classes/programmes-pricing).
4. British Council Pakistan. [myEnglish course structure and content](https://www.britishcouncil.pk/myenglish-frequently-asked-questions).
5. Berlitz. [The Berlitz Method and Learning Cycle](https://www.berlitz.com/about/the-berlitz-method).
6. Berlitz. [Proficiency levels and needs analysis](https://www.berlitz.com/about/proficiency-levels).
7. EF English Live. [Courses and personalised learning plan](https://englishlive.ef.com/en/courses/).
8. Council of Europe. [The action-oriented approach](https://www.coe.int/en/web/common-european-framework-reference-languages/the-action-oriented-approach).
9. British Council Malaysia. [myClass learning outcomes and flexible lesson choice](https://www.britishcouncil.my/english-courses/adults/myclass/learning-outcomes).
10. Cambridge English. [Guided learning hours](https://support.cambridgeenglish.org/hc/en-gb/articles/202838506-Guided-learning-hours) and [research discussion of learning time](https://www.cambridge.org/elt/blog/2018/10/11/how-long-learn-language/).

[返回首页](../README.md) · [课程实现规格](../skills/learn-english-systematically/references/curriculum.md)

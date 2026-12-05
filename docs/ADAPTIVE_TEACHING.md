# 有依据地调整课程，同时保留学习的连续性

**Adaptive teaching with a stable destination, a traceable course history, and an accountable next step.**

研究核对日期：2026-12-06。适用于教学技能 1.3.0。本文解释教学依据、实现方式及适用边界；具体发布和验收结果以对应 Release 为准。例子均为虚构，不包含真实学习者档案。

学习者未理解当前课、需要更多练习，或只能每次学十五分钟时，教师应及时改变支持和未来安排。课程同时需要保持方向、记录和接续位置。两项要求可以共同实现：**目标与历史保持稳定，未来教学路径按证据、约束和授权修订。**

本系统先交付完整课程地图。后续调整保留原目录，显示当前目录与原因，并从仍有效的活动断点继续。它不会因为“固定课程”而要求学习者硬撑，也不会把一次困难变成整套课程重做。

## 1. 哪些研究与专业实践支持这项设计

| 来源 | 能够支持的原则 | 本系统如何使用 | 不能据此声称什么 |
|---|---|---|---|
| Council of Europe 成人语言课程指导 [1] | 学习需求、时间、频率与学习者参与应进入设计；教师可根据实际需要调整或补充课程 | 收集时间和用途，在完整地图内有依据地修订未来安排 | 该页面背景是成人移民语言教育，不是所有职业培训的同一处方 |
| Cambridge 教师发展框架 [2] | 有原则的适应应有明确理由，并来自对学习者需要的理解 | 保存触发、诊断、具体动作、权限和复查点 | 它不是本软件的认证，也不验证本项目自动评分 |
| British Council 形成性评价与课程、教案指导 [3][4][5] | 用学习证据调整教学；前后课应衔接；计划用时可以根据活动实际进展调整 | 先辨别困难，再改变示范、支架或后续任务，课末留下接续记录 | 教师发展文章不是本软件效果的随机试验 |
| Kim & Webb 的二语间隔练习元分析 [6] | 分散练习有总体支持，但受任务、间隔和保持时间等因素影响 | 把提取和复习分布到实际课程中，保持条件与记录透明 | 不证明所有人的课越短越好，也不提供唯一最佳课表 |
| Serrano 的二语练习分布研究综述 [7] | 单项内容的练习间隔与整门课程的强度属于不同问题，结果受情境影响 | 分开处理复习间隔、每次会话时长与每周投入 | 不能把间隔效应推成“整个课程越稀疏越有效” |
| Guskey & Anderman 对掌握定义的讨论 [8] | 正确率必须结合内容、难度、复杂度和任务解释 | 正式标准预先公开，课堂支持看具体错误性质 | 不存在脱离任务的通用“80%等于掌握”定律 |
| European Language Portfolio 的语言学习经历记录 [9] | 计划、反思、自评和可见的学习经历支持学习者参与 | 保存困难、策略、成果及后续目标，便于反思与续学 | 它不规定本项目的数据库、哈希或同步实现 |

Kim 与 Webb 汇总了 48 项实验、3,411 名参与者，报告了二语间隔练习的总体积极效果，同时分析了调节因素；这一汇总不能转换成某个人预期提高多少分或几天毕业。[6] Serrano 的综述提醒，课程强度研究与具体语言项目间隔研究不能混为同一个剂量问题。[7]

机构资料用于借鉴可执行的教学组织方式，研究用于判断原则及边界。稳定编号、只追加事件、课程摘要、预算上限和活动迁移是本项目为解决连续性问题采用的工程措施。**这些来源没有验证本系统整体教学效果。** 仍需通过真实未见任务、延迟保持、现实用途迁移和使用者反馈持续检验。

## 2. 顶层设计：三种不同的变化

| 层次 | 具体内容 | 改变方式 |
|---|---|---|
| 能力目标 | 最终要完成的任务、范围、权重、辅助条件、成功标准与必测域 | 改变时明确说明并创建目标新版本，历史目标与证据保留 |
| 教学课程 | 阶段、单元、课次、活动、材料、前置关系和教学预算 | 可以在授权内修订未来路径，保存后继课程、映射和变更理由 |
| 实际会话 | 今天可学多少分钟、每周安排多少分钟、从哪个活动继续 | 重新排程未完活动，保持逻辑课与有效断点 |

这一区分解决了旧设计过于僵硬的问题：**同一个能力目标需要更多练习时，不必假装目标改变了。** 原目标中的预算是最初承诺；新的课程版本可以用独立教学预算表达当前需要。两者同时保留，让学习者看到为什么增加或减少了工作。

同样，一节课分几次学习不应改变能力目标。一节三十分钟逻辑课分成两个十五分钟会话，仍是一节课。第一次已完成的活动保留，第二次从准确断点接续。重启、提取与反馈可能需要额外时间，因此不能保证两个短会话在所有条件下与一个长会话完全等价。

## 3. 学习者没跟上时，系统怎么决定下一步

教师先辨明阻碍，再选最小有效改变。以下是决策方向，不是凭一个分数自动诊断的医学式标签。

| 观察到的情况 | 优先核对 | 教师安排 |
|---|---|---|
| 听力连续失败 | 音频能否播放、音量、刺激条件；看文字后是否理解 | 先修正材料问题，或区分听辨与词义困难；文字帮助后的成功另记 |
| 句子理解困难 | 词义、结构、背景知识或指令是否不清 | 分段解释、给具体示范，再用新材料检查 |
| 有提示时会，独立时不会 | 所需提示和可独立完成的部分 | 保持目标，逐步撤除支架，不把辅助成功记为独立掌握 |
| 核心前置能力缺失 | 后续哪些课实际依赖它 | 有限补强，暂缓依赖分支，继续其他具备条件的任务 |
| 内容已经容易 | 是否有不同情境的独立证据 | 减少冗余练习或提高一个挑战维度，保留验收路径 |
| 每次时间太长 | 是单次时长变化，还是每周总时间也变化 | 立即缩短会话并保留断点，按实际周预算更新预测 |

时间要求不需要先证明能力不足，也不用等待两次失败或两周记录。教师可用一个低负担的短检查澄清原因，但不以重复测试代替教学。支持无效时更换方法，不能反复重复同一个解释。

下一步由教师安排，并简要告诉学习者原因。例如：“你能读懂这段，但正常语速的数字还不稳定。先用这一小段做对比听辨，再回到原课的独立确认任务。”学习者可以提出困难、暂停和时间约束；教师不能把安排教学顺序的责任变成“你想下一步学什么”。

正式测验期间保留原卷、原条件和断点。纠正后的答案用于学习，不能回填为未受帮助的原始成绩。原始测试有缺陷时按独立审查流程处理，不能通过事后改标准制造进步。

## 4. 调整权限：教师可以主动，但要有边界

完整课程接受时，同时记录可由教师直接处理的适应范围与累计新增教学时间上限。系统保存真实接受引用，不要求学习者填技术表，也不自动制造同意。

| 情况 | 如何处理 |
|---|---|
| 同课内改善解释、调整提示、更换等规格材料 | 教师根据观察执行，保留实际材料与支持条件 |
| 已接受策略内的未来重排、有限补强、复查或排程 | 教师保存理由、受影响内容及后续版本，直接推进 |
| 学习者明确要求“以后每次最多十五分钟” | 把该请求作为授权，立即调整会话约束，无须再次询问同一件事 |
| 额外工作超出已接受上限，或与硬期限冲突 | 展示具体工作量与影响，由学习者决定取舍 |
| 目标、标准、费用或新的外部数据权限发生变化 | 形成具体方案并取得相应授权，不能靠普通调课策略代替 |

适应性策略按目标生效，同一目标改了课程版本不会把累计新增分钟“清零”。策略上限是双方约定的管理规则，不能包装成研究给出的最优课时。没有授权的提案保持提案状态，不悄悄执行。

## 5. “会继续学”与“已稳固掌握”分开判断

三项指标各有用途：

1. **活动与课次完成：** 是否按该课要求完成活动、交付作品，并经过完成条件复核。
2. **后续任务准备程度：** 是否满足某条前置关系要求；可以是 `ready`，也可以是 `needs_support`。
3. **正式能力掌握：** 是否满足原目标的独立、未见、任务标准与延迟迁移证据。

同一学生可以完成一节课，但某项前置能力还需要支持；也可以已经具备进入下一项教学活动的准备程度，但还没有正式延迟确认。系统不能把参与、准备与掌握混成一个漂亮百分比。

原有正式能力确认采用两项不同未见任务及至少七天间隔，这是当前版本的公开规则，不是全球统一的唯一标准。它继续适用于最终确认，**不会让每节后续课都等待七天**。仍需补强的前置项只影响依赖它的任务；不相关的可行课程继续推进。

正式 80% 等门槛同样需要在已定义的题目和任务条件下解释。[8] 本次升级不重写现有学习者的原始测验或判分。将来修改评分方法须另作有证据、可追溯的版本变更。

## 6. 目录发生变化，为什么学习不会断掉

每份课程有稳定编号和摘要，后继版本指向旧版并保存课次映射。原事件不修改、不删除。系统区分显示和日程变化与实质学习要求变化：

- 改标题、时长估计、日程或前置关系，不应清空仍相同的课次完成证据。
- 未完成课也保留相同活动的完成记录与有效断点，不只迁移整课。
- 实质材料规格、活动要求或完成条件变化，不能无条件继承整课完成；相同部分继续保留，改变部分需要新证据。
- 实际学习时间跨版本按原事件去重，不能既在旧版算一次又在新版重复算，也不能改版后归零。
- 后续新增真实工作时，当前课程分母可以增加；报告并列展示原始预算和当前预算，解释百分比变化，能力证据不会因此下降。

“目录有版本”不意味着每次换个例句都需要新课程。普通等规格替换记为材料/教学记录；涉及路径或工作量的实质变化才形成课程修订。

### 一个连续调整的虚构例子

课程 L03 包含四项必做活动。学生已完成前两项，第三项独立表达仍依赖提示，随后提出每次只能学十五分钟。

系统先保留前两项与第三项断点，立即将下一次会话限制在十五分钟。教师安排不同的示范与撤除提示练习，并记录具体观察。若还需要额外支持，在已接受时间策略内创建未来课程修订；L03 已完成活动保留，后续直接依赖这项表达的课暂缓，另一项无依赖阅读任务可以继续。

下一次检查若独立表现已满足前置条件，追加准备程度记录并恢复依赖分支；若仍有困难，则记录此次支持没有解决的部分，再决定下一项有限支持。所有决定、原话、尝试和结果留在同一档案，新窗口能够解释为什么这样安排。

这不是把整个课程重新编写，也不是错误达到某个次数后就自动降级目标。

## 7. 时间预测与学习报告如何呈现

报告把几类数字并列显示：原始预算、当前教学预算、当前版本课次/活动进度、跨版本实际有效分钟、剩余工作估计、未来会话安排、正式能力证据和保存状态。

剩余 300 分钟、每周 150 分钟，对应名义工作量约两周；每周 75 分钟则约四周。这只是计算示例，尚未加入重启、复习、延迟任务和实际日历约束。会话排程不会承诺精确毕业日。没有足够时间信息就保留未知，不填虚假的日期。

剩余量根据未完活动与教学需要估计，不是“原预算减去所有花过的分钟”。在一个活动上卡了二十分钟，不能据此宣称相应工作已经完成。长期速度预测需要可比的实际记录，当前明确时间反馈则即时处理。

短会话仍须尊重活动的完整性。输入、练习、复习可以按其设计分段；不能拆分的独立产出或封存测试超过时长上限时，明确显示阻碍，由教师安排可行步骤，不能静默省略或改评分条件。已有学习或准备程度记录变化后，旧预测会提示需刷新，下一次排程另存快照。

动态图和图表用于表达真实数据：实际记录可以显示趋势，尚未进行的学习显示规划，未完成的复查显示待验证。排课、播放视频、参加语音或缩短会话都不产生能力加分。换课程版本造成的分母变化必须有说明，不能连成看似连续增长的折线。

## 8. 实现与跨窗口存档

| 组件 | 本版职责 |
|---|---|
| `adaptive_learning.py` | 建立适应策略、记录决策、检查并输出课程修订、生成会话预测、追加效果复查、计算适应性摘要 |
| `curriculum_runtime.py` | 校验课程、预算和前置关系；保留有效完成/部分活动；计算当前课程与跨版本投入 |
| `adaptation_policies` / `adaptation_events` | 保存授权范围、触发、理由、动作与后续结果 |
| `planning_forecasts` / `active_forecast_id` | 保存各次预测及当前指针，避免覆盖旧承诺 |
| `readiness_events` | 保存特定前置任务的准备程度与证据，与正式掌握分开 |
| 原归档和同步通道 | 将增量合并到新检查点并执行写回、读回与核验；继续使用既有 Drive / Apps Script 方案 |

写命令生成绑定检查点原字节哈希的 `checkpoint_delta`，不会原地覆盖状态。先恢复与校验，再通过现有同步流程写回；真实读回核验前继续报告待同步。预测不是定时提醒，代码生成增量不是云端保存成功。无需为本扩展新增付费服务，也不建立脱离原档案的第二套教学记忆。

没有新字段的旧档案继续可读；没有真实接受记录时不生成适应策略。正在进行的封存测验、原成绩、目标及初测断点继续沿用。个人目标、回答、分数、录音和授权引用保存在私人档案，不写入公开仓库。

精确命令与数据结构见 [教师执行手册](../skills/learn-english-systematically/references/adaptive-teaching.md) 和 [数据契约](../skills/learn-english-systematically/references/data-contract.md)。工具能检查结构、引用和上限，不能替代教师对原作、难度、公平性和具体教学支持的判断。

## English overview

The system uses principled adaptation within a visible, versioned course. Learning goals and assessment standards are preserved; unfinished instruction may change when evidence or learner constraints justify it. The teacher selects the next appropriate activity, while the learner controls goals, time and substantive tradeoffs.

Logical lessons are distinct from actual sessions. A shorter session resumes the same activity chain. Revised teaching budgets do not require inventing a new proficiency goal, and curriculum revisions do not erase valid completed or partial work. Policies have a cumulative extra-time ceiling across revisions. Decisions, authorization, affected work and follow-up outcomes remain in the learner's archive.

Activity completion, prerequisite readiness and independently verified retention are separate. Supported practice can inform teaching without becoming independent assessment evidence. A readiness gap blocks only dependent work; the final retention rule does not impose a seven-day wait before every lesson.

The design draws on Council of Europe adult curriculum guidance, Cambridge's principled adaptation framework, British Council formative assessment and planning resources, and research on spacing and programme intensity. These sources inform principles and limitations; they do not validate this software, its automated judgments, or an individual's completion forecast. Append-only records, hashes, version mapping and authorization ceilings are engineering choices made to preserve continuity and accountability.

## 来源

1. Council of Europe. [Curriculum: adult migrant language education](https://www.coe.int/en/web/lang-migrants/curriculum).
2. Cambridge English. [Teaching Framework: teaching, learning and assessment](https://www.cambridgeenglish.org/educators-organisations/professional-development/teaching-framework/assessment/).
3. British Council TeachingEnglish. [Assessment for learning](https://www.teachingenglish.org.uk/professional-development/teachers/assessing-learning/assessment-learning).
4. British Council TeachingEnglish. [Planning lessons and courses](https://www.teachingenglish.org.uk/professional-development/teachers/planning-lessons-and-courses).
5. British Council TeachingEnglish. [Lesson planning](https://www.teachingenglish.org.uk/professional-development/teachers/planning-lessons-and-courses/lesson-planning).
6. Kim, S. K., & Webb, S. (2022). [The Effects of Spaced Practice on Second Language Learning: A Meta-Analysis](https://doi.org/10.1111/lang.12479). *Language Learning*.
7. Serrano, R. (2022). [A state-of-the-art review of distribution-of-practice effects on L2 learning](https://pressto.amu.edu.pl/ssllt/article/view/35602). *Studies in Second Language Learning and Teaching*.
8. Guskey, T. R., & Anderman, E. M. [In Search of a Useful Definition of Mastery](https://tguskey.com/wp-content/uploads/Mastery-Learning-2-In-Search-of-a-Useful-Definition-of-Mastery.pdf).
9. Council of Europe. [The Language Biography](https://www.coe.int/en/web/portfolio/the-language-biography).

[返回首页](../README.md) · [完整课程设计](COURSE_DESIGN.md) · [教师执行手册](../skills/learn-english-systematically/references/adaptive-teaching.md)

正式阶段、结业与延迟测评保留整体施测条件，排程器不因短会话偏好拆分正式任务；超过当前上限时明确呈现阻碍与可行取舍。预测发生时间不得早于已经保存的学习证据，也不得回退覆盖较新的同目标安排。

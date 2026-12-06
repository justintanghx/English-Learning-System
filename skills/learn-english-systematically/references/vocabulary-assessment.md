# 词汇量测量与教学使用

日常执行优先使用[精简执行](efficient-execution.md)中的浏览器收答、原子批次审阅和自动归档命令。本手册保留完整测量方法；旧逐题API继续兼容，新宿主不再为每题临时编写保存和归档代码。

## 目录

1. [先选择要测的知识](#先选择要测的知识)
2. [两条已经可运行的路径](#两条已经可运行的路径)
3. [教师怎样实施和评分](#教师怎样实施和评分)
4. [报告数量、范围及下一步](#报告数量范围及下一步)
5. [断点、私人档案与另一位学习者](#断点私人档案与另一位学习者)
6. [无代码环境](#无代码环境)

## 先选择要测的知识

需要词汇量结果时，实际施测并给出数值估计及单位。不要用“词汇量不等于整体英语水平”代替测量，也不要从现有语法题、材料词频或几次对话追算一个词数。已有英语诊断成绩照常报告，词汇测量作为额外证据接入；不要求重做已有初测。

先明确是看到词能理解、听到词能理解，还是能主动说写。当前内置的两条路径测**书面接受性词汇**；它们的数量可用于词汇学习安排，不能替代真实听力、口语或完整职业任务的验收。目标若明确要求词汇数量，必须同时约定计数单位、测量工具、适用词表、独立条件和期望标准。词元、词族、词形与词义数不可混算。

独立词汇测量可以先取作答，再解释结果。**正式课程的新内容仍先讲授、示范、解释，再练习。** 不要把词汇测试的流程扩展成“所有学习都先答题”。

## 两条已经可运行的路径

| 路径 | 实际输出 | 适用与操作 |
|---|---|---|
| NGSL 1.2 常用词数量估计 | 在 2,809 个有排名的核心词元范围内，估计认识多少个；给出抽样范围、各段成绩及待教词 | 内置完整词表和官方参考释义；三个频率段随机抽样。默认每段 20 个，共 60 个；可用每段 10 个、共 30 个作较粗估计。让学习者用熟悉的语言说明一个常用含义，教师按冻结规则评分。适合需要从常用词基础入手的人 |
| Nation VST 14k 完整量表 | 140 题原始正确数，乘以 100，得书面接受性词族数量估计；量表上限 14,000 | 从已知公开来源导入完整题本和私用答案，按原顺序施测全部 140 题。可暂停、分块接续；不删高频段或低频段后冒充完整量表 |

NGSL 词表由 Browne、Culligan、Phillips 发布，当前随包保存的数据及释义使用 CC BY-SA 4.0。**本地分层抽样、词义回忆和评分流程是系统实现的开发性测量方案，不冒称已经过心理测量验证的“官方 NGSL 测试”。** 数值来自完整词表上的预先随机抽样与实际回答，不来自“看着眼熟就打勾”的自报。它只覆盖明确的 2,809 词元；词表以外的总量仍需另一种合适测量。

Nation 当前官方说明推荐低于约 5,000 词的 EFL 学习者采用合适的 Vocabulary Levels Test，而不把完整高上限 VST 用作该人群的主要定位工具。系统因此提供常用词数量路径，而不是让初学者被大量罕见词反复挫败。若已完成 VST，即使数值较低也照实报告原始分和数量，同时说明适用性，再把教学放到能实际定位的常用词和目标任务上。

VST 原件明确允许教师和研究者使用。为不将使用许可扩大解释为公开再发行许可，本仓不附完整 VST 题库；`import-vst` 自动取得公开题本并在学习者私人目录建立冻结副本。导入器只读取静态文字与答案数据，不运行网页脚本，不提交个人信息、不带浏览器登录或 cookies。后续施测、评分和续接不联网。网上题本的文字与纸本有少量差异，保存实际来源和 SHA-256，不声称两者字节一致。

2026-12-06 对 140 个答案与作者官方答案逐一核对，发现公开网页版一个错误键：`VST14-12-09`。导入器只对已核对的同一题面应用作者答案，保存原网页答案及修正依据；这项修正发生在新测试开始前。已经封存的旧测试不能暗改评分。若未来题面、选项或答案不再匹配已核对的整卷内容，导入器拒绝启动，须先重新审校。

## 教师怎样实施和评分

### 1. 建立一次独立测量

从技能目录运行，文件放在当前学习者的私人目录。`--learner` 使用档案中已核实的学习者 ID；不要沿用示例身份。

```bash
python3 scripts/vocabulary_assessment.py bank
python3 scripts/vocabulary_assessment.py start --learner LEARNER_ID --per-band 20 --out vocab-session-01.json
python3 scripts/vocabulary_assessment.py next --session vocab-session-01.json --count 5
```

随机样本、参考释义、评分规则、题本版本、来源、词表范围与计划哈希均在首答前冻结。不能看见作答后换成更容易的词，也不能只抽自己已经知道学员不认识的词来估总量。随机种子只用于复算，不是考试难度等级。

先给一个另写的作答格式示例，说明可以用中文或其他熟悉的语言解释含义，不要求写一段正确英文。不得讲解当前待测词、泄露答案、把学习中已经提示后的表现当作独立首答。一次给少量项目；学习者需要暂停就保存。

### 2. 两种作答入口

聊天中逐项保存；每个输出用新的文件名：

```bash
python3 scripts/vocabulary_assessment.py respond --session vocab-session-01.json --item ITEM_ID --answer "学习者实际原话" --out vocab-session-02.json
python3 scripts/vocabulary_assessment.py respond --session vocab-session-02.json --item NEXT_ITEM_ID --unknown --out vocab-session-03.json
```

也可交付无答案的浏览器测量页：

```bash
python3 scripts/vocabulary_assessment.py render --session vocab-session-01.json --out vocabulary-test.html
python3 scripts/vocabulary_assessment.py import-responses --session vocab-session-01.json --responses vocabulary-responses.json --out vocab-session-answered.json
```

页面不包含答案键或参考释义，不发网络请求。它保留首答、在当前浏览器续答并导出 JSON；浏览器存储不可用时明确要求导出。**导出成功不等于已经存入学习档案**，还须接入原有增量归档和读回核验。导入检查同一会话、题本和样本，拒绝改写既有回答。

### 3. NGSL 词义回答须真正审阅

`teacher-review` 是教师专用输出，不直接发给正在测量的学习者：

```bash
python3 scripts/vocabulary_assessment.py teacher-review --session vocab-session-answered.json
python3 scripts/vocabulary_assessment.py rate --session vocab-session-answered.json --item ITEM_ID --correct yes --rater "实际评分者或 AI 及版本" --rationale "原答中的具体含义与冻结参考释义相符；语言小错未妨碍理解" --out vocab-session-rated.json
```

采用首答前冻结的规则：

- 一个准确的普通含义、恰当译义，或能清楚表明普通用法的解释，记正确；不要求逐字复述英文释义。
- 只说“认识”“见过”、答错词义、给出无法判断理解的泛泛例句，不能记为正确。
- 学习者明确说不知道，才按该题不知道计零；没有作答、尚未审阅均保留待处理。
- 参考释义不是全部词义。若原答表达另一种常用且正确的含义，应接受，并在 `--alternate-sense-source` 留下所核对的词典来源；不能因为不等于单一标准中文译词而误判。
- 拼写、语法与口音不是该回忆题的独立扣分项目。边界回答先复核，不猜测学习者“本来应该会”。原作、评分者、时间、理由与原答哈希一同保存。
- 全程未结束前不给当前量表的正确答案；完成后再把实际词义、语块、例句、声音示范和应用练习纳入教学。

### 4. VST 完整施测

```bash
python3 scripts/vocabulary_assessment.py import-vst --out private-vst14-bank.json
python3 scripts/vocabulary_assessment.py start --bank private-vst14-bank.json --learner LEARNER_ID --out vst-session-01.json
python3 scripts/vocabulary_assessment.py next --bank private-vst14-bank.json --session vst-session-01.json --count 5
python3 scripts/vocabulary_assessment.py render --bank private-vst14-bank.json --session vst-session-01.json --out private-vst14-test.html
```

已有源 HTML 时用 `--source-html SOURCE.html` 离线导入。保留题面、选项、题量、顺序与计分单位；明确不知道记录为不作答，不把后来订正补为独立成绩。VST 不使用教师主观改分入口，按封存键计算；如发现题目缺陷，另建审查记录并按正式测评修订流程处理。

作者网站提供普通话双语版本。需要中文选项时优先核对并使用该已发表版本，不让 AI 临时改写选项后继续声称为原版。本版本**未内置或宣称已校准双语 VST**；在未取得可靠的完整双语题本与键时，可立即使用允许中文回忆的内置 NGSL 路径，不把语言条件问题变成“无法测词汇量”。

## 报告数量、范围及下一步

```bash
python3 scripts/vocabulary_assessment.py score --session vocab-session-rated.json
```

在首次解释报告时同时交付：

1. **实测成绩：**已答、已评分、正确数、已评分正确率；别把未答或待审阅记零。一次 30 题已全部完成，就报告这次 30 题成绩，不强迫补到另一个题量才开口。
2. **数量与单位：**完成 NGSL 计划后，按每段人口数乘该段实测正确率，再相加；完成完整 VST 后按原始正确数乘 100。不要把 NGSL 范围内的估计写成全英语词汇总量。
3. **不确定性：**NGSL 使用有限总体超几何分布的区间反演，各段作 Bonferroni 同时 95% 覆盖后求和；零分与满分都保留非零抽样范围，除非真测了整个人口。这个范围只描述随机抽样的不确定性，不涵盖评分错误、词义歧义或作弊。VST 导入器未取得个人校准误差，明确不制造“±500”之类精确范围。
4. **适用条件：**原始作答是否独立、是否用过词典、是否做过同一题本。已知得到帮助或先看过答案的，保留实际答题成绩，另作教学表现；不给独立词汇量认证。
5. **目标补足：**先处理本次确实不知道或答错、且与目标任务相关的高频词、常用义和语块；再结合课文、真实声音、示范与输出组织教学。不要把“还差 600 个”理解为随机背 600 个词即可完成阅读或沟通目标。

比较两次数量时，核对计数单位、词表范围、格式、辅助条件及题目暴露。NGSL 参考释义常常有多个可接受意义，教师评阅的一致性是后续需要持续审查的部分。报告本身不宣称统计范围就是教学达标证据或官方 CEFR 等级。

## 断点、私人档案与另一位学习者

`vocabulary-session-1.0` 保存独立的 `learner_id`、`session_id`、开始时间、题本 ID/版本/哈希、冻结样本、原作和评分。`load_bank_for_session(session, bank_records)` 先按哈希读取随包词表，再从私人档案的 `{payload: bank}` 记录恢复准确版本；不访问网络、不猜测路径。每个不同题本哈希在私人档案保存一次，尤其是来源导入的 VST；这样更换设备、AI 或后续词表更新后仍能复算。

会话每次增量采用新修订，留存旧原作。课程目标变更不清除词汇测量；只有计数单位和测量条件相容时才继续引用，不能复制成一份新测评。另一位使用者建立自己的会话和私人档案，绝不继承示例数据或其他人的词汇数。

## 无代码环境

Chat 版遵守同样的冻结样本、参考释义、原作和报告规则。读取 `assets/vocabulary-instruments.json` 选择工具；没有 Python 时可使用 `assets/vocabulary-ngsl-chat-forms.json` 内的 A 或 B 预抽样题本。两卷均由完整 NGSL 词表随机产生，每卷三段各 20 项，并已保存种子、题目 ID、参考释义、原始来源哈希及逐正确数的区间表。

先记录当前学习者、题本 ID、题本哈希和开始时间，再按固定顺序给 5 个词，**只展示词，不展示教师参考释义**。收齐 60 项首答并审阅后，分别数出三段正确数 `c1,c2,c3`，计算 `1000*c1/20 + 1000*c2/20 + 809*c3/20`，并按随附区间表合计三个下界和上界。交付原分、数量范围和下一步教学，不以没有执行器为由一直不给结果。人工/AI 算术复核应列出三段正确数与计算式，不能声称执行了 Python；未写入档案时交付待归档增量，不伪称已经保存。

预制卷是已冻结的真正随机样本，不是教师临时挑词。不要任意删改当前题本后沿用同一数量解释；若要 30 题方案，在可执行环境首答前另建每段 10 项的会话。再次测量时核对是否已练过同一试卷；A、B 不是已经验证等值的平行量表。能力允许执行时仍优先使用脚本完成条件检查、评分复算、区间与归档。

其他已有受审题本也可按其固定计分规则计算并保留逐题复算证据。不能临时凭感觉选一批常见词再乘成总词汇量。

来源：[NGSL 官方词表、释义与许可](https://www.newgeneralservicelist.com/new-general-service-list)、[Nation 官方测量工具与适用人群](https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/vocabulary-tests)、[VST 规格与计分](https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/vocabulary-tests/the-vocabulary-size-test/Vocabulary-Size-Test-information-and-specifications.pdf)、[VST 作者答案与教师使用许可](https://www.wgtn.ac.nz/lals/media/files/2016/september/fourteen-thousand-vocabulary-size-test-answers.pdf)、[实际导入的 LexTutor 数字题本](https://www.lextutor.ca/tests/vst/)。

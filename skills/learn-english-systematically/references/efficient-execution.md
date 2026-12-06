# 精简执行：把程序事务留在程序中

用于日常学习；解释教学方法或建立新课程时，再查对应手册。完整教学、证据、听说读写、全课程备课和媒体要求保持不变。节省来源是减少重复上下文与机械操作，不能靠少出题、少讲解、换简单评分或不保存实现。

## 一次恢复，按当前任务读取

优先直接使用已挂载的完整技能目录。复制、下载、解压、哈希检查和JSON处理在程序中执行；只把路径、版本、成功／失败与当前任务返回模型。不要把源码、整个词表、音视频base64或完整SYSTEM_PROTOCOL打印给模型。Gemini Full运行命令经 `gemini_runtime.py run --tool TOOL -- ...`；首次或输入改变时自测，无变化则复用严格绑定的成功自测回执，每次仍核验当前文件。`prepare --details` 只用于排错。

从学习者既定位置按ID取得manifest、其指向的检查点与未合并事件，用原 `learning_archive inspect/restore` 核验。旧START_HERE若要求全文读SYSTEM_PROTOCOL，只把它作为档案位置索引，实际教学用当前已安装版本；旧封存测评和学习历史不迁移、不重测。同一Task继续同一阶段时复用已核验本地原件与内容指纹，写云端前仍重读基线并处理并发。

```text
python scripts/learning_context.py context --state STATE.json --purpose vocabulary
python scripts/learning_context.py context --state STATE.json
python scripts/learning_context.py work --state STATE.json --out NEW_WORK.json
```

`context`是身份、断点与动作索引，不是评分依据。`work`把原调度器当前工作单完整保存，只读取这一单需要的材料和原答。不能截断课文或评分依据来满足上下文预算；大材料按教学意义分段，完整证据留文件并按需取回。历史与全课程不要随每次回调重复发送。

## 词汇测量

沿用已冻结会话。新测量NGSL默认三段各20题；仅在事前选择较粗的30题方案时用各10题。VST仍完整140题。一次作答界面的题量和模型调用次数是两回事。

优先交付已有无答案作答页，在页面逐题输入、暂停和续答，减少出题收答时的模型往返；不改变题目、顺序或语义评分。用户继续聊天也可每5词一块，用批次API。页面导出只代表原答文件存在，教师导入与云端保存仍须实际完成。

```text
python scripts/vocabulary_assessment.py start --learner LEARNER_ID --out SESSION.json
python scripts/vocabulary_assessment.py render --session SESSION.json --out TEST.html
python scripts/vocabulary_assessment.py import-responses --session SESSION.json --responses EXPORTED.json --out ANSWERED.json
```

聊天先用 `next --session SESSION.json --count 5` 取得本轮无答案题面和四项绑定，再提交一份 `vocabulary-response-batch-1.0`：`session_id,bank_sha256,plan_sha256,base_session_sha256,responses`。responses只含本轮新回答，每项保留`item_id,answer,unknown,assistance,responded_at`；时间来自真实记录，不补造。可用熟悉的语言解释；不知道须为真实明确反馈。

```text
python scripts/vocabulary_assessment.py respond-batch --session SESSION.json --responses BATCH.json --out ANSWERED.json
python scripts/vocabulary_assessment.py teacher-review --session ANSWERED.json --compact --limit 20
```

审阅包以一次rubric和每项的词、完整参考释义、真实原答供教师逐条判断。准确常用义、译义或合理解释均可，语言小错不单独扣分；不同于参考释义的另一常用义须核查来源。缺答或待审不记零。正式测量完成前不向学习者显示答案。超出当前20项的pending继续审阅，不能静默丢弃。

把真正审阅的结果作为 `vocabulary-rating-batch-1.0` 提交，沿用当前四项绑定，包含真实`rater`与`ratings`，每项含`item_id,correct,rationale`及适用的`alternate_sense_source`。不使用通用理由批量伪装审阅；程序只负责绑定与计分，不替教师判断中文或多义词。

```text
python scripts/vocabulary_assessment.py rate-batch --session ANSWERED.json --ratings RATINGS.json --out RATED.json
python scripts/vocabulary_assessment.py score --session RATED.json --out SCORE.json
python scripts/vocabulary_archive.py prepare --manifest MANIFEST.json --state STATE.json --session RATED.json --out-dir NEW_SAVE --report
```

`prepare`自动生成正确快照修订、时间、增量及候选检查点，不再手写`vocabulary_sessions`封装。重试复用相同文件，已经归档的同一session不重复产生修订。输出保持待同步；沿原唯一发布者完成上传和真实读回。`vocabulary_archive.py queue-plan`根据原manifest、sync-config和实际上传读回观察，分两步生成候选manifest与原同步请求；首次缺候选ID则先上传候选，取得真实ID及hash后续接，不手写队列schema。用`queue-plan --help`核对参数，不把本地比较hash说成已云端核验。使用本次score文件解释原分、频段成绩、数量单位、范围、限制及对应教学，不能只报一个总词数。

## 保存和看板

每块首答和停点必须可靠保存；本地副本、待同步事件、已上传、主指针已发布分别报告。原哈希、身份、冲突检查与读回要求保留。自动上传和发布以既有连接器和同步器为准，不打印整份事件、检查点、manifest和HTML到聊天。

单纯记录作答时不渲染全套看板。测评完成、课末、变更计划或用户询问进度时生成一次；普通续学若已有相同指纹视图直接复用。必要长报告留文件，聊天保留足够成绩解释和教学反馈。不能把页面已显示或程序退出成功当云端已保存。

## 计量边界

Gemini Apps百分比是平台计算额度。UTF-8字节、调用次数、自测次数、API token和Apps额度分别标记；没有实际可比provider usage时，不报告“整次节省99%”。不为凑百分比隐去语义评分、讲解、音频或不确定性。

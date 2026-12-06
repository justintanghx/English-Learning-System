# 视频与语音课程：使用同一目标、课节和证据链

## 目录

1. 选择媒体的教学理由
2. 视频课的完整流程
3. 视频资源、播放器与记录
4. 语音模式与宿主能力
5. 课程接续与测评边界
6. 研究依据与适用范围

## 1. 选择媒体的教学理由

在冻结课程的具体课节中安排媒体活动，写清它帮助学习者观察什么：人物互动与语气、动作与空间关系、流程与先后顺序、数字/日期变化、文本与情境的关系。保留该课的 `plan_id`、`lesson_id` 和 `activity_id`；视频只是材料及活动载体，不另起一套学习档案。

- 听力教学须有学习者实际听到的声音，口语教学须给可听示范和说话机会；纯文本不能替代这些经历。视频按目标选用，不要求每课必有。
- 需要动作、顺序或情境线索时安排相关视频或动态示范；只需查一个词义时可用简短文字或静态图。
- 用短片段、可暂停播放、字幕和回忆任务控制信息量。不要把长视频播放列表当成课程体系。
- 画面、标注与解说应服务于当前目标。装饰性动画、背景音乐和不相关镜头可能增加负担；动效本身不证明教学有效。[M1–M5]
- 根据理解表现选择字幕支持。英文完整字幕可用于建立语音与词形对应；必要的中文解释可在暂停后提供。逐步撤除帮助，并用不同内容检查独立理解。不要把“永远禁止字幕”或“必须双语字幕”写成普适规则。[M2, M3]
- 视频、字幕与回忆问题的长度和数量是教学设计选择，不是研究证明的唯一最优参数。

## 2. 视频课的完整流程

1. **课前定位**：读入同一份档案及固定课节，说明今日目标、视频为何出现、最后要完成什么任务。教师先备妥当前材料，检查实际可播放性、音轨、字幕、许可和替代材料；“计划使用”不等于已交付，不把寻找教材的责任转给学员。
2. **首次理解**：先教授必要词义、语块和完整示范，再进入有支持的视频练习；明确字幕与回放条件。新内容不以未经讲解的问答开场。辅助后表现属于学习过程；学习字幕与正式听力测量条件分别记录。
3. **分段暂停**：在预设语义边界暂停，要求学习者回忆信息、解释变化、预测回应或完成一个小动作。[M1, M4]
4. **针对性讲解**：核对已答各项正误，围绕重点困难重播片段，解释语境义、语块或声音如何对应意思；提供可接受回答、依据和示范，再给修正机会。仅指出“错了”或接着问下一题不构成讲解。
5. **新情境输出**：关闭不再需要的字幕/脚本，用不同人物、时间或条件要求学习者口述、复述、互动或写出回复。该活动仍是练习，不能直接冒充未见正式验收。[M5]
6. **读回与存档**：保留原始回答、播放与字幕条件、教师反馈、下一次无提示任务及断点。核对档案修订后走已有事件、检查点和同步流程。

播放器中的三次暂停示例与 60 秒演示仅用于说明功能。实际课程按课节目标分配时间，避免为了使用视频而缩减独立表达、反馈和延迟提取。

## 3. 视频资源、播放器与记录

### 3.1 材料清单

`assets/video-lesson.example.json` 提供虚构结构示例。每个实际材料至少保存：

- `plan_id`、`lesson_id`、`activity_id`、`media_id`；可附 `plan_definition_sha256` 绑定冻结课程定义。
- 标题、可观察目标、`purpose: teaching`、实际时长、分段时间点和每段回忆问题。
- MP4/WebM 来源、来源检查状态与日期、明确有无音轨、真人/合成声音说明、许可依据及署名。
- 本地媒体的 SHA-256；外部链接若没有取得原始字节，不宣称内容哈希已核验。
- 原始教学规范的 `lesson_spec_sha256`，覆盖问题、字幕、目标、时间点与媒体引用。只有视频字节相同而题目被改写时，原始答案仍不能按新题目悄悄复核。
- 英文字幕时间轴，以及同目标替代内容的稳定 ID 和使用方法。

示例文件中的全零哈希是占位值，不能用于发布或声称已验证。可使用仓库的可选 `tools/build_video_demo.py` 生成真实虚构演示；教学工具本身不依赖视频生成库。

### 3.2 可运行工具

1.4.0 内含三段真正带英语音轨的原创教学视频，位于 `assets/teaching-media-bundle.json`，与旅行、办公、学术写作示例教案绑定。它们是可运行的有限示例，不是为所有学习者预定的课程，也不作为未见正式验收材料。提取不需要网络、FFmpeg 或语音账户：

```bash
python scripts/teaching_media.py examples
python scripts/teaching_media.py extract --id travel --out-dir media/travel
python scripts/teaching_design.py example travel --kind lesson --out travel-lesson.json
python scripts/teaching_design.py render travel-lesson.json --media-root media --out travel-lesson.html
```

`extract` 输出带音轨的 MP4、英文字幕、中文解释和可播放页面，核对随包 SHA-256。声音来自 FFmpeg / Flite 合成，声音质量和学习者设备播放仍需实际检查。课堂播放器先展示教学，相关练习要求学习者确认能听见；播放日志不等于听懂。

为**新目标**制作材料时，先写 `english-teaching-media/1` 教学规范（标题、目的、原创或适用许可、英文解说、屏幕示例、学习者语言解释），再运行 `teaching_media.py capabilities`。宿主具备 FFmpeg 的 `flite`、`drawtext`、`libx264` 与 FFprobe 时，`build --spec MEDIA.json --out-dir NEW_MEDIA_DIRECTORY` 产生实际 WAV、MP4、字幕和核验记录。程序不安装依赖、不联网、不写学习档案。缺少该引擎时可采用宿主实际提供的语音功能或已核对的合法素材；不能输出一个无声音的页面后声称交付了听力课。

原分段视频播放器仍可使用：

```bash
python scripts/lesson_media.py validate --lesson lesson.json
python scripts/lesson_media.py render --lesson lesson.json --media-root ./media --out ./video-lesson.html
```

- `validate` 检查结构、稳定编号、来源协议、许可字段、时间范围及问题关联；不联网，不代表已检查播放或字节。
- `render` 使用 Python 标准库。对本地媒体限制在指定目录内、拒绝路径逃逸并核验 SHA-256，将不超过 32 MiB 的 MP4/WebM 嵌入独立 HTML，便于离线携带。
- 外部媒体使用经授权的 HTTPS MP4/WebM 资源地址；视频网站的观看页面不是可直接播放的媒体地址。Python 不抓取外部媒体。浏览器播放仍受站点访问、编码和宿主能力影响，不能提前保证其可用。
- 播放器提供原生视频控制、可切换英文字幕、文字稿、分段暂停和文字回答。页面不执行任意外部脚本，不向云盘或其他服务器发送学习回答。
- 外部下载、托管或转载按实际许可执行。没有转载许可时保留官方链接；不能为了离线播放擅自搬运受版权限制的视频。

### 3.3 草稿与真实学习进度

下载文件的类型为 `english-media-learning-draft/1`，状态为 `pending_teacher_review`，包含固定课程和课节编号、会话 ID、首次回答、追加的后续尝试、跳过/未答问题、字幕与文字稿使用情况、播放日志、媒体来源与字节核验情况。每次有变化的导出生成同一会话下的新快照修订；内容未变的重复下载保持同一快照。已经记录的首次回答不能被后续修改覆盖。

播放日志是播放器观测，不证明学习者专注观看；播放结束和正确回忆也不自动证明长期掌握。播放器不自动评分，不增加目标掌握率，不自动完成整节课，也不声称云端已保存。关闭页面前下载草稿；页面本身不保证持久保留回答。

教师收到草稿后须核对当前档案、计划定义及课节 ID，复核原始作答和使用条件，把可采信材料保存为证据，再创建标准课节事件。活动的完成与整节课的完成分别处理；无声音或只读字幕的内容不能充当独立听力证据。写入、检查点、读回及同步仍使用系统原有链路，不能由 HTML 绕过。

### 3.4 执行复核与统一归档

```bash
python scripts/lesson_media.py review-draft --checkpoint learner-state.json --lesson lesson.json --draft media-draft.json --review teacher-review.json --out event-media-reviewed.json
```

教师准备 `teacher-review.json`，填入 `learner_id`、原始下载文件的 `draft_sha256`、`decision: accepted`、`reviewer`、`rationale`、`evidence_ref`、`draft_evidence_ref`、`evidence_refs`、带时区的 `reviewed_at`、`status: partial|paused`、`cumulative_actual_minutes`、`activity_completed` 和 `resume_activity_id`。

- `cumulative_actual_minutes` 是教师核对的该会话累计有效分钟，不能直接复制播放秒数。转换器对后续快照只追加超过已记录累计值的部分，避免暂停、续学和多次导出造成重复计时。
- 实际学习的 `started_at` 与导出的 `occurred_at` 必须保留；教师复核时间另外记录。不能把几天后复核的日期当作几天后进行过独立练习，也不能提前完成尚未开放的课节。
- 实际课程必须同时绑定 `plan_definition_sha256`；示例播放器不能直接附加到真实学习者。媒体 ID 要匹配固定课节的内容项、活动引用及视频位置。
- 已有内容的真实文件准备好后，可在复核记录提供 `material_binding`：`content_id`、`source_ref`、`content_sha256`、`verified_at`、`verification_ref`、`reviewer`、`same_spec_confirmed: true`。只有实际核验后才填写；程序追加材料绑定，不修改冻结目录。材料 ID 与课节 ID 分开。
- 输出是标准 `checkpoint_delta` 候选事件，绑定原检查点字节哈希、学习者及修订号。随后运行现有档案校验、恢复、生成检查点和同步流程，并读回确认。此命令自身不写云盘。
- 转换器只更新已复核的当前活动，课节保持 `partial` 或 `paused`。整节课是否完成由固定课程的活动清单和完成规则判断；目标掌握仍由独立、未见及延迟证据规则判断。
- 相同快照重复导入返回 `already_recorded`；相同编号的冲突内容、倒序快照、首次回答篡改或合并后累计时间冲突都会被拒绝。并发情况下重新读取最新检查点后复核，不用覆盖旧事件解决。

## 4. 语音模式与宿主能力

把文字、录音、实时语音看作同一课程的输入输出方式。切换方式时继续同一课节和断点，保留同一评分规则、原始证据要求、复习队列和档案协议。

先检查当前模式是否实际支持读档、代码执行、录音/转写访问、文件写回及同步。网页聊天、任务运行器和实时语音的工具范围可能不同；已连接一个应用不等于语音模式能调用它。

- **支持工具的语音模式**：按文字流程调用相同程序，保存原始输入和教学事件，读回确认后再报告保存成功。
- **不能执行工具的语音模式**：由可执行的文字/任务模式先生成绑定当前课节的语音任务包，语音阶段按该任务练习；回到可执行模式后接收原始录音或可用转写、核对断点、运行同一验证与保存链路。语音过程中只能报告练习及待同步状态。
- **没有可用记录**：保存“本次发生练习”的自报事实及缺失证据，安排必要补录，不捏造逐字稿、评分、学习时长或掌握变化。
- 只有转写时可以观察内容和可见语言组织；发音、声音层面的流利度和真实听辨须有可观察音频。语音识别文本正确不充分证明发音正确。
- 一次只口头呈现当前任务和必要提示。课程目录、详细图表和保存收据仍可在配套文字页面呈现，不连续朗读长表格。

宿主限制不能靠技能文字解除。降级流程应公开说明并保持同一学习链路，不能把“语音可以聊天”当作“实时具备完整工具执行能力”。

## 5. 课程接续与测评边界

- 视频损坏或外链失效时，选择仍能服务该能力的替代材料，保留原课号和未完活动，记录实际内容与条件。听力目标可用适合的真实音频；只有文字时可先作相关读写支持，听说活动仍待完成，不能声称文本完成了原听说目标。
- 已冻结课节的目标、验收标准和课程分母按课程版本管理；材料替换不把过去成绩改成新材料成绩。
- 正式测试与教学素材分开。不得先播放并讲解测试音频再将同题计为未见验收；正式或延迟检索先按冻结条件独立作答，再讲解验证的表达和答案。课堂练习照常提供反馈，辅助后/重做须如实标记。
- 当前学习者仍在基线测评时，继续现有封存题和断点。视频功能可以准备，但不打断测评、不偷换试卷，也不把虚构演示自动写入该学习者档案。

## 6. 研究依据与适用范围

以下是原始研究，不是对本系统完整产品效果的验证。把研究结论与工程默认分开：

- **M1** Mayer, R. E., & Chandler, P. (2001). *When learning is just a click away: Does simple user interaction foster deeper understanding of multimedia messages?* 两项雷电形成动画实验中，学习者控制分段节奏提高迁移表现，保持测验没有同样差异。支持可暂停分段，不证明所有英语视频采用固定秒数都会更有效。https://doi.org/10.1037/0022-0663.93.2.390
- **M2** Montero Perez, M., Peters, E., & Desmet, P. (2014). *Is less more? Effectiveness and perceived usefulness of keyword and full captioned video for L2 listening comprehension.* 226 名大学生观看法语短片；完整字幕在总体理解上优于无字幕和关键词字幕，提供音频片段的细节题未见组间差异。https://www.cambridge.org/core/journals/recall/article/abs/is-less-more-effectiveness-and-perceived-usefulness-of-keyword-and-full-captioned-video-for-l2-listening-comprehension/9AD29F86C1752148FDBB500921922223
- **M3** Lee, H., & Mayer, R. E. (2018). *Fostering learning from instructional video in a second language.* 韩国大学生学习英文南极视频时，带文本的条件在理解与主观难度上有优势，提示二语情境下不能机械套用“字幕必然冗余”。研究考察的是该内容课，不等同于证明长期英语口语增长。https://doi.org/10.1002/acp.3436
- **M4** Szpunar, K. K., Khan, N. Y., & Schacter, D. L. (2013). *Interpolated memory tests reduce mind wandering and improve learning of online lectures.* 两项在线讲座实验支持在片段间插入提取任务，以改善注意与学习。https://doi.org/10.1073/pnas.1221764110
- **M5** Fiorella, L., Stull, A. T., Kuhlmann, S., & Mayer, R. E. (2020). *Fostering generative learning from video lessons: Benefits of instructor-generated drawings and learner-generated explanations.* 196 名大学生的肾脏知识视频实验中，解释所学优于重复观看；动态画图与解释的组合对迁移更有利。不能直接把该效应量套用到所有语言学习者。https://doi.org/10.1037/edu0000408
- **补充作者综述** Mayer, R. E., Fiorella, L., & Stull, A. (2020). *Five ways to increase the effectiveness of instructional video.* 强调相关动态示范、生成性活动、二语字幕及适用条件；不支持增加无关但有趣的镜头。https://doi.org/10.1007/s11423-020-09749-6

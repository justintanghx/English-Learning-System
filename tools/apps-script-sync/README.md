# 私有 Google Apps Script 存档同步器

这个同步器让只能**新建并下载 Drive 文件**的 AI 宿主提交保存请求，由用户自己的私有 Apps Script 更新**原始 `manifest.json` 文件 ID 的内容**。事件、检查点与原答案保留；无需付费服务器、外部数据库或公开写入端点。Google 服务的免费额度仍会限制运行频率和可用性。

代码、配置模板可以公开；真实 `learner_id`、文件/文件夹 ID、作答、成绩和任何凭据不进入源码仓库。真实配置只放在用户自己的 **Script Properties**。本目录的样例和测试全部为虚构资料。

## 边界：一个发布者，多个提交者

**同一份 manifest 只能由一个协调好的发布者写入。** 默认 `publisher_mode=apps_script`：Gemini、ChatGPT 和其他客户端向 inbox 提交不可变请求，Apps Script 发布指针。直接 Drive API/MCP 适配器可以同时安装、上传事件与检查点，但不得绕开队列写同一份 manifest。

[`DriveApp.File.setContent`](https://developers.google.com/apps-script/reference/drive/file#setContent(String)) 可按原文件 ID 替换内容。本实现没有 Drive 跨客户端条件写入或原子 CAS。[`LockService.getScriptLock`](https://developers.google.com/apps-script/reference/lock/lock-service#getScriptLock()) 只串行化**同一个 Apps Script 项目**内遵守锁的执行；它不能阻止另一个脚本项目、人工编辑或 API 客户端同时改写。写前哈希比较和写后读回能发现许多冲突，不能消除比较与写入之间的外部竞争窗口。

本脚本不调用官方 Drive MCP。普通 Apps Script OAuth 令牌不能被假定满足该 MCP 服务的 AI Agent 客户端要求；未验证的路径不会自动降级运行。直接 MCP 的 ETag 条件上传由宿主适配器单独处理。

## 文件与配置

| 文件 | 用途 |
| --- | --- |
| `Code.gs` | 无第三方依赖的 V8 Apps Script；包含纯校验核心、Drive 适配器及手动管理入口 |
| `appsscript.json` | 仅申请 Drive 与本脚本触发器管理权限，无外部网络请求权限 |
| `config.example.json` | 私有部署配置模板，初始停用，默认 15 分钟轮询 |
| `request.example.json` | 请求结构示例；全零哈希和 `REPLACE_*` 必须替换，不能直接用于学习档案 |
| `test_sync.cjs` | 使用 Node 内置模块的本地故障、重试、历史保留和边界测试 |

`ENGLISH_SYNC_CONFIG` 是一个 Script Property，值为完整 JSON。`hub_folder_id` 的直接子文件夹必须包括 `checkpoints_folder_id`、`events_folder_id`、`inbox_folder_id`、`receipts_folder_id`、`journal_folder_id`。固定 `manifest_file_id` 直接位于 hub 内。每个文件只能有一个父文件夹；内容须是原始 UTF-8 JSON 文件，不接受 Google Docs 转换文件、提取的文本摘要或快捷方式。

OAuth 的 `drive` scope 是宽权限，**不等于 Google 强制实施的单文件夹权限**。代码在下载请求引用的内容之前核对父文件夹、类型和大小，并在每个业务阶段进一步核对对应的白名单目录。保管脚本编辑权与 Script Properties；其他人能改脚本就能改变这些应用层约束。

## 部署：先虚构云端自测，再启用真实档案

1. 在本人账号创建**私有、独立 Apps Script 项目**，将 `Code.gs` 放入编辑器。在项目设置打开清单文件显示，用本目录 `appsscript.json` 替换项目清单。不点击“部署为 Web 应用”；此方案没有 `doGet` / `doPost`。
2. 手动运行 `createEnglishSyncSandbox()`，按 Google 页面完成必要授权。这只新建一个名称包含 `FICTIONAL` 的独立测试 hub，配置保存到 **`ENGLISH_SYNC_SANDBOX_CONFIG` / `ENGLISH_SYNC_SANDBOX_FIXTURE`**；不访问生产配置，不建立定时任务，也不删除文件。
3. 运行 `runEnglishSyncSandboxTest()` 两次。第一次应返回 `fictional_cloud_smoke_test_verified` 且 `execution.writes=1`，第二次为同一 revision、`execution.writes=0`。它验证真实 Drive 中的固定 manifest ID 更新、检查点/事件字节保持、读回与回执；它使用简化虚构资料，**不验证教学方案，也不证明真实学习档案已经同步**。
4. 在真实 hub 下建立私有 `sync-inbox`、`sync-receipts`、`sync-journal` 文件夹。保留已有 checkpoints、events 和原 manifest。将 `config.example.json` 的值换成真实、核对过的 ID；保持 `enabled=false`，将完整 JSON 保存到 **`ENGLISH_SYNC_CONFIG`**。配置不会自动从任意云盘文件或请求中加载。
5. 运行 `diagnoseEnglishSync()`。它检查目录、身份、当前检查点原字节哈希和指针，只报告 `content_write_tested=false`。这一步成功不代表已完成写入验收。
6. 让所有宿主采用队列模式，确认没有另一个发布者。先让宿主用正式 `learning_archive.py` / `learning_engine.py` 验证真实事件、原试卷与候选状态，再上传候选和请求。将生产配置设为 `enabled=true`，手动运行 `runEnglishSyncOnce()`。读取回执并核对当前 manifest / checkpoint，成功后才向学习者报告已同步。
7. 需要自动轮询时，**明确手动运行** `installEnglishSyncTrigger()`。它只安装本项目 `runEnglishSyncOnce` 触发器，不会在上传代码、创建 Sandbox 或诊断时自动开启。默认 15 分钟，可将 `trigger_interval_minutes` 设为 5、10、15 或 30。已有触发器不会被悄悄改频率；改频率先运行 `removeEnglishSyncTriggers()` 再安装。

如果 Google 的授权或组织政策阻止运行，就保留请求为待同步，并报告实际阻断；源码和本地测试通过不等于云端已部署。私有脚本的 Google 授权是账户操作，不能通过公开源码绕过。

## 宿主发起的虚构队列端到端验收

完成固定 r1 → r2 自测后，可以让 Gemini 等宿主在同一个独立 sandbox 中提交新的虚构传输事件，验证“宿主上传 → 后台发布原 ID → 回执与字节核验 → 新会话恢复”。这条路径使用 **`runEnglishSyncSandboxQueueOnce()`**，原样调用生产使用的 `EnglishSync.process()`；它不固定 revision，可以从当前 r2 推进到 r3 或后续版本。旧 **`runEnglishSyncSandboxTest()` 只检查最初的 r2 样本**，sandbox 已前进后不要用它判断新请求是否成功。

新入口在同一 `ScriptLock` 内读取 `ENGLISH_SYNC_SANDBOX_CONFIG` 与 `ENGLISH_SYNC_CONFIG`，仅为检查隔离读取生产配置，不读取生产档案。sandbox 学习者必须以 `FICTIONAL-SYNC-TEST-` 开头，后缀只能是字母、数字、`_` 或 `-`，且不同于生产学习者。sandbox 的全部七个资源 ID 必须与生产全部七个资源 ID 交叉无重合；缺少任一配置或发现重合时，在访问存储前拒绝执行。配置、生产 handler 与生产触发器都不被修改。

1. 从私有 sandbox 配置给宿主提供学习者、协议及七个资源 ID，明确这是虚构存储验收。宿主按下方协议下载当前 manifest 与检查点原字节；使用新的稳定请求 ID，上传一个 `fictional_host_transport_test` 事件、新检查点和候选 manifest，最后将请求上传 inbox。保留原始历史与所有既有字段，不增加真实成绩、能力评级或学习进度。
2. 请求上传并读回核验后，显式运行 **`installEnglishSyncSandboxOnceTrigger()`**。它仅创建 `runEnglishSyncSandboxQueueOnce` 的单次触发器，调用 `after(60000)`；60 秒为最短延迟，不保证届时立即执行。重复安装保留已有的一条同名触发器；若发现多条则拒绝添加，生产定时触发器保持不变。
3. 查看实际触发器执行结果，再由宿主读取 `verification-<request_id>.json`、固定 manifest ID 和新检查点原字节。确认请求 SHA、manifest SHA、revision、学习者、最后事件和检查点 ID / SHA 全部绑定一致。`busy`、`pending`、仅已安装触发器或已上传请求均不代表验收通过。
4. 在新宿主会话仅凭 sandbox 配置与固定 manifest 恢复相同检查点和事件；可将同一请求原字节以新 Drive ID 重投，验证原 manifest 字节不变且结果为 `already_verified`、`writes=0`。这验证存储与恢复链路，不冒充真实学习活动。
5. 验收后运行 **`removeEnglishSyncSandboxTriggers()`**，只清理新 sandbox handler 的触发器。若单次执行因为锁忙、服务错误或尚未入队而没有完成，先检查请求与回执，再清理并重新安装单次触发器；不要为重试修改已提交请求的字节，也不要触碰生产触发器。

### Gemini 入队指令模板

将占位符替换为**私有 sandbox**的配置值后发送给宿主。不得将模板中的占位符作为实际 Drive ID 或哈希上传。宿主使用自己已有的创建文件、下载原字节和读取元数据工具；无需具备覆盖原文件内容的能力。

```text
执行一次独立 FICTIONAL sandbox 的存储端到端验收。
配置：learner_id=<SANDBOX_LEARNER_ID>，protocol_version=1.0.1，schema_version=1.0；
hub_folder_id=<SANDBOX_HUB_ID>，manifest_file_id=<SANDBOX_MANIFEST_ID>，
checkpoints_folder_id=<SANDBOX_CHECKPOINTS_ID>，events_folder_id=<SANDBOX_EVENTS_ID>，
inbox_folder_id=<SANDBOX_INBOX_ID>，receipts_folder_id=<SANDBOX_RECEIPTS_ID>，
journal_folder_id=<SANDBOX_JOURNAL_ID>。
request_id=<UNIQUE_ASCII_FICTIONAL_REQUEST_ID>，event_id=<UNIQUE_ASCII_FICTIONAL_EVENT_ID>。

1. 核对 learner_id 的 FICTIONAL-SYNC-TEST- 前缀。按固定 ID 下载 manifest 原字节，
   计算 SHA-256 为 M0；读取其 revision 为 R，current_checkpoint 为 C0。
   下载 C0.file_id 原字节核验 C0.file_sha256，核对身份、协议、revision 与最后事件。
   检查指定目录父子关系；只在这套 sandbox 范围操作。
2. 创建事件：event_id、learner_id、protocol_version、base_revision=R、
   base_checkpoint_sha256=C0.file_sha256、kind=fictional_host_transport_test、
   occurred_at=当前带时区的 ISO 时间。上传为原始 UTF-8 application/json 到 events。
   下载核验原字节 SHA，记录真实 ID 与 SHA；不生成学习成绩或能力结论。
3. 深拷贝旧检查点，保留全部旧字段和历史，只将 revision 改为 R+1，
   在 event_ids 末尾追加本次 event_id，并在 restoration_history 末尾追加：
   {base_revision:R, base_checkpoint_sha256:C0.file_sha256,
    source_manifest_sha256:M0, applied_event_ids:[event_id]}。
   上传新文件到 checkpoints，读回核验原字节并记下新 ID / SHA。
4. 深拷贝旧 manifest，保留配置和旧字段；revision=R+1，current_checkpoint=新 ID / SHA，
   previous_checkpoint=完整深拷贝 C0 再加入 revision:R，last_event_id=本次 event_id，
   written_at=带时区的 ISO 时间，status 保持与检查点一致。
   若旧 derived_views 存在，仅改 status=pending_refresh、target_checkpoint_revision=R+1；
   其他 derived_views 字段保留；旧字段不存在则不要新增。
   将候选作为独立 JSON 文件上传 inbox，下载核验并记录真实 ID / SHA。
5. 生成 english-sync-request/1 请求，字段严格按本目录 request.example.json：
   request_id、learner_id、manifest_file_id；base_revision=R，expected_manifest_sha256=M0；
   base_checkpoint={file_id:C0.file_id,file_sha256:C0.file_sha256}；
   candidate_manifest={file_id:候选真实ID,file_sha256:候选原字节SHA}；
   events=[{event_id:本次event_id,file_id:事件真实ID,file_sha256:事件原字节SHA}]。
   最后上传 inbox，文件名必须是 sync-request-<request_id>.json；下载核验原字节 SHA。
6. 输出“已入队，待后台同步”和本次请求 ID、请求 SHA、R→R+1、各输入真实 ID / SHA。
   不覆盖 manifest，不伪造回执，不把上传成功说成已同步。保存完全相同的请求字节用于重试。
   后台发布后，只在读回真实 verification 回执、固定 manifest 和检查点并核验全部绑定后，
   才报告“虚构存储链路已验证”。若当前 revision 已继续前进，报告本次历史回执和实际最新状态。
```

## 提交协议

推荐通过相邻目录的 [Drive MCP 宿主适配器](../drive-mcp-adapter/README.md) 生成/提交请求；只有现成 create/download 工具的宿主也能按相同协议提交。

1. 按固定 `manifest_file_id` 下载**原字节**，计算 SHA-256；验证学习者、协议、revision 与原检查点哈希。不能依靠同名文件搜索决定哪个是权威档案。
2. 使用正式存档引擎恢复事件、保留作答与评分、验证状态。生成的新检查点必须是 `base_revision + 1`，旧检查点不能覆盖。
3. 把不可变事件上传到配置的 events，把不可变检查点上传到 checkpoints；用下载后的原字节核验每个 SHA-256。
4. 用 `learning_archive.publish_manifest()` 准备候选 manifest，填入**真实上传 ID 与原字节哈希**。候选放 inbox，不能覆盖固定 manifest。候选保持原配置字段；`derived_views` 若已存在，必须改成 `pending_refresh` 并记录新 `target_checkpoint_revision`。
5. 生成 `request_schema=english-sync-request/1`。`request_id` 为稳定的 8–100 位字母/数字/`_`/`-` 标识，重试复用同一个逻辑 ID 和**完全相同的请求原字节**。请求名必须是 **`sync-request-<request_id>.json`**，最后上传至 inbox 并读回核验。上传请求是“提交”，不等于“保存已完成”。
6. `events` 按检查点新增 `event_ids` 的顺序列出 `{event_id,file_id,file_sha256}`，每次 1–64 个。每个事件的 learner、protocol、base revision、base checkpoint 原字节 SHA 都须一致。检查点最新 `restoration_history` 必须绑定本次 base revision、base checkpoint SHA、source manifest SHA 和新增事件 ID。
7. 查询 receipts 中 `verification-<request_id>.json` 或 `sync-status-*.json`。只有绑定该请求哈希、manifest、学习者、revision 和 checkpoint 的 `status=verified` 回执，加上当前指针核验，才说明这个保存完成。下一次学习始终重新读取固定 manifest，不能把旧回执当作“目前仍停留在这个 revision”的保证。

完整请求结构见 `request.example.json`。哈希是下载文件的原字节哈希；不要对格式化 JSON、解析后重序列化文本或连接器提取摘要计算哈希。请求中的 URL 不被脚本访问。

## 保留历史与重试行为

同步器验证存储一致性，并保留旧历史结构：`goal_versions`、`observations`、`assessments`、`sessions`、`learning_items`、`event_history`、`restoration_history`、原诊断内容及未知扩展不得被删改；诊断续学游标和现有引擎允许的当前偏好可推进。它不重算成绩、不解释题目、不校准能力等级，**不能替代正式学习引擎的状态语义、事件来源与试卷验证**。

### 课程修订与教学时间预算

`curriculum_plans`、`lesson_events`、`voice_sessions` 保持只追加，已保存记录连新增内部字段也不能就地改变。课程可以在同一学习者、同一目标下追加已批准的新版本，`active_curriculum_id` 随修订链前进；原课程和原作答保持完整。跨目标沿用父课程必须绑定下节说明的已接受目标修订；没有该记录、退回已被替代的课程或没有批准依据的替换均被拒绝。

课程仍使用 `schema_version=1.0`。新课程修订可以附带可选 `teaching_budget`，明确记录原目标哈希、各单元新的教学分钟、原因、授权引用与授权时刻。发布器检查预算仍绑定原目标封存哈希，授权引用等于本次 `change.approval_ref`，授权时刻等于 `change.approved_at` 的同一时刻，并位于前后课程封存时间之间；单元分钟必须为有限正数，至少 `0.1`。**增加教学时间不会修改目标标准、原成绩或已获得的掌握证据。**

这里的云端检查范围是身份、引用、不可变历史与发布指针。正式 Python 引擎仍负责完整课程摘要、单元覆盖、课时合计、先修关系、活动等价性、调整授权范围与证据含义。脚本不会用 JavaScript 序列化结果重算 Python 的课程封存哈希，也不会把时间预算、日期或课程完成率解释成能力等级。

### 目标协商与正式终测适用性

`goal_proposals` 保存可审阅的变更方案，`goal_revisions` 保存已经接受的目标与课程转换。两者使用唯一 ID，并严格保留已保存的数组前缀。提案本身不改变当前目标；切换当前目标须在同一候选中提供唯一的新接受记录，绑定前后目标、前后课程及其封存摘要、原提案摘要、接受时间与学习者的明确要求。课程历史映射须与所接受的提案一致，不能在发布时增加未复核的来源。

目标变更清空当前排程指针，之后按新目标的未完成工作建立新预测。恢复旧方向也建立新修订，不能把档案直接指回旧目标、旧课程或旧检查点。旧的测评、初测小块、活动断点和实际时间始终保留。

纯 `curriculum_restructure` 可在提案中包含经过明确复核的 `final_applicability`，引用原正式终测及其摘要、比较条件摘要与复核记录；接受记录必须原样保留这份引用。发布器检查原测评确为已有 `final`、来源目标存在、复核早于提案且晚于测评，以及范围与条件匹配声明。它不复制一份新的测评、不重写旧分数，也不在 JavaScript 中判定目标能力等价性。

可选 `assessment_applicability_events` 记录 `revoke_reference` 或 `withdraw_source`。撤销引用须绑定接受版本及原终测，撤回来源须绑定原终测；记录包含复核人、原因、证据引用与时间。所有事件只追加，原始 assessment 保留。正式 Python 引擎核对完整对象摘要、能力标准与模态、验收范围、材料暴露、后续失败和争议，并计算当前结业资格；云端回执仅证明该检查点按协议保存成功。

### 目标测评、课堂与词汇测量记录

发布器支持 `goal_referenced_v1` 新目标及以下可选扩展。旧档案可以不含这些字段；首次加入后，每次发布都保留完整的旧数组前缀，拒绝重复记录 ID、删改原答，或给已封存记录悄悄增加内部字段。改变测评模式须建立新的目标定义，不能修改既有目标。

| 扩展 | 发布器核对的传输绑定 |
| --- | --- |
| `goal_assessment_plans` | 同一学习者、正式或诊断预留目标、封存摘要、唯一能力及任务 ID；显式目标摘要须匹配原目标 |
| `goal_assessment_attempts` | 原计划 ID/摘要、目标、测评轮次与任务；同一轮的分块不能重复原任务或改变测评身份 |
| `goal_assessment_reviews` | 已保留的原作答块与任务、原答及前次有效分数摘要、复核时间；原分与原答不改写 |
| `teaching_courses` / `teaching_lessons` | 原测评计划、目标、课程及节点；已接受课程保留实际接受引用，关联正式目录时须属于同一目标 |
| `teaching_sessions` | 原学习者与课包、从零连续的会话修订；新快照保留全部旧事件、原答、条件和时间顺序 |
| `vocabulary_banks` / `vocabulary_sessions` | 私人题本与样本摘要、学习者和会话；新快照保留原答案及既有评分，内置题本版本由 Python 核验 |
| `education_events` | 报告摘要、原课程节点，或明确的测评任务可用/延期记录 |
| `active_teaching_course_id` | 可由空值激活或切换到当前目标下已接受的课程；接受新目标时可清空待备课，或指向新目标课程，旧课程和断点继续保留 |

目标切换仍须通过前述已接受的 `goal_revisions`；仅修改教学课程指针不能绕过该要求。教学课程的冻结成绩依据、完整摘要、内容质量、教学步骤、评分及词汇数量由正式 Python 引擎验证。JavaScript 不重算 Python 规范 JSON 摘要，也不把传输回执解释为教学或结业验收。

**已部署的旧发布器需要更新 `Code.gs`。** 旧版会把 `active_teaching_course_id` 当作不可变扩展，拒绝从已有空值激活课程、切换课程或在改目标后清空指针。最小更新是替换同一个私有 Apps Script 项目的 `Code.gs` 并保存；继续使用原 `ENGLISH_SYNC_CONFIG`、manifest ID、文件夹和既有触发器，无需重新建档、重设权限、改共享或部署为 Web 应用。不要为绕过旧发布器而删除检查点字段。

更新后可手动运行纯内存 `testEnglishEducationCompatibility()`，预期 `status=fictional_education_compatibility_verified`、`checks=7`、`drive_writes=0`。它检查新指针与历史绑定，不读取任何配置或云端档案，不安装触发器。真实队列发布仍按原流程核对候选、回执与原 manifest；代码更新及该自检本身不表示已完成云端保存。只追加上传的 Drive MCP 宿主适配器保留完整 JSON 字节，无需为这些扩展改接口。

### 自适应教学与排课预测

以下扩展均为可选，旧档案不必为了继续保存而补造记录。一旦记录已保存，后续候选必须逐条、完整保留原数组前缀；已保存数组内每条记录的 `id` 唯一。重复事件的幂等重放由正式档案引擎先去重，不能在检查点里堆积重复记录。

| 扩展 | 发布器核对的绑定与保留要求 |
| --- | --- |
| `adaptation_policies` | 学习者、目标封存哈希、明确接受引用、先接受后记录、同一目标的记录时间不倒退；政策跨该目标的课程修订保留 |
| `adaptation_events` | 原课程与目标、原因及触发证据、授权引用、后续复查引用；修订关联直接后继课程，排课关联指定预测，跟进关联原干预 |
| `planning_forecasts` | 课程 ID 与封存哈希、原检查点 SHA 格式、基线 revision 不越过当前档案且在同一课程下不倒退、时间约束与范围基本形状 |
| `readiness_events` | 原课程中的课节、该课程生效期间的记录时间、非空证据引用、`ready` 或 `needs_support`；不会自动生成掌握证据 |
| `active_forecast_id` | 指向数组中最后一条匹配当前目标和当前课程的预测；没有匹配预测时才可为 `null`，不能回指旧预测 |

课程修改后，旧预测保留在历史中；若新课程还没有预测，显式将当前预测指针设为 `null`。同一课程继续学习后，原预测也可能因为新增学习记录而过时；发布器容许保存这段真实过程，不强迫每一条学习记录同时生成新排课。可选 `progress_sha256` 在云端仅校验哈希格式，正式 Python 引擎负责核对其与当前课程、课节记录和 readiness 记录的关系，并向界面明确报告预测是否已过时。

同步器校验事件与预测发生在所引用课程的生效期间；旧课程被后继版本替代后，不能继续用更晚的时间向旧课程追加干预或排课。修订事件可恰好发生于新版本封存时刻。政策授权引用须匹配原接受记录，修订授权引用须匹配该课程变更的批准记录，排课授权引用须匹配预测的学习者时间偏好请求。

这些是**发布一致性检查**。单次活动是否可以拆分、完整课程覆盖、先修准备度、哪些课应暂缓、累计新增教学时间是否仍在批准范围内、排课分钟合计、能力掌握与教学效果，均由正式 Python 校验器和教学流程负责。宿主提交前仍须通过这些完整校验；云端成功回执只证明指定检查点已被发布，并不认证其中的教学效果。

升级已有私有脚本时只替换 `Code.gs`，保留现有 Script Properties、固定 manifest ID 和原有唯一生产定时触发器；本次功能不需要重新安装触发器。可先运行课程、自适应、目标变更和终测适用性的四个纯内存自测，分别检查 6、12、7、9 项，共 34 项。它们只使用虚构内存对象，不访问 Google 服务、不读写生产配置、不写 Drive，也不增加或删除触发器；这证明代码内的发布检查可运行，**不替代真实 Drive 传输或正式学习进度同步的验收**。

| 情况 | 处理 |
| --- | --- |
| 同一请求 ID、完全相同字节被上传成多个 Drive 文件 | 合并为同一逻辑请求；成功后保留并归档各副本，不重复写 manifest |
| 同请求 ID 的内容不同，或同基线存在不同有效候选 | 留在 inbox，写 `pending_sync` 状态；不自行选优、不自动合并 |
| 写 manifest 前 | 先保存并读回不可变 journal，绑定请求哈希与旧 manifest 原字节；再次验证所有引用文件 |
| manifest 已写，但回执尚未写成功 | 下次以 journal + 当前候选哈希恢复，补回执，不再写一次 manifest |
| 旧请求被重试而 manifest 已继续前进 | 已有有效回执时只完成归档；无回执且不能证明结果时留待调解，绝不向旧版本回退 |
| 回读不一致、目录越界、哈希缺失、事件身份不符 | 保留输入和已存在 journal，报告待同步，不产生成功回执 |
| 成功 | 固定 manifest 保留原 ID；request/candidate 移入 journal，事件/checkpoint 留原位；不删除学习历史 |

`verification-<request_id>.json` 与已有仪表板的 `scope=archive_pointer` 核验回执兼容。它绑定 `learner_id`、`revision`、`manifest_file_id`、`checkpoint_file_id`、`checkpoint_sha256`、`last_event_id`、`verified_at`，并保留请求 SHA 与发布时 manifest SHA。`derived_views=stale` 表示报告页面需从新状态重新生成；指针核验本身不代表 HTML 已刷新。

待同步状态的 `status_schema` 是 `english-sync-status/1`，状态为 `pending_sync`，含 request file ID / 原字节 SHA、观察到的 manifest SHA 和原因。文件名按这些绑定信息去重；同一故障的反复轮询不会每次都创建新文件。它们是保留的历史记录，后续有效成功回执可结束同一请求；不要把任意旧 pending 文件视为当前失败。当 Drive / 配额故障连状态记录也无法写入时，输入仍保留，返回 `status_record_pending=true`，宿主不得声称已持久化错误回执。

## 配额、轮询与运维

Google 官方 [Apps Script 配额](https://developers.google.com/apps-script/guides/services/quotas) 当前列出消费型账号的触发器总运行时间 **90 分钟/日**，额度按用户计算、可能变更，达到任何关联服务额度都可能暂时不可用。因此默认采用 15 分钟轮询；它是目标间隔，不是实时同步或最长延迟承诺。[可安装触发器](https://developers.google.com/apps-script/guides/triggers/installable) 需要创建者授权，并在其账户权限下执行。

每次最多发布一个逻辑请求，主动执行预算约 150 秒；当前单文件上限 1 MB、待处理请求上限 100、inbox 枚举上限 500 文件。小型个人学习档案通常适合；达到上限会停留待处理，不能通过丢弃旧学习记录绕过。网络延迟、Google 配额、授权撤销或触发器暂停都可能延后保存。需要即时提交可手动运行一次；不需要新建付费服务。

`writes` 仅表示成功返回的 manifest 写调用次数。写调用抛出错误时，服务端可能已经写入；`write_attempted=true` 与 journal 用于后续核验，不能把 `writes=0` 直接解释为“云端绝对没有变更”。暂停或改配置前应先等待本脚本执行结束。

| 手动函数 | 作用 |
| --- | --- |
| `testEnglishCurriculumCompatibility()` | 纯内存虚构课程修订检查，不访问 Google 服务或生产状态 |
| `testEnglishAdaptiveCompatibility()` | 纯内存虚构自适应历史、预算、预测指针及准备度绑定检查，无云端写入 |
| `testEnglishGoalChangeCompatibility()` | 纯内存提案、明确接受、跨目标课程及历史绑定检查，无云端写入 |
| `testEnglishFinalApplicabilityCompatibility()` | 纯内存终测引用、撤销、来源撤回与原答案保留检查，无云端写入 |
| `diagnoseEnglishSync()` | 只读检查生产配置，报告实际触发器数量；不测试内容写入 |
| `runEnglishSyncOnce()` | 取得 ScriptLock 后处理一次队列；未启用/非本发布模式时不写 |
| `installEnglishSyncTrigger()` | 仅在 enabled 且 apps_script 模式下显式创建一个定时触发器 |
| `pauseEnglishSync()` | 在锁内把生产 enabled 设为 false，触发器后续执行不发布 |
| `removeEnglishSyncTriggers()` | 只删除本项目中本处理函数的触发器，不碰其他任务 |
| `createEnglishSyncSandbox()` | 显式创建独立虚构云端测试，不配置生产 |
| `runEnglishSyncSandboxTest()` | 验收最初固定 r2 自测；仅在 sandbox 尚未继续前进时重复运行 |
| `runEnglishSyncSandboxQueueOnce()` | 交叉检查 sandbox / 生产资源隔离后，使用同一发布核心处理一次虚构队列 |
| `installEnglishSyncSandboxOnceTrigger()` | 显式创建最短 60 秒后运行的单次 sandbox 触发器，不改变生产计划 |
| `removeEnglishSyncSandboxTriggers()` | 仅删除新 sandbox queue handler 的触发器，保留生产与其他任务 |

切换到直接 API/MCP 发布前：暂停脚本、移除其触发器、确认无正在执行的发布、处理或明确保留待调解 journal，然后把 `publisher_mode` 改为 `direct_api`。直接发布者重新读取最新原字节及服务支持的 ETag 后才能写入。切换回 Apps Script 则先停止直接发布者，再重新读取基线、诊断、启用；未处理的分支不可简单改 revision 或哈希强行发布。两个模式可以安装在同一系统，但不能无协调地同时写同一 manifest。

## 本地测试

在仓库根目录运行：

```sh
node tools/apps-script-sync/test_sync.cjs
```

测试覆盖原 ID 发布、原字节验证、身份/目录/格式限制、历史保留、同请求副本合并、分叉、旧请求、journal/receipt 的多个失败断点、pending 去重、超时和适配器越目录预检；另覆盖通用 sandbox 的 r3 发布和幂等重试、全部 7×7 资源交叉隔离、身份与配置缺失、项目锁、单次触发器幂等和仅 sandbox 清理。它不需要网络，也不读取真实档案；**本地测试成功不等于 Google 云端已授权、已部署或已同步真实学习进度**。

课程与自适应回归还覆盖已批准预算扩展、原目标与分数保留、四类新历史不可变、唯一 ID、跨学习者/目标/课程拒绝、预测指针换版与空指针边界、预测基线防倒退、政策接受记录、原课程生效期、干预和跟进引用，以及纯内存入口在全部 Google 服务不可用时仍可运行。所有样本均为虚构。

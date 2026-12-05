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
| `diagnoseEnglishSync()` | 只读检查生产配置，报告实际触发器数量；不测试内容写入 |
| `runEnglishSyncOnce()` | 取得 ScriptLock 后处理一次队列；未启用/非本发布模式时不写 |
| `installEnglishSyncTrigger()` | 仅在 enabled 且 apps_script 模式下显式创建一个定时触发器 |
| `pauseEnglishSync()` | 在锁内把生产 enabled 设为 false，触发器后续执行不发布 |
| `removeEnglishSyncTriggers()` | 只删除本项目中本处理函数的触发器，不碰其他任务 |
| `createEnglishSyncSandbox()` | 显式创建独立虚构云端测试，不配置生产 |
| `runEnglishSyncSandboxTest()` | 显式验收虚构原 ID 写回、证据字节和回执，可重复运行 |

切换到直接 API/MCP 发布前：暂停脚本、移除其触发器、确认无正在执行的发布、处理或明确保留待调解 journal，然后把 `publisher_mode` 改为 `direct_api`。直接发布者重新读取最新原字节及服务支持的 ETag 后才能写入。切换回 Apps Script 则先停止直接发布者，再重新读取基线、诊断、启用；未处理的分支不可简单改 revision 或哈希强行发布。两个模式可以安装在同一系统，但不能无协调地同时写同一 manifest。

## 本地测试

在仓库根目录运行：

```sh
node tools/apps-script-sync/test_sync.cjs
```

测试覆盖原 ID 发布、原字节验证、身份/目录/格式限制、历史保留、同请求副本合并、分叉、旧请求、journal/receipt 的多个失败断点、pending 去重、超时和适配器越目录预检。它不需要网络，也不读取真实档案；**本地测试成功不等于 Google 云端已授权、已部署或已同步真实学习进度**。

# Drive 同步与唯一发布者

适用：Gemini 部署 2026.12.06.4；教学版本 1.4.1。沿用自旧版起的单写者存储协议。这里仅定义宿主存储适配，不改变测评、评分、目标、复习或档案协议。安装技能不等于 MCP 已连接、脚本已授权或触发器已运行。

## 1. 每个宿主分别核验

检查当前完整工具库存及实际参数：原始字节下载、创建文件、按原 ID 更新内容、枚举指定目录及分页。Google 官方 Drive MCP 的 `upload_file_revision` 支持内容更新；某些宿主的 `update_file` 只支持元数据。不要把一个工具缺少参数推广为整个 Drive 或所有 Gemini 环境都不能覆盖文件。

官方 MCP 端点为 `https://drivemcp.googleapis.com/mcp/v1`。它需要宿主支持的 OAuth 连接；不能把临时访问令牌写进技能、档案、同步请求、日志或公开仓库。是否能调用工具及读取既有文件，必须用实际结果确认。工具清单可见或连接卡片显示 Connected 并不证明文件授权。

独立测试目录中的虚构文件用于能力验收：创建 → 原字节下载 → 同 ID 内容更新 → 再下载校验；如工具有 `etag`，还须验证旧 token 的提交被拒且当前内容未变。只能使用服务返回的原样 token，不能用 SHA-256 或修订号替代。新 OAuth 应用可能没有旧文件的 `drive.file` 权限；读取失败不能直接解释为档案丢失。

## 2. 读取该学习者的同步配置

在学习者已指定并授权的 hub 中查找唯一的 `sync-config.json`，按原字节读取。它包含 `config_version`、`publisher_mode`、`enabled`、`learner_id`、`protocol_version`、`schema_version`，以及 hub、manifest、checkpoints、events、inbox、receipts、journal 的实际 ID。账户凭据不在此文件中。多份不同配置、身份不符或目录不匹配时暂停发布并保留本次增量，不择一猜测。

供宿主读取的私人配置副本仅用于路由；脚本实际采用其私有 Script Properties。复制了配置文件不能证明后台正在运行。读取最新 manifest 和对应检查点，核对身份、修订及哈希，再检查已有请求和回执。

- `publisher_mode=apps_script` 且 `enabled=true`：宿主上传新记录和请求；**只有配置的一个私有脚本更新 manifest**。即使宿主拥有内容覆盖工具，也不得同时直写该 manifest。
- `publisher_mode=direct_api`：后台发布者须已暂停且触发器停用，方可按原交接协议由有能力的宿主发布。需要原 ID 更新、提交前再读取和提交后字节核验；没有条件写入能力时明确非原子并发保证。
- 配置缺失、未激活或权限不足：维持之前已核验的发布模式；不能证明后台停用及发布者身份时，仅归档本次增量并保留待同步记录，不直写 manifest。不得自行创建另一个同名 manifest、重建学员或改共享权限。

## 3. 队列保存流程

1. 保留本次原始作答、评分与已冻结试卷；沿用当前最新检查点生成追加事件。
2. 在 Full Task 中实际运行当前原版 `learning_archive` 的 inspect/restore 与 `learning_engine validate`，取得合法候选检查点。保留原件；不能由模型重写既有目标、分数和历史。同步器只核验存储一致性，不代替该语义检查。
3. 新事件上传到配置的 events；新检查点上传到 checkpoints。逐一按 ID 下载原始字节核对 SHA-256。所有内容一旦作为证据引用就不再覆盖；修正另建记录。
4. 依据同一份原始 manifest 和原版 `learning_archive.publish_manifest` 生成候选指针。保持未变化字段原样，revision 恰好 +1，previous_checkpoint 绑定旧指针，derived_views 继续标记待刷新。将候选上传 inbox 并下载核验。它应使用独立候选文件名，不叫 `manifest.json`。
5. 建立唯一请求 ID（例如 UUID），上传 `sync-request-REQUEST_ID.json` 至 inbox。字段格式如下；`file_sha256` 一律为对应云端原始字节的 SHA-256。

```json
{
  "request_schema": "english-sync-request/1",
  "request_id": "FICTIONAL_REQUEST_UUID",
  "learner_id": "FICTIONAL_LEARNER",
  "manifest_file_id": "CONFIGURED_MANIFEST_ID",
  "base_revision": 1,
  "expected_manifest_sha256": "SHA256_OF_BASE_MANIFEST_BYTES",
  "base_checkpoint": {"file_id": "BASE_CHECKPOINT_ID", "file_sha256": "SHA256_OF_BASE_CHECKPOINT"},
  "candidate_manifest": {"file_id": "CANDIDATE_FILE_ID", "file_sha256": "SHA256_OF_CANDIDATE_BYTES"},
  "events": [{"event_id": "FICTIONAL_NEW_EVENT_ID", "file_id": "NEW_EVENT_FILE_ID", "file_sha256": "SHA256_OF_EVENT_BYTES"}]
}
```

这些是说明占位值，不能作为实际请求上传。events 顺序必须与候选检查点新增的 event_ids 相同，且每个事件明确绑定基线修订与检查点哈希。

6. 下载请求原字节并核验。调用结果不明时，先按确切请求名和指定父目录查询并分页，再核对已有字节；相同内容复用，不生成新 request_id 盲重试。相同请求 ID 的不同字节是冲突。
7. 只在取得匹配的成功回执及当前 manifest 后报告完成。核对回执 `scope=archive_pointer`、`status=verified`、学习者、请求 ID/请求哈希、manifest ID、revision、checkpoint ID/hash、manifest_snapshot_sha256；当前指针已更高时，重新核对检查点、原事件内容及其哈希，确认已合并相同事件再解释为后续修订。仅有相同 event_id 不充分，不能回退。

**上传请求后可能需要等待下一次触发。** 不能阻塞课程无限等待；告诉学习者“记录已上传并核验，指针等待发布”，保留请求定位与下一项学习任务。触发器间隔、执行配额、授权失效或停用可能延迟发布。后台状态以真实配置和执行结果为准，不承诺实时或永久运行。

## 4. 错误、冲突与恢复

读取 receipts 中与请求绑定的 pending 状态；保留原输入，区分缺权限、哈希不符、陈旧基线、重复身份与竞争候选。后台异常不应要求用户重新答已归档的题目。

manifest 已前进时，从最新检查点和未合并事件重新 inspect/restore；不能把旧候选的 revision 改成较大数字直接覆盖。遇到相互矛盾的真实回答或任务状态，报告具体冲突后再处理。脚本的局部锁不阻止人工、其他 MCP 或另一个 Script 项目直接写同一文件，因此唯一发布规则是必需条件。

脚本先写准备日志，再更新原 ID，随后读回并生成回执。若提交成功后回执生成失败，下次依据准备日志和当前字节恢复，不再次加 revision，也不把 manifest 回滚。正常运行保留旧检查点和事件，不把“新建文件再删除旧入口”作为默认发布策略。

## 5. 报告与可验证的保存状态

报告使用已核验的不可变检查点和独立回执；主指针发布不等于 HTML 或资料镜像已经刷新。无法覆盖现有报告时，可以上传带修订号的新报告并交付该文件链接，明确旧固定链接仍是旧版；不得谎报旧链接已更新。学习进度以主档及事件为准。

成功回执不是账户权限证明或数字签名。下次会话仍应重新读取当前数据；不能因旧回执存在就忽略后来修改、撤销权限或新事件。此适配不授予其他用户访问私人档案，也不把真实资料带入公开源代码。

实现与部署说明位于本仓 `tools/apps-script-sync/` 和 `tools/drive-mcp-adapter/`。除非已实际完成并验证安装，按“代码已准备、连接或后台待启用”报告。

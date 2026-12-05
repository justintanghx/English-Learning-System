# Google Drive MCP 宿主适配器

本目录把英语系统接到 **Google 官方 Drive MCP**，不启动自托管服务，不安装第三方依赖，也不存储 OAuth 凭据。需要 Python 3.10 或更高版本。

**默认模式：宿主只追加事件、检查点、候选和同步请求；[Apps Script 同步器](../apps-script-sync/README.md)是正式 `manifest.json` 的唯一发布者。** 本 CLI 没有任意工具调用或直接覆盖正式 manifest 的命令。唯一暴露的内容替换验收，只操作探针刚刚创建的虚构测试文件。

## 当前状态与真实能力边界

- 本目录包含可执行客户端、离线模拟测试和接入说明，不包含 OAuth client、访问令牌、个人 Drive ID 或上线回执。
- 本轮 Gemini 既有连接的完整库存核查发现 12 个 Drive 工具，未发现 `upload_file_revision`；已有 `update_file` 仅提供 ID、标题、父目录参数。这是该连接当时的能力，不是所有 Gemini 或 Google Drive 的永久限制。
- 官方服务确实提供内容更新工具，但**不能由官方文档或离线测试推定用户的宿主已接通**。须完成下文的真实测试，才能将该宿主标记为可用。
- 此客户端只接收宿主外部注入的短期 token，不执行 OAuth 登录或刷新。持久接续应交给宿主的 Connected App/OAuth 凭据管理；临时任务目录里的 token 不能当长期部署方案。
- 若服务要求交互授权、form elicitation 或其他服务器回调，此最小客户端会停止，交由支持相应能力的宿主处理。它不会自动批准、绕过权限或切换到另一端点规避批准。

## 1. 先复用已有连接，再考虑增加连接

向正在使用的 AI 请求完整工具发现，至少检查以下能力及参数。工具名可能带宿主前缀；必须查看真实 schema，不可凭名字猜测。

| 能力 | Google 官方工具 | 关键参数/返回值 |
|---|---|---|
| 按目录与完整文件名查重 | `search_files` | `query`、`pageToken`、`pageSize`；完整读取全部分页 |
| 按 ID 查元数据 | `get_file_metadata` | 输入 `fileId`；返回 `id`、`parentId`、`mimeType`、`etag` |
| 读取原始字节 | `download_file_content` | 输入 `fileId`；返回 base64 `content` |
| 新建原始 JSON 文件 | `create_file` | `title`、`parentId`、`textContent`、`contentMimeType`、`disableConversionToGoogleType` |
| 按原 ID 更新内容 | `upload_file_revision` | `fileId`、`textContent` 或 `base64Content`、`contentMimeType`、`etag` |

已有连接能完成这些操作时直接使用它。不为更换工具重新建学习者、重做初测、复制出另一个正式 manifest，或扩大云盘共享范围。原文件属于普通 JSON/blob；不要转换成 Google Docs，否则无法直接用原始文件字节哈希核验。

Google 的 `tools/list` 可以在未登录时成功，故“列出工具”与“账户已授权、能更新目标文件”必须分开记录。[官方设置及故障排查](https://developers.google.com/workspace/guides/configure-mcp-servers)

## 2. 官方服务与 OAuth 接入

| 项目 | 设置 |
|---|---|
| Server URL | `https://drivemcp.googleapis.com/mcp/v1` |
| Transport | Streamable HTTP |
| Authentication | Google OAuth 2.0 |
| Google Cloud 服务 | `drive.googleapis.com` 与 `drivemcp.googleapis.com` |
| OAuth client | 静态 Client ID 与 Client Secret；勾选 **Use this client for an AI-powered agent** |
| 默认计费层 | **Standard Tier**；不要启用 Scaled Tier |

推荐单人使用 Google Cloud **Personal mode onboarding**：选定/创建自己的项目，配置宿主实际提供的回调 URI，核对 AI-powered-agent 选项，完成 Google 显示的政策与授权步骤。Personal mode 仅对该 Google 账户有效，无须另做多用户应用验证。[官方 Drive MCP 设置](https://developers.google.com/workspace/drive/api/guides/configure-mcp-server)

Google OAuth 不提供 RFC 7591 Dynamic Client Registration。Gemini 可在网页端 Settings → Connected Apps → Custom apps 添加 URL；展开 **Advanced features → Show more** 输入静态凭据。**回调 URI 必须从该宿主实际界面取得**，不要照抄 Claude、Antigravity 或猜测 Gemini 的地址。完成后用 `@` 明确选择该连接。当前 Google 帮助文档有地区、账户、语言及 History 条件，实际是否可用以账户界面为准。[Gemini 官方 Custom Apps 说明](https://support.google.com/gemini/answer/17209137)

权限选择以目标文件为准。官方示例使用 `drive.readonly` 与 `drive.file`；后者仅能写应用创建、打开或经文件选择器授权的文件。新建 OAuth client 不会自动获得旧档案写权限；新客户端对旧文件返回 404/403 时应核对授权，不能据此宣布档案丢失。需要更宽范围时，由宿主展示明确的 Google OAuth 授权页，不能把凭据或会话 cookie 写入仓库。[Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Web OAuth 客户端若只拿到在线 access token，可能约一小时后需要重新登录。由宿主支持 `access_type=offline` 或 `offline_access` 并安全管理 refresh token；本适配器不生成、不保存和不刷新 token。[官方刷新与认证排查](https://developers.google.com/workspace/guides/configure-mcp-servers)

### 零新增账单

截至 2026-12-05 的 Google 官方规则，Standard Tier 默认免费，不需要 Google Cloud Billing account 或信用卡。GA Workspace MCP 每项目、每产品每天最多 5,000 请求，部分工具内部计作多次请求；超额度应等待或减少请求。**不要为这个个人学习系统启用 Scaled Tier、购买服务器或自动申请付费扩容。** 这不改变 AI 宿主自身的套餐和地区限制。[官方使用层级](https://developers.google.com/workspace/guides/quota-usage-tiers) · [官方定价说明](https://developers.google.com/workspace/guides/quota-pricing)

## 3. 运行离线测试

在仓库根目录执行：

```sh
python -B -m unittest discover -s tools/drive-mcp-adapter -p 'test_*.py' -v
python -B tools/drive-mcp-adapter/drive_mcp.py --help
```

测试仅使用内存中的虚构 Drive 服务，不发网络请求、不读取真实档案、不创建云端文件，也不需要 token。覆盖同 ID 内容更新、Unicode 原始字节、旧 etag 拒绝、错误服务行为、入队与发布的区分、基线冲突、回执绑定、目录限制和凭据错误脱敏。

## 4. 宿主能力验收

### 凭据注入

有原生连接器时，直接调用其工具即可，不必运行 Python 客户端。需要在宿主运行此客户端时，令牌必须由该宿主的受支持凭据机制注入环境变量 `ENGLISH_DRIVE_ACCESS_TOKEN`；也可用 `--token-env VARIABLE_NAME` 指定变量名。不要把 token 当命令行参数、贴入聊天、提交到 Git 或写入学习档案。不要通过浏览器 cookie 提取令牌。

只读工具发现可以不提供 token：

```sh
python -B tools/drive-mcp-adapter/drive_mcp.py discover
```

该命令输出 `tool_discovery_only`，明确保留 `authenticated_file_access_verified: false`。如果 schema 缺失，不要凭空添加参数；先查看当前工具原文与宿主支持情况。

### 独立虚构文件验收

在私有 Drive 新建专用测试文件夹，确认与学习档案隔离。宿主完成授权并注入 token 后，把占位 ID 替换为该测试文件夹的真实 ID：

```sh
python -B tools/drive-mcp-adapter/drive_mcp.py probe --test-folder-id TEST_FOLDER_ID --allow-test-writes
```

探针依次执行：

1. 验证目标确为文件夹，并检查全部必要工具参数。
2. 创建仅含虚构数据的 JSON，禁用 Google 类型转换。
3. 下载 base64 原始内容，核对 SHA-256、父目录与文件名。
4. 读取真实 `File.etag`；按同一文件 ID 上传第二版内容。
5. 读回核对第二版字节与新 etag。
6. 用已经过时的第一版 etag 尝试写入不同的虚构第三版；必须得到 `FAILED_PRECONDITION`。
7. 再次读回，确认第二版仍然完整。

成功只表示该连接、该时点、该测试文件的能力得到验证；尚不证明旧档案的具体授权或正式同步已完成。测试文件保留供检查，不自动删除。若失败或网络中断，先在专用文件夹检查实际结果，不盲目重试；超时并不代表服务端一定没有写入。

etag 是服务返回的不透明 token，必须原样保留；不是 revision 数字、内容 SHA 或客户端拼接值。[官方 `upload_file_revision` 契约](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/upload_file_revision)

## 5. 默认队列集成

私有配置复用 [同步器配置样例](../apps-script-sync/config.example.json)，保存在仓库外。两端必须使用同一 learner ID、原 manifest ID 和白名单目录。`publisher_mode` 必须为 `apps_script`；正式提交时本地配置的 `enabled` 也须为 `true`。本地配置只是期望值，还需实际完成 Script 安装与授权；不能由此声称触发器已运行。

先用既有 `learning_archive.py inspect/restore` 核验原件、恢复支持的增量，并用其 `publish_manifest()` 函数准备候选。**此适配器不生成分数、不重建目标、不更改教学规则，也不替代 canonical 引擎的完整数据验证。** 旧档案、事件和已冻结试卷保持原字节。

保存顺序如下：

1. 下载并核对最新 manifest 原字节及其检查点；保存基线哈希。
2. 将新的事件与检查点分别上传白名单目录，逐个读回核验。
3. 用实际检查点 ID/哈希生成候选 manifest，上传至 inbox，名称为 `manifest-candidate-REQUEST_ID.json`。
4. 生成 `sync-request-REQUEST_ID.json`，并提交 inbox。**此刻仍是 `pending_sync`。**
5. Script 验证候选、事件、基线和来源后，发布到原 manifest ID，再生成回执。
6. 宿主按回执 ID核对请求、候选哈希、最新 manifest 和检查点。派生报告的刷新状态独立核验。

### 上传不可变材料

以下 ID、文件路径都是占位。`REQUEST_ID` 使用一次保存操作固定的唯一标识，例如 `save-20261205-UUID`；重试不得静默生成新的业务请求 ID。

```sh
python -B tools/drive-mcp-adapter/drive_mcp.py upload-json --config PRIVATE_CONFIG.json --role event --file NEW_EVENT.json --request-id REQUEST_ID
python -B tools/drive-mcp-adapter/drive_mcp.py upload-json --config PRIVATE_CONFIG.json --role checkpoint --file NEW_CHECKPOINT.json --request-id REQUEST_ID
python -B tools/drive-mcp-adapter/drive_mcp.py upload-json --config PRIVATE_CONFIG.json --role candidate --file CANDIDATE_MANIFEST.json --request-id REQUEST_ID
```

上传返回的实际 `file_id` 和 `file_sha256` 才能进入请求。工具使用 `disableConversionToGoogleType: true`，保留输入 UTF-8 字节，读回检查原始 SHA-256。新建前按完整文件名与白名单父目录读取全部搜索分页；存在同名字节完全一致的文件则复用原 ID，同名异内容则拒绝。候选和请求也查 journal，避免已被 Script 归档后重建。搜索与新建不是原子事务，两个同时运行的宿主仍可能产生完全相同的副本；Script 负责同 ID 同字节业务请求的幂等归并。调用结果不明时先通过原生连接器核对目录和已知 ID，再从断点继续，**不要盲目重新上传来猜测第一次是否成功。**

事件索引是私有 JSON 文件，按新检查点 `event_ids` 中新增事件的顺序列出：

```json
{
  "events": [
    {
      "event_id": "event-FICTIONAL-ONLY",
      "file_id": "ACTUAL_UPLOADED_EVENT_ID",
      "file_sha256": "REPLACE_WITH_ACTUAL_64_LOWERCASE_HEX_SHA256"
    }
  ]
}
```

离线构造请求，不触网：

```sh
python -B tools/drive-mcp-adapter/drive_mcp.py prepare-request --config PRIVATE_CONFIG.json --base-manifest BASE_MANIFEST.json --candidate-manifest CANDIDATE_MANIFEST.json --candidate-file-id ACTUAL_CANDIDATE_ID --events-index EVENTS_INDEX.json --request-id REQUEST_ID --out sync-request-REQUEST_ID.json
```

该输出必须为新路径；不覆盖旧请求。其 schema 与同步器一致：

```json
{
  "request_schema": "english-sync-request/1",
  "request_id": "FICTIONAL-REQUEST-0001",
  "learner_id": "FICTIONAL_LEARNER",
  "manifest_file_id": "ACTUAL_ORIGINAL_MANIFEST_ID",
  "base_revision": 3,
  "expected_manifest_sha256": "BASE_RAW_SHA256",
  "base_checkpoint": {"file_id": "BASE_CHECKPOINT_ID", "file_sha256": "BASE_CHECKPOINT_RAW_SHA256"},
  "candidate_manifest": {"file_id": "UPLOADED_CANDIDATE_ID", "file_sha256": "CANDIDATE_RAW_SHA256"},
  "events": [{"event_id": "event-FICTIONAL-ONLY", "file_id": "UPLOADED_EVENT_ID", "file_sha256": "EVENT_RAW_SHA256"}]
}
```

此展示使用不可执行的哈希占位，以免被误当成真实学习档案。`prepare-request` 会生成正确原始字节哈希；候选和事件的文件 ID必须来自已核验的上传。

提交和回执核验：

```sh
python -B tools/drive-mcp-adapter/drive_mcp.py submit-request --config PRIVATE_CONFIG.json --request sync-request-REQUEST_ID.json
python -B tools/drive-mcp-adapter/drive_mcp.py verify-receipt --config PRIVATE_CONFIG.json --request sync-request-REQUEST_ID.json --receipt-file-id ACTUAL_RECEIPT_ID
```

新请求提交前再次检查远端 manifest、候选、事件和检查点的原字节与白名单目录，只新建同步请求。返回 `queued_pending_sync` 不等于保存完成；相同请求已存在时返回 `request_exists_verify_receipt` 并复用 ID，仍须核验回执。成功处理的请求与候选由 Script 移至 journal，保留文件 ID 和内容；回执位于 receipts，名为 `verification-REQUEST_ID.json`。

回执校验要求 `request_sha256` 与本地请求原字节一致，`manifest_snapshot_sha256` 与候选原字节一致，并实际重读原 manifest 与检查点。如果 manifest 已被后续学习推进，本命令会保守拒绝当前一致性检查；重新恢复最新档案，并单独核对历史回执，不能把旧回执包装成“当前仍为该修订”。回执是该次核验记录，不是数字签名，也不证明报告已刷新。

### 可直接交给 Gemini 的最小执行指令

> 使用已有的英语学习档案与既有连接器，先完整检查工具 schema。默认 publisher_mode=apps_script，不直接更新正式 manifest。先按原协议核对基线并恢复增量；将新事件、新检查点和候选上传各自白名单目录、禁用类型转换、读回核对原字节。用 english-sync-request/1 创建唯一请求并放入 inbox。新请求入队时只报告“记录已归档，指针待发布”。只有 Script 回执与原 manifest/检查点读回一致后，报告主指针同步完成。遇到基线变化、权限不足或工具缺失保留已有记录与文件 ID，从断点恢复，不重测、不新建正式 manifest、不删除旧档案。若需要使用 Python 适配器，仅接受宿主受支持凭据机制注入的短期 token，不提取 cookie，不要求把 token 发到聊天中。

## 6. 直接 MCP 发布只用于显式维护模式

官方 MCP 的内容更新能力也可用于停用队列后的人工维护，但本最小 CLI 不开放正式 manifest 更新入口。需要直接发布时：

1. 暂停 Script/删除其触发器，确认没有仍在执行的任务及未调解 journal。
2. 将双方配置明确切换为 `direct_api`，停止队列提交。单改本地 JSON 不足以暂停云端脚本。
3. 重新读取原 manifest metadata/字节/metadata，核对两个 etag 相同及完整基线哈希。
4. 通过支持交互授权的官方 MCP 宿主，向同一 ID 调用 `upload_file_revision`，传入真实 etag 与已验证候选原字节。
5. 若 `FAILED_PRECONDITION`，停止并重新恢复当前档案；不去掉 etag 重试。成功后读回，核对同 ID、原字节、指针和检查点，再生成独立核验记录。
6. 恢复队列前处理遗留请求/日志，再切回 `apps_script` 并重新启用单一 Script。

Apps Script 默认 DriveApp 内容写入没有在本项目中确立跨服务 CAS 保证；ScriptLock 只保护同一脚本的执行，不能锁住外部 MCP、别的脚本或人工修改。**不能同时启用 Script 单发布者与外部直接 manifest 写入。** 本适配器也不将 REST 请求里的 `If-Match` 冒充已验证的 Drive media-upload 原子契约。

## 7. 失败处理与验收记录

| 结果 | 处理 |
|---|---|
| 工具发现成功 | 继续做真实授权与独立测试文件验收，不宣称已部署 |
| `authentication_required` / `permission_denied` | 在宿主 OAuth 流程核对服务启用、scope、AI-agent client 与目标文件权限 |
| `host_interaction_required` | 用原生 MCP 宿主完成需要的批准；本工具不自动回答批准请求 |
| `file_sha256_mismatch` / `baseline_changed` | 保留候选与事件，重新读取基线并检查冲突，不覆盖后来进度 |
| `failed_precondition` | 使用旧版本条件的写入被拒绝，重新读取并核对，不无条件重试 |
| `queued_pending_sync` | 等待 Script 处理并核验回执，仍不算主指针完成 |
| 传输超时或结果未知 | 先检查同目录、请求 ID、已知 file ID 和 Script journal，禁止盲目重新上传 |
| 达到免费额度 | 减少轮询或等待重置，不自动切付费层 |

真正上线后，在私人部署记录中保存日期、宿主/连接器、探针结果、测试文件 ID、Script project ID、publisher_mode、触发器状态和一次真实队列回执。不要把这些个人 ID、学习内容或凭据提交公开仓库。换聊天窗口后至少恢复原档案并验证读取；临时计算环境重建不应要求重建 Drive 档案。

## 一手技术文档

- [Google Drive MCP 配置](https://developers.google.com/workspace/drive/api/guides/configure-mcp-server)
- [Google Workspace MCP 认证、DCR、Apps Script 限制](https://developers.google.com/workspace/guides/configure-mcp-servers)
- [Gemini Custom Apps](https://support.google.com/gemini/answer/17209137)
- [新建原始文件与转换开关](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/create_file)
- [精确文件名、父目录查询与分页](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/search_files)
- [同 ID 内容更新与 etag](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/upload_file_revision)
- [元数据](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/get_file_metadata) · [原始内容](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/download_file_content)
- [Drive REST v3 files.update](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/update)
- [免费 Standard Tier](https://developers.google.com/workspace/guides/quota-usage-tiers)
- [MCP Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) · [MCP 初始化](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)

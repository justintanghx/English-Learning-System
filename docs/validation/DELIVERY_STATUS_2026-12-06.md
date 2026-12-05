# 2026-12-06 交付状态与接续记录

日期：2026-12-06，Asia/Shanghai。候选教学版本 1.3.0，部署标识 2026.12.06.1。

## 当前结论

最终实现、测试及 Gemini/Apps Script 原位部署已完成；**最终源码尚未成功推送至本 PR，main 尚未合并，GitHub Release 尚未发布**。工作执行环境离线、执行连接返回 502，浏览器能力随后不可用，阻断了最后发布步骤。本文件与研究文档通过仍可用的 GitHub 连接器保存，不能被当作最终实现已在该分支上的证明。

PR #12 原候选代码提交为 69fc1493fc736d6bdb25e2705036c11979172b09。该旧提交的 CI 不代表本轮最终实现的 CI。

## 已验证的最终实现

- 323 项仓库 Python、23 项 Drive adapter、65 项 Apps Script 测试，共 411 项通过。
- 隔离安装、verify、9 项注册自检、重复安装 unchanged、34 项索引文件核验及导出运行通过。
- 动态教学独立验收 52/52 项通过。
- 目标变更独立验收 150/150 项断言通过、73 次公开 CLI 调用，12 个功能脚本在正负例执行前后摘要一致。
- 已修复缩小范围后的过期待办、恢复旧目标重复安排半课、跨版本同源活动重复授予完成三项独立发现的问题。
- 未修改真实目标、原答、成绩或初测断点。

正式教学源 32 文件；canonical SHA-256：
6e52bfc3b1c9797bb180a99ce87b2e0195e38ea748cf83a3227c8dc001815495

技能源 Git tree：
42984bdec54fc845f28122d436b1ba3cff94f6a7

离线前全部暂存内容的预期整仓 tree：
c31e1d6b82560ad9b683c03a577a4eec40b8a98b

最后一项 tree 创建调用因执行环境替换丢失结果；随后经 GitHub GET 核查，预期 tree 返回 404。不能假定最终源码已被接收，也不能直接合并旧 PR。

## 已生成并安装的包

| 包 | 字节 | SHA-256 |
| --- | ---: | --- |
| learn-english-systematically-full-1.3.0-2026.12.06.1.zip | 411044 | 61b95b91ac45847920bee8009cfd93072e03a76344a9d57dcb15c2771a3793c1 |
| learn-english-systematically-1.3.0-gemini-chat-2026.12.06.1.zip | 134026 | 2231609962fb3df9e6f56bf0d4a66e80dafa9494edf30e577218dd2305924923 |

Full 38 文件、37 清单资源、32 canonical 文件、11 工具入口。
Full manifest SHA：250b72a52e45bf439a5c68ddb72e76c6065e24bb9b7668cdd4ebb1c696b422ba。
Runtime SHA：1af8710ffa55ada08846e2217cdc2e26a238ac00d5eacc11f16ef0d4451ef4c1。
Chat 20 个教学资料文件，不含 Python 脚本。

离线后尝试保全安装包时，文件上传同样因执行服务 502 失败；没有可确认的新增文件附件。包已在 Gemini 原技能中安装并启用，不应重复重建或替换为旧包。

## 实际宿主证据摘要

### Gemini Full

原技能已原位更新并启用。新无附件 Task 取得安装的 38 个文件，37 个 integrity 资源及 32 个 canonical 文件摘要全部匹配；prepare ready，9/9 自检通过。12 条 runtime 命令退出 0，包括 init、validate、metrics、render、课程校验、goal selftest/metrics、adaptive metrics；其中三个模块仅运行 help，不能描述为完整功能流程的宿主验收。

### Gemini Chat

原技能更新并启用，20 文件原包回读通过。独立新聊天列出 20 文件并累计读取 9 份规则正文，七组情境最终回答正确。状态为 **passed_with_followup_corrections**：首次漏列 runtime-recovery，曾把上传与字节核验、无回执与未发布混淆；追问后纠正。不得写成首次全部通过，也不得将模型口头回答等同于程序执行。

### 原 Apps Script

Code.gs 重载后及所有验收结束后均完整读回一致：
80,090 bytes，SHA-256 b6045c35e8276a5c7e44edb052bc4ab87311d3d4f6fbb63fd18037af6fb0ba8f。

云端实际执行课程 6、自适应 12、目标变更 7，共 25 项纯内存 checks，无 Drive 写入或配置/触发器变化。

原源码备份已保留，其 SHA-256：
b2229b1ce5c5f10df0eebf380effcf70f930c177d236aa73cd86ae67a1467789。

### 隔离虚构云端往返

- 旧 bootstrap 与本轮请求同基线 r3 时，发布器正确返回 competing_candidates，固定主指针发布次数为 0。
- 仅将本轮冲突请求和 candidate 可逆移到既有虚构 journal，保留 ID、名称、全部字节及修改时间；未删除资料。
- 原 bootstrap 经原发布器实际推进 r3→r4，verified、writes=1；13 项回执绑定检查通过。
- 新 transport 请求实际推进 r4→r5，verified、writes=1；独立原字节与 12 项绑定核验通过，其他教学事实逐字段不变。
- 完全相同的 921 字节请求重复提交后，返回 already_verified、writes=0；主清单及原回执保持原字节和元数据。
- writes 指固定主清单的发布次数；journal、status、receipt 和请求归档另计，不应解释为全部云对象零写入。

### 换窗口冷恢复

另一个无附件新 Full Task 从安装资源和云端原件恢复 r5；9 项 prepare 自检及 6 条 runtime 命令通过。5 个云对象 SHA 与独立原字节核验一致。半课恢复为 paused，act-video 已完成，实际 4 分钟，从 act-output 继续，下一课仍等待必要前置。archive_pointer verified；派生视图准确保留 pending_refresh/stale。该过程未增加学习事实，也没有执行新的目标接受或回滚。

### 生产保全

三项原配置字符串全部不变；原唯一生产定时触发器仍为 runEnglishSyncOnce / Head / 每 15 分钟。生产 manifest 仅做元数据核验，其身份、大小、摘要和修改时间均与基线一致。未读取真实答案、手动执行生产发布、新增权限或触发器。

## 恢复环境后的确定接续步骤

1. 找到原工作区中已暂存的最终源码、测试、包与匿名宿主记录，先检查实际字节；不要从摘要重写代码或重新诊断学习者。
2. 比对本文件记录的 canonical、技能 tree、包与 Code.gs 摘要。保留原工作区，合入本 PR 的这份状态文档与研究文档。
3. 将最终源码和四份匿名宿主 JSON 保存到 PR。私有会话链接、Drive ID 和 private-* 记录不进入公开仓库。
4. 对最终提交运行 Ubuntu/Windows CI。没有必要重新改动已验证、同摘要的 Gemini 包或生产配置。
5. CI 及最终差异核对通过后合并 main，创建 v2026.12.06.1 Release，上传两份已验证 ZIP，再读回 tag、提交与附件摘要。
6. 将本状态更新为实际结果；只有完成第五步后才能称为正式发行完成。

本轮是连接中断，不是缺少用户授权，不需要用户重新确认同一开发和发布方案。

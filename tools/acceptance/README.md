# 独立连续流程验收

这两套脚本独立构造虚构目标、课程、原卷和作答，不导入仓库单元测试 helper，不读取真实学习者档案，不调用云服务。所有学习状态变化都经公开 CLI 生成增量，再由 `learning_archive.py restore` 恢复、读回与重复回放。

在仓库根目录运行：

```bash
python3 -B tools/acceptance/final_applicability_acceptance.py
python3 -B tools/acceptance/short_session_continuity_acceptance.py
```

也可用 `--repository /path/to/English-Learning-System` 指向待验版本。每次运行创建新的 `run-NN` 或 `session-run-NN` 目录，保存 CLI 参数及退出码、原始材料、事件、清单、检查点、指标与 HTML 报告；这些生成目录不进入版本控制。

正式终测链覆盖仅提案、接受纯结构重组、原终测引用、不相容标准与范围、过期方案、后续失败及争议、撤销、来源撤回、恢复旧方向和同刻证据顺序。短会话链覆盖三十分钟逻辑课、四分钟半课断点、十五分钟安排、恢复后继续六分钟活动、十分钟实际累计和剩余十五加五分钟排程。

验收在执行前后核验 12 个运行脚本摘要；任何脚本变化或断言失败均返回非零。检查计数包括预期拒绝的负例，不等同于真实教学效果或模型回答准确率。

本目录是执行环境恢复后重新编写的验收，并非丢失旧脚本的字节复原。[最终回执](../../docs/validation/REBUILT_INDEPENDENT_ACCEPTANCE.json)与[说明](../../docs/validation/REBUILT_INDEPENDENT_ACCEPTANCE.md)保留本次实际运行计数及源码摘要。发布进仓库时只调整了默认仓库路径；验收场景和断言保持不变。

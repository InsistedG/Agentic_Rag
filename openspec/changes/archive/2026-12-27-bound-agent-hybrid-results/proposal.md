## Why

受控混合检索的单查询响应边界。当前两路直接取首组，会丢掉额外组并把部分无效值判为空。

## What Changes

在 knowledge/tools/milvus_utils.py 共用边界验证结构与实际 K，保留未受控图、图谱、合法 SDK 回包、原有行级处理和空列表兼容。不变更索引、模型与提示词。

## Impact

PRD-001 B1、ADR-005、006、012，SPEC-099，SC/TEST-323 至 324，TASK-344 至 346。

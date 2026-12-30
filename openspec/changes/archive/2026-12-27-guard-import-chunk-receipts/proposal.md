# Phase 7.46 · 切片入库回执

## Why

ImportMilvusNode 只看第一行向量，insert_count 只记日志。主键数量错误仍会继续到 KnowledgeGraphNode，后者可能先清理同型号资料再用后备标识建图，影响 B1 来源追溯。

## What Changes

- 在切片节点访问存储前核对每行归属和必填字段。写入后整批验证计数与主键，失败阻断后继。
- 使用真实 PyMilvus 编解码与合成空存储验证接口、图和任务状态。保留未知写入状态，不自动补写或清库。

## Capabilities

### New Capabilities

- `import-chunk-receipts`：保护来源主键与图谱处理边界。

## Impact

PRD-001、ADR-006、010、012。收紧异常导入行为，保留现有表结构、接口、默认查询图和成功路径。

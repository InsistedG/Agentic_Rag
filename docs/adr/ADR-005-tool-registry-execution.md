# ADR-005 · 工具注册与执行治理

| 字段 | 记录 |
|---|---|
| 状态 | Accepted · 架构原则 |
| 提出日期、提出人 | 2026-12-18 · 项目负责人与 Codex 讨论，Codex 整理 |
| 适用范围 | [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · 调用参数、分支状态与外发控制 |
| 关联规格与变更 | SPEC-006、SPEC-009 · [Phase 1 提案](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/proposal.md) 仅列前置工作 |
| 决策人、日期、批准依据、版本 | 项目负责人 · 2026-12-18 · 逐项讨论中明确选择本方案 · 原则 v1.0 |
| 替代 / 被替代 | 无 |

## 问题与约束

[向量](../../knowledge/processor/query_process/nodes/search_embedding.py)、[图谱](../../knowledge/processor/query_process/nodes/query_kg.py) 和 [Web](../../knowledge/processor/query_process/nodes/web_search_mcp.py) 各自处理客户端、异常和返回字典。Web 已在 finally 中清理连接，仍缺统一外发决策与状态分类。

## 候选方案

| 方案 | 如何满足目标 | 开发与运行成本 | 兼容性、失败模式与可逆性 |
|---|---|---|---|
| 节点直连 | 沿用现有实现 | 接入便宜，治理逻辑重复 | 错误与空结果难区分 |
| 注册表与统一执行器 | 本地函数、MCP 保留原协议 | 维护描述、适配与公共判据 | 可按工具禁用，无需替换检索器 |
| 全部服务化为 MCP | 统一网络协议 | 增加部署、认证和序列化成本 | 本地推理也受网络状态影响 |

## 推荐决定与后果

Registry 声明工具名、输入输出、权限、数据去向、费用与只读性。Executor 重新校验参数与主体、预留预算、设置时限、记录尝试、规范化 ToolResult。只对明确可重试的只读失败重试。模型不得选择任意端点、查询语句或写记忆工具。调用结果按不可信内容处理。

## 验证、迁移与回退

Phase 1 约束现有分支。Phase 2 用同一组空结果、超时、拒绝、异常和取消契约测试 Local/MCP。检查非法调用未到达客户端，超时资源有界。若适配损失来源或重复访问，关闭该工具，保留安全的原本地实现。

## 用户结论

采用 Tool Registry、Tool Executor、本地和 MCP 适配、结构化 ToolResult 与执行治理。 具体接口、参数和交付门槛随对应阶段送审。

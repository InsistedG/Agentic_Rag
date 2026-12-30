# 模块迁移与回退清单

按调用边界逐步切换。各阶段先固定旧行为和外部调用次数，在相同替身或只读快照对比新投影，最后才切换调用方。[Phase 1 文件表](../../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/design.md) 记录已验收的基线范围。[Phase 2 设计](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)记录已验收的隔离检索改动。下表中后续组件名为职责建议。

| 现有入口 | 保留与迁移顺序 | 替代前必须证明 | 失败时 |
|---|---|---|---|
| [FastAPI](../../knowledge/api/app.py)、[查询路由](../../knowledge/api/query_router.py)、[聊天页](../../knowledge/front/chat.html) | 1 补归属、互斥与终态。4 切换核验后发布。6 引入独立运行及快照 | 同步、SSE、状态、历史、删除和旧客户端错误可解释 | 保留安全校验，必要时只开同步 |
| [Query Graph](../../knowledge/processor/query_process/main_graph.py)、[State](../../knowledge/processor/query_process/state.py)、[BaseNode](../../knowledge/processor/query_process/base.py) | 1 保留拓扑与字典。2 引入分层通道与 Reducer。3 并行调度。6 快照版本 | 旧键映射、乱序合并、失败分支和恢复一致 | 关闭新调度，不导入不兼容快照 |
| [商品确认](../../knowledge/processor/query_process/nodes/item_name_confirm.py)、[提示](../../knowledge/processor/query_process/prompt.py) | 1 保留未决对象。3 分离解析、路由与历史副作用 | 多商品、配件、纠正和重规划不重复保存消息 | 缺项只追问，不退回遗漏对象 |
| [向量](../../knowledge/processor/query_process/nodes/search_embedding.py)、[HyDE](../../knowledge/processor/query_process/nodes/search_embedding_hyde.py) | 1 明确实际 K 和空错。2 通过 Local 适配复用 [编码](../../knowledge/tools/embedding_utils.py) 与 [Milvus](../../knowledge/tools/milvus_utils.py) | 同过滤、相同两层 K、同候选 ID 与分支状态 | 保持修复版原节点，单路可禁用 |
| [KG](../../knowledge/processor/query_process/nodes/query_kg.py)、[Web](../../knowledge/processor/query_process/nodes/web_search_mcp.py) | 1 回填校验与外发控制。2 新执行器复用本地查询和 MCP 调用 | 失效引用逐条隔离、拒绝外发零调用、真实协议另验 | 关闭故障来源，展示缺失 |
| [RRF](../../knowledge/processor/query_process/nodes/rrf.py)、[重排](../../knowledge/processor/query_process/nodes/rerank.py) | 1 成对修复。2 迁移至证据池与局部排序。4 保护关键事实 | 同路一票、跨路可追溯、截断不复活、冲突保留 | 按同一个版本回退融合与消费端 |
| [答案输出](../../knowledge/processor/query_process/nodes/answer_output.py) | 1 标记实际输入和失败。4 拆上下文、草稿、核验、发布与写入 | 不可见证据不能引用，失败与重放不形成成功记忆 | 关闭有风险的发布路径，返回保守结果 |
| [Mongo 历史](../../knowledge/tools/mongo_history_utils.py)、[对话记忆](../../knowledge/tools/chat_memory_utils.py) | 1 作用域与清空。5 由 Memory Manager 包装已有实现，条件比较 Mem0 | 归属、纠正、删除和撤销后不可恢复 | 停止受影响读取，保留隔离与失效凭据 |
| [任务状态](../../knowledge/utils/task_utils.py)、[队列](../../knowledge/utils/sse_util.py)、[任务服务](../../knowledge/services/task_service.py) | 1 区分导入和查询，按实例清理。6 Task Store、Recovery Manager 与 Checkpointer 分工 | 同会话竞争、断流、终态、跨进程恢复与幂等性分别测 | 退回单实例模式，停止新增恢复 |
| [导入图](../../knowledge/processor/import_process/main_graph.py)、[文件服务](../../knowledge/services/file_import_service.py) | 复用现有导入。来源清单、分块缺陷及索引一致性另审 | 同商品多手册和部分写失败，旧索引可回退 | 不切索引，不自动重导 |
| [评测器](../../knowledge/evaluation/retrieval_evaluator.py)、[调参器](../../knowledge/evaluation/recall_optimizer.py) | 1 隔离与逐题记录。后续扩充专项评测和消融 | 新报告保留现有顶层字段，缺失不伪装零分，未污染服务配置 | 隔离存档候选报告，旧报告仅供参考 |

## 发布顺序与所有权

公共请求和事件字段由 API 所有者维护，证据主键由资料快照与适配器共同校验，运行终态由运行管理提交，跨会话事实由记忆策略决定。影子执行不得重复外发、计费或持久化写入，优先重放冻结的工具结果。每次切换保留旧投影、配置版本与失败样本。移除兼容路径前核对调用方、保留期限和回退演练，并另行复审。

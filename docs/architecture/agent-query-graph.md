# 查询图与决策路径

## 现状 · 以编译代码为准

[图定义](../../knowledge/processor/query_process/main_graph.py) 创建全局 query_app。[基类](../../knowledge/processor/query_process/base.py) 包装 process、进度与异常。[状态](../../knowledge/processor/query_process/state.py) 为 TypedDict，服务端向图传入原问题、由可信主体、会话和代次派生的内部作用域、独立任务号和流式标志。公共会话号不直接充当存储键。下图是默认图和 Phase 2 候选共用的拓扑。下表描述 [Phase 1 默认路径](../reviews/phase-1-end.md)，[Phase 2](../reviews/phase-2-end.md) 对相同节点的增量职责另列在后。

```mermaid
flowchart TD
    I["item_name_confirm"] --> D{"已有 answer"}
    D -->|"是"| A["answer_output"]
    D -->|"否"| M["multi_search"]
    subgraph Parallel["固定并行分支"]
        E["search_embedding"]
        H["search_embedding_hyde"]
        G["query_kg"]
        W["web_search_mcp"]
    end
    M --> E
    M --> H
    M --> G
    M --> W
    E --> J["join"]
    H --> J
    G --> J
    W --> J
    J --> R["rrf"] --> K["rerank"] --> A
    A --> Z(["END"])
```

| 实际节点 | 输入与调用 | 输出及现有边界 |
|---|---|---|
| [商品确认](../../knowledge/processor/query_process/nodes/item_name_confirm.py) | original_query、session_id → 历史与记忆、LLM 抽取、Milvus 对齐、按作用域写入 | item_names、rewritten_query 或 answer，附 history 与记忆字段。保留已知主体与配件，仅追问缺项。解析故障走技术失败出口 |
| multi_search / join | 前者返回原状态，后者返回空更新 | 四条静态入边在本图同一轮汇合，不能据此假定任意长度动态 DAG 都会等待 |
| [向量](../../knowledge/processor/query_process/nodes/search_embedding.py) | 改写问题和商品过滤 → BGE-M3 稠密与稀疏、Milvus WeightedRanker | embedding_chunks，两层 K 兼容值 10，可显式启用独立值 |
| [HyDE](../../knowledge/processor/query_process/nodes/search_embedding_hyde.py) | 改写问题 → LLM 假设文档 → 问题和假设拼接做混合搜索 | hyde_embedding_chunks、hyde_doc，兼容 K 为 10，假设文档不能作原始证据 |
| [图谱](../../knowledge/processor/query_process/nodes/query_kg.py) | 去商品名后抽实体 → Milvus 对齐 → Neo4j 种子与一跳 → Milvus 回填 | kg_chunks、kg_triples 及对齐诊断字段。按 INT64 逐项校验，失效引用单独计数，输出 ID 为字符串 |
| [Web](../../knowledge/processor/query_process/nodes/web_search_mcp.py) | 原文与改写相同且命中公开许可清单 → MCP → pages | web_search_docs 含 title、url、snippet。默认跳过，超时或失败单列，连接在 finally 中清理 |
| [RRF](../../knowledge/processor/query_process/nodes/rrf.py) | 四路结果按排名与权重加和 | rrf_chunks，保留通道、位次、独立权重及贡献，同来源同片只投一次 |
| [重排](../../knowledge/processor/query_process/nodes/rerank.py) | 仅融合结果 → 重排与截断 | reranked_docs，含正文与来源、融合和重排分。模型异常按融合序有界降级 |
| [输出](../../knowledge/processor/query_process/nodes/answer_output.py) | 已有答案直接返回，否则按字符预算拼文档、记忆、历史、图关系并调模型 | 可见证据、遗漏、answer 和 outcome。逐条检查 finish_reason，包括无正文尾块。流式 delta 仍提前可见，异常结束、中断和空答不写成功历史与记忆 |

[Phase 1](../reviews/phase-1-start.md) 保留上述边。Web 未获许可时节点可执行控制检查并返回跳过，禁止发外部请求。每路独立报告状态与耗时。正常空返回资料不足，空伴失败返回未完成。有有效正文时允许部分降级。没有任何原片装入上下文时不调用生成模型。只有实际入模的本地片能与图谱回查片对应时才拼接关系，关系与单条片段间的逐项核验仍待后续阶段。现成 answer 这条边尚未实现完整的四类意图路由。

评测入口在批量入图前校验向量与 HyDE 两路实际 K，任一非法即停止。节点保留各自的上限检查。

HTTP 交付只认 answer_output 的显式结果。四类动作为 answer、clarification、insufficient 和 failed。前 3 类对应 completed，技术错误对应 failed。SSE 的 final 只发一次。实际限制和测试见[验收单](../reviews/phase-1-end.md)。

## Phase 2 · 隔离候选的实际路径

[图工厂](../../knowledge/processor/query_process/main_graph.py)调用 `create_query_graph()` 时仍生成默认图。仅[隔离宿主](../../knowledge/test/query/phase2_fixtures.py)按次校验权限和配置，注入独立的 `retrieval` 执行器。宿主在测试进程同时绑定工厂模块和路由模块的 `query_app`，退出时恢复。请求体、问题文本和模型输出均不能切换图。一次请求只执行一套图。

| 位置 | 候选增量与实际约束 |
|---|---|
| item_name_confirm | [投影层](../../knowledge/processor/query_process/retrieval/projection.py)检查输入、授权和单次使用。使用原节点解析商品。澄清或已知失败直接输出，不分配检索次数 |
| multi_search | 仅返回 retrieval_request。一次运行固定 root、第一轮。沿用已有绝对截止，不在分支刷新。按向量、HyDE、KG、Web 的顺序预留，一路至多一次，通常三路，最多四路 |
| 四条检索边 | [目录](../../knowledge/processor/query_process/retrieval/registry.py)先验参数与许可。[适配层](../../knowledge/processor/query_process/retrieval/adapters.py)通过[执行器](../../knowledge/processor/query_process/retrieval/executor.py)和基类 bounded_call 调各节点 process，复用同一组 12 个工作槽。每支只返回本路旧字段、状态及一次结算事件。Web 未获准时不构造客户端 |
| join | 汇总前再次验证四路回执、归属和旧字段。按[证据身份](../../knowledge/processor/query_process/retrieval/evidence.py)排除同键异文，不能只按原位过滤。图谱缺少逐条关系与原片的对应，候选在此清空 kg_triples 并保留省略数，原文仍须回查。授权失败、重复异值或缺失事件均停止本轮 |
| rrf / rerank | 仅从可用池生成 root 局部表。每路取最佳原位，先融合截断，再调用重排。分数有缺失、非有限或模型失败时按融合原序有界降级。无显式标签的单任务不扩召 |
| answer_output | 向原输出节点传旧字段，继续按字符预算决定可见片段。写历史与更新记忆前复核作用域。正常 SSE 仍会先发正文，再发唯一 final。断开订阅不等于取消。取消和撤销不承诺撤回已发内容 |

[配对验证](../evaluations/phase-2-comparison.md)使用模拟模型、编码、存储与重排。多任务、多轮和带标注的双屏互斥只验证离线算法。当前图没有动态计划、语义判定或循环补查。退出隔离进程恢复默认路径，不重放已派发请求。

## 目标 · 单 Agent 控制流

```mermaid
flowchart TD
    S["校验归属与初始化预算"] --> U["授权记忆与实体解析"] --> R{"规则和按需 LLM 路由"}
    R -->|"Direct 或 Clarification"| N["非事实回复或定向追问"]
    R -->|"Fast"| X
    R -->|"Agentic"| P
    subgraph Loop["受限取证循环"]
        P["生成或增量更新计划"] --> V{"DAG 与预算合法"}
        V -->|"是"| X["调度就绪任务与执行工具"]
        X --> E["证据池、融合与重排"] --> G["按事实评分"] --> D{"确定性决策"}
        D -->|"局部缺口且有预算"| X
        D -->|"依赖改变且有预算"| P
    end
    V -->|"否且无法安全回退"| F["保守说明或失败"]
    D -->|"需用户补充"| N
    D -->|"无可证内容或故障"| F
    subgraph Output["发布前检查"]
        C["可见清单与 AnswerDraft"] --> A{"逐项核验通过"}
        A -->|"可限次修正"| C
        A -->|"仍不通过"| F
    end
    D -->|"已有充分或部分可证结论"| C
    A -->|"是"| T["统一终态与结果发布"]
    F --> T
    N --> T
    T --> H["按资格幂等写入记忆"]
```

图省略每步均执行的取消、时限、权限及脱敏事件检查。Fast 只跳过初始计划。无效计划若可缩为获准的固定本地查询，可有界回退，禁止直接执行无效工具。追问、拒绝或失败文案包含商品事实时也须进入核验。

### 何时继续，何时停

| 观察 | 决策与约束 |
|---|---|
| 已撤销、取消或超时 | 停止新增工作，丢弃迟到结果，按运行状态结束 |
| 缺用户可给的必要条件 | 保存已明确项并定向追问，禁止用工具猜型号 |
| 已有适用且无冲突的必要条件反证 | 足以否定指定组合，可跳过无关召回。明确其他方案未知 |
| 同一范围材料冲突 | 优先查版本、作用条件和原文。有预算才补查，无法消解则明确冲突 |
| 已知缺口只需换工具或查询 | 有限 ReAct，只补对应事实。重复动作没有新信息时终止 |
| 新依赖改变任务图 | 仅增量重规划，重验 DAG 与剩余预算，复用仍有效证据 |
| 预算耗尽或无进展 | 核验可支持的部分，说明未知项。没有材料时不编造确定结论 |

详细职责见 [领域契约](domain-models.md) 与 [端到端示例](data-flow.md)。

## Phase 3 已验证的影子路径

[独立宿主](../../knowledge/test/query/agent_preview.py) 仅接合成资料。[AgentGraph](../../knowledge/processor/query_process/agent/graph.py) 的 route 读取外部已解析的 Intent，plan_tasks 直出非取证路径、构造最小快速计划或校验模型计划。schedule 从每轮完成表重算前置，Send 向至多四个 retrieve 分派只读动作。collect 构建全局证据池与每项局部排名，终态仅展示路径和任务统计。模型和重排共享运行时限，影子宿主不写历史。见[受托复验](../reviews/phase-3-end.md)。

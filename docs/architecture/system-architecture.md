# 系统边界与部署视图

## L1 · 目标系统上下文

咨询者关心接法和条件，资料维护者关心资料是否可用。外部系统只接收完成当前动作所需的数据。虚线表示可选调用。

```mermaid
flowchart LR
    U["咨询者"] -->|"型号与使用条件"| S["掌柜智库 2.0"]
    S -->|"追问、进度与有依据的结论"| U
    M["资料维护者"] -->|"产品手册与插图"| S
    S -->|"导入状态与失败信息"| M
    S <-->|"按需解析 PDF"| P["MinerU 解析"]
    S <-->|"获准的文本与图片"| L["语言与视觉模型"]
    S <-->|"存取插图"| C["业务图片存储 COS"]
    S -.->|"获准的最小查询"| W["Web 检索"]
    W -.->|"待核验证据"| S
    S -.->|"脱敏事件"| O["可插拔观测后端"]
```

## L2 · 现有容器与调用方向

当前 [FastAPI 入口](../../knowledge/api/app.py) 同时挂载静态页、导入与查询。下面按单应用进程说明执行边界。框内的 Python 模块并未独立部署。模型端点位置、实例数和网络策略需要到实际环境核对。

```mermaid
flowchart LR
    UI["浏览器 · 导入和聊天"] <-->|"HTTP / SSE"| HTTP
    subgraph App["掌柜智库 · Python 应用进程"]
        HTTP["FastAPI 路由和静态文件"]
        I["文件服务与 Import Graph"]
        Q["Query Graph"]
        Tasks["任务字典与 SSE 队列"]
        BGE["本地 BGE-M3 与重排模型"]
        HTTP -->|"后台导入"| I
        HTTP -->|"同步或后台查询"| Q
        HTTP <--> Tasks
        I --> Tasks
        Q --> Tasks
        I --> BGE
        Q --> BGE
    end
    subgraph Data["文件与数据库"]
        Files[("本地任务目录")]
        Milvus[("Milvus · 切片、实体和记忆片段")]
        Neo[("Neo4j · 图谱")]
        Mongo[("MongoDB · 历史与摘要")]
    end
    subgraph Services["按执行路径调用"]
        PDF["PDF 解析 API 或本地 CLI"]
        Media["VLM 与 COS"]
        LLM["语言模型接口"]
        Web["Web 检索 MCP"]
    end
    HTTP -->|"历史读删"| Mongo
    I <--> Files
    I --> PDF
    I --> Media
    I --> LLM
    I --> Milvus
    I --> Neo
    Q --> LLM
    Q -.->|"仅明确许可的公开查询"| Web
    Q <--> Milvus
    Q --> Neo
    Q <--> Mongo
```

- [上传路由](../../knowledge/api/import_file_router.py) 直接注册 `/upload` 和 `/status/{task_id}`。入口注释中的 `/import` 前缀没有应用到路由。查询借用同一套 [任务状态](../../knowledge/utils/task_utils.py)，对 q_ 查询任务先核验主体、会话代次和任务归属，导入状态另行校验。
- [查询路由](../../knowledge/api/query_router.py) 创建队列并调用图。[评测器](../../knowledge/evaluation/retrieval_evaluator.py) 直接 invoke 图，按样本构造隔离作用域，并以 evaluation 模式禁止历史和记忆读写。真实存储隔离仍需单独验证。
- Milvus 的部署依赖与 COS 业务配图分开管理。MongoDB 已用于会话控制、消息和摘要，仍需独立评估检查点支持、隔离和容量。当前图编译时未传持久化 Checkpointer。

## L3 · 目标查询组件

采用模块化单体起步。各框表示职责，边表示主要调用或数据交接。控制分支与回路详见 [查询图](agent-query-graph.md)。

```mermaid
flowchart TB
    subgraph Control["运行与编排"]
        API["查询入口与授权"] --> Run["运行管理"]
        Run --> Graph["LangGraph 与分层状态"]
        Graph --> Router["实体解析与路由"]
        Router --> Planner["计划与 DAG 调度"]
        Decision["确定性决策控制器"]
    end
    subgraph Retrieve["取证"]
        Exec["工具注册与执行"] --> Pool["证据池与子任务排序"]
        Pool --> Grade["所需事实评分"]
    end
    subgraph Reply["上下文与发布"]
        Ctx["上下文管理"] --> Draft["答案草稿"]
        Draft --> Verify["陈述与引用核验"]
        Verify --> Publish["发布控制"]
    end
    subgraph Durable["状态与副作用"]
        Memory["记忆管理与 Provider"]
        Recover["恢复管理"]
        Store[("Task Store")]
        CP[("Checkpointer")]
    end
    Run <--> Store
    Run --> Recover
    Recover --> CP
    Graph <--> CP
    Graph --> Ctx
    Memory --> Ctx
    Router -->|"快速检索"| Exec
    Router -->|"非事实直答或澄清"| Publish
    Planner --> Exec
    Grade --> Decision
    Decision -->|"局部补查"| Exec
    Decision -->|"增量计划"| Planner
    Decision -->|"可回答范围"| Ctx
    Pool --> Ctx
    Publish -->|"请求提交终态"| Run
    Run -->|"终态确认后按策略写入"| Memory
```

组件间靠结构化输入、受控结果和事件协作。模型提出计划或判断，控制器决定下一步，执行器复核工具授权，发布控制器核验，运行管理提交唯一终态。OpenTelemetry 和脱敏日志跨模块关联，观测故障不能决定业务成败。

## 取舍与增长条件

单进程队列仅适用于当前开发边界。分发到多个 Worker 前要有跨进程归属、排他执行和快照恢复测试。优先验证现有存储能否满足要求，只有出现可测瓶颈再评估 Redis 等扩展。各技术选项和成本见 [ADR 索引](../adr/README.md)。

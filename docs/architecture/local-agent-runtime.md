# 掌柜智库的本机运行架构

2026-12-27，按独立工作树 `codex/agentic-rag` 核对。基线 `5962915` 本身不包含这些变更。查询调用图见 [Phase 7.29](../reviews/phase-7.29-end.md)，合成目录见 [Phase 7.38](../reviews/phase-7.38-end.md)。[受控混合检索](../reviews/phase-7.59-end.md)先核对单查询组数及命中上限，再提取首组。命中记录若同时包含两处 chunk_id，[检索适配器](../../knowledge/processor/query_process/retrieval/adapters.py)只保留编号合法且一致的行。普通预览使用真实编排、合成手册和客户端替身。18770 另启本机模型。[本机混合检索实验](../engineering/agent-checks.md#用合成手册核对本机-milvus-lite)另起 Milvus Lite 临时库，使用本机 BGE-M3 与重排。VMware 上的完整服务、真实业务索引、外部推理、独立保留集与生产准入仍待验证。

需要还原这份工作台代码时，见[本机核验分支与恢复步骤](../reviews/phase-7.57-end.md)。独立恢复后须另配解释器与权重路径。现有运行中的预览只属于原来的开发目录。

## 从实际入口选择路径

|入口|实际装配|用户可以核对什么|
|---|---|---|
|[Qwen 五题工作台](http://127.0.0.1:18771/front/chat.html)|[独立宿主](../../knowledge/test/query/qwen_lite_preview.py)在预编码后加载本机语言模型，五题受限规划通过后预热重排、写入并读回临时库。[单轮入口](../../knowledge/test/query/bge_live_preview.py)在路由前核对原问，服务端固定工具权限。|每次提交重新规划，经真实 Milvus Lite 混合检索、BGE 重排、补查控制和核验后发布。手册及问题为合成，HyDE 文本固定。只支持[五题](../reviews/phase-7.63-end.md)，不接收其他问题。|
|[默认 FastAPI](../../knowledge/api/app.py)|app 挂载导入、静态页和 create_query_app()。未传 query_runner 时，[路由](../../knowledge/api/query_router.py)使用[原始 Query Graph](../../knowledge/processor/query_process/main_graph.py)。|商品确认后可以直接输出，或经向量、HyDE、图谱、Web 四个分支汇合，再 RRF、重排和输出。Web 默认跳过外发。其他分支仍可能访问真实资源，勿当作离线演示启动。|
|[Milvus Lite 命令](../../knowledge/test/query/bge_milvus_probe.py)|[独占临时实例](../../knowledge/test/query/bge_milvus_store.py)以原号写入合成手册。[LiteIndex](../../knowledge/test/query/bge_milvus_index.py)把实际 SDK 请求交给本机 gRPC 服务，核对五片及分数后保留服务顺序。|复用单轮工作台的真实重排、核验与两种交付。规划及 HyDE 文本为模拟，使用进程内 HTTP 客户端。|
|[本机 BGE](http://127.0.0.1:18770/front/chat.html)|[独立预览](../../knowledge/test/query/bge_live_preview.py) 先用 BGE-M3 预编码，再用 [LiveIndex](../../knowledge/test/query/bge_live_index.py) 内积检索与[实时重排](../../knowledge/test/query/bge_live_runtime.py)校验每轮证据池。|规划与 HyDE 文本为模拟。双屏仅 H1、D1/D2/D3/D5、S1、S2，1080p 75Hz。接口仅 A1、B2。[实测与失败处理](../reviews/phase-7.55-end.md)。|
|[单轮设备核验](http://127.0.0.1:18767/front/chat.html)|[workbench_preview](../../knowledge/test/query/workbench_preview.py) 显式装配 create_agent_app、[AgentQueryService](../../knowledge/services/agent_query_service.py)、合成目录和 SamplePlanner。|每次独立调查。可查接口、比较两品或核验双屏，查看原片和每次补查的渠道。|
|[多轮咨询](http://127.0.0.1:18765/front/chat.html)|[MemoryHost](../../knowledge/test/query/memory_preview.py) 通过[对话层](../../knowledge/processor/query_process/memory/dialog.py)处理指代、确认、更正与遗忘。|继承确认过的设备，重新查询资料。预览的 [LocalProvider](../../knowledge/processor/query_process/memory/provider.py) 用进程内 SQLite。|
|[任务恢复](http://127.0.0.1:18766/front/chat.html)|[合成任务宿主](../../knowledge/test/query/recovery_preview.py) 调用 [RecoveryManager](../../knowledge/processor/query_process/recovery/manager.py)，临时 SQLite [任务库](../../knowledge/processor/query_process/recovery/store.py)与[交付图检查点](../../knowledge/processor/query_process/recovery/checkpoint.py)分工。|交付前暂停，刷新后读取、恢复或取消。检索先完成，再保存已核验交付。进程重启可能失去身份和临时数据。|
|[导入状态](http://127.0.0.1:18768/front/import.html)|[导入预览](../../knowledge/test/query/import_status_preview.py)仅使用合成文件与传输，浏览器运行实际进度脚本。|完成、失败和失联三种页面状态。此页不会上传或操作数据库。实际图谱更新与中断处置见[导入链路](import-architecture.md)。|
|[手册对照](http://127.0.0.1:18769/front/compare.html)|[只读宿主](../../knowledge/test/query/manual_comparison_preview.py)启动时读取两组按指纹核对的[实验输出](../../knowledge/test/query/manual_comparison.json)。|展开两次回答和原片。可按[工作台实验](../evaluations/phase-7.44-delivery.md)与[表格异议实验](../evaluations/phase-7.50-delivery.md)在本机权重环境另行复跑。|

单轮 [AgentQueryService](../../knowledge/services/agent_query_service.py) 可由服务端设置 allowed_actions。每一项按轮次、型号、渠道一起授权。未配置时仍按原受控目录，空集禁止全部检索。请求体和规划模型都不能提供权限。[AgentGraph](../../knowledge/processor/query_process/agent/graph.py) 在第一轮和增量的任何 Send 之前审核整份计划，[ToolRun](../../knowledge/processor/query_process/agent/tools.py) 在消耗预算前复核单步。18770、18771 的新进程和 Lite 联测只授权首轮目录内设备的向量检索，以及第二轮 D3 的 HyDE。未授权步骤即使排在依赖末端，也不应触发该批的任何检索。排名后的原片与来源核验继续执行。

默认图的[Web 节点](../../knowledge/processor/query_process/nodes/web_search_mcp.py)要求原问非空，原问与改写结果去除首尾空白后相同，且精确命中[查询配置](../../knowledge/processor/query_process/config.py)的 `WEB_PUBLIC_QUERIES`。默认清单为空，未获准的请求返回 `skipped`。Agent 候选的工具目录不开放 Web。

单轮可用 [Windows 启动器](../../start-workbench-preview.cmd)。多轮与恢复可用[双页启动器](../../start-agent-preview.cmd)。两种脚本的 `--check` 只检查进程归属和页面，`--no-open` 在端口空闲时启动但不打开网页。启动器为新进程设置 24 小时有效期，复用已运行的实例不会自动加载新代码。详见[环境和限制](../engineering/agent-checks.md)。

### 两个咨询页的合成目录

| 入口 | 可问接口的型号 | 可核验的双屏接法 | 条件不全时 |
|---|---|---|---|
| [单轮目录](../../knowledge/test/query/workbench_catalog.py) | A1、B2、C1、T1 | H1 经 D1 至 D5 接 S1 与 S2。接 S5 与 S6 时仅允许 D2。 | 按提示重新提交完整问句，不继承先前设备。 |
| [多轮目录](../../knowledge/test/query/memory_samples.py) | A1、B1、B2、C1、T1 | H1 经 [D1 至 D5](../../knowledge/test/query/decision_samples.py) 接 S1 与 S2 或 S5 与 S6。 | 可按提示补一项扩展坞型号、分辨率或刷新率。A1 与 B 系列比较时可补 B1 或 B2。只给一个型号要求比较时，需重发含两款型号的问题。 |

两页在未标端口时按提问顺序绑定屏幕，第一台核验 VGA 输入，第二台核验 HDMI 输入。两台均用圆括号标注时按端口绑定，可以先写 HDMI 屏。如「S6（HDMI）和 S5（VGA）」仍按 S5、S6 查询。每对括号须完整，单边、错配或重复标注需要重新确认。目录只限定可以调查的接法。能否同时输出还要看相同模式下的手册原片。多轮页的补充范围仅适用于启用了会话补充的[合成宿主](../../knowledge/test/query/memory_preview.py)。

## 单轮核验如何运行

图中实线对应执行路径。虚线表示控制器在相关阶段发送的可选进度消息，不能提前发布正文。GitHub 和支持 Mermaid 的 Markdown 预览可直接显示此图。

```mermaid
flowchart TD
  Q["POST /query · 校验来源、会话和任务"] --> C["AgentQueryService · 目录解析及原问复核"]
  C --> R{"AgentGraph._route 调用 routing.route"}
  R -->|问候或信息不足| T["直接答复或追问"]
  R -->|已确认单品接口| F["预设单步 Fast 计划"]
  R -->|比较或双屏| P["规划客户端生成结构化计划"]
  F --> V{"校验目标、依赖和额度"}
  P --> V
  V -->|拒绝| X["失败或保守退出"]
  V -->|通过| W["按依赖派发可执行任务"]
  W --> E["ToolRun 和 Executor · 向量、HyDE 或图谱"]
  E --> D{"还有就绪任务吗"}
  D -->|有| W
  D -->|无| B["全量证据池 · 去重并隔离同键冲突"]
  B --> K["按任务核对型号、快照、版本和章节"]
  K --> L["子任务 Weighted RRF 和重排"]
  L --> G["grade · 核验各项必要条件"]
  G --> H{"Controller.invoke 调用 controller.choose"}
  H -->|仍缺证且有预算和进展| I["定向补查或增量重规划"]
  I --> J{"校验增量步骤"}
  J -->|通过| W
  J -->|拒绝| A["按已有证据整理上下文"]
  H -->|停止取证| A
  H -->|无法核验| X
  A --> U{"核验结构化草稿和引用"}
  U -->|通过| O["按需反查本次原片的渠道和轮次"]
  U -->|不通过| X
  T --> Z["提交本轮终态 · 同步或 SSE"]
  O --> Z
  X --> Z
  R -.-> S["SSE 执行进度"]
  G -.-> S
```

### 谁负责每一步

|决策|源码、输入和输出|本机边界|
|---|---|---|
|ADR-001、002 单 Agent 与状态|[AgentGraph](../../knowledge/processor/query_process/agent/graph.py) 将 Intent 投影为图状态，按依赖用 Send 派发，merge_rows 合并结果。|每次调用新建图，初始执行和增量执行分开。调度节点会等待上一批派发返回。|
|ADR-003、004 路由与计划|[目录](../../knowledge/processor/query_process/agent/catalog.py)校验型号、角色和条件。[路由](../../knowledge/processor/query_process/agent/routing.py)决定路径，[计划](../../knowledge/processor/query_process/agent/planning.py)校验 Pydantic 结构、目标覆盖和 DAG。|单轮目录只接受受控表达。通用路由支持模型提示，特定接口问题直接按规则处理。合成规划器无法证明真实模型的拆解效果。|
|ADR-005 工具权限|[ToolRun](../../knowledge/processor/query_process/agent/tools.py)按已核对的目标创建请求，经[执行器](../../knowledge/processor/query_process/retrieval/executor.py)取回回执和候选。|每个计划最多 8 步，默认并行宽度 4，每次运行工具预算 12。Agent 允许三种本地检索方式，不开放 Web。|
|ADR-006 证据和排名|[证据池](../../knowledge/processor/query_process/retrieval/evidence.py)按运行、来源、快照、版本和原片号归并。先筛原始归属，再按任务融合、重排。|[已绑定手册版本](../evaluations/phase-7.29-comparison.md)不得回退到无版本资料。未声明快照列的旧集合依赖服务端快照，不能证明外部索引一致。|
|ADR-007 评分与补查|[评分](../../knowledge/processor/query_process/agent/grading.py)核对当前范围与原句。独立反证可以否决组合。未选中的同范围异议可阻止单侧判断。[控制器](../../knowledge/processor/query_process/agent/controller.py)决定继续或退出。|默认最多两次补查，第二次允许增量重规划。缺乏进展、额度不足、无可用渠道等会停止。重新计分使用首轮和新增回执。|
|ADR-008 会话|[MemoryManager](../../knowledge/processor/query_process/memory/manager.py)通过作用域和版本管理读写。[多轮宿主](../../knowledge/test/query/memory_preview.py)在交付前再次核对版本。|单轮工作台不继承会话设备。多轮实验用 LocalProvider，未启用 Mem0 真实写入。|
|ADR-009、010 上下文与交付|[ContextManager](../../knowledge/processor/query_process/agent/context.py)选择原句并生成清单，[review](../../knowledge/processor/query_process/agent/answer.py)核验草稿，[来源投影](../../knowledge/processor/query_process/agent/origins.py)反查已采用的引用。|工作台使用程序渲染，未配置远端写作和核验模型。进度不含未核验正文。可选来源损坏时隐藏标签，保留已核验答案。|
|ADR-011 恢复|[交付管理器](../../knowledge/processor/query_process/recovery/manager.py)按运行标识和租约保护终态及记忆副作用。|恢复页只恢复交付过程，未实现任意检索节点跨进程续跑。|
|ADR-012 评测|[观测模块](../../knowledge/processor/query_process/agent/telemetry.py)仅保留允许的阶段、工具与结果字段。[本机验收](../../knowledge/test/query/agent_acceptance.py)检查基线、路由、业务、记忆、恢复、系统和观测。|本机通过仍返回 release=false。外部观测、真实效果及成本要另行验证。|

## 本机模型如何启动

[start-bge-preview.cmd](../../start-bge-preview.cmd) 只选择 18770。启动器在单独的锁内检查监听者、解释器、工作目录、启动参数和页面字节，打开前复查。预热时宿主另持进程锁，同一工作树中不会重复加载。两个锁与本机目录配置都不进入交付包。服务寿命 8 小时，重启会清空会话。参见[命令与前提](../engineering/agent-checks.md#本机实时重排)。

## 三分钟复验

1. 在单轮工作台选 H1 / D2 / S5 / S6、1080p、75 Hz。主机和扩展坞来自首轮向量检索，S5 来自第一次 HyDE 补查，S6 来自第二次图谱回查。展开“核验过程”检查重新规划。
2. 依次换成 D4、D5 和 D3 配 S1、S2。分别应看到不可行、资料冲突、资料不足。缺证不能当成否决。输入“A1 与 C1 的接口有什么区别？”应保留 A1 的原片。
3. 在多轮页按顺序体验双屏接法、补充 D1、更正 D2、再查和忘记。待补内容过期后重新提问。恢复页另选 D2，勾选交付前暂停，启动并刷新，再恢复。
4. 在手册对照页面选 D2，核对两版直接引文的数量与原句。D5 的两条相反依据在两版都存在。表格提示能阻止单侧结论，不能直接升格为引文。独立重启方式见[导入状态](../reviews/phase-7.47-end.md)与[手册对照](../reviews/phase-7.52-end.md)。
5. 需要核对自动化结果时，查看[历次验收](../STATUS.md)和[离线复验方法](../engineering/agent-checks.md)。Phase 4 的独立页面仍有单独的浏览器访问限制，以上入口不能代替它。

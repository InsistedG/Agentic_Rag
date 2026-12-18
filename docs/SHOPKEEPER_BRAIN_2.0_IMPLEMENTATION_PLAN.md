# Shopkeeper Brain 2.0 · Phase 0 源码审计与实施计划

2026-12-15　｜　审计对象为本地副本工作树　｜　设计依据为桌面 V1.1　｜　**待确认，尚未实施 Phase 1**

## 01　评审结论

**建议推进有上限的自适应检索，暂缓引入 Mem0。** 现有系统能查手册、扩展图谱、搜索网页，也能在商品不明确时追问。它缺少的关键决策是判断“还缺哪条证据、值得再查一次吗”。先验证这个决策能否改善答案完整度与成本，再决定记忆迁移和断点恢复的投入。

### 用现有题库判断价值

[混合题集 m0009](../knowledge/evaluation/data/testset_mixed.json) 问 B7-420 手册里蓝牙鼠标的设备上限、切换按键、低电量指示。题目标了两个来源切片。[6 月 1 日历史报告](../knowledge/evaluation/reports/eval_20260601_140827.json) 中该题返回了 B5-440 与 B7-420 的澄清问题，检索数为 0。记录能说明流程停在澄清，不能据此认定是某个向量分数、模型或索引导致的。

| 决策点 | 本项目值得做的改动 | 用什么现象判断有效 |
|---|---|---|
| 型号已明确，但候选相近 | 先核对完整型号、别名和冲突，保留“手册所属产品”和“被问配件”两种角色 | 不轻易改成另一台电脑，不把配件当成必须另有一本手册的主商品 |
| 型号已确认，三个问题只查到两个 | 将三个事实分别关联到可引用切片，只补查低电量指示 | 已有两个事实不丢失，补查没有重复跑无关工具 |
| 第二次仍缺材料 | 说明已知事实与未确认项，允许追问，停止继续花费 | 不杜撰第三项，记录停止原因，调用数有上限 |
| 用户下次问“它怎么切换” | 先用本会话事实消解指代，再从产品资料取据 | 当前会话已足够时无需跨会话存储，用户偏好不充当规格证据 |

这一例也说明了升级顺序。只把 Planner 放在现有商品确认之后，仍然处理不了被提前拦下的问题。反过来，若简单参数题能由一次本地检索回答，每题增加规划、评分、验证三次模型调用也未必划算。保留四路固定图作为对照，让简单题和复杂题分别证明收益。

### 范围和证据

- 仓库为 `shopkeeper_brain - 副本`，分支 `codex/long-term-memory`，HEAD 为 `9917d82a6a91c4bd3545c312afefffcc54191647`。本报告包含未提交改动。`knowledge/evaluation/`、`knowledge/test/query/`、`knowledge/tools/chat_memory_utils.py`、COS 和文档解析客户端等在当前副本中尚未跟踪。只检出 HEAD 不能复现本报告。
- 桌面 `SHOPKEEPER_BRAIN_2.0_TDD.md` 共 1,651 行，SHA-256 为 `ebc2def39b0e8a59b78d96f6e66a30f95530435c11fa1885de711155e5384cd1`。与粘贴版逐行比对后，排版、代码围栏和公式转义不同，技术主张一致。下文节号与行号以桌面版为准。配图用于评估目标方案。
- 阅读范围覆盖 76 个 Python 文件（含 10 个空文件）、两个前端页面、测试笔记本、依赖清单、仓库说明及两份长期记忆文档。扫描 6 份题集、13 份历史评测与 3 份调参报告，并检查本地解析产物的字段。第三方依赖、缓存和产品原始媒体不计入自研源码。未输出密钥。
- **源码**表示从工作树核对的实现。**离线**表示在本地执行，外部模型、检索或存储均用替身或禁用。**历史**表示已有报告。**建议**表示尚待确认的修改。未连接真实服务，未重新导入手册、重跑 RAGAS 或证明线上效果。
- 文件简写统一为 `K/ = knowledge/`，`I/ = knowledge/processor/import_process/`，`Q/ = knowledge/processor/query_process/`，`E/ = knowledge/evaluation/`，`T/ = knowledge/test/`。行号均指本次工作树。后文的修改清单与新增清单仅用于规划。

## 02　真实项目架构图

以 [FastAPI 入口](../knowledge/api/app.py#L21)、[入库图](../knowledge/processor/import_process/main_graph.py#L58)、[查询图](../knowledge/processor/query_process/main_graph.py#L100) 和 [评测入口](../knowledge/evaluation/retrieval_evaluator.py#L109) 为依据。连线表示调用或数据访问。方框内列出同一组件负责的连续步骤，图中没有接入规划器、Mem0、持久化检查点或跨进程消息队列。

```mermaid
flowchart TD
    UI["导入页与聊天页"] --> API["FastAPI · app.py"]
    API --> IMP["上传路由与后台任务"]
    API --> ASK["查询与历史路由"]
    EVAL["检索评测器"] --> RUN
    subgraph ingest["Import Graph"]
        DOC["文件分流 · PDF 转 MD"] --> IMG["图片描述与链接替换"]
        IMG --> CUT["切分 · 识别商品 · BGE-M3"]
        CUT --> INS["插入切片并回填 ID"]
        INS --> EX["抽取实体与关系"]
    end
    subgraph online["Query Graph"]
        RUN["商品确认与记忆读取"] -->|确认| FETCH["四路检索 · 融合 · 重排"]
        FETCH --> OUT["回答节点与结果返回"]
        RUN -->|澄清| OUT
    end
    subgraph stores["知识数据与外部检索"]
        COS[("腾讯云 COS 图片")]
        MV[("Milvus 商品与切片")]
        KG[("Milvus 实体与 Neo4j")]
        WEB["百炼 MCP 搜索"]
    end
    subgraph state["会话与执行状态"]
        CHAT[("MongoDB 消息与摘要")]
        MEM[("Milvus 会话片段")]
        QUE["任务字典与 SSE 队列"]
    end
    IMP --> DOC
    ASK --> RUN
    API --> QUE
    IMG --> COS
    CUT -->|商品名| MV
    INS -->|切片| MV
    EX --> KG
    FETCH --> MV
    FETCH --> KG
    FETCH --> WEB
    OUT -->|生成后写入| CHAT
    OUT -->|生成后写入| MEM
    OUT --> QUE
    RUN -->|读取| CHAT
    RUN -->|读取| MEM
    classDef storage fill:#e0f3eb,stroke:#33806f,color:#134335
    classDef core fill:#21485e,stroke:#21485e,color:#ffffff
    class COS,MV,KG,CHAT,MEM storage
    class API,FETCH,CUT core
```

**入库顺序有依赖。** 商品名先写 Milvus，切片写入后再把 ID 回填给图谱。Neo4j 中的实体通过 `MENTIONED_IN` 指向切片，查询时再用该 ID 回 Milvus 取原文。上图省略了各节点对通用 LLM、VLM、BGE 模型客户端的调用。对象存储实际走 COS，仓库另有未接到该节点的 MinIO 客户端。

## 03　真实 Query Graph 流程图

下图逐边对应编译图的 **10 个注册节点、15 条边**，另标起点和终点。边上的条件是 `route_after_item_confirm` 的判断。框组只标阶段，不增加节点。

```mermaid
flowchart TD
    S(["START"]) --> C["item_name_confirm"]
    C -->|answer 非空| A["answer_output"]
    C -->|answer 为空| M["multi_search"]
    subgraph branches["同一轮并行调度"]
        V["search_embedding"]
        H["search_embedding_hyde"]
        K["query_kg"]
        W["web_search_mcp"]
    end
    M --> V
    M --> H
    M --> K
    M --> W
    subgraph ranking["汇合与排序"]
        J["join"] --> F["rrf"]
        F --> R["rerank"]
    end
    V --> J
    H --> J
    K --> J
    W --> J
    R --> A
    A --> Z(["END"])
```

- `multi_search` 返回原状态，`join` 返回空更新。四条静态边固定调度四个分支，各分支只写自己的字段。分支内部仍可能跳过或失败，调度不保证四路都命中。
- 商品候选不明确或没识别到产品时，确认节点生成并写入澄清消息，`answer_output` 直接返回原状态。没有第二次 LLM 生成，也不会走该节点的长期记忆更新。
- 商品已确认时，重排后无条件生成。提示词要求材料不足时说明缺失，图上没有充分性判断、重新检索或引用核验。离线模拟四路都为空时仍调用了一次生成。
- 两张图可在支持 Mermaid 的 Markdown 预览中直接查看。下表给出每条数据路径的代码依据。

## 04　现有模块、输入输出和复用清单

### 4.1 接入层与任务生命周期

| 实际文件与入口 | 输入 → 输出 | 调用关系与复用判断 |
|---|---|---|
| `main.py:7–14`，`K/api/app.py:12–36` | 根脚本只打印问候。服务模块创建 `app` | 复用 FastAPI，已挂载导入路由、查询应用的路由和 `/front`。直接复制子应用的 routes 还带入重复文档路由，后续改用 APIRouter |
| `K/front/import.html:321–572`，`K/api/import_file_router.py:22–58` | PDF、MD、ZIP → `POST /upload` 返回任务 ID → `GET /status/{task_id}` | `GET /` 返回导入页。前端轮询 1.5 秒，按 PDF 8 步、其余 7 步计算。保留上传和轮询协议 |
| `K/core/deps.py:10–18`，`K/core/paths.py:7–23`，`K/schema/upload_schema.py:7–8`，`K/schema/task_schema.py:7–12` | 本地路径、服务依赖 → 上传回执、状态、进行中和已完成列表、答案与错误 | 缓存服务实例，临时目录为 `knowledge/temp_data`。保留两个响应模型 |
| `K/services/file_import_service.py:21–99` | UploadFile → UUID、文件目录、入口路径 → 图执行状态 | ZIP 检查成员路径，解压后取排序首个 MD。后台 `run_upload_file_task` 构造默认状态并消费 `import_graph.stream`，异常记 failed |
| `K/services/task_service.py:13–34`，`K/utils/task_utils.py:7–98` | 任务 ID、节点名、结果 → 进程内四组字典 | 两张图的 BaseNode 写进度，状态接口聚合读取。节点名去重，无法区分重复执行的轮次。`entry_node` 与中文映射键 `entry` 不一致 |
| `K/front/chat.html:351–356,721–966`，`K/api/query_router.py:47–136` | `query`、可选 `session_id`、`is_stream` → 同步结果或后台回执 | 浏览器 localStorage 保存会话。服务端缺省生成 UUID。`POST /query`、`GET /stream/{session_id}`、`GET/DELETE /history/{session_id}` 均存在，前端还支持 Markdown 和图片展示 |
| `K/api/query_router.py:143–252` | 初始四字段 → `query_app.stream` 的节点更新 → 保存答案，发送 final | 把 session 当 task。循环里只保留最后一次节点更新，当前末节点返回全状态所以能取到答案。以后末节点若只写记忆就会丢答案 |
| `K/utils/sse_util.py:8–105`，`Q/base.py:54–102` | 进程内 Queue → SSE | 路由先建队列，生成器发 ready，BaseNode 发 progress，路由发 node_log，回答节点发 delta，路由发 final。异常也以 final 携带 failed。服务端未遇 final 主动退出，通常靠前端关闭。断开清队列，未取消图任务 |

### 4.2 入库图与持久化

[I/main_graph.py](../knowledge/processor/import_process/main_graph.py#L10) 的 `create_import_graph` 注册 8 个业务节点。`I/state.py:16–116` 定义 11 个字段，`create_default_state` 深拷贝默认值。`I/base.py:48–88` 追踪进度并封装 `I/exceptions.py` 的异常。`I/config.py:13–152` 从环境读取参数。下面每行输出作为下一行或指定分支的输入。

| 节点与源码 | 输入 → 输出 | 调用关系与复用判断 |
|---|---|---|
| `I/nodes/entry_node.py:16–56` · EntryNode | `import_file_path, file_dir` → 类型标记、`pdf_path/md_path, file_title` | PDF 到转换节点，MD 直接到图片节点。两标记均空有结束边，但不支持的扩展名会先抛 ValidationError |
| `I/nodes/pdf_to_md_node.py:24–150` · PdfToMdNode | PDF → `md_path` | `DOC_PARSE_ENABLED` 当前开启，`K/utils/doc_parse_client.py:59–327` 上传、轮询、解包。关闭时走 MinerU CLI。二者是配置选择，没有自动从 API 切回 CLI |
| `I/nodes/md_img_node.py:13–108` · MarkDownImageNode | MD 内 `images/` 的 Markdown 或 HTML 引用 → `md_content` 和带链接副本 | `K/utils/vlm_client.py:87–183` 生成描述并限速重试，`K/utils/cos_client.py:17–95` 上传。`K/utils/minio_client.py` 未被当前节点调用。独立图片文件不能直接导入 |
| `I/nodes/document_split_node.py:42–82,107–291,297–588` · DocumentSplitNode | `md_content, file_title` → `chunks` | HTML 表格展开，跟踪 Markdown 标题层级，长段递归切分并重叠，短段同父合并。写入 `chunks.json` 时尚未产生数据库 ID |
| `I/nodes/item_name_recognition.py:49–73,103–190,199–334` · ItemNameRecognitionNode | 文件名与前 3 个切片 → 单个 `item_name` 回填全篇 | LLM 未识别时回退文件名。BGE-M3 编码商品名后插入商品集合。索引写入失败可只记警告 |
| `I/nodes/bge_embedding.py:36–128` · BgeEmbeddingNode | 商品名加正文 → 每片 dense 和 L2 归一化 sparse | 每批 5 条。保留标题、父标题、序号、文件名和商品。批失败会返回原批次，不能由“节点结束”推断每片向量完备 |
| `I/nodes/import_milvus.py:40–75,95–172` · ImportMilvusNode | 带向量切片 → 插入 Milvus，返回 ID 转字符串写回 `chunks` | 保留 ID 关联。返回数量不符只告警，图谱分支可能拿不到有效 ID |
| `I/nodes/knowledge_graph.py:159–332,337–448` · KnowledgeGraphNode | `item_name, chunks` → 清理同商品旧图和实体向量，抽取与清洗后分别落库，返回原状态 | 4 个工作线程，LLM 信号量 2，向量化加锁。异常多处只告警，成功计数不能证明两库都写入 |
| `I/nodes/writers/milvus_entity_writer.py:30–202` · MilvusEntityWriter | 实体名、源切片 ID、正文前 200 字、商品名 → 实体向量记录 | 为查询 KG 的实体对齐提供候选。复用单例 BGE 模型，按商品清理旧记录 |
| `I/nodes/writers/neo4j_graph_writer.py:32–153` · Neo4jGraphWriter | 清洗后的实体与关系、商品与切片 ID → 事务 MERGE 实体、切片、关系 | 复用参数化模板和实体/关系类型白名单。实体与切片按商品分区，查询端回查使用相同键 |

### 4.3 查询状态与四路检索

[Q/state.py](../knowledge/processor/query_process/state.py#L10) 有 25 个字段。`Q/config.py:12–198` 与入库配置都用 `override=True` 读环境文件，单例缓存。`Q/base.py` 包装日志、进度和 `Q/exceptions.py` 异常，`Q/nodes/__init__.py` 导出节点和函数包装器，主图直接实例化节点。API 只传 `original_query, session_id, task_id, is_stream`，没有自动注入 `DEFAULT_STATE` 全部字段。

| 模块 | 读入字段与调用 | 产生的状态、后续消费者和复用边界 |
|---|---|---|
| `Q/nodes/item_name_confirm.py:25–65,100–183,189–375` · ItemNameConfirmNode | `original_query, session_id` → 历史、摘要、语义片段 → 保存用户消息 → LLM 提取与改写 → 商品名混检 | 写 `history, memory_summary, memory_profile, memory_snippets`。高分大于 0.7，优先精确名，否则取最高。无高分且至少 0.6 时列候选。确认则写 `item_names, rewritten_query`，否则写 `answer`。保留实体确认，分离历史写入与可重复的查询改写 |
| `Q/main_graph.py:24–37,78–131` · route_after_item_confirm | `answer` 是否非空 → 回答或固定并行检索 | 复用旧图和 `query_app` 入口，动态规划后续放在独立图。当前 `compile()` 未传 checkpointer |
| `Q/nodes/search_embedding.py:22–93` · SearchEmbeddingNode | `rewritten_query, item_names` → BGE-M3 → 商品过滤 → Milvus 加权混检 | 写 `embedding_chunks`，元素为含 `entity` 的命中，实体带 `chunk_id, content, item_name`，进入 RRF。失败可抛到整图 |
| `Q/nodes/search_embedding_hyde.py:23–101` · SearchEmbeddingHydeNode | 改写问题或原问 → LLM 生成假设文档 → 拼接问题混检 | 写 `hyde_embedding_chunks, hyde_doc`，异常可返回空更新。假设文档只用于召回，不能充当证据 |
| `Q/nodes/query_kg.py:34–81,128–212,235–365,371–521` · QueryKgNode | 从问题去商品名 → LLM 提实体 → Milvus 对齐 → Neo4j 同商品精确/包含找种子 → 双向一跳 → 种子和邻居按 2 与 1 加权 → Milvus 回填原文 | `kg_chunks` 是平铺字典，入 RRF。`kg_triples` 作为字符串另入提示词。`kg_seed_nodes, kg_entities, kg_aligned_entities, kg_alignments` 用于调试。当前不做任意多跳遍历 |
| `Q/nodes/web_search_mcp.py:24–88` · WebSearchMcpNode | `rewritten_query` → `asyncio.run(_mcp_call)` → `bailian_web_search`，请求 5 条 | 写 `web_search_docs`，字段为 title、url、snippet，无正文抓取。空或失败可返回空更新。保留 MCP 实现，提供异步入口 |
| `Q/nodes/rrf.py:21–62,68–134` · RrfNode | 解包 entity 或平铺记录，Web 从 URL 生成短哈希 → 按 `weight / (k + rank)` 累加 | `rrf_chunks` 只保留首次命中的文档，丢融合分和分支贡献。当前 k 为 60，最多 10 条。保留算法，修正键、权重与元数据 |
| `Q/nodes/rerank.py:21–80,86–152` · RerankNode | 问题、含 content 的融合结果和原始网页 → FlagReranker 相关性分 → 分差截断 | `reranked_docs` 含 text、source、chunk_id、doc_id、title、url、score。当前最少 3、最多 8，候选不足按实数，加载失败沿用原序。需保留商品与来源 |
| `Q/nodes/answer_output.py:21–149,155–291` · AnswerOutputNode | 已有 answer 则返回。否则按重排文档、记忆、历史、三元组顺序分配 12,000 字符 → `Q/prompt.py:46–90` → LLM | 写 `prompt, answer`，可发 delta，之后同步写聊天历史及记忆。保留格式化和生成能力，后续把生成、核验、落库分开。现有编号是模型输出文本，未核验证据 |

### 4.4 工具、存储和评测

| 文件与函数 | 输入 → 输出与真实调用方 | 复用与限制 |
|---|---|---|
| `K/tools/embedding_utils.py:14–75`，`K/tools/normalize_sparse_vector.py:11–33` | 入库取 BGE-M3 单例做 encode_documents。查询、商品对齐、KG 对齐和会话片段用 generate_hybrid_embeddings 得到 dense 与 sparse | 共用模型，查询函数调用 encode_queries，稀疏向量做 L2 归一化。重复并发需限制模型资源 |
| `K/tools/milvus_utils.py:13–147` | get_milvus_client、build_hybrid_search_requests、execute_hybrid_search、fetch_chunks_by_ids → 两路 ANN、WeightedRanker 和按 ID 查询 | 底层默认 IP，KG 密集向量单独传 COSINE。normalize_score 形参未被函数显式消费。查询也复用 ImportConfig |
| `K/tools/llm_utils.py:10–41`，`K/tools/reranker_utils.py:17–46`，`K/tools/neo4j_utils.py:13–44` | 模型名、温度、JSON 模式 → 缓存 ChatOpenAI。环境参数 → FlagReranker 或 None。连接配置 → Neo4j driver | 复用客户端。调用者有的是可降级分支，有的是确认或生成等关键步骤，错误处理应分开 |
| `K/tools/mongo_history_utils.py:17–124` | get_recent_messages、save_chat_message、update_message_item_names、clear_history → `chat_message` | 记录 session_id、role、text、rewritten_query、item_names、timestamp，按 ObjectId 更新。确认、回答、历史接口调用。当前删除只清原始消息 |
| `K/tools/chat_memory_utils.py:28–145` | get_memory_summary、upsert_memory_summary、format_memory_context → `chat_memory_summary` 与记忆字符串 | 读写条件只有 scope_type=session 和 scope_id。profile、message_count、source_message_ids、updated_at、version 同文档保存。只预留 user_id |
| `K/tools/chat_memory_utils.py:160–335` | save_memory_snippet、retrieve_memory_snippets → 会话问答向量与 Top 3 历史片段 | 主键取会话及两条消息标识的 SHA-1，先查再插。仅传入非空 user_id 时追加用户过滤，目前调用方未传。命中供指代消解和回答风格参考 |
| `E/__init__.py:20–39`，`E/config.py:19–91` | 兼容 RAGAS 的导入补丁与评测配置 → 生成器、评测器、调参器 | 已有独立评测包，补丁与版本相关，勿重复建包 |
| `E/testset_generator.py:63–111,162–272`，`E/gen_single_hop.py:36–135` | Milvus 切片 → LLM 单片问题或同商品两片组合 → 含 query、reference、expected_chunk_ids 的 JSON | 生成提示要求出现商品名。两片组合不保证存在多步推理依赖，需人工复核 |
| `E/retrieval_evaluator.py:41–90,109–314`，`E/recall_optimizer.py:22–28,105–163` | 直接调用 query_app.invoke → 取重排文本和答案 → RAGAS → 汇总报告。调参器暂改全局 QueryConfig 再恢复 | 复用加载、运行、保存流程。现有指标仅忠实度、上下文精度与召回。评测输入可能含生成时因字符预算被截掉的片段 |
| `T/query/test_chat_memory_utils.py`，`T/query/test_long_term_memory_degradation.py` | 工具格式、伪集合、模拟异常 → 8 项工具测试及 2 项节点降级测试 | 保留并扩展。`T/import/base/test_base.ipynb` 只演示路径，`T/import/minuer/gpu/test_gpu.py` 是 GPU 探测，`K/api/test.py` 是无关链表练习 |

`K/scripts/clean_all_data.py` 在模块顶层执行清库，未导入、未运行。根目录 `scripts/` 无业务入口。`I/nodes/my_document_spliter_node.py` 仅有暂存与工作树状态差异，不存在可调用实现，实际切分器为 DocumentSplitNode。

### 4.5 存储契约与迁移边界

以下是建表代码或读写语句体现的契约，尚未读取线上实际 schema、索引、集合数量或数据版本。

| 逻辑存储 | 主键、字段与索引 | 增量兼容约束 |
|---|---|---|
| Milvus 商品名 | 自动 VARCHAR pk，file_title、item_name，1024 维 dense 和 sparse 均 IP | 插入未按商品版本替换，不能把候选数当唯一商品数 |
| Milvus 切片 | 自动 INT64 chunk_id，content、title、parent_title、part、file_title、item_name，dense 维度由首片决定，AUTOINDEX/IP 与稀疏倒排/IP | part 是拆分序号，默认 0，存 INT8。ID 跨 JS 和 JSON 边界用字符串，回查合法 INT64 时显式转换。没有 page_number、版本或来源 URI 保证 |
| Milvus 实体 | 自动 INT64 pk，entity_name、source_chunk_id、context、item_name，1024 维 IVF_FLAT/COSINE 与稀疏倒排/IP | 实体 ID 与切片 ID 不同。实体源 ID 为字符串，取原文须回到切片集合 |
| Milvus 会话片段 | VARCHAR memory_id，scope_type、scope_id、user_id、text、item_names（JSON 字符串）、created_at，双向量 IP | 与知识库分开。旧键没有用户维度，不能只在读取时补用户过滤 |
| Neo4j | Entity 按 name 与 item_name 合并，附 Device、Part、Operation、Step、Warning、Condition、Tool 标签。Chunk 按 id 与 item_name 合并。MENTIONED_IN 连接实体和原文，另有 HAS_STEP、NEXT_STEP、REQUIRES 等关系 | 类型标签未进入实体合并键。同名跨类型可能合并。图谱三元组是检索线索，关键事实仍应定位到原文 |
| MongoDB | chat_message 保存逐条消息，chat_memory_summary 保存会话摘要和画像 | 代码中没有可验证的租户归属、生命周期索引或跨会话用户映射。保留历史库，不用 Mem0 替代 |

## 05　V1.1 与源码的差异及技术取舍

| 桌面 TDD / 配图 | 源码事实或设计矛盾 | 评审建议 |
|---|---|---|
| §2.1、配图左侧 | 配图有独立图片、MinIO、页码，源码只接收 PDF、MD 或含 MD 的 ZIP。图片实际用 COS。Milvus 与 Neo4j 写入有前后依赖 | 保留入库链路。没有页码就引用文档标题、章节和切片 ID。不要生成虚假页码 |
| §2.2、§6.4 | 切片字段基本对齐，但无可靠版本字段。当前 Vector 和 HyDE 甚至没有返回已存在的 file_title、title | 先补可回传字段，缺失标为未知。版本检查及 schema 迁移另行验证，Phase 1 不改集合 |
| §3.1、§8.5、配图中部 | 文档先取记忆，图中先理解问题。源码在确认节点内先取记忆再做商品提取 | 只进行一次初始记忆读取，先鉴别作用域。按需补取时限定缺失信息。禁止记忆写入出现在模型可直接选择的检索工具列表 |
| §3.2、§4.1–4.4 | Planner 接收已确定的意图和复杂度又要识别它们。复杂度、跟进轮次、多跳和业务意图也会重叠 | 将跟进和多跳作为独立特征。前处理产出可空提示，Planner 决定任务。沿用 rewritten_query 并做单一映射，避免 normalized_query 和它独立漂移 |
| §4.4、§5 | 现有节点同步接收状态，计划是异步任务表。仅校验 Pydantic 字段无法阻止依赖成环、越权与超预算 | 服务端校验工具白名单、分工具参数、唯一任务 ID、依赖无环、商品范围和网络权限。按依赖就绪分批，并行组只作提示。首版可限制为一批独立子任务加一轮补查 |
| §5.3、§7 | 原四路写不同字段，同工具两次并行仍会写同一个键。某些失败只返回空字典，多轮复用旧状态会误取上一轮结果 | 每任务使用独立输入，按轮次、任务 ID 收集结果，单点合并。区分空、失败、超时、跳过。清本轮字段，只累积明确保留的证据 |
| §6.1–6.3 | KG 以“路径加切片”为 ID 与“同一片只算一条”冲突。原 RRF 丢失排名、贡献和商品信息。Memory 与事实证据混排会抬高旧回复权重 | 本地以知识库快照和规范化 chunk_id 为主键，路径、来源、子问题、原始排名作为多条 provenance。Web 用规范化 URL。记忆和 HyDE 假设文本不进入事实排名。不同子问题先看各自覆盖，再合并上下文 |
| §6.4–7.2 | 图中缺少预算用尽、无进展、需追问和冲突未解的出口。Top K 分数不能代表已覆盖全部问题 | 检查“商品 × 待回答事实 × 实际引用”表。规则处理错型号、空证据和重复，语义不确定才调用模型。无新增有效证据时停止或追问 |
| §8.1–8.9 | 现有摘要和片段已能做会话记忆。没有 Mem0 依赖、可信用户身份或实际 SDK 调用。只读比较一个空的新库没有意义 | 延后选型。在隔离环境用同一批合成、已授权样本预置数据，比较旧方案与 Mem0 的增益、隔离和删除。仅当收益明确才切写 |
| §9 | 当前两图均无检查点。直接把客户端 session_id 当 thread_id 会混淆权限、并发与恢复。旧 answer 非空会触发短路 | 优先按可信主体和独立执行 ID 恢复同一请求。新问题重新初始化运行态。若采用会话线程，须串行并清除上一轮临时字段。检查点不是消息队列 |
| §10、配图下侧 | 当前生成同时发布 delta、写历史、写记忆。事后发现错误，内容已经发出 | 对需核验的回答先展示进度，缓存草稿，核验后再发布和写回。若保留即时流式，则明确只有最终版本受检，不能承诺已发文本都经过核验 |
| §11.1 L1188、§12 L1247、§13 | “尚需补充完整 API 应用入口和查询路由”与已注册端点矛盾。现有还会发 node_log，失败以 final 表达 | 演进已有 app.py 和 query_router.py，保留旧 URL 和事件。版本化接口、取消和跨进程消息属于后续扩展 |
| §12 L1248、§13、§15 | 已有独立 evaluation 包、题集、RAGAS 及调参。未实现完整 Agent、记忆、IR 指标、全链路耗时成本。测试目录是 test 单数 | 扩展原评测器，首阶段就固定分母和错误口径。避免重复创建 ragas_eval.py、tests/、query.py、stream.py |
| §14、§15.5 | 阶段清单未单列生成核验，消融却要求 G。原 A 已含会话记忆，E 再“增加记忆”存在混杂 | 核验作为 Phase 4 独立开关。将原始快照、修复后四路、无记忆对照和原会话记忆分开记录，再比较 Mem0 |

### 三个需要先约定的行为

1. **工具选择**。建议保留四路固定图作为可回归对照。新图简单事实优先商品过滤混检，术语不匹配再用 HyDE，关系型问题增加 KG。外部最新信息或允许外查的缺口才选 Web。对照评测必须固定相同的外发权限。不得把会话摘要、个人信息或内部资料直接发给搜索服务。
2. **停止与核验**。建议试验起点为首轮加最多 2 轮补查、总计最多 8 次工具尝试，重试也计数。单次最多 2 次额外重试且不能突破总额。由服务端限制总时长和上下文，给生成留预算。相同工具、商品、规范化问题与参数重复时优先复用。没有新覆盖即停止。核验只允许有限修订，重新检索共用剩余预算。数值来自设计建议，未做性能验证。
3. **记忆与身份**。用户记忆只保存用户明确、稳定、可修改和可删除的事实。标注来源、更新时间和优先级，用户当前纠正高于旧摘要。型号规格以产品资料为准。Mem0 的 run_id 是业务映射候选，不能代替权限检查，也不能假定只按 user_id 搜索就自动排除全部会话私有事实。

## 06　问题定位、修复方法与回归条件

优先级按数据隔离、错误答案和评测误导的影响排序。P0、P1 表示风险优先级，Phase 表示实施阶段。下列均为建议，未修改实现。

### 6.1 需要优先修正的查询行为

| 编号 | 位置与已核实行为 | 修改方案与验收样例 |
|---|---|---|
| R1 · P0 | `Q/nodes/rrf.py:23–38,89–103,125–134`，`Q/config.py:39–47`。Web 读取 KG 权重，Vector 与 HyDE 固定为 1，单路重复项会重复贡献 | 增加独立权重，初始 Web 取原有效值 0.5，Vector 和 HyDE 各 1。每路每个键仅计首次有效排名，跨路相加，保留分数和各路排名。改单路权重时其他路贡献不变 |
| R2 · P0 | `Q/nodes/rerank.py:41–80`。真实网页只有 snippet，融合后因无 content 被跳过，随后整份原始 Web 列表又追加。离线同 URL 两条经 RRF 变 1 条，重排输入仍为 2。被截掉的网页也从 0 变 1 | RRF 入口将 snippet 转 content，保留 url、source 和稳定键。重排只读融合结果。单条正常网页不会必然重复。覆盖重复、空 URL、被截断、只有 Web 和没有 Web 五种情况 |
| R3 · P1 | `Q/nodes/search_embedding.py:22–25,52–70`，`Q/nodes/search_embedding_hyde.py:23–26,77–91`。本地配置均为 15，候选和返回上限实际均为 10 | 两路分别读取自己的配置，同时传给 ANN 请求与 hybrid_search。先显式用 10 和 10 做兼容对照，再单测 7 和 13 等不等值，最后独立评估 15 和 15，避免把扩召收益算给 Agent |
| R4 · P0 | `K/tools/mongo_history_utils.py:34–54`，`Q/nodes/answer_output.py:122–135,232–242`。模拟 16 条记录，取 10 条为 1–10，摘要取 1–12。单条用户 text 被输出为用户和助手两行。窗口满 12 后按窗口长度取模可能轮轮摘要 | 按 timestamp 与 _id 逆序取最近 N 条再反转，校验 limit，优先按 role/text 输出一次，旧成对字段单独兼容。用上次摘要水位后新增消息数判断周期，并合并旧摘要。验 7–16、同时间戳、6/12/14/18 条及重复执行 |
| R5 · P0 | `K/api/query_router.py:47–51,82–136,207–212`，`Q/state.py:16–40`，`K/tools/chat_memory_utils.py:92–145,210–263,270–312`。两个不同 user_id 查询同一 session 得到相同 Mongo 条件，片段调用也未传用户 | 先绑定服务端可信主体与会话归属，之后才读写。所有历史、摘要、片段、状态和流均校验。摘要读写键、片段过滤和去重 ID 同时包含作用域。无可信归属时禁止读取他人旧数据，匿名使用独立服务端凭证。验证同名会话不同用户互不可见 |
| R6 · P0 | `K/tools/mongo_history_utils.py:78–124`，`Q/nodes/item_name_confirm.py:35–61,329–375`，`Q/nodes/answer_output.py:186–230`。只按 ObjectId 更新，用户消息 ID 未回填 State，助手 ID 未保存，实际用问题与答案前 120 字代替。清空历史只清一张表 | 更新附带主体及会话条件，保存真实两条消息 ID，无稳定 ID 时跳过片段写入并告警。清空会话同时撤销摘要和片段可见性，部分失败可重试。拒绝仅凭旧 session_id 认领。回归重放、清空再追问和迟到写回 |
| R7 · P0 | `Q/nodes/answer_output.py:30–42,155–180`，`K/api/query_router.py:228–252`。模拟第一段后超时，返回 partial，历史与记忆写入函数各被调用 1 次。同步失败也可能保存道歉文本 | 区分成功、材料不足、部分输出与失败。失败发送一次 failed 终态，不写成功历史和长期片段。前端标明未完成，断流和同步异常均测试。不能把技术失败算成知识不足 |
| R8 · P1 | `Q/nodes/item_name_confirm.py:253–327,329–346`。离线 A 分数 0.98、B 分数 0.65 时只留下 A，B 的候选被忽略。初次抽取异常也可被解释成商品不明，回填覆盖所有缺名历史 | 保留每个原始商品的确认、候选和未命中状态。区分对比对象和配件上下文。对比缺 B 时仅追问 B，不给出完整对比结论。只回填关联澄清轮次，技术异常另行标记 |

### 6.2 运行、入库和评测边界

| 编号 | 位置与风险 | 修改方案与验收样例 |
|---|---|---|
| R9 · P1 | `Q/nodes/web_search_mcp.py:33–88` 设置 HTTP 300 秒、客户端会话 30 秒，外面调用 asyncio.run。`K/api/query_router.py:98` 在异步路由直接运行同步图 | 同步图整体交给受限工作线程，异步工具直接 await 共用的 MCP 协程。使用客户端超时、总截止时间和清理逻辑。当前图分支可能在线程中运行，不能断言每次都会嵌套事件循环。测同步、已有循环、超时和清理 |
| R10 · P1 | `Q/base.py:73–94`，`Q/nodes/search_embedding.py:45–77`，`Q/nodes/query_kg.py:438–486`，`K/tools/milvus_utils.py:83–146`。普通检索异常可阻断整图，其他分支多返回空。图谱 ID 转 int 在异常处理外 | 为每路返回明确状态、空结果和耗时。单路故障可使用其余证据，全路故障不生成正常结论。失效 ID 按条隔离。用 SDK 原生 deadline 限制阻塞，协程超时不等于已终止 GPU 或同步线程 |
| R11 · P0 | `K/utils/sse_util.py:17–35,57–105`，`K/utils/task_utils.py:7–13,49–98`，`K/api/query_router.py:88–98,203–238`。同 session 两次建队列会替换对象，断开时按键删除可能影响新请求；末次更新不等于完整图状态 | 近期旧接口限制每会话一个在途任务，冲突给明确响应，队列按具体实例清理，final 后退出，终态加过期回收。后续独立 task_id 与 request_id，显式保存最终答案。模拟并发、断开、重连和末节点无 answer |
| R12 · P1 | `E/retrieval_evaluator.py:123–153,205–279,301–314`，`E/recall_optimizer.py:139–163`。不同运行同题用相同 eval_q1。评分先压成字典，逐题又调其 to_pandas，被捕获后丢分。dropna 不记录有效分母 | 运行、实验组、样本独立命名空间，非记忆实验禁用记忆读写。逐题先保留分数、实际送入模型的 ID、失败原因及耗时，再聚合并报有效数/总数。保留旧字段。先校验 ID 与当前索引快照一致，再算 Recall@K 等指标 |
| R13 · P1 | `I/nodes/document_split_node.py:119–147,190–191,277–291`。单行双列表格 USB 与 2 离线被转为空白。临时 MD 扫描含 2 处此形状，可能有副本 | 单行保留键和值，无法识别时保留原始文本。对比一行、两行、跨行表头。单独安排入库修复，先定位受影响资料，不自动重建全库 |
| R14 · P1 | `I/nodes/import_milvus.py:155–172`，`I/nodes/knowledge_graph.py:187–218,237–302,443–448`。重导切片追加，图与实体按商品先清。缺 ID 用十六进制哈希，离线回查示例触发 ValueError | 短期只接收真实 Milvus ID，缺失时不建立假引用。独立评估多手册同商品和重复入库，采用文档版本或独立快照后再切换。区分抽取、两库成功、跳过和失败。禁止为此在现库试清数据 |
| R15 · P0 | `K/tools/mongo_history_utils.py:24`，`Q/nodes/item_name_confirm.py:382–393`，`K/api/query_router.py:143–164,241–251`，`K/utils/cos_client.py:38–55,83–94` | 日志可能包含带认证的连接串、原问题和错误详情。图片显式 public-read。只记录脱敏事件与错误码，外发和图片访问按资料权限决定。敏感资料上线前独立评估已有对象的可见性，不擅自改桶策略 |

**为什么 R1 和 R2 必须一起验证。** 只把原始 Web 追加逻辑删掉会让普通 snippet 消失。只把 snippet 改名为 content 又可能让同一网页分别以 local 和 web 两个身份进入精排。应将标准化、计分、重排消费路径作为一个可回退的变更单元。

## 07　可复核的基线

### 7.1 离线结果

| 检查 | 结果 | 解释边界 |
|---|---|---|
| Python AST 与本地导入 | 76 个文件可解析，两张图和 FastAPI app 可加载，OpenAPI 列出 6 个业务路径，其中 history 有两个方法 | 没有启动常驻服务，没有验证数据库连接 |
| 现有查询测试 | **10 passed，5.26 秒** | 仅覆盖现有两份记忆相关测试。耗时属于本次 pytest，不是请求延迟 |
| 真实图加外部替身 | 商品不明执行 2 个注册节点，确认后四路空结果执行 10 个注册节点并到达生成。入库 PDF、MD 分流正确，TXT 抛 ValidationError | 不代表真实检索质量、流式时延或写库成功 |
| 定向离线复现 | R2、R3、R4、R5、R7、R8、R10、R11、R12、R13、R14 见上表 | 通过进程内临时输入或替身定位行为，未创建回归测试文件。生成失败仅观测写函数调用，未对生产存储写入 |

本次执行的回归命令如下，使用副本自带虚拟环境。

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
& .\knowledge\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider knowledge/test/query
```

### 7.2 历史题集与已记录分数

| 文件名，均在 E/data 下 | 总条数 / 不同问题数 | 用途与限制 |
|---|---|---|
| testset_20260530_163915.json | 0 / 0 | 空集，排除 |
| testset_20260530_170526.json | 29 / 29 | 早期单片集，历史部分评分为空或失败 |
| testset_opt_5.json | 4 / 4 | 仅调参，文件名中的 5 不是实际数量 |
| testset_mixed.json | 25 / 25 | 15 条单片、10 条双片，10 个商品名。建议冻结为兼容性回放组 |
| testset_v2.json | 22 / 21 | 15 条单片、7 条双片，q0010 与 q0011 文本相同而标签 ID 不同 |
| testset_single_v2.json | 30 / 29 | 30 条单片，s0004 与 s0019 同文异 ID。重复问题需先检查答案及可替代证据 |

[历史报告目录](../knowledge/evaluation/reports/) 中以下三次报告的题目顺序与对应题集一致。**只作历史参考，不能当成当前分支的新基线，也不能横向解释成系统提升。**

| 2026-06-01 文件名 | 题集 | 题数 | Faithfulness | Context Precision | Context Recall | 零召回记录 |
|---|---|---:|---:|---:|---:|---:|
| eval_20260601_140827.json | mixed | 25 | 0.7461 | 0.6695 | 0.7267 | 2 |
| eval_20260601_162924.json | v2 | 22 | 0.7596 | 0.7737 | 0.9242 | 0 |
| eval_20260601_165741.json | single_v2 | 30 | 0.8040 | 0.8930 | 0.9233 | 0 |

- 三份快照均记载 K=60、KG=0.5、RRF 截断 10、普通和 HyDE 上限各 15、精排上限 8。当前源码两路实际均取 10，无法仅据旧快照还原当时生效参数。报告缺逐题指标有效分母，零召回包含澄清，不能简单计作工具失败。
- 现有非空题集均显式含标注商品名，且每条只标一个主商品。不同题集有 22 个 query_id 对应不止一个问题文本。评测图会写聊天历史，若连接相同后端并复用旧 ID，存在串样本风险。
- 建议固定 mixed 的原文件，SHA-256 为 `5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b`。现存手册临时目录 34 份 chunks.json 共 724 条切片记录，保存时还没有数据库 ID。不能用该数量推断线上行数，也不能直接还原题集 ID。
- 后续增加独立人工标注组，覆盖省略型号、相似商品、双商品单边缺证、配件、二次检索、不可答、冲突、外部时效、记忆更正及跨用户隔离。记录允许的工具集合、关键事实、可替代依据、期望动作和停止条件。单独留出测试集，禁止用同一批题选参数后再宣称泛化收益。

### 7.3 本地运行时版本

来源为 `knowledge/.venv` 的 Python 及包元数据，表示本机安装状态。服务端部署版本、模型权重版本和实际 GPU 可用性未核实。

| 范围 | 已安装版本 |
|---|---|
| 编排 | Python 3.12.8，langgraph 1.2.2，langgraph-checkpoint 4.1.1，langchain 1.3.2，langchain-core 1.4.0，langchain-openai 1.2.1，pydantic 2.13.3 |
| 检索与存储 | pymilvus 2.6.12，pymilvus-model 0.3.2，neo4j 6.1.0，pymongo 4.17.0，FlagEmbedding 1.4.0，torch 2.6.0+cu124，sentence-transformers 5.4.1 |
| 接入与模型 | fastapi 0.136.1，starlette 0.52.1，uvicorn 0.46.0，openai 2.38.0，openai-agents 0.17.4，mcp 1.27.1，httpx 0.28.1 |
| 解析与评测 | mineru 3.1.6，cos-python-sdk-v5 1.9.44，minio 7.2.20，beautifulsoup4 4.14.3，ragas 0.4.3，pytest 9.0.3 |

`K/requirements.txt` 大量依赖未锁版本，Torch 源标注 cu120，本机实际为 cu124。`requirements_back.txt` 是另一份清单。未发现已安装的 mem0ai、mem0、langgraph-checkpoint-mongodb。基础 checkpoint 包已安装不等于图已启用恢复。Phase 0 没有安装 SDK 或验证任何 Mem0 接口。

## 08　文件级实施清单

**本轮只交付审计文档。** 本节所有文件动作均待确认。已存在但尚未跟踪的文件列入“修改”，不能直接覆盖。路径前缀见第 01 节。`Q/nodes/` 下继续沿用现有 BaseNode 约定，新增模块与旧图并存。标“条件”的文件只在前置实验通过后考虑。

### 8.1 现有文件的具体修改计划

| 文件 | 阶段 | 具体动作 |
|---|---|---|
| `Q/config.py` | 1，3–4 | 补 Vector、HyDE、Web 独立权重，校验 K 和超时。分开记录配置值与生效值。后续再加入工具预算、时长与开关 |
| `Q/state.py` | 1，2 | 保留 25 个字段。增可选可信主体、请求 ID、助手消息 ID、生成状态和各路独立状态。后续用兼容扩展承载计划与证据，避免替换旧 TypedDict |
| `Q/base.py` | 1，3 | 失败时移除 running，记录失败而不计完成。统一脱敏和时长，后续事件带轮次、子任务 ID |
| `Q/nodes/rrf.py` | 1，2 | R1、R2。入口解包及去重，独立权重，保留排名贡献。Phase 2 将标准化抽给共用 normalizer，仍保持旧输出键 |
| `Q/nodes/rerank.py` | 1，2 | 只消费融合候选，保留来源、商品、标题、ID、两种分数，兼容旧 text 输出和模型不可用时原序降级。同步调整文件内示例 |
| `Q/nodes/search_embedding.py` | 1，2 | 读取实际 K，补返回已有元数据，使用共用过滤、明确失败结果。后续接受每个子问题独立输入 |
| `Q/nodes/search_embedding_hyde.py` | 1，2 | 独立 K 和超时，区分生成失败与检索为空，保留假设文本的调试用途，避免把它当原文 |
| `Q/nodes/query_kg.py` | 1，2 | 校验每个 ID、跳过失效引用、保留商品与标题，关联路径到源片段。区分对齐、图查询、回填异常，不扩大遍历深度 |
| `Q/nodes/web_search_mcp.py` | 1，2 | 复用 _mcp_call，拆出纯结果解析和可 await 的调用，保留同步图入口，补 deadline、清理、失败类型与外发约束 |
| `Q/nodes/item_name_confirm.py` | 1，3 | 贯通作用域与真实消息 ID，按商品保存未决项，缩小历史回填范围。后续拆出可重复的理解步骤，重规划不得重写用户消息 |
| `Q/nodes/answer_output.py` | 1，4 | 单次按实际角色格式化，按新消息水位更新摘要，失败不入记忆。后续抽取无副作用的提示词与生成函数，旧入口继续封装调用 |
| `Q/prompt.py` | 1，4 | 增加主商品、配件和待澄清对象的提取约束。后续只允许引用实际提供的证据 ID，区分偏好与产品事实 |
| `K/tools/milvus_utils.py` | 1 | 统一表达式值转义和商品过滤，向 hybrid_search、query 传原生 timeout。保留入库调用默认行为 |
| `K/tools/llm_utils.py` | 1 | 查询侧提供超时与重试上限，缓存键包含影响客户端行为的参数。入库调用默认不变 |
| `K/tools/neo4j_utils.py` | 1 | 明确驱动连接和失败后清理，查询事务的时限在调用端设置，避免把查询限制施加给批量入库 |
| `K/tools/mongo_history_utils.py` | 1 | 维护可信主体与会话归属，按归属查改删，最近 N 条稳定排序后按时间返回，增加按水位取消息的能力，去除连接串日志 |
| `K/tools/chat_memory_utils.py` | 1，5 | 摘要读写、片段检索、幂等和清理共用作用域，记录摘要水位。旧记录只在可验证归属下兼容。后续作为旧后端与可回退实现 |
| `K/api/query_router.py` | 1，6 | 请求中注入可信主体，限制同会话并发，非流式调用避免阻塞事件循环，保留最终答案与唯一终态。后续增加独立任务 ID 和版本化路由 |
| `K/api/import_file_router.py` | 1 | `/status` 同时能暴露查询结果。读取前验证查询任务归属，保持上传任务的状态查询兼容 |
| `K/api/app.py` | 1，6 | 配合可信凭证限制允许的前端来源。后续用共享路由注册替代逐个复制应用路由，检查文档端点、挂载顺序及旧接口 |
| `K/utils/task_utils.py` | 1，6 | 原子登记在途任务、归属和终态，过期清理并区分上传和查询任务。后续按任务与轮次记录，不能按节点名吞掉重试 |
| `K/utils/sse_util.py` | 1，6 | 只清理本请求队列，final 后退出，处理断连。后续增加版本化事件与跨进程传输适配点 |
| `K/front/chat.html` | 1，6 | 防止重复回车，显示冲突与失败，清空仅在服务端确认后生效。后续按 task_id 接流，保留节点日志和最终证据。支持旧事件 |
| `E/retrieval_evaluator.py` | 1，7 | 隔离运行 ID、控制记忆副作用、保存逐题有效分母、实际上下文与失败类别。后续加入有标签的检索指标和新旧图对照 |
| `E/recall_optimizer.py` | 1，7 | 验证参数是否生效，隔离 trial，评分失败不计作 0 分最优候选。后续统一试验种子与预算 |
| `T/query/test_chat_memory_utils.py` | 1 | 调整旧的 session-only 断言，补写用户过滤、去重、旧数据和删除边界 |
| `T/query/test_long_term_memory_degradation.py` | 1 | 覆盖摘要/向量故障降级，区分无权访问和后端不可用，失败回复不入记忆 |
| `Q/main_graph.py` | 6，条件 | 原图 `query_app` 默认保持。仅在接入时需工厂参数才改签名，不把新图节点直接塞进旧入口 |
| `K/requirements.txt` | 5–6，条件 | 在隔离环境证明版本组合可用后才添加 Mem0 和持久化实现依赖，核对干净安装与旧图导入 |
| `I/nodes/document_split_node.py` | 独立修复，条件 | R13。单行表保留，验证旧切分差异，仅对确需修复的资料规划重建 |
| `I/nodes/import_milvus.py` | 独立修复，条件 | R14。校验实际插入数量与 ID 一一对应，不完整批次明确标记失败 |
| `I/nodes/knowledge_graph.py` | 独立修复，条件 | R14。取消伪 ID 回查路径，细分两库结果。在引入可验证的文档边界前不调整清理策略 |

### 8.2 拟新增文件和各自职责

| 文件 | 阶段 | 输入、输出与验收对象 |
|---|---|---|
| `K/core/query_identity.py` | 1 | 解析认证主体或签名匿名凭证，校验会话与任务归属。只向内部传可信上下文，不信任请求体 user_id |
| `T/query/test_fusion.py` | 1 | 固定四路候选，断言分数、去重、来源、截断与无重排模型时的输出 |
| `T/query/test_retrieval_contracts.py` | 1 | 替身捕获真实 ANN 与返回 K、过滤条件、KG 失效 ID、超时和网络清理 |
| `T/query/test_history.py` | 1 | 时间窗口、角色、摘要水位、消息 ID、按归属回填和清空 |
| `T/query/test_query_graph.py` | 1 | 旧图澄清、双商品、四路并发、部分故障、全部失败、生成中断与成功写入次数 |
| `T/query/test_query_api.py` | 1 | 同步及 SSE 契约、旧 URL、跨用户拒绝、并发冲突、队列清理、上传状态兼容 |
| `T/query/test_evaluation.py` | 1 | 重复题号隔离、空数据、NaN、失败分母、实际参数、逐题和汇总一致性 |
| `Q/schemas/evidence.py` | 2 | 证据、来源贡献、排名与工具结果模型，统一真实切片键并保留原始元数据 |
| `Q/tools/evidence_normalizer.py` | 2 | 将 Milvus 命中、KG 平铺记录和网页摘要转换到同一模型，保留旧格式输出适配 |
| `Q/tools/retrieval_registry.py` | 2 | 注册四个薄适配器和参数约束，复用现有节点逻辑，返回带状态的任务结果。记忆读工具以后再注册 |
| `T/query/test_evidence.py` | 2 | 校验同片多来源、不同路径、空 URL、跨轮去重与旧输出兼容 |
| `Q/agent_graph.py` | 3–6 | 独立构图入口。先接计划与路由，再接证据判断、回边、核验和可选 checkpointer。旧图仍独立可调用 |
| `Q/schemas/planner.py` | 3 | 定义任务、依赖、意图与预算，拒绝未知工具、非法范围、重复 ID 和依赖环 |
| `Q/nodes/agent_planner.py` | 3 | 消费已确认对象、上下文、允许工具与缺口，简单题用规则，复杂题产出受约束计划 |
| `Q/nodes/tool_router.py` | 3 | 按依赖执行任务，验证参数和权限，以 task ID 汇合结果，写入结构化耗时和错误 |
| `T/query/test_planner.py` | 3 | 样例断言计划满足约束，错误模型输出退回允许的本地策略 |
| `T/query/test_tool_router.py` | 3 | 测越权、同工具并发、错误隔离、预算、超时和可取消性 |
| `Q/nodes/evidence_grader.py` | 4 | 将事实需求映射到实际证据，输出缺口、冲突与建议动作。规则优先，必要时追加语义评判 |
| `Q/nodes/replanning.py` | 4 | 仅为未覆盖事实生成新任务，应用重复、无进展、耗时、次数与上下文上限 |
| `Q/nodes/answer_generation.py` | 4 | 复用既有格式化与模型调用，产出草稿、实际送入模型的证据映射和不确定项，不写库 |
| `Q/nodes/answer_verification.py` | 4 | 校验引用存在、型号和关键声明支持。输出通过、有限修正或保守回复 |
| `Q/nodes/memory_write.py` | 4–5 | 最终回复后单次幂等写入，先复用旧记忆，后挂接明确的写入策略。不得由 Planner 任意调用 |
| `T/query/test_evidence_grader.py` | 4 | 覆盖子问题缺失、型号不符、来源冲突、证据不足和无凭据的自信回答 |
| `T/query/test_agent_loop.py` | 4 | 测两轮定向补查、无进展退出、预算耗尽、并发结果归并和无重复写入 |
| `T/query/test_verification.py` | 4 | 缺失或错误引文、截断后不可见证据、核验失败、流式发布时序 |
| `Q/schemas/memory.py` | 5，条件 | 区分会话事实和用户事实的来源、作用域、更新与过期信息 |
| `K/tools/mem0_adapter.py` | 5，条件 | 封装选定 SDK 的会话和用户查询、写入、按归属删除与故障降级，使用独立存储 |
| `Q/nodes/memory_retrieval.py` | 5，条件 | 统一旧记忆与候选后端的只读比较，按权限构造上下文，替代确认节点内的重复读取 |
| `T/query/test_memory_isolation.py` | 5，条件 | 对旧后端和 Mem0 跑同一组跨用户、跨会话、撤回、过期与故障用例 |
| `Q/checkpointer.py` | 6，条件 | 封装图运行的持久化选择和可信 thread_id 创建。恢复同一次执行，明确状态版本 |
| `T/query/test_checkpointer.py` | 6 | 中断重启与重复提交后只发布一次终态，历史和记忆无重复写，旧答案不污染下一次请求 |
| `E/agent_eval.py` | 7 | 从任务轨迹和人工标签计算工具选择、事实覆盖、有效补查、完成率、调用与成本 |
| `E/memory_eval.py` | 7 | 从多会话样例计算召回、纠错、遗忘和跨用户隔离 |
| `E/data/agent_cases.json` | 3 起 | 独立人工题，标注商品、事实、允许工具、证据集合、停止动作及划分 |
| `E/data/memory_cases.json` | 5 前 | 使用合成身份构造同用户跨会话与不同用户同会话名测试，包含纠正和删除 |
| `T/import/test_ingestion_contracts.py` | 独立修复，条件 | 单行表、ID 回填异常、同商品两份资料与部分写失败的离线测试 |

新目录按实际包约定补空的 `Q/tools/__init__.py` 与 `Q/schemas/__init__.py`，保持无副作用。不新建第二套检索器、聊天存储、通用 API 服务或 RAGAS 运行器。原图已有的工具、存储客户端、前端导入页和上传服务优先原样复用。

## 09　Phase 1 详细实施计划（待批准）

**目标**是在原拓扑上形成可复测、可隔离、失败可识别的对照组。Phase 1 不引入 Planner、Mem0、持久化检查点，不更换数据库、不全量重建索引。推荐按下面的顺序分批验收，每批先写能复现当前问题的测试，再做最小修改。

| 顺序 | 工作与依赖 | 验收条件 | 回退办法 |
|---|---|---|---|
| 1A　锁定对照 | 记录工作树、依赖、实际参数、模型与索引快照。先用替身记录旧图两条分支、成功响应、失败事件和进度。隔离测试状态，在 10 项旧测之外加六份测试，先看预期失败 | 不访问真实库也能复现 R1–R12 的关键行为。伪数据、运行组和试验组可区分。旧 API 的请求响应字段有快照 | 保留原代码和只读快照，测试夹具不动线上数据 |
| 1B　修复融合与精排 | R1–R3。先把有效 K 明确设回 10、10。统一 Web、KG、本地候选键，按路去重并计分，保留来源与分数。随后验证独立 K 配置 | 同片在 Vector 第 1 和 KG 第 2 时得 `1/61 + 0.5/62`。同 URL 同路最多投一票，进精排一次，被截断则零次。空 URL 不合并为同一个空串哈希。只改 Web 权重不变更 KG 贡献。精排不可用时保留融合顺序 | 融合与精排成对回退，权重与 K 独立还原。若外发策略不允许，回退也不得重新开放 Web |
| 1C　修复会话与身份 | R4–R6、R11 的归属部分。先确认可用认证来源，没有登录时由服务端签发随机匿名身份并验证凭证。将该主体关联到新建会话，所有访问先验证归属，再读取历史、摘要和片段 | A 不能查、改、删 B 的历史、状态、流或记忆。伪造请求体身份无效。旧会话无可信映射时不自动合并。16 条取最近 10，单条只显示一次。清空再问不召回旧内容，摘要按增量幂等更新 | 关闭增强记忆，保留按主体隔离的历史。旧数据先只读留存，未经明确迁移计划不回填、不清库。禁止回退到无鉴权共享读 |
| 1D　修复商品与引用来源 | R8、R10 的 ID 部分。保存每对象的对齐结果，明确配件上下文，限制回填。传递已存在标题、商品名、源 ID。对无效 KG 引用逐条跳过 | A 明确、B 模糊时只询问 B。单产品无歧义时仍走旧检索。工具异常与“找不到商品”能区分。一条坏 ID 不使可用切片消失。旧集合缺可选字段时结果仍可读 | 保留旧单商品接口，多商品无法保证时保守追问。无效 ID 不进入引用 |
| 1E　失败、时限与流式兼容 | R7、R9–R11、R15 日志部分。为各分支设置独立超时与状态，保留原并行边。只重试可恢复的只读调用。同步查询不阻塞异步路由，MCP 清理放在 finally。一个在途任务占用一个旧会话 | Web 超时仍能用本地材料。全路不可用返回故障，全部成功但无依据明确说明材料缺失。中途断流不得写记忆。每个成功/失败请求只有一个终态。第二个同会话并发请求明确拒绝且不覆盖队列。日志无密钥、原始连接串和完整聊天 | 按调用方关闭故障工具或流式输出，保留同步通道。任务清理不能影响其他用户 |
| 1F　对照回放 | R12。评测先隔离会话和写入目标，再进行本地合成回放。外部条件具备后，在隔离索引和相同模型条件下对原快照及修复版跑 mixed，再单独比较扩召 | 每题保存来源、实际输入、状态、实际 K 和耗时。报告按题区分正常、澄清、材料不足、系统失败和评分失败。原有及新增回归全部通过，差异逐例说明。缺失服务记“未验证”，不能报性能提升 | 保留原始题集、旧报告和配置，按独立运行目录回退，禁止调参污染服务进程 |

### 测试设计的关键细节

- **身份与兼容**。保留旧路由和请求主体字段。浏览器可通过同源签名 Cookie 继续访问，写请求同时校验来源。非浏览器调用者需要保留服务端凭证。已有 localStorage 中的 session_id 不能证明归属。若无法安全绑定历史，会话另起且明确告知，不能静默把旧会话分给第一个请求者。
- **删除语义**。清空当前会话即撤销原始历史、摘要和会话片段，删除范围不扩大到所有跨会话用户事实。先通过会话失效标记阻止旧读与迟到写，再让各存储按范围幂等清理。验证失败重试、并发写及不可恢复旧数据的处理。实际执行旧库清理须另评估。
- **外部失败**。区分工具“正常但无结果”和“不可用”。若有可用原文，只基于可用材料回答。若只有聊天记忆或假设文档，不作为产品事实来源。已向用户发过 delta 时不得自动从头重试导致重复文本。
- **测试分层**。离线层用确定性模型与数据库替身，检查节点、图和 FastAPI。集成层使用独立测试集合、测试数据库和合成用户，检查 Milvus 真实过滤、Neo4j ID 往返、Mongo 排序、Web 超时与 SSE 断连。真实模型层冻结模型、索引、题集及网络权限，记录冷启动与稳态差异。
- **通过标准**。原图兼容性测试通过，已确认的跨主体泄漏、错误归属、重复写、错误成功终态均为 0。资料不足可以是正确结果。时延、成本、质量阈值在取得可比基线后确定，不预先写出未经测试的提升百分比。

## 10　后续阶段、风险和决策条件

| 阶段 | 交付与验收 | 暂停条件或风险处理 |
|---|---|---|
| 2　证据与工具适配 | 新旧图调用同一套底层检索。统一 ID、来源、排名与状态。用固定候选验证新旧返回一致 | 保留旧字典接口，先不改集合。若路径与同片 ID 重复计分，先修正再引入 Planner |
| 3　计划与工具选择 | 简单参数题只查本地，关系题可查 KG，多商品可拆任务，外部时效题经授权才查 Web。无效计划回退到允许的本地检索 | 拒绝未注册工具、原始数据库语句、依赖环和预算越界。把同工具并发与失败降级纳入验收 |
| 4　缺口补查及核验 | 仅补查缺失事实。验证充分、冲突、无进展、证据不足、超时和核验失败均有确定出口。保持只写一次历史和记忆 | 记录真实缺口、最终依据、轮次和停止原因，不记录内部思维链。若增加调用却无新增有效覆盖，关闭补查并保留单轮模式 |
| 5　记忆对照，条件执行 | 先比较现有会话方案和无记忆，再用合成数据比较 Mem0。跨会话正例、跨用户负例、撤回和纠错均通过后才考虑接写 | 尚未选定 OSS 或 Platform。先验证 SDK 精确版本、过滤组合、异步接口、独立向量存储、删除、过期、数据去向和迁移成本。未验证时保持旧方案。无可信映射禁止升级旧摘要为用户事实 |
| 6　恢复与服务 | 服务端绑定主体、会话、独立请求与线程。模拟中断、重启、重放，确保不复用旧答案、不重复发事件和写记忆。旧地址仍可用 | 单进程队列不能跨 Worker。检查点仅保存可序列化、受限且有期限的状态。若承诺断线补发事件，还需带序号的可回放存储，单独 Pub/Sub 不够 |
| 7　评测与优化 | 同题同条件汇报分组结果、有效分母、失败和成本。把已标注的证据覆盖与引用正确性和 RAGAS 同时报告 | 题量小仅作探索性结果。Web 先用冻结响应做对照，实时性另测。缺少稳定金标 ID 时禁止解释 Recall@K、MRR、NDCG |

### 建议的消融顺序

1. 先记录原始四路快照与修复后四路结果，两者保持相同记忆开关。原始快照只在隔离环境作为对照，安全修复不能为对照而在真实环境关闭。
2. 固定修复后的检索、身份和上下文策略，依次比较固定四路、动态选路、加入评分但不补查、加入定向补查。评分本身若不改变答案动作，单独评估其缺口识别能力。核验作为独立开关，分别观察支持率和首段延迟。
3. 同一稳定查询策略下，另做无记忆、原会话记忆、Mem0 会话记忆、再加用户记忆的对照。逐组重置状态。跟进场景只允许同一脚本内的轮次共享历史。
4. 对每题保存任务成功、工具选择、缺口是否补齐、引用是否对应真实材料、工具调用数、首段和总耗时、Token、成本及错误。有效补查率以确有缺口且发起补查的题为分母，同时报告误触发率。人工复核分歧，P95 同时给样本数，不跨题集比较平均分。

**本轮的决策建议**是优先修复现有四路查询图，再单独验证动态选路和补查的价值。下一次讨论优先确定两个产品行为。资料不足时是否允许把改写后的问题发到公网，以及没有登录凭证的旧会话如何处理。建议默认不向公网发送含个人或内部信息的内容，未能证明归属的旧会话暂时隔离。这两个决定会直接影响路由、记忆、前端和可重复评测。

**停止点**　Phase 0 审计结束。未修改业务代码、配置或测试文件，未实施新增模块、上线、写库或数据迁移。后续执行以确认范围为准。

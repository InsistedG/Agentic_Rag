# 手册导入与证据来源

## 现状 · 上传入口和 Import Graph

[上传接口](../../knowledge/api/import_file_router.py) 同步保存文件，随后在后台执行 [文件服务](../../knowledge/services/file_import_service.py)。ZIP 递归查找排序后的首个 Markdown。图入口只接收 PDF 或 Markdown 路径。服务用 stream 更新进度，不依赖独立示例函数返回的最后一个节点更新。

```mermaid
flowchart TD
    A["上传 PDF、Markdown 或 ZIP"] --> B["保存入任务目录，ZIP 取首个 Markdown"]
    B --> C["entry_node"]
    subgraph Prepare["文档处理"]
        C -->|"PDF"| D["pdf_to_md_node"]
        C -->|"Markdown"| E["md_img_node"]
        D --> E
        E --> F["document_split"] --> G["item_name_recognition"]
    end
    subgraph Persist["向量与图谱"]
        G -->|"商品已确认，按配置保存"| H["bge_embedding"] --> I["import_milvus"]
        G -->|"来源、识别或商品写入失败"| X
        G -->|"启用时，独立核对单行回执"| P[("Milvus 商品")]
        I -->|"完整回执或空批跳过"| J["knowledge_graph"]
        I -->|"非法批次或写入未确认"| X["终止，人工核对"]
        I --> K[("Milvus 切片")]
        J -->|"准备失败，旧实体和图不替换"| X
        J -->|"来源、抽取、实体向量与目标检查通过"| U{"启用实体集合"}
        U -->|"是"| L[("Milvus 实体")]
        L -->|"写入未确认"| X
        L -->|"回执完整"| N[("Neo4j 商品图事务")]
        U -->|"否"| N
        N -->|"提交未确认"| X
    end
    J -->|"空列表跳过"| Z(["结束"])
    N -->|"提交确认"| Z
```

[图定义](../../knowledge/processor/import_process/main_graph.py) 与 [状态](../../knowledge/processor/import_process/state.py) 决定分流。entry_node 先校验路径与后缀，不支持的后缀会抛出验证错误。路由函数自身在两个开关均关闭时返回结束。

| 节点 | 消费 → 产生 | 影响与复用边界 |
|---|---|---|
| [入口](../../knowledge/processor/import_process/nodes/entry_node.py) | import_file_path、file_dir → 文件标志、pdf_path 或 md_path、file_title | 保留后缀和目录约定 |
| [PDF](../../knowledge/processor/import_process/nodes/pdf_to_md_node.py) | PDF → Markdown 路径与资源 | MinerU 解析 API 或本地 CLI 取决于配置，需单独验证外发范围 |
| [图像](../../knowledge/processor/import_process/nodes/md_img_node.py) | Markdown、相对资源 → 处理后的 md_content | VLM 与 COS 涉及图像数据和访问策略 |
| [分块](../../knowledge/processor/import_process/nodes/document_split_node.py) | md_content → 带层级与标题的 chunks | 保留表格、型号与限定条件，单行表丢失风险单列 |
| [商品识别](../../knowledge/processor/import_process/nodes/item_name_recognition.py) | file_title 与 chunks → 商品名称和切片归属 | 同商品不同手册或版本要独立追溯 |
| [编码](../../knowledge/processor/import_process/nodes/bge_embedding.py) | 切片文本 → 稠密与稀疏向量 | 复用 BGE-M3，查询与入库向量契约须匹配 |
| [切片入库](../../knowledge/processor/import_process/nodes/import_milvus.py) | chunks → 整批校验、插入、按序回填十进制字符串 ID | 非空批次须同时核对插入数、主键数量、合法性和唯一性，失败不建图 |
| [图谱](../../knowledge/processor/import_process/nodes/knowledge_graph.py) | 商品、切片、ID → 实体、关系与来源 | [Milvus 实体写入](../../knowledge/processor/import_process/nodes/writers/milvus_entity_writer.py) 与 [Neo4j 写入](../../knowledge/processor/import_process/nodes/writers/neo4j_graph_writer.py) 分开，跨库一致性待验 |

## 进度和终态

后台每个 UUID 由一个任务写入。导入节点完成时从运行中转入已完成，异常或取消仅移除当前标记。后台捕获普通异常时先准备固定提示，再发布失败状态。状态接口只在失败时显示核对提示，终态不返回运行项，导入任务不返回答案。查询任务的 q_ 标识和会话验证保持独立。

[导入页](../../knowledge/front/import.html)按文件分别查询。PDF 8 步，Markdown 或 ZIP 7 步。仅在接口返回 completed 且全部步骤按序完成时显示 100%。上传等待最多 120 秒，状态读取单次最多 15 秒，间隔 1.5 秒。连续三次无法取得有效状态则保留最近进度、提示未确认并停止查询。网络异常不会中止后台工作，页面不会重发上传。服务重启可能丢失进程内任务记录。显示失败或未确认时均应先核查入库。

## 商品识别和归属

[Phase 7.54](../reviews/phase-7.54-start.md) 起，识别前核对每片的文件标题、正文、章节和分段。拒绝已有商品、旧主键和其他不属于分块输出的字段。模型仍只看文件标题和默认前三片，每片正文截到 800 字符，拼出的切片上下文至多 2500 字符。只有确认过的单行商品名才会进入后继。识别失败不再改用文件名。两个包都叫 readme.md 时，模型超时不能让它们自动归入同一商品。

商品集合名为空字符串时，保留识别并跳过商品编码和保存。启用时需要完整连接配置。校验单行 1024 维 BGE-M3 向量、CSR 稀疏向量和集合描述后才插入。商品主键是自动生成的 VARCHAR 数字串，切片与图谱来源沿用 Int64 规则。回执不完整时终止任务，先检查商品集合。即使商品写入成功，后续编码或切片写入仍可能失败，不能据此认定全链路可用。

商品识别与图谱抽取共用[模型终态检查](../../knowledge/tools/model_response.py)。LangChain 消息须有完成标志，明确截断、拒绝或工具动作不能继续，即使正文看似有效。图谱传输异常或正常空答保留原重试上限。现有普通离线替身可不带元数据。不验证模型的语义正确性，单行错误型号仍可能通过，上传前应复核资料和型号。

## 切片写入失败时

[Phase 7.46 验收](../reviews/phase-7.46-end.md)覆盖五个文本字段、INT8 分段号、稠密和稀疏向量。新批次不得携带旧主键。当前 SDK 2.6.12 对原建表参数未开启动态字段。额外字段、来源不符、分段号超过范围等在连接切片库前拒绝。商品识别可能已写入其他集合。空列表沿用原先跳过规则，不代表已有可用证据。

若插入抛错或回执不完整，停止本次图谱后继。先核对商品、文件、章节和实际主键，确认是否部分或全部入库。不要直接重传或按商品清空。客户端无法回滚远端，完整回执也不能独立验证服务器的行顺序。成功路径仍可能重建同型号图谱。

## 图谱更新的失败处理

切片写入完成后，[图谱节点](../../knowledge/processor/import_process/nodes/knowledge_graph.py)只接受当前商品和文件的原片。片号必须是唯一的十进制 Int64 字符串。缺失时不再补造哈希。先并发抽取，再按输入顺序校验实体和关系。模型明确返回两个空列表的片可跳过。整批无实体、无响应、非法结构或不同实体被截成同名时，本次任务失败，原图与原实体保持不变。

启用实体集合时，先为每片准备去重后的实体向量。检查目标 Neo4j 数据库可读、Milvus 集合可加载且描述与原有字段兼容。不存在的实体集合可能在此阶段创建。更新时使用参数化商品名清理原实体，每片写回需核对行数与主键，全批也不得重号。全部回执确认后，才在同一 Neo4j 托管事务内以商品为单位清理和写入新图。实体集合未配置时仅处理 Neo4j。

| 失败处 | 操作建议 |
|---|---|
| 准备或目标检查 | 核对已写入的切片、商品、文件、模型输出与目标结构。不要直接重传 |
| 实体清理或插入未确认 | 暂停同商品导入。核对实体集合当前行数和每条 source_chunk_id，旧图尚未开始替换 |
| 图事务执行或提交失联 | 核对新旧图中的原片号及关系，再逐项对照切片与实体向量。禁止自行推定事务已提交或已回滚 |

同进程固定数量的锁保证同商品的更新过程互斥。不同进程、其他写入者、预检后断线、跨库提交与可见性仍独立。全批向量保留在内存，超长手册需另外评估内存、服务端事务限制和提交耗时。当前成功更新仍会替换同商品的旧图和实体，同商品不同文件没有独立版本。应用失败状态只提示核对，不带出原文、商品或驱动异常。

## 参数如何进入证据

[分块节点](../../knowledge/processor/import_process/nodes/document_split_node.py)在 Markdown 标题拆分前处理独立 HTML 表。单行键值保留为一条带标签的文本，例如「- HDMI：0。」。多层表头按行列位置组合，无法识别配对的表格优先保留文本。正文中的比较符和实体不再经整篇 HTML 序列化。表外普通段落仍会按原配置切分。

短段合并要求父标题和标题均相同。相邻两个型号或两个工作模式的标题不同就各自成片。代价是切片数量、识别上下文和新生成的 ID 可能变化。[商品识别](../../knowledge/processor/import_process/nodes/item_name_recognition.py)默认仍取前 3 片，并给整个文件回填同一商品名。多型号合订本即使标题拆分正确，仍需先复核文档级商品归属，不能视为按型号分别入库。

[证据判定](../../knowledge/processor/query_process/agent/grading.py)在入选和已截断的同范围候选中检查带明确提示标签的相反说明。未核实的表格行可以阻止单侧结论，不能作为直接引文。列出 VGA 和 HDMI 不足以证明双屏并用。

## 对 B1 和评测的影响

- **旧资料需单独核查。** [历史审计](../SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) R13 的修正仅适用于新切分流程。现库不会自动重建，旧切片仍可能缺少参数或标题。
- **重导会改变引用。** R14 涉及切片追加、按商品重置图数据和缺失回填时的非数字引用。Phase 1 仅在读端隔离无效引用。不能用本地中间文件的位置直接替代 Milvus 主键。
- **任务完成与来源可用要分别核验。** 建议独立导入变更记录文档指纹、版本、章节或表格坐标、切片指纹、分块版本、索引快照和实际主键。只有完成数量、引用回查和抽样核对的快照才作为基准。跨库中断时保留旧可用快照，待核对后再切换。
- **权限随来源传播。** 插图可见性、服务端外发和原始文档保留需要独立审查。来源授权不足时禁止进入公开报告或外部评判。

Phase 1 不改变导入实现、桶权限、索引或现库。后续修复应先在独立空集合验证同商品两份资料、重复导入和中断重试。任何真实清理、回填、重建、切换都需单独批准。

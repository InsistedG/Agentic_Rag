# Phase 7.28 · 手册版本取回与排序前适用范围核验

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-preserve-manual-scope-before-ranking/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-preserve-manual-scope-before-ranking/design.md) · [增量](../../openspec/changes/archive/2026-12-27-preserve-manual-scope-before-ranking/specs/manual-scope-selection/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-preserve-manual-scope-before-ranking/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。三路取片都没有请求已有的快照和版本列。离线按列返回时，旧片可被当成当前资料。即使保留元数据，异快照、未绑定版本或空型号的高位片也可能挤掉当前手册，导致错误缺证。

ADR-005、ADR-006、ADR-007、ADR-010、ADR-012 已接受。为受控 Agent 的向量、HyDE 和图谱回填读取集合已声明的快照与版本。按本轮请求和任务目标在 RRF 截断前筛查本地候选，保留原始命中及完整性冲突。禁止用不适用的原片给出结论。

本机基线为 7.27 的 4846 项和插件 426 项。沿用旧冻结数据与执行参数，只有新增合成反例限制为一个 RRF 名额。采集两侧状态、引用和调用数。回退可整体撤销此次取片、候选过滤及其新测试，停用受影响的候选实例。无真实数据库、外部模型、跨版本自动选取、索引迁移、依赖或 HTTP 契约变动。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-233|SPEC-072 / SC-238 / TEST-238|knowledge/tools/milvus_utils.py、knowledge/processor/query_process/nodes/{search_embedding,search_embedding_hyde,query_kg}.py、retrieval/adapters.py、knowledge/test/query/test_manual_projection.py|每个通道只取已声明的可选列。旧集合和非 Agent 请求保留原行为，声明列丢失或类型错误不提升为当前资料。探测不增加查询，不越过取消和时限。|
|TASK-234|SPEC-072 / SC-239 / TEST-239|knowledge/processor/query_process/agent/{graph,grading}.py、knowledge/test/query/test_manual_scope_rank.py|不适用原片不占 RRF 名额、不进入重排，不沿用失效选择。保留全池、命中顺序、权重和次数，评分再校验。有效冲突仍会阻止单侧结论。|
|TASK-235|SPEC-072 / SC-240 / TEST-240|knowledge/test/query/test_manual_scope_delivery.py、docs/evaluations/phase-7.28-comparison.md|同步和 SSE 不交付异快照或未绑定版本。单槽第二位有效时返回正确原片，无额外补查。只剩旧片时不得肯定或否定，独立正常题和恢复仍通过。|

TASK-236。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

仅在受控 Agent 取片启用。无 describe_collection 时沿用原投影，受控模式如收到额外的合法元数据仍保留。声明列不在返回行、类型错误或空快照不能回退成当前快照。未声明快照采用旧请求的快照，空串版本沿用无版本约定。旧入口及实体搜索不变。

已声明请求快照时，复用评分的来源、快照、版本、标题和商品条件。按命中任务取目标，同键不能借用别的目标。当前控制器没有外部版本绑定，非空版本不参与决策。保留无请求快照的影子排序语义和独立 grade 的显式版本接口。

先固定 A1 单品标准问法，首位异快照、首位非空版本、仅异快照、仅非空版本、正常五组。合成客户端按字段投影，单槽。每种模式均要求 5/5。另测双屏或两品的局部缺证、同号异版等边界。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。启动前 OpenSpec 41/41，新增三个场景尚无测试，实现前按反例先测。取片和排序同步开展，交付组在原独立回放树跑基线，不在开发树撤销他人改动。retrieval/adapters.py 相对 knowledge/processor/query_process，按需调整取片边界。

## TASK-234 范围补充复审

回归由 24 失败、9 通过转为 33 通过后，独立审查与源码核对发现：原池会从另一条命中补全缺失的商品名。仅检查合并后原片，空归属命中会借到其他任务或渠道的高位票。新增 4 个用例均失败。Codex 受托批准在 knowledge/processor/query_process/retrieval/evidence.py 构池时额外保留具备原始商品归属的命中引用供排序使用。build_pool 的原签名、返回内容、持久化结构与未绑定快照的影子路径不变。新验证纳入 SC-239。

## TASK-233、234 异常边界复审

字段描述接口完全不存在时保留旧调用。若已返回描述但缺少 fields、名称为空、重复或类型异常，不能假定集合没有版本信息。Codex 受托批准在原取片工具和投影测试内补充描述异常用例，禁止异常后继续取片。明确的可选列空列表仍采用旧投影。补充完整 DecisionService 的归属对照，沿用同一单槽限制。

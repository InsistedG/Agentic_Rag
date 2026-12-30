# Phase 7.4 · 图谱检索的归属与请求上限

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-validate-graph-evidence/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-validate-graph-evidence/design.md) · [增量](../../openspec/changes/archive/2026-12-27-validate-graph-evidence/specs/graph-evidence-bounds/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-validate-graph-evidence/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。合成探针中一次模型回复包含 300 个短实体，仅 1704 字节，导致 300 次对齐和 600 次种子查询。错属种子及原片引用可被后续同号命中掩盖，50 条重复引用和 50 个正文变体能生成 2500 条候选。原始种子附加字段还能使回执无法序列化。

在候选图谱节点按步骤检查客户端响应、限制后继查询数量、核对设备与来源归属，保留合法结果、原位次及冲突证据。只约束 ToolRun 派发的图谱副本。默认图和旧适配器行为、模型字节上限、冻结评测、排序和外部依赖均不改。只做本地合成实验。

依据 ADR-005、ADR-006、ADR-007、ADR-009。用节点副本上的显式标记区分候选与旧入口，校验响应前不读取任意附加字段。单次至多 8 个去重实体，每个至多 5 条对齐结果和一次精确、一次模糊种子查询，保留单项恰好达到回复 2048 字节的合法结果。各层按宿主设置的上限检查，片段回填与展开分别不超过 kg_max_total_chunks。列表超限一律拒绝该批，不能截断异文。非法行计 invalid，缺正文计 missing，合法项保留。仅在所有项损坏时标 invalid_response。SDK 内部重试和服务器内存分配不在本地计数内。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-124|SPEC-049 / SC-152|TEST-152|processor/query_process/nodes/query_kg.py、processor/query_process/agent/tools.py、test/query/test_kg_entity_bounds.py|test_kg_inputs。严格解析仅含 entities 的 JSON，稳定去重，拒绝损坏数据，超限抽取不编码。对齐必须是零组或单组，先核对命中字段和设备再交给图谱，混合错误有记录|
|TASK-125|SPEC-049 / SC-153|TEST-153|processor/query_process/nodes/query_kg.py、test/query/test_kg_node_bounds.py|test_kg_nodes。种子只投影授权商品和合法名称，一跳必须连接当前种子且商品一致，违规行不得发起下一次请求，回执结算一次|
|TASK-126|SPEC-049 / SC-154|TEST-154|processor/query_process/nodes/query_kg.py、test/query/test_kg_chunk_bounds.py|test_kg_chunks。仅使用实际种子商品的原片引用，回填逐条核对引用归属。保留原始位次和同号异文，超过引用、回填或展开上限则整批拒绝|

TASK-127。严格逐项 TDD。完整基础、恢复与插件、压测和冻结对照必须无失败或跳过。复核合成页面，审批归档前检查编号、链接、Git 范围和正式规格。

缺省配置按每实体 3 个种子候选、总种子 30、每个种子关系 50、总关系 50、取片 50 验证。当前 B1 受控语法中每个动作仅授权一个型号。保留旧集合缺 item_name 的对齐与回填兼容，前者只能在当前商品内查种子，后者必须能追溯同一已核对的原片引用。无新依赖。回退可关闭候选图谱检索，使用原入口。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 4 项，开始时任务 0/4，材料 4/4，严格校验 18/18。编号承接 SPEC-048、SC/TEST-151、TASK-123。新增范围另行复核。

## 补审

回查助手实际按不同 ID 数请求正文。即便下游已能保留同号异文，单个 ID 也只请求 1 条，会让服从 limit 的数据库隐藏另一条。给候选增加可选行数限制，请求取片上限加一，发现溢出即拒绝。宿主上限不得超过 16383，以适应常用的 16384 行窗口。旧调用不传参数，继续按 ID 数查。额外区分损坏响应与合法空列表。只覆盖数据库实际返回的内容，不保证数据库返回其内部全部版本。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-128|SPEC-049 / SC-155|TEST-155|knowledge/tools/milvus_utils.py、processor/query_process/nodes/query_kg.py、test/query/test_kg_chunk_bounds.py|test_kg_chunks_window。仅候选按总上限加一回查。超额拒绝而非截断，不能因单 ID 隐藏冲突，旧入口仍按不同 ID 数回查|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。

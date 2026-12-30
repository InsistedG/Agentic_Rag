# Phase 7.3 · 候选工具中止与模型总预算

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-bound-agent-tool-calls/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bound-agent-tool-calls/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bound-agent-tool-calls/specs/agent-tool-limits/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bound-agent-tool-calls/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。隔离实验中，HyDE 或图谱抽取返回前撤销运行，外层已报取消，工作线程却继续编码与检索。另有 D4 在结构化模型上限为一次时继续调用 HyDE。两者都会增加没有受控额度的调用。

让候选工具每个新的客户端动作服从当前作用域、取消状态和原截止时间，决策服务将结构化和工具内模型调用纳入同一总额度。只改本机执行治理。禁止切换默认图、修改冻结题与既有计数口径、联网和新增依赖。保留旧固定图和原节点的独立入口。

依据 ADR-005、ADR-007、ADR-009、ADR-012。对每次适配的独立节点副本提供 check_client() 回调，沿用执行器的活动检查、原锁和已结算标记。禁止把回调、运行对象和模型写进图状态。BaseNode.invoke_tool_model(client, prompt) 负责调用模型和在配置预算时核对预留与回复。入口通过 run 关联本轮预算，结构化 calls / used 保留原定义，tool_calls / tool_used 单列，total_calls / total_used 为总量。各类竞争同一把锁。实际 UTF-8 输入字节加 128 余量和 2048 回复预留，单次及累计上限沿用 16384 / 65536，模型合计不超过 16 次。失败不返还。SDK 中已发出的同步请求不能强杀，检查可阻止后继请求，不保证供应商账单。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-118|SPEC-048 / SC-147|TEST-147|processor/query_process/base.py、processor/query_process/retrieval/adapters.py、processor/query_process/retrieval/executor.py、processor/query_process/agent/tools.py、processor/query_process/nodes/search_embedding.py、processor/query_process/nodes/search_embedding_hyde.py、test/query/test_agent_tools.py|test_client_boundary。候选副本停止继续发起编码和混搜，超时结算后工作线程也停止后继请求。只结算一次，旧图不额外读取会话|
|TASK-119|SPEC-048 / SC-148|TEST-148|processor/query_process/nodes/query_kg.py、test/query/test_agent_kg_limits.py|test_kg_boundary。每次新客户端调用须复核，不能因循环、事务回调、重试或异常吞掉撤销而继续检索，正常路径保持|
|TASK-120|SPEC-048 / SC-149|TEST-149|processor/query_process/agent/context.py、test/query/test_agent_context.py|test_model_ledger。保留原有结构化计数，提供工具内和总量计数，统一限制单次窗口、累计单位和次数。失败预留不返还，所有剩余额度按合计计算|
|TASK-121|SPEC-048 / SC-150|TEST-150|processor/query_process/base.py、processor/query_process/agent/service.py、processor/query_process/agent/tools.py、processor/query_process/nodes/search_embedding_hyde.py、processor/query_process/nodes/query_kg.py、test/query/test_agent_model_limits.py|test_tool_model。调用前按实际内容预留，拒绝未获配额的模型，坏回复禁止进入编码和查询，旧节点保持兼容。正常配对及额外模型计数可核对|

TASK-122。逐项 TDD，检查默认路径、超时后的迟到线程、并发竞争、冻结三档 36 个位置、系统压测、插件与基础回归，无失败跳过。再更新两页做受托复验，核对 OpenSpec、链接、Git 范围与验收记录。

绑定接口为 Budget.reserve_tool(prompt, reply=2048)，支持字符串或由字符串消息构成的列表，拒绝无效值。没有提供工具预算的历史独立节点保留原调用方式。模型未声明结束原因时按本地替身协议检查，显式异常结束拒绝。不可把字节估算当计费或将重试限制当作强制取消。回退可禁用独立候选、保留默认入口与冻结报告。复验仍只允许更新空闲且确认归属的 18765 和 18766，原隔离环境、授权、审批和限制不变。

## 受托启动

2026-12-27，按本次委托通过上述本地 5 项。启动前 0/5，材料 4/4，严格校验 17/17。前序编号 SPEC-047、SC/TEST-146、TASK-117。执行中发现额外契约影响单独复核。

## 补审

适配器复核发现 Milvus 读取字段时会先请求集合描述，取回结果后还会执行第二个客户端动作。追加该处边界，向量、HyDE 和图谱统一使用可选的 before_request 回调，在描述后再次核对剩余时间及权限。原导入和非候选调用不绑定候选作用域。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-123|SPEC-048 / SC-151|TEST-151|knowledge/tools/milvus_utils.py、processor/query_process/nodes/query_kg.py、processor/query_process/nodes/search_embedding.py、processor/query_process/nodes/search_embedding_hyde.py、test/query/test_agent_tools.py|test_schema_boundary。在发起第二次混搜或取片前再检查，不能复用探测前的剩余额度，原有无回调调用仍兼容|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。

# Phase 7.11 · 候选链路原始响应与同条件反证核查

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-check-original-decision-inputs/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-check-original-decision-inputs/design.md) · [增量](../../openspec/changes/archive/2026-12-27-check-original-decision-inputs/specs/original-decision-inputs/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-check-original-decision-inputs/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。合成回放中，即使 SDK 禁止重试，同源 307 仍会让规划、写作、HyDE、图谱重发一次。多条 choices 中第二条拒绝会在转换时消失。D2 反证仅加「注意」前缀会漏判并错误保存可行接法。

限制受控同步 SDK 到一次不跟随重定向的模型请求，先检验原始响应再允许转换，并拦住同一条件下带明确提示语或端口别称的相反证据。不改默认图、不处理任意第三方客户端或自定义传输，不增加依赖、不扩大模型出站范围、不把不确定句提升为引文。

依据 ADR-004、ADR-005、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。逐次绑定转发给原有连接池的同步 HTTP 客户端，在请求层关闭重定向，共享客户端不变，保留超时、检查和预算。任何原始候选歧义、错误和非终态都必须在取首条前拒绝。扩充已有原片异议预检，只在主体、方向、条件都相符时阻断单侧结论。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-155|SPEC-056 / SC-176|TEST-176|processor/query_process/agent/model.py、processor/query_process/base.py、test/query/test_sdk_redirect.py|test_sdk_redirect。四路均不自动跳转，单次预留至多一次 HTTP 请求，成功对照可用，共享连接保持原行为|
|TASK-156|SPEC-056 / SC-177|TEST-177|processor/query_process/agent/model.py、processor/query_process/base.py、test/query/test_sdk_envelope.py|test_sdk_envelope。原始回包须为唯一索引 0 的完整助手消息，不丢弃拒绝信号，失败不能进入后续检索、引文或交付，保留旧替身|
|TASK-157|SPEC-056 / SC-178|TEST-178|processor/query_process/agent/grading.py、test/query/test_manual_dissent.py|test_manual_dissent。同条件异议只阻断原结论，不产生引用或记忆，不向模型泄漏未选片。异条件、示例和已撤回信息不干扰|

TASK-158。逐组观察有效失败与修复，全量回放基础、插件、业务与记忆配对，复查两页和归档。

仅使用 httpx 内存传输、合成目录、临时运行和本机隔离页面。新规则不保证覆盖任意自然语言、连接池内部自定义重试或远端行为。回退时停用这类客户端和存在歧义的目录，保留原有授权检查。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 4 项，开始时任务 0/4，材料 4/4，严格校验 25/25。编号承接 SPEC-055、SC/TEST-175、TASK-154。新增范围另行复核。

## 补审

追加离线探针发现 HyDE 客户端显式 0.75 秒会被改为 20 秒，使用受控时钟 50.0 会在预留前被错误判为过期。另有两次跨运行相同路由请求在 LangChain 内存缓存启用时只触发一次原始响应核对。候选工具按本动作时钟在预算预留后装配，与结构化路径共同禁用共享响应缓存，现有独立节点和默认图保持原有行为。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-159|SPEC-056 / SC-179|TEST-179|processor/query_process/agent/model.py、processor/query_process/base.py、processor/query_process/retrieval/executor.py、processor/query_process/nodes/query_kg.py、processor/query_process/nodes/search_embedding_hyde.py、test/query/test_sdk_tool_scope.py|test_sdk_tool_scope。不延长工具超时，保留动作和总截止，逐次读取新响应，缓存与共享客户端行为原样保留|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。

## 补审

SC-179 第一轮修正已通过 5 项，仍有 8 项在真实下游调用前报超时。Milvus 的 _timeout 用系统时钟解释执行器的绝对截止，与注入时钟不同源。仅令工作线程在既有截止旁同步绑定和还原时钟。非查询和默认时钟语义不变。另验证本次 SDK 请求在发送前失去作用域时零传输。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-160|SPEC-056 / SC-180|TEST-180|knowledge/tools/milvus_utils.py、processor/query_process/base.py、processor/query_process/agent/model.py、test/query/test_sdk_scope_clock.py|test_sdk_scope_clock。下游读取同源时钟与剩余时长，不遗留线程状态，SDK 在 HTTP 发送前复查权限|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。

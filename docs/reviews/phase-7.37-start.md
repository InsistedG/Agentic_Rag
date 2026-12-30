# Phase 7.37 · 限制候选 Agent 发给模型的单次生成上限

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-bound-agent-completion-requests/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bound-agent-completion-requests/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bound-agent-completion-requests/specs/agent-completion-ceilings/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bound-agent-completion-requests/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。同步候选已在发出请求前预留回复空间，收到结果后校验 UTF-8 字节。然而在真实 SDK 与内存传输中，结构化模型配置 reply=128 的请求未携带生成上限，或延用客户端的 8192，透传额外参数也能覆盖。仅在事后丢弃超长回答无法限制请求本身。

ADR-005、ADR-009、ADR-010、ADR-012 已接受。在受控的同步 Chat Completions 中给每次请求单独指定正整数输出 token 上限。结构化模型以本次 reply 数值为上限，HyDE 与图谱抽取为 2048，同时保留更小的已配置限制。拒绝可能覆盖上限的透传参数。保留后验字节和完整性校验，不能把 token 上限当成字节数、实际用量或费用。

只调整候选同步 ChatOpenAI 每次请求的参数与原有输出校验衔接，保持模型名、提示、依赖、预算口径、共享对象和默认图。保留模型返回后独立校验，覆盖超长多字节与截断。隔离实测全部使用 httpx.MockTransport 和合成输入，外部请求为零。失败时关闭候选真实模型装配，回退该次副本限制并保留反例。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-263|SPEC-080 / SC-260 / TEST-260|knowledge/processor/query_process/agent/model.py、knowledge/test/query/test_sdk_generation_cap.py|最终请求仅有一个与本次上限相符的参数，异常限制在网络前拒绝。无共享实例污染，原有超时、取消、单次尝试与完整答案要求继续成立。|
|TASK-264|SPEC-080 / SC-261 / TEST-261|knowledge/processor/query_process/base.py、knowledge/test/query/test_tool_generation_cap.py、docs/engineering/agent-checks.md|两种工具的实际请求都受限，保留图谱 JSON 要求和当前调用记账。禁止无效回复进入后续检索。|

TASK-265。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

只改受控运行的客户端副本，不更改独立直接调用、未受控默认图和框架代理。客户指定的更小正整数必须保留。

仅核验本机内存传输与合成证据。第三方是否遵守参数、计费单位、推理 token 及实际语义效果须另外评测。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 49/49。已复核 SDK 请求、结构化模型和工具入口。采用现有 reply 数值作为独立 token 硬上限，保留原字节预算，两者各自生效。不声称可以替代模型分词、账单与语义测量。

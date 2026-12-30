# Phase 7.68 · 把适用条件筛选从单独的首轮评分接到完整候选服务

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-verify-scoped-agent-delivery/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-verify-scoped-agent-delivery/design.md) · [增量](../../openspec/changes/archive/2026-12-27-verify-scoped-agent-delivery/specs/scoped-agent-delivery/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-verify-scoped-agent-delivery/tasks.md)

PRD-001 B1、ADR-005、006、007、010、012，SPEC-108，SC/TEST-351 至 353，TASK-381 至 384。

以本机 7.67 为父，只允许验证后新增 codex/agentic-rag-scoped-delivery-verified 本机分支，不推送。

为 AgentQueryService 和 DecisionService 增加仅由服务器传递的严格布尔配置，默认关闭。仅在独立本机命令 --scoped-delivery 显式启用。使用 135 片冻结手册、17 个已核实的向量目标、真实 CPU BGE 与 Milvus Lite、受限 SamplePlanner 和固定 HyDE 文本。保留其他实验、生产 API、已开网页、Qwen 五题、数据归属、依赖与预算。

沿用 7.64 九题原始输入、结论和全部原片金标。每次检索返回该型号前十，完整保留证据池。对各任务先独立计算合规候选，再核对模型输入、顺序、数量、得分和截断结果。零适用候选按缺证处理，D3 在 75Hz 仅补查一次，其他八题不补查。两种传输各九题、35 次查询、350 个命中、34 条最终引文，另跑同一会话 D1 的 75→60→75 共 12 次查询和 12 条引文。禁止请求覆盖配置和隐式兜底。未达标保留失败，禁用参数即回退。

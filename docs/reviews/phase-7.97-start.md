# Phase 7.97 · 阻止同一设备的部分工具故障被当成可持久化的完整取证

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-require-healthy-attempts-for-device-writes/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-require-healthy-attempts-for-device-writes/design.md) · [增量](../../openspec/changes/archive/2026-12-27-require-healthy-attempts-for-device-writes/specs/device-write-health/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-require-healthy-attempts-for-device-writes/tasks.md)

PRD-001 B1，ADR-005、007、008、010、011、012，SPEC-137，SC/TEST-441 至 443，TASK-500 至 503。

以上版 7.96 为父，增加本地 codex/agentic-rag-write-health-verified。要求跨工具故障实测零误写，既有有效答案、引文与健康行为不退化，独立重放、OpenSpec、恢复与插件均通过。

仅收紧候选 DecisionService 的成功写入资格。已有接口、答案和引用不变，不改变正常空回执、单侧独立反证、执行与重试、预算、状态、会话协议、历史记录、Provider、检查点或用户数据。候选的多轮和恢复路径本来就调用 qualifies，验证两种消费者都能阻断不合格结果。只测合成客户端及临时库。

去掉双重判据。明确的草稿经现有规则核验且实际发起过取证、所有已返回的工具回执均为 ok 或 empty，才有资格进入既有的成功写入分支。继续保留结论和必要证据、来源与目标的一切限制。错误、超时、跳过不能等同于空。正常空结果有时与另一路完整证据并存，这种情况仍可写。未取证的待补目标继续受独立的澄清合同管控。只读回答可以保留当前可验证的独立事实。该决策优先保证会话和断点恢复不固化不完整执行，代价是辅助工具故障时用户可能需要重述设备。

固定首轮四个向量步骤和额外一次同目标的 HyDE 或图谱，分别以 D1 反证、D2 全支持、D3 缺证、D5 冲突运行。核对实际失败回执、真实图和账本、答案和原片、授权、资格及完整核验凭据。分别验证 HTTP 同步与 SSE、失效和下一轮重问、已有设备更正及恢复关系。异常写入为零。不能把有效空回执当故障，不能伪造澄清、重试、恢复或进行真实持久化。退回时停止受影响的写入路径，保留前版仅用于复现。

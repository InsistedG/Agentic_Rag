# Phase 7.39 · 核对候选查询每轮模型回报的 Token 用量

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-measure-agent-chat-usage/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-measure-agent-chat-usage/design.md) · [增量](../../openspec/changes/archive/2026-12-27-measure-agent-chat-usage/specs/agent-chat-usage/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-measure-agent-chat-usage/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。受控请求已经预留 UTF-8 字节并限制生成上限，运行结束却无法从同一份预算核对实际返回的模型用量。规划、重新规划、HyDE 与知识图谱可能共享一次查询的额度，累加不完整回执会低报。

ADR-005、ADR-009、ADR-010、ADR-012 已接受。在单轮 Budget 中提供独立的 chat_usage() 快照，仅核对本轮受控同步 Chat Completions 原始回包的三项用量。保留预留与有效回报次数，全部预留都有合法回报且至少一次才展示合计，缺项保持未知。HTTP 失败、截断、无用量和未知价格不猜数。不改变模型行为、原始预算、对外字段和上线门槛。

只允许同步候选的内部只读统计，快照字段为 reserved、reported、prompt_tokens、completion_tokens、total_tokens、cost。按预留模型调用为分母，无传输、失败或不完整响应不能补齐其覆盖。按完整协议校验通过的回包计，后续应用层拒绝正文时仍须保留用量。真实计价、HTTP 对外字段、观测导出和质量报告不变。回退移除用量记录入口和内部快照，继续保留原字节与调用数预留。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-269|SPEC-082 / SC-264 / TEST-264|knowledge/processor/query_process/agent/context.py、knowledge/processor/query_process/agent/model.py、knowledge/test/query/test_chat_usage.py|仅统计协议中完整且可验证的 prompt_tokens、completion_tokens、total_tokens。无数据或覆盖不全时三项合计均为 None。费用恒为 None。原有保守退出不变。|
|TASK-270|SPEC-082 / SC-265 / TEST-265|knowledge/processor/query_process/base.py、knowledge/test/query/test_chat_usage_workflow.py、docs/evaluations/phase-7.39-usage.md|正确流程得到四条原片。验收核对独立捕获的请求数与合计。缺一份回报保持未知，不能改变答案。并发运行隔离，不纳入向量、重排和成本。|

TASK-271。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

首要目的是区分预留和可核对的用量。拒绝布尔、零输入、越界、合计错误与不完整回执，不保留响应、身份、标签或提示内容。只统计有效完整单条响应中的用量。三项必须为原生正整数且不超过 INT64 上限，二者之和恰好等于总量。返回完整且非空的模型正文时不接受零个生成 Token。

仅在隔离测试中用固定的模拟回报核对汇总。受控之外的客户端和没有调用的 Fast Path 不能报实测零，不把回报当作真实提供商账单。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 51/51。核对 Budget、_SinglePost、DecisionService 和工具入口。本轮只保留整数计数，用量采集不能引入额外网络动作，HTTP 和基础验收口径原样保留。

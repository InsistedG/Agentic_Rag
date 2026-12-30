# Phase 7.35 · 核对 RAGAS 返回的逐题输入与分数归属

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-verify-ragas-result-alignment/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-verify-ragas-result-alignment/design.md) · [增量](../../openspec/changes/archive/2026-12-27-verify-ragas-result-alignment/specs/ragas-result-alignment/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-verify-ragas-result-alignment/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。本机禁网运行 RAGAS 0.4.3 的 evaluate 与 to_pandas，使用两题固定分数。正常返回顺序正确。对输出注入整行倒序、重复和单行丢失输入列三类故障，旧聚合器仍报 2/2 有效，错配时可能把分数记入另一题。

ADR-009、ADR-012 已接受。在 RAGAS 结果提供输入列时，逐项核对原问、实际可见上下文及顺序、响应和参考答案与发送值是否完全一致。缺列、异值或混合行中的无归属分数不得计入该题，保留其他相符题及原分母。不能凭位置重排或把回显正文写入报告。

基于 7.34 本机环境。只处理裁判输入投影和返回行校验，保留题集原件、金标、记分范围、调参完整率、查询图、模型、依赖和报告字段。回退仅还原投影和对齐逻辑，并暂停有错配风险的自动排名。无外部调用、真实数据或发布开关变化。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-256|SPEC-078 / SC-255 / TEST-255|knowledge/evaluation/retrieval_evaluator.py、knowledge/test/query/test_judge_alignment.py|行数不符沿用整批缺失。含回显的批次只保留四项均与该位置原始发送值相同的行，错位记 judge_failed，管道失败原因优先。全部只含指标的兼容调用仍按位置处理。|
|TASK-257|SPEC-078 / SC-256 / TEST-256|knowledge/test/query/test_ragas_result_frame.py、docs/evaluations/README.md|正常按题评分，倒序有效 0/2，重复第一行只有第一题有效，第二行去掉回显只有第一题有效。调参拒绝错位批次。无网络尝试，不调用外部模型。|

TASK-258。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

复用同一份输入投影，对空上下文沿用原有单个空字符串占位。无回显的旧接口、完全相同输入之间的交换与上游只调换分数的错误无法识别，不能宣称解决所有关联问题。

只用受隔离的子进程和测试专用确定性分数，核实 SDK 结构与调参响应。禁止以指标名声称获得语义质量分。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 47/47。已在禁网子进程使用 RAGAS 0.4.3 与自定义固定分数，原始结果正常，故障注入发现按位置错配。只处理本地聚合，不改变 SDK 或真实模型请求范围。

# Phase 7.33 · 金标读取、裁判计分与调参可比性

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-protect-semantic-trial-ranking/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-protect-semantic-trial-ranking/design.md) · [增量](../../openspec/changes/archive/2026-12-27-protect-semantic-trial-ranking/specs/semantic-trial-integrity/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-protect-semantic-trial-ranking/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。离线复现中，标量字符串 12345 被拆成五个金标并可能通过快照核对。布尔、负数和大于一的值进入了均值，极大整数抛出异常。调参器把 1/25 有效的 0.93 排在 25/25 的 0.92 前，并能在同秒覆盖旧报告。

ADR-012 已接受。在检索前校验无损金标数组与题号。只对合法的单位区间裁判分数求有效均值并保留缺失原因。调参只接受所有应评题都有合法目标分数、逐题记录与汇总相符、且同批数据集与快照一致的试验。每份调参报告独立保存。

只处理旧 RAGAS 正式评测器与调参工具的确定性输入及输出校验。按 7.32 原始题集和基线验证，保留历史报告、业务服务、公开 HTTP、默认图、模型与依赖，不设生产质量阈值。本次 100% 目标覆盖仅用于同一批超参数排名。恢复代码可回退到旧版，需停用自动排名并人工审查报告。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-248|SPEC-076 / SC-249 / TEST-249|knowledge/evaluation/retrieval_evaluator.py、knowledge/test/query/test_trial_gold.py|非数组、非法成员、空题集及无效题号在调用前拒绝。未标注或空数组可评语义，但不能标记为金标已核定。仅显式题号及完全匹配的人工映射允许核定。|
|TASK-249|SPEC-076 / SC-250 / TEST-250|knowledge/evaluation/retrieval_evaluator.py、knowledge/test/query/test_trial_scores.py|只认零至一的有限数值，保留有效零分。标记缺失分数、裁判失败及管道异常，部分有效仍按实际分母报告。|
|TASK-250|SPEC-076 / SC-251 / TEST-251|knowledge/evaluation/recall_optimizer.py、knowledge/test/query/test_trial_ranking.py|排名前校验完整覆盖、有效分数、题号、失败标记、摘要和组间数据身份。异常时停止本批，不发布部分赢家。正常时保留原排序和合法零分。|
|TASK-251|SPEC-076 / SC-252 / TEST-252|knowledge/evaluation/recall_optimizer.py、knowledge/test/query/test_trial_report.py、docs/evaluations/README.md|同秒正常并发分别保留内容，碰撞时原文件不变。报告记录有效批次的数据集指纹和快照。|

TASK-252。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

保留旧题集的大整数十进制字符串、原文件和允许缺少题号时的序号回退。只解析一次题集字节，避免指纹和评估读取到两份不同输入。

保持 SC-014 规定的 25/25 与 5/25 均值不变。行数不符时不猜测对齐。无真实裁判请求。

仅调参目标要求完整覆盖，未选的其他指标缺失仍可排名。语义调参与金标排名分开。拒绝不完整批次会失去该批赢家，避免进一步消耗模型调用。

仅临时目录写入合成文件，历史报告保持只读。沿用原报告字段，不输出原问或模型正文。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机隔离范围。OpenSpec 严格 45/45，四项新场景逐项红绿。用 25 题合成矩阵核查 0.93 仅一项有效的反例，并保留完整组 0.92 和 0 的正向对照。有效均值保留在评测报告，完整目标覆盖只用于调参。

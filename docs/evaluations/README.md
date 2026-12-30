# RAG 评测和性能基准

**[Phase 23 · 真实业务盲测与选型](phase-23-blind.md)**　独立厂商手册，原始 8 个位置和授权续测 592 个位置全部封存。保留首批技术失败，重新核对 671 条引文、1,749 次回执。B 得分最高，无候选通过全部门槛。[逐题查看](../../knowledge/evaluation/reports/phase23/index.html) · [验收](../reviews/phase-23-end.md)。

**[Phase 22 · 限定语与字段修改](phase-22-qualified.md)**　独立统计 2,304 组定向合成输入、两批各 48 题的历史模型票和 U06 的真实原件回查。原批次未执行位置保留。[本地交互](../../knowledge/evaluation/reports/phase22/index.html) · [验收](../reviews/phase-22-end.md)。

**[Phase 21 · 原句辅助重排](phase-21-passages.md)**　同一融合表同时核验原排名和保护后窗口。两轮 132 个真实只读位置，原片和原句分别回查分词边界。未验证最终回答。[逐题对照](../../knowledge/evaluation/reports/phase21/index.html) · [验收](../reviews/phase-21-end.md)。

**[Phase 20 · 双款检索](phase-20-individual.md)**　66 个只读取证位置逆序复验，原始、融合、重排、归属、普通与聚焦窗口逐层核对。[逐题对照](../../knowledge/evaluation/reports/phase20/index.html) · [受托验收](../reviews/phase-20-end.md)。

**[Phase 19 · 约束判读](phase-19-precision.md)**　固定第一版模型标签和语义消息，分别对照两批已见合成题与 2748 组变换，保留未解决案例。[离线逐题](../../knowledge/evaluation/reports/phase19/index.html) · [受托验收](../reviews/phase-19-end.md)。

**[Phase 18 · 取证恢复](phase-18-recovery.md)**　真实本地嵌入与重排、VMware 只读取证。127/127 正常，单列一次模拟退出，28.17 秒恢复，之后 6/6。保留原默认。[受托验收](../reviews/phase-18-end.md) · [规格](../../openspec/specs/local-bge-recovery/spec.md)。

[有限预算的接口冲突](phase-7.104-port-conflicts.md) · 固定 512 组枚举，含历史对照、精确字节、反序和模拟写作。

**[Phase 17 · 新原句与同目录新事实](../../knowledge/evaluation/reports/phase17/index.html)**　真实问答第一轮 14、17、7 问通过，第二轮出现 6 个故障、8 个未执行。合成原句 44、27、28 问通过，保留默认。[评测](../evaluations/phase-17-live.md) · [受托验收](../reviews/phase-17-end.md)。

**[Phase 16 · 证据能回答问题吗？](../../knowledge/evaluation/reports/phase16/index.html)**　用已见合成题的相同模型判断复核，43/48 → 47/48，零新增调用。可对照原文、改票或切换初选反证。默认不变。[回放记录](../evaluations/phase-16-replay.md) · [受托验收](../reviews/phase-16-end.md) · [现行规格](../../openspec/specs/manual-answer-fields/spec.md)。

[Phase 15 独立复核](phase-15-live.md) · [交互对照](../../knowledge/evaluation/reports/phase15/index.html) · [协议](../../knowledge/evaluation/reports/phase15/protocol.json) · [首批清单](../../knowledge/evaluation/reports/phase15/pairs/manifest.json) · 24 对合成题，真实 DeepSeek Flash，固定原句仅测发布前复核。147 次调用均有回执，保留默认问答。

[Phase 14 真实约束推理](phase-14-live.md) · [交互与原件](../../knowledge/evaluation/reports/phase14/index.html) · 120 个问答及 64 个条件位置均完成。默认、Phase 13、Phase 14 各 24/40、30/40、20/40。候选拒绝过多，保留默认。逐轮缺证题请读 bound_report.snapshot()["by_kind"]。

[Phase 13 模型服务与决策质量](phase-13-live.md) · [交互报告](../../knowledge/evaluation/reports/phase13/index.html) · [预检](../../knowledge/evaluation/reports/phase13/health/) · [取证](../../knowledge/evaluation/reports/phase13/retrieval/manifest.json) · [协议](../../knowledge/evaluation/reports/phase13/protocol.json) · [问答](../../knowledge/evaluation/reports/phase13/facts/manifest.json) · [裁判](../../knowledge/evaluation/reports/phase13/judge/manifest.json) · 同目录新事实 20 题，三版各两轮，分别通过 26/40、34/40、36/40。候选相对默认 P95 降低 18.23%，P50 增加 6.93%。R03 相对 Phase 12 退步，校准未通过。全部评测 557 次派发中有 5 次费用未知。

[Phase 12 语义决策与反证推理](phase-12-live.md) · [三版交互报告](../../knowledge/evaluation/reports/phase12/index.html) · [首批汇总](../../knowledge/evaluation/reports/phase12/judge/summary.json) · [复验汇总](../../knowledge/evaluation/reports/phase12/replica/summary.json) · 校准 18/18，旧题候选 9/10。独立新题首批故障，复验在 26/120 后停派。保留缺失、费用未知和反例，不作总体效果结论。

[Phase 11 决策与推理效率](phase-11-live.md) · [双轮交互报告](../../knowledge/evaluation/reports/phase11/index.html) · 20 道新题、80 次业务查询，逐商品定位证据丢失与限制误判。候选和现有版各 34/40，裁判校准 11/12，保留原默认。

[Phase 10 真实手册评测](phase-10-live.md) · [离线交互报告](../../knowledge/evaluation/reports/phase10/index.html) · 20 题配对、原文回查、RAGAS 及归属诊断、终态分位和用量。保留失败和单题退步，候选未切换。

[Phase 9 可恢复查询](phase-9-recovery.md) · 真实重启、在途处理、固定开发题逐条回查、偏好补偿、MongoDB 单机拓扑与隔离副本集验证。

[Phase 8 智能手册问答](phase-8-live.md) · 三道固定开发题、扩展手册样例、图谱、HyDE、偏好隔离和引用回查，含服务首次失败、修复后复验和基线对照。

[长期偏好与手册规划](phase-7.107-profile.md) · 真实模型提取、语义召回、同问不同偏好对照、服务重启与撤回。

[Mem0 长期商品偏好](phase-7.106-memory.md) · 四进程 SDK 复验、本机双主体隔离、页面重启与更新、真实手册问答。

[固定 35 片手册的多轮回归](phase-7.103-context-sessions.md) · 保留全称异议、指定模式的首句提示和折行限制。

[手册首句与折行上下文](phase-7.102-manual-notices.md) · 指定模式的适用范围、设备与引文对照。

[手册标题与全称异议](phase-7.101-manual-scope.md) · 真实分块、24 轮页面脚本与 4608 种资料对照。

[逐题重合与整组复核](phase-7.100-linked-split.md) · 保留旧报告，分别统计开发题直接交叉、候选关联新增和复核并集。

[双屏会话实验室](phase-7.99-b1-lab.md) · 20 组逐项核对同步与 SSE，另验并发更正、浏览器交互和窄屏布局。

[所有显示模式下的反向说明](phase-7.98-all-modes.md) · 16 组会话对照和 4032 组评分检查。明确的全称条件与未指明条件分开验证。

[辅助工具故障与设备记忆](phase-7.97-write-health.md) · 92 项离线配对，涵盖独立引文、记忆更正和任务接续。

[目录服务与单步补查](phase-7.96-host.md) · 48 组端到端配对。两侧检索和 192 条原片一致，按实例控制增量重排。

[手册中的 @ 与全角分隔符](phase-7.95-at-dissent.md) · 20 个合成同条件反证场景均停止单侧结论，40 个不同频率或撤回对照保留原行为。

[单步补查与规划开销](phase-7.94-single-step.md) · 对照 12 组触发题和 4 组阴性题。保留第二轮取证，每个触发题少一次模拟重规划。

[有限上下文与引用字节](phase-7.79-context.md) · 636 字节下两项必要证据的合成核验从 102/128 到 128/128。更少一字节仍全部保守退出。

[按权限选择补查工具](phase-7.78-scoped-fallback.md) · 20 组配对，仅允许图谱的两道缺证题各补查一次。其余 18 组两版一致，客户端为替身。

## 2.0 专项协议

| 评审内容 | 文档 |
|---|---|
| 样本、金标与快照是否可信 | [基准题集与标注](benchmark-design.md) |
| 产品判断、检索和 RAGAS 如何计分 | [指标与门槛](evaluation-metrics.md) |
| 路由、计划、补查与核验是否有效 | [Agent 评测](agent-evaluation.md) |
| 纠错、隔离与遗忘是否成立 | [记忆评测](memory-evaluation.md) |
| 如何将收益归因到单项改动 | [配对消融](ablation-study.md) |
| 真实 BGE 在合成手册中能验证什么 | [模型、排序、证据和复现](phase-7.42-bge.md) |
| 重排结果能否送达到工作台 | [同步、SSE、补查及引文核对](phase-7.44-delivery.md) |
| 如何记录链路、费用、负载与失败 | [系统基准](performance-benchmark.md) |

以上为评测设计。Phase 1 的[批准范围](../reviews/phase-1-start.md)、[隔离回放及复现命令](phase-1-baseline.md)、[验收单](../reviews/phase-1-end.md)分别记录授权、证据和结论。[Phase 2 批准判据](../reviews/phase-2-start.md)、[配对报告](phase-2-comparison.md)与[验收单](../reviews/phase-2-end.md)记录固定四路的独立回放。客户端替身保留实际节点和模型输入。两侧各 25/25，业务字段、顺序与调用逐题一致。合成商品和预标注的双屏样本只验证流程与排序。真实检索质量与成本仍待验证。

## 适用条件

涉及检索、提示词、模型、工具决策或记忆效果时，阶段启动前约定可比较的对照条件和门槛，实施前取得基线。若目标只涉及确定性行为，说明为何无需模型评测。

## 固定实验条件

| 记录项 | 最低信息 |
|---|---|
| 身份 | 实验编号、关联 Change、[SC-NNN 与 TEST-NNN](../engineering/identifiers.md)、日期、负责人、基线与候选版本、未提交差异摘要 |
| 输入 | 数据集与 SHA-256、样本数、分组、标注版本、知识库与索引快照、等价证据判定规则 |
| 运行环境 | 服务与模型版本、提示词指纹、模型参数、检索上限、超时重试、硬件、依赖、并发、冷暖启动 |
| 评判与重复 | 裁判模型和评分配置、抽查方法、重复次数、随机种子可控性、聚合方式 |
| 门槛 | 主指标、允许回退上限、最少有效样本、失败处理、延迟与成本预算、批准来源 |
| 隔离 | 独立测试数据、运行和会话标识、记忆与缓存策略、外部访问范围、脱敏规则 |

按同一题目逐对比较，保持非目标变量不变。调参集与保留测试集分开，多轮场景按会话分组。基线和候选各自从同等初始状态启动，多轮组内可共享上下文，组间禁止串用。无法隔离时暂停受影响的实验。

## 指标口径

| 目标 | 如何统计 |
|---|---|
| 可用性与动作 | 以所有提交样本为分母，分别报告成功、澄清、拒答、零召回、超时和异常数。动作正确率按有动作标注的题目计算 |
| 召回 | 对有非空证据标注的题目，逐题计算 Top K 去重命中标注数 / 标注数，再做宏平均。完整命中率另计，事先规定 K、等价片段和失败计分 |
| 回答质量 | 分别报告 Faithfulness、Context Precision、Context Recall 的有效均值与有效数 / 应评数，列出空值、裁判失败及异常样例。未评分不能默认为通过 |
| 性能 | 同负载下分别记录首个有效内容、端到端耗时的 p50/p95、样本数、预热与并发。分列成功请求和失败请求，明确超时及重试产生的耗时 |
| 成本 | 记录模型与工具调用次数、输入和输出 Token、重试、计价版本、币种及总成本。按所有请求报告均值，单列裁判开销。缺少价格时只报用量 |

遇到重复试验，给出离散程度及主要退化案例。小样本只陈述观察，禁止外推总体收益。门槛或有效样本不足时记录“待验证”。已确认违反硬性条件时记录“不通过”，不得用平均分抵消隔离等确定性失败。

## 现有资源及限制

- [评测入口](../../knowledge/evaluation/retrieval_evaluator.py) 使用数据集指纹、独立运行号、组、序号与题号派生隔离键，查询图关闭历史和记忆读写。正式评测入口要求 EVAL_ISOLATED=1 和快照标识，标识本身不能证明隔离。缺少与题集、索引和金标一一匹配的清单时排名为 unverified。逐题区分重排、实际入模、分支状态和评分缺失，Token 及成本未知时保留空值。接入真实服务前须验证独立后端或可复核的会话隔离，禁止用清库代替隔离。
- [混合题集](../../knowledge/evaluation/data/testset_mixed.json) 在 2026-12-15 核对为 25 条，SHA-256 为 `5C8A209659D015F0387DFA6D61489947EEEA70E1BC2B55C135389276C975D23B`。仅作候选回放集。缺少隐式型号、多轮与交叉用户等覆盖，不能单独证明这些能力。
- [历史报告](../../knowledge/evaluation/reports/) 只供参考。当前评测器输出不能直接覆盖上述全部指标。缺失数据须另行采集，不能把历史结果写成当前基线。

## 调参时的比较条件

[调参工具](../../knowledge/evaluation/recall_optimizer.py)只处理已指定的 faithfulness、context_precision 或 context_recall。正式请求须满足前述隔离条件。按题号和输入顺序比较同一批次，使用同一份输入字节计算指纹和解析题集。快照须为非空可打印文本且无首尾空白。显式题号接受非负整数和同样格式的文本。缺省题号仍可按位置做语义评测，但不能据此核定原片身份。expected_chunk_ids 必须是数组，若缺字段则按空数组处理。十进制 ID 保留原始拼写，0041 与 41 的映射不能互换。

|场景|独立评测|调参排名|
|---|---|---|
|25 题只有 1 题得到 0.93|保存均值 0.93、覆盖 1/25 与其余缺失原因|本批停止，不保存赢家|
|25 题都得到 0.92 或都得到 0|分别保留 0.92 或 0，覆盖 25/25|两组均可参与，零是有效分数|
|裁判分数越界、非有限、布尔或类型不符|该项 missing_score，不按零分处理|目标项缺失即停止|
|管道失败、裁判缺行、非字典行|逐题保留 pipeline_error 或 judge_failed。总行数不一致时不按位置猜测|不发布本批排名|
|其他指标缺测或金标映射未核定|各指标和排名状态独立记录|只要求选定的语义指标完整，不代表原片排名已验证|

进入排名前还会核对题号、终态、有效数与应评数，按完整逐题分数重新计算四位小数均值。换数据集、换快照、题号顺序变化或试验为空均拒绝。本批目标在启动时固定。时间戳与随机标识共同组成报告名，以独占方式新建。报告附数据集指纹和声明的快照。旧报告路径保留。中断的批次不产出排名，重试需另行评估成本。

[Phase 7.33 验收](../reviews/phase-7.33-end.md)使用替身分数。上述完整覆盖条件只用于比较同批超参数，不能证明来源授权、真实索引一致性、裁判语义正确性或生产可用性。

## 阶段评测记录格式

记录上述实验条件和用户批准的判据，附可复查的原始结果位置、复现命令及脱敏失败样本。变更的模型行为须与确定性测试分别下结论。

| 场景 / 指标 | 门槛与方向 | 基线 | 候选 | 差值与单位 | 有效数 / 应评数 | 证据和结论 |
|---|---|---|---|---|---|---|
| SC-021 固定网页 W 每题入模次数 | 保留一次 | 2 | 1 | −1 次 | 25/25 对 | [隔离回放](phase-1-baseline.md)通过 |
| SC-071 / TEST-071 原图和候选配对 | 逐题相同 | 25/25 | 25/25 | 0 对业务差异 | 25/25 对 | [客户端层配对](phase-2-comparison.md)通过 |
| SC-049 / TEST-049 同步与流式授权读取 | 写入和业务调用不增加 | 6 / 7 次 | 27 / 28 次 | 各 +21 次 | 各 1 组 | 另跑原图回退，恢复至 6 / 7 次 |
| 真实检索与三项 RAGAS | 见启动单 | 未运行 | 未运行 | 未知 | 各 0/25 | 未获真实比较授权，待验证 |


[Phase 4 配对回放](phase-4-comparison.md)记录合成开发题的增益和开销。

[Phase 5 多轮回放](phase-5-comparison.md)及[只读提供者实验](phase-5-providers.md)分列合成投影和真实 OSS 实测。

[Phase 7 本地验收](../reviews/phase-7-end.md) · [SPEC-042 至 045](../../openspec/specs/agent-evaluation/spec.md)。[逐题消融](phase-7-ablation.md) · [系统测量](phase-7-system.md) · [分组与限制](phase-7-summary.md) · [复验命令](../engineering/agent-checks.md)。

## RAGAS 评分归属

[Phase 7.35 启动条件](../reviews/phase-7.35-start.md)。运行 python -B -m pytest -q -p no:cacheprovider -s knowledge/test/query/test_judge_alignment.py knowledge/test/query/test_ragas_result_frame.py。后者在临时目录屏蔽网络，用 RAGAS 0.4.3 的 EvaluationDataset、evaluate、to_pandas 和本地固定分数，验证返回表与逐题报告的关系。

- 行数不符沿用整批缺失。只要任一返回行含有输入列，每行的 user_input、retrieved_contexts（包括顺序）、response、reference 都须与发出值一致。没有上下文时发送单元素空字符串列表，报告仍按实际检索数 0 记录。输入列不会随分数写回报告。
- 不符行的三个分数缺失，记 judge_failed。保留原题数、其他题的分数以及 pipeline_error 优先级。汇总可显示有效题均值，优化器禁止将不完整目标指标用于排名。
- 纯指标旧接口按位置处理，无法发现其错序。四项输入完全一致的题互换，或只换分数、原列不动，都超出这种校验的识别范围。此检查不评判模型语义、索引质量或独立保留集。

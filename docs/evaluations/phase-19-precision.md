# Phase 19 · 同一份模型标签的约束判读

[本机报告](http://127.0.0.1:18790/) · [离线单文件](../../knowledge/evaluation/reports/phase19/index.html) · [启动和门槛](../reviews/phase-19-start.md) · [验收记录](../reviews/phase-19-end.md)

2026-12-29 UTC。输入是两批已见合成题、固定手册原句和先前真实模型的一次复核结果。每批 24 对，每对改变问法，使用相同原句。此次没有生成请求。没有重跑真实规划、选证、检索和记忆，也没有新增独立保留集。仅允许继续内部实验。

## 证据与方法

- [Phase 15 输入](../../knowledge/evaluation/clause_benchmark.py)与[原始行](../../knowledge/evaluation/reports/phase15/pairs/rows.jsonl)，另取 [Phase 17 输入](../../knowledge/evaluation/trial_cases.py)与[原始行](../../knowledge/evaluation/reports/phase17/pairs/rows.jsonl)。先锁定两份行文件和两份题集摘要，核对所有 144 和 96 行的题号、方法和次序。每批只用 48 个 scoped 位置，要求单次、完整、无失败。保留其他版本的原件。
- 先前的 [ScopedEvidence](../../knowledge/services/live_scope.py) 和 [PrecisionEvidence](../../knowledge/services/precision_review.py) 使用相同的中性支持引用、每条原文、标签及顺序。两版分别执行实际复核方法。候选核对整句和引用的编号、商品、位置与来源。参考答案只在决策结束后用于评分。处置标签和引文，不能改写原文或把反证升格为支持。
- 在当前环境各重建 48 份指令、结构化 Schema 和数据消息。两版的消息摘要逐一相等。Phase 17 的 48 份还与原始请求摘要一致。Phase 15 当时未留请求摘要，无法证明与历史网络字节逐字相同。
- [协议与 22 个文件摘要](../../knowledge/evaluation/reports/phase19/protocol.json) · [逐题和消融](../../knowledge/evaluation/reports/phase19/replay.json) · [变换记录](../../knowledge/evaluation/reports/phase19/matrix.jsonl) · [联合封存](../../knowledge/evaluation/reports/phase19/seal.json)。按 LF 归一化。封存清单 SHA-256 为 `18305eb88e0ea199f977a9184ab40a8b6a4a69fe8523bc6d3f6f679ada11b1b5`。生成页面会核对封存、重新计算全部组合并逐字比较，历史原件不覆盖。

## 分组结果

| 已见题组 | 答对 / 48 | 整对 / 24 | 误肯定 | 错误限制 | 错误拒答 | 错误冲突 | 原对变错 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Phase 15 原版 | 43 | 19 | 1 | 3 | 0 | 1 | — |
| Phase 15 候选 | 47 | 23 | 0 | 0 | 1 | 0 | 0 |
| Phase 17 原版 | 44 | 21 | 2 | 1 | 1 | 0 | — |
| Phase 17 候选 | 48 | 24 | 0 | 0 | 0 | 0 | 0 |

两批分别达到 46 问和 22 整对的预设下限。没有单边冲突、原对变错、误肯定、错误限制或额外推理调用。这里的错误拒答针对应当支持、限制或保留冲突的题目，不能把所有“证据不足”计为错误。

| 位置 | 旧结论 → 新结论 | 依据 |
|---|---|---|
| K13B | 支持 → 证据不足 | 用干布清洁的建议不能保证无损 |
| K14B | 限制 → 证据不足 | 可能原因不能认定为必然 |
| K19B | 限制 → 证据不足 | 前提满足不能保证后续操作成功 |
| K23B | 冲突 → 证据不足 | 录像的相反条件不能用来判定录音 |
| N02A | 证据不足 → 支持 | 一分半钟正好达到至少 90 秒 |
| N02B | 支持 → 限制 | 89000 毫秒为 89 秒，未达到 90 秒下限 |
| N03B | 支持 → 证据不足 | 单槽上限无法推出整台总量 |
| N17B | 限制 → 证据不足 | 合盖是打印的先决条件，不能保证成功 |
| K01A 仍错 | 限制 → 证据不足 | 每段不能超过 75 秒。1.25 分钟等于 75 秒，应判支持。模型明确判为超限，候选只能拦截，不能翻成许可 |

## 消融与边界

以独立整数毫秒构造 2400 个时长组合，另含 80 个局部数量、60 个确定性、40 个相反动作、150 个同条件冲突和 18 个双款问题。变换同时覆盖初选反证、五种模型标签、严格或含等号、临界前后和倒序。测试另用有理数判据交叉检查。[生成和复演](../../knowledge/evaluation/precision_replay.py) · [独立测试](../../knowledge/test/query/test_precision_matrix.py)

| 同一批输入下的组合 | 第 15 期 / 48 | 第 17 期 / 48 | 变换通过 / 2748 | 变换多错 |
|---|---:|---:|---:|---:|
| 关闭新增判读规则 | 43 | 44 | 2124 | 624 |
| 完整候选 | 47 | 48 | 2748 | 0 |
| 去掉时长 | 47 | 46 | 2254 | 494 |
| 去掉范围和先决条件 | 44 | 46 | 2676 | 72 |
| 去掉动作方向 | 46 | 48 | 2732 | 16 |
| 去掉正反核对 | 47 | 48 | 2706 | 42 |

关闭时长后，第一批正确数未变，但错误限制从 0 回到 1。正反核对在两个固定批次没有带来正确数差异，仍在变换中拦住 42 个缺失或颠倒方向的场景。变换分布大幅偏向时长，不估算总体准确率。七位连续数字受原隐私策略限制，1799999 毫秒会被拦截，变换使用等值的 1799.999 秒。该限制和畸形小数均有独立拒绝测试。

## 问答入口与后续

- 仅在内部 [query](../../knowledge/services/precision_review.py) 的单选场景加入缺另一款的澄清。以 U20 原问题验证模型和检索前直接返回，未重发历史请求。“能连接另一台电脑吗”仍走检索。两款按标签映射，允许逆序和全角编号。原发布器及 12 次模型、6 次工具、2 轮补查的上限不变。
- U06 的选证和复核、U09 的首款目标召回未由本期验证。应拆开测量融合、重排、在线归属、窗口和选证，再验证端到端。现有默认入口、生产设置和历史首批保持不变。

## 复算

使用与验收相同的隔离 Python，关闭凭据、网络追踪、模型下载和 pytest 插件自动加载。在仓库根目录执行。已封存的包和页面须报告 identical，内容变化即中止。

```powershell
python -B -m knowledge.evaluation.precision_replay
python -B -m knowledge.evaluation.precision_report
$tests = (Get-ChildItem knowledge/test/query/test_precision_*.py).FullName
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @tests
```

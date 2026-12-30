# Phase 7.79 · 有限上下文的引用覆盖

[启动判据](../reviews/phase-7.79-start.md) · [边界测试](../../knowledge/test/query/test_context_byte_coverage.py) · [完整交付](../../knowledge/test/query/test_context_byte_delivery.py)

## 现象和口径

2026-12-27，Codex 在本机将 7.78 空仓恢复的 `c81b3540b6008984e337516bb3beae998dfed438` 与本期候选逐项对照。只调整 [ContextManager](../../knowledge/processor/query_process/agent/context.py)。检索、重排、分级、草稿和核验条件保持原样。

一条原句的两个出处在公开清单中分别占 318 和 319 字节。字数相同，第二个出处的开始坐标有两位数，序列化时多用一个字节。另一个目标需要 318 字节。旧逻辑先按字数和引用标识选代表，先放入较大的出处会在 636 字节时只剩 317 字节。答案核验正确拦截了证据不全的草稿。

固定 [D1 与 D2 合成原句](../../knowledge/test/query/test_grading.py)，在重复资料前插入 1 至 128 段“附录。”，分别取三个预算。每组固定运行标识，对照公开清单、结论和原文。仅测试分级后的分配与核验，无模型和数据库。

|证据预算|旧版通过核验|本期通过核验|判据|
|---|---|---|---|
|635 字节|0/128|0/128|不够两条，全部保守退出|
|636 字节|102/128|128/128|恰好放入两条完整引用|
|16384 字节|128/128|128/128|保留三个出处和原有清单次序|

充足预算下 128 组有序公开清单和正文的共同 SHA-256 为 `6ae6391acc029efbfb743cc2a87e7cfbcbf116b39ff43143de2c1751dd20cad6`。只在超窗时优先同目标同方向序列化较小的原句。独立反证仍优先，冲突缺半侧时仍不可给确定结论。单位是写作输入的 UTF-8 字节，并非实际推理的 token 或费用。

## 四目标与写作输入

沿用 [DecisionLab、chain 和 chapters](../../knowledge/test/query/decision_samples.py)。D2 的资料增加一个带 73 段前缀的同文出处。全量五句，四个必要目标的最小引用合计 1222 字节。每次重新创建运行，旧版探索的 16 次中 9 次可行、7 次保守退出。此次开发目录在同样预算下 16 次均可行，每次四处原文。运行标识会影响旧版同字数排序，这一组只作现象复验，精确配对以上表为准。

附加测试覆盖三种前缀长度、两种候选顺序、有无模拟写作。模型输入逐项对比公开证据和出处。写作窗口等于实际消息字节、预留 2048 和安全量 128 之和时核验成功。再少一个字节时不会交给写作客户端。候选查询图和核验器为真实代码，工具、规划器、模型和库为替身。

使用[离线解释器](../engineering/agent-checks.md#选择解释器和检查范围)执行以下命令。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_context_byte_coverage.py knowledge/test/query/test_context_byte_delivery.py knowledge/test/query/test_agent_context.py knowledge/test/query/test_verified_answer.py
```

结论仅适用于相同方向有更小的完整出处可选的场景。未证明一般预算分配全局最优，也未测量生产保留集质量。

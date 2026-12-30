# Phase 7.78 · 只有图谱获准时能否补齐关键条件

[启动和判据](../reviews/phase-7.78-start.md) · [决策对照](../../knowledge/test/query/test_scoped_fallback.py) · [交付对照](../../knowledge/test/query/test_scoped_fallback_delivery.py)

## 口径

2026-12-27，Codex 在本机对照 7.77 空仓恢复的 `dce67ccc68875d9923207edc69fa3b715c1c6f7c` 与本期候选。使用 [合成手册](../../knowledge/test/query/decision_samples.py) 中的 chain 和 DecisionLab，固定 SamplePlanner、快照 v3、四个首轮向量目标、最多两轮补查、总工具预算 6。调用 DecisionService，显式打开已核验来源。只改变第二轮给指定扩展坞的授权。按型号和授权逐题配对，比较结论、停止原因、记忆资格、剩余预算、尝试、轮次和引文数，连同答案和有序来源数组一起核对。权限拒绝以异常及已消费的工具数登记。

这是工具选择和取证的确定性模拟。图、控制器、计划、节点、合并、证据核验为真实代码。模型、重排、Milvus 和图谱客户端为替身。该五题未独立留出。不能用作模型自主决策、图谱真实召回增益或生产延迟证据。

## 结果

|第二轮许可|D1|D2|D3|D4|D5|检索次数，旧版 → 本期|
|---|---|---|---|---|---|---|
|仅 HyDE|不可行|可行|资料不足|不可行|冲突|22 → 22|
|仅图谱|不可行|可行|拒绝 → 资料不足|拒绝 → 不可行|冲突|20 → 22|
|无|不可行|可行|拒绝|拒绝|冲突|20 → 20|
|HyDE 和图谱|不可行|可行|资料不足|不可行|冲突|22 → 22|

- 20 组中只改变 2 组，均为旧版拟定了宿主未批准的动作，原图在派发前正确拦截。两版实际越权派发都为零。原有 18 组完全一致，包含拒绝请求，拒绝时没有公开原片。
- D3 的图谱回源只有配备两种接口的描述，没有同时输出的条件，不能当作肯定或否定证据。第二轮后无进展即停，仍只有其余三个目标的引文。
- D4 的图谱回源给出 1080p 75Hz 同时输出的明确否决。四处必要引文中只有 D4 标为第二轮图谱。原问题和首轮授权未变。
- 合计 84 → 86 次工具尝试，两道修复题各从 4 次增至 5 次。两种渠道都有许可时保持 HyDE 优先。只限制第二轮为零的两道题仍技术失败。

## 复验

在[离线解释器环境](../engineering/agent-checks.md#选择解释器和检查范围)运行以下命令。首组包含 20 个冻结配对场景和四目标权限组合，第二组覆盖两种传输。其他为原有停止、执行权限和宿主用例。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_scoped_fallback.py knowledge/test/query/test_scoped_fallback_delivery.py knowledge/test/query/test_agent_loop.py knowledge/test/query/test_host_action_scope.py knowledge/test/query/test_host_action_graph.py knowledge/test/query/test_host_action_delivery.py
```

附加边界按四个目标各四种权限、两种补查轮次、五档剩余预算穷举 2560 个选择组合。它们是 10 个参数化测试中的内部断言，不额外计入 pytest 数。实际三轮场景覆盖不同目标在第二轮分别使用图谱和 HyDE，再用剩余获准渠道增量规划。取消、环、重复及超额计划均不得再派发。

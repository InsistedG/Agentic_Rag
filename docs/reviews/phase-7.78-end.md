# Phase 7.78 · 补查前按本轮权限选择工具

2026-12-27，Codex 根据[阶段委托](delegation-2026-12-27.md)验收[批准范围](phase-7.78-start.md)。PRD-001 B1、ADR-004、005、007、010、012，SPEC-118。内部控制器更改，用户未亲测。当前页面配置没有新增渠道，未重启或更换服务。

## 受托结论

[固定对照](../evaluations/phase-7.78-scoped-fallback.md)通过。真正的问题是控制器拟定了宿主无法执行的补查。现在以不可变的宿主配置为依据，从当前目标的未试工具中选择。图、执行器分别保留原有权限检查。仅在宿主已给相应轮次与型号授权的前提下使用其他渠道。

|任务|检查与证据|
|---|---|
|TASK-421 · SC-381 / TEST-381|[20 组配对](../../knowledge/test/query/test_scoped_fallback.py)先出现 D3、D4 第二轮仅图谱时两项 unauthorized_action，另 18 通过。独立调用同一受控图的合法增量验证返回内容。调整 [控制器](../../knowledge/processor/query_process/agent/controller.py)和[工具授权](../../knowledge/processor/query_process/agent/tools.py)后，含原有循环及权限测试 121 通过。|
|TASK-422 · SC-382 / TEST-382|追加 21 个多缺口和增量边界，含预算 4 到 12、任意一项权限缺失、第三轮未获批准时不调用重规划、环与取消。与首组共 41 通过。再加 10 个参数化测试遍历 2560 种授权、轮次及预算。|
|TASK-423 · SC-383 / TEST-383|[实际候选 FastAPI 与客户端替身](../../knowledge/test/query/test_scoped_fallback_delivery.py)12 通过。覆盖两种传输、两种题目及三种授权。D4 回源显示第二轮实际工具，D3 无伪造引用，无权查询时不显示答案或原片。原有测试与本期前两批加交付合计 494 通过，再加穷举后两个本期文件共 63 通过。组间重叠。|

## TASK-424 · 交接

上版 `dce67ccc68875d9923207edc69fa3b715c1c6f7c` 空仓恢复专项 3538 通过。验前树 `0b0c234ad181417227d2a67c9123091fff6ffdd3`，1200 文件，四个本次 Python 文件两边相同。两侧对照上版，均只有 D3、D4 的单图谱组改变，分别为资料不足和有据否决，20 组共 86 次检索。两侧逐题数据和答案及来源摘要一致。

[组合验收](../engineering/agent-checks.md#组合验收)开发和独立重放各 10155 通过（232.81、230.37 秒），插件各 426 通过（46.35、44.72 秒）。各组有重叠，均有两条既有警告。OpenSpec 各 87/87，LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。

通过本机受限补查与合成对照。未对生产数据、真实图谱和模型自主选择工具作出结论。生产准入关闭，默认查询未切换，Phase 4 原页面仍待验证。未推送，回退可恢复 7.77。

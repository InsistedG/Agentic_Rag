# Phase 7.71 · 核对实际切片中的手册标题

2026-12-27，Codex 按[本次委托](delegation-2026-12-27.md)办理[启动范围](phase-7.71-start.md)验收。PRD-001 B1、ADR-006、007、010、012、SPEC-111。[对照结果与复验命令](../evaluations/phase-7.71-display-manual.md)。

|关联项|结果|
|---|---|
|TASK-393 · SC-360 / TEST-360|[真实切片与原句](../../knowledge/test/query/test_display_manual_heading.py)最初得到 missing，预期 refutes。调整[评分器](../../knowledge/processor/query_process/agent/grading.py)按标题字段、目录型号和正文开头判断，保留绝对坐标，8 项通过。|
|TASK-394 · SC-361 / TEST-361|扩展为 62 项后，58 通过、4 失败。原测试错误假定子标题仍在一片，改为逐片断言，仍有三处有效失败。带标题的单句改写触发裁判，三个换行被误接收。限制为规范直接陈述与分块器实际空行后，含同片、表格异议回归共 308 通过。|
|TASK-395 · SC-362 / TEST-362|[交付回归](../../knowledge/test/query/test_display_manual_delivery.py)调用现有分块器与工作台工厂，无新实现。当前 20 通过。在 7.70 验证副本上复制同两份测试交叉核对，18 失败，仅关闭开关两项通过。独立对照未写回前版。|

## TASK-396 · 受托结论

上版 `70a0545f109fe3124cdbc61fe16474addd7e5baf` 空仓恢复专项 2912 通过。验前树 `ca5e957e73117763a05e22d1fc195c65f25ed218`，三个实现与测试文件和独立重放一致。

[组合验收](../engineering/agent-checks.md#组合验收)两侧各 9746 通过（开发 254.04、重放 252.28 秒），插件各 426 通过（50.64、49.51 秒），组间有重叠，均有两条既有警告。OpenSpec 各 80/80，LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。

仅通过本机合成资料的实际分块和候选交付。未运行真实上传或新模型实验，未更改运行中的服务。关闭 read_mode_paragraphs 或退回 7.70 即可回退。未推送，Phase 4 原址仍待验。

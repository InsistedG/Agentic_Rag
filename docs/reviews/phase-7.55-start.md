# Phase 7.55 · 可提问的本机 BGE 工作台

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准。关联 PRD-001 B1、ADR-001、005、006、010、012、SPEC-096、SC/TEST-313 至 316、TASK-331 至 335。

[提案](../../openspec/changes/archive/2026-12-27-serve-live-bge-workbench/proposal.md) · [设计与回退](../../openspec/changes/archive/2026-12-27-serve-live-bge-workbench/design.md) · [增量](../../openspec/changes/archive/2026-12-27-serve-live-bge-workbench/specs/live-bge-workbench/spec.md) · [任务与文件](../../openspec/changes/archive/2026-12-27-serve-live-bge-workbench/tasks.md)

## 范围与分工

仅在独立宿主 127.0.0.1 的 18770 端口接入本机权重。测试、预览和客户端适配器位于 knowledge/test/query。前端使用服务器提供的独立实验标记，保留原工作台行为。采用[原手册工作台](../evaluations/phase-7.44-delivery.md)已核对的 45 片与 10 个标准查询。优先支持有完整正反例的基础手册。表格对照保留在 18769。工作台使用进程内检索，无外部 LLM 或持久化。无生产切换。单个问题内部的并行取证和既有预算不变。

## 判据

严格 TDD 后，使用真实 CPU FP32 重排。逐题核对 D1 不可行、D2 可行、D3 资料不足且一轮补查、D5 冲突、A1 与 B2 已核实。两种交付均核对原片与来源，拒绝未覆盖模式，附加单品、换序、改写、重复提交、故障与浏览器检查。记录实际内存及本机耗时，区分热机与冷启动。开发与重放树分别完成基础、插件与严格校验。未通过时关闭该入口，原工作台继续可用。

## 交叉复审

2026-12-27，按既定 SC-314 和 SC-315 补充故障与缺项判据。初次交叉复核在原片标题受损时仍发布肯定，或在超出目录时只追问其他参数。受托批准在 TASK-332、333 的原文件内逐轮校验取证回执与汇总结果的一致性，在本机入口优先说明已明确的条件超出范围。同步与 SSE 均须覆盖。保留已有全局来源投影兼容策略，不改变其他宿主及生产 API。回退方式不变。

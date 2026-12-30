# Phase 7.50 · 表格异议到工作台交付

2026-12-27，Codex 按[受托范围](delegation-2026-12-27.md)审核并批准 PRD-001 B1、ADR-005、006、007、010、012、SPEC-092，SC/TEST-297 至 300、TASK-311 至 315。此项只增加离线验证，沿用已接受架构。不切换默认图、改动正式服务、浏览器预览、依赖、旧语料或模型配置。

[提案](../../openspec/changes/archive/2026-12-27-verify-table-agent-delivery/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-verify-table-agent-delivery/design.md) · [规格](../../openspec/changes/archive/2026-12-27-verify-table-agent-delivery/specs/table-agent-delivery/spec.md) · [任务和文件](../../openspec/changes/archive/2026-12-27-verify-table-agent-delivery/tasks.md)

## 冻结条件

[表格实测](../evaluations/phase-7.48-tables.md)仅到判定，无法据此证明补查后的答案。沿用全部 45 片与 5 题、真实 BGE-M3 和 bge-reranker-large、本地 CPU FP32、内存检索和合成计划。只给 D1、D2、D3 加对应型号的「配有 HDMI 和 VGA 接口。」假设，A1、B2 用「提供接口说明。」。共 9 条原查询和 5 条另行编码的补查查询。固定提示词必须精确匹配。通过 FastAPI TestClient 各自运行同步和 SSE，不能只重放已生成的答案。

每种传输各 5 题，D1、D2、D3 对应三条直接引用、接口对比无来源，均一轮补查后 no_progress，结论为 unknown。D5 两条相反引文及主机与屏幕三条引文，结论 conflict，不补查。各 23 次工具调用、23 次重排、14 条引文。逐次核对候选、分数、入选范围与表格位置，D1/D2 原方向片必须仍在每轮入选列表。截断表格仍需阻止单侧结论。针对合成入选、落选、跨线程、跨题、损坏事件、运行归属和零引文分别反测。如实测不符，先定位偏差，不更改样本使结果通过。

每项先红灯再实现，回归原有探针与传输契约。两目录完成隔离回归、真实模型双通道与严格 OpenSpec，验收后逐项归档。无新页面，预览仍为合成。回退恢复原探针及其测试，保留上一已验收本机分支。

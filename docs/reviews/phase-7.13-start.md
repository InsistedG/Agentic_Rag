# Phase 7.13 · 多轮页的跨渠道取证与二次补查

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-demonstrate-incremental-replanning/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-demonstrate-incremental-replanning/design.md) · [增量](../../openspec/changes/archive/2026-12-27-demonstrate-incremental-replanning/specs/b1-replanning-preview/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-demonstrate-incremental-replanning/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。此前第二轮重规划仅由临时测试目录触发，现有多轮页无法直接试用。用新合成显示器做进程内对照，D2 首轮四次向量检索，然后两次 HyDE 找回一份原片，最后只对一个缺项查图谱，即可补齐四个约束。

在多轮页提供一组可编辑的跨渠道双屏问句，实际运行现有控制器的两轮补查，保留当前完整判据和设备范围。不改生产入口、独立恢复页、原合成资料、旧评测集或停止规则。不对补查次数或结论硬编码，不把模型假设作为证据。

依据 ADR-003、ADR-004、ADR-005、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。限定本机多轮会话的新增屏幕对 S5 与 S6。仅由 HyDE 找到 S5 的 VGA 手册，仅由图谱原片回填获得 S6 的 HDMI 手册。两条均只证明 1080p 75Hz。主机 H1 与 D1 至 D5 仍使用既有资料。显式解析完整输入和缺一项的问句，原节点、控制器、额度、核验、记忆和 SSE 守卫原样执行。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-168|SPEC-058 / SC-187|TEST-187|test/query/memory_samples.py、test/query/memory_preview.py、test/query/test_replan_catalog.py|test_replan_catalog。仅多轮会话的完整屏幕对生效，S5 仅 HyDE、S6 仅 KG 能返回对应手册，原目录与其他入口不变|
|TASK-169|SPEC-058 / SC-188|TEST-188|test/query/memory_samples.py、test/query/test_replan_execution.py|test_replan_execution。D2 按 4、2、1 次工具逐轮补齐并只重规划 S6，不新增目标。禁用或缺少原片时不肯定，不写错误配置，确认新条件可提前终止|
|TASK-170|SPEC-058 / SC-189|TEST-189|test/query/memory_lab.html、test/query/test_replan_page.py|test_replan_page。以独立试填入口呈现新组合，旧草稿与按钮保持，试填无自动提交，待补仅放行完整屏幕对，核验过程只根据实际事件呈现|
|TASK-171|SPEC-058 / SC-190|TEST-190|test/query/memory_preview.py、test/query/test_replan_delivery.py|test_replan_delivery。核对工具调用、引用归属、重规划事件和可写范围，旧结果不得跨会话或在状态变化后交付|

TASK-172。先观察每组失败并原样复验。回放冻结三档和记忆、基础与插件、冷启动两页并走查补查、纠错和普通问法。

只为演示隔离的二次补查链路而新增合成目录。手册由测试替身返回，不能从这一组合估算真实检索质量。D1、D4 可能提前否决，依据不齐时不得保存为完整配置。回退时取消新增解析与页面入口，恢复原来的本机目录工厂。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 27/27。编号承接 SPEC-057、SC/TEST-186、TASK-167。新增范围另行复核。

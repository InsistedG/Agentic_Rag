# Phase 7.25 · 单轮原片的检索渠道、轮次与失败恢复提示

2026-12-27，codex/agentic-rag，5962915 加既有工作树。分阶段执行，依据[本次委托](delegation-2026-12-27.md)与 [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)，ADR-005、ADR-006、ADR-007、ADR-010、ADR-012。

[提案](../../openspec/changes/archive/2026-12-27-trace-workbench-evidence/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-trace-workbench-evidence/design.md) · [增量](../../openspec/changes/archive/2026-12-27-trace-workbench-evidence/specs/workbench-citations/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-trace-workbench-evidence/tasks.md)

工作台只显示原片号，无法区分首轮、定向补查与重规划的贡献。实测重启后正确拒绝旧号，但页面没有提示可重新提交。

在服务端明确启用并由本页请求时，把已核验原片与该轮真实渠道和检索轮次逐条对齐。无标签仍可读原答案。会话失效、入参和服务不可用分别提示，禁止自动重投。

复用 SPEC-061 已存在的 DecisionService.collect_origins 和查询终态投影回调。将 memory_preview._project_origins 提升到 agent/origins.py，原名称保留为导入别名。create_agent_app 的新服务端关键字 show_origins 默认 False，仅允许布尔值。合成工作台显式启用。本页提交 /query 时设置 Prefer 请求头，值为 include="citation-origins"。服务器只响应完全一致且唯一的偏好值，正文参数和请求头单独都不能打开关闭的能力。不接收请求侧自报命中。来源标签 citation_origins 的结构与多轮页相同，只有 item、字符串 chunk_id 和 hits，每项只有 channel 和 round，渠道为 embedding、hyde、kg，轮次从 1 开始。没有证据或投影异常时省略整个扩展。原站与通用单轮接口保持不变。

客户端核对型号、原片编号、已完成的补查阶段和重复项，只使用 textContent 写标签。每次清空上次引用。保留当前表单供用户决定是否重试。

|任务|规格与场景|逐文件范围|验收|
|---|---|---|---|
|TASK-224|SPEC-070 / SC-231 / TEST-231|knowledge/api/{app,query_router}.py、knowledge/services/agent_query_service.py、knowledge/processor/query_process/agent/origins.py、knowledge/test/query/{memory_preview,workbench_preview,test_workbench_origins}.py|test_workbench_origins。只在双重选择且核验完成时交付当前原片的窄字段，禁止进度、缓存、失败和普通应用携带。异常投影隐藏，不影响原答案、调用和工具预算。|
|TASK-225|SPEC-070 / SC-232 / TEST-232|knowledge/api/agent_workbench.html、knowledge/test/query/test_workbench_labels.py|test_workbench_labels。逐条按型号与原片号显示首轮、补查 1、补查 2 和对应渠道。异常标签整组隐藏，核验结果与原片保留。|
|TASK-226|SPEC-070 / SC-233 / TEST-233|knowledge/api/agent_workbench.html、knowledge/test/query/test_workbench_retry.py|test_workbench_retry。401 和 404 丢弃旧号，提示重新提交。422 提醒检查问题，503 提示稍后重试，409 提醒等待。无原始响应泄漏，不重发，仍可编辑。|
|TASK-227|SPEC-070 / SC-234 / TEST-234|knowledge/test/query/test_workbench_roundtrip.py、docs/engineering/agent-checks.md|test_workbench_roundtrip。实际单轮宿主的同步和流式终态交给页面脚本，验证三轮命中、分歧双方、无残留和来源开关对照。|

TASK-228。按[离线命令](../engineering/agent-checks.md)执行。每组先观察有效失败再原样复验，运行基础与 Phase 7.21 扩展组，零跳过，浏览器走查，核对归档规格、链接和 Git。

原有 4611 项与扩展 426 项为基线，沿用模拟快照与原判据。标注是检索来源，不能单凭其判定可信度。不开启真实 Web、模型或数据库，不改原题集、检索和排序。回退关闭 show_origins，旧请求保持原结果。可单独撤销页面标签和提示。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机范围。公开字段为已核验原片的有限投影。此前单轮服务默认不开启，新增受控选择，不影响普通应用或原查询客户端。OpenSpec 39/39，TASK 1–228、SC 1–234 连续。启动前仅本阶段 4 个新映射待实现。

# Phase 3 启动单 · 影子路由、结构化计划与动态检索

2026-12-27 · v1.0 · 独立工作树 codex/agentic-rag，基点 5962915 加已验收未提交工作。依据[本次用户委托](delegation-2026-12-27.md)单独代审，不改变长期制度。

## 审批对象

[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012 已接受。现有 query_app 在已有追问或失败答复时直接输出，其余固定四路。固定图的每轮调用默认只有一个 root，缺少跨商品依赖。B1 需要区分单品查参、缺项与整链路取证。简单事实缩短检索路径，多商品问题按必要条件拆分，只有通过校验且前置满足的动作才能调用底层工具。

[提案](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/design.md) · [规格](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/specs/agent-planning/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/tasks.md) · [执行计划](../plans/2026-12-27-introduce-agent-planning.md)。

## 范围和顺序

独立候选复用 Phase 2 的 Registry、Executor、Client 适配、EvidencePool、局部重排和服务端代次检查。宿主先解析实体和目标事实，路由只判路径。规则限定非事实直答、缺项和复杂条件，模型仅对未决意图给结构化建议。模型拟定任务和依赖，程序拼装一项事实对应的检索参数。Fast 跳过 Planner。LangGraph Send 按就绪波次派发，只返回本任务结果，稳定归并后再派下一波。相比串行执行增加了依赖校验和同步开销，避免不同分支并发扣同一份配额。总时限不重置。

不改默认图、原接口、历史、提示和依赖，不发布动态检索产生的商品结论。禁止外发、真实模型和数据库操作。补查、答案核验、长期记忆和恢复留在后续阶段。

|任务|规格与场景|验证项|文件，相对 knowledge/|验证方法与通过条件|
|---|---|---|---|---|
|TASK-040|SPEC-026 / SC-076|TEST-076|evaluation/data/agent_routes.json、test/query/test_agent_routes.py|test_route_baseline。原图仍走有答案或固定四路，标注包含全部四类、单独故障与必要条件。原题字节不变|
|TASK-041|SPEC-026 / SC-077|TEST-077|processor/query_process/agent/__init__.py、processor/query_process/agent/routing.py、test/query/test_agent_routes.py|test_route_rules。只追问缺项，技术失败单列，纯问候无需模型。混合商品问题不直答，确认项与目标约束保留|
|TASK-042|SPEC-026 / SC-078|TEST-078|processor/query_process/agent/routing.py、processor/query_process/agent/model.py、test/query/test_agent_routes.py|test_route_hybrid。单品可走 Fast，复杂查询必须走 Agentic。按需解析建议，坏输出保守分流。结构化模型消息仅含必要字段，四路矩阵逐题可复核|
|TASK-043|SPEC-027 / SC-079|TEST-079|processor/query_process/agent/planning.py、test/query/test_agent_plan.py|test_plan_contract。拒绝整批且客户端零调用，单品走预设最小计划。模型仅引用已有条件，不拼接任意调用参数|
|TASK-044|SPEC-027 / SC-080|TEST-080|processor/query_process/agent/planning.py、test/query/test_agent_plan.py|test_plan_dag。拒绝坏图，按确定顺序调度就绪任务，依赖失败逐级阻塞，独立分支保留，重放并发补丁冲突可检测|
|TASK-045|SPEC-027 / SC-081|TEST-081|processor/query_process/agent/model.py、processor/query_process/agent/planning.py、test/query/test_agent_plan.py|test_plan_model。严格检查结构化结果，未通过时拒绝，记录受控原因，禁止自动重试。截止与取消先于分配|
|TASK-046|SPEC-028 / SC-082|TEST-082|processor/query_process/retrieval/executor.py、processor/query_process/agent/tools.py、test/query/test_agent_tools.py|test_tool_grant。只准指定任务使用分配的渠道。保留快照和时限，重复调用不再派发，旧四路行为不变|
|TASK-047|SPEC-028 / SC-083|TEST-083|processor/query_process/agent/graph.py、processor/query_process/agent/tools.py、test/query/test_agent_graph.py|test_graph_dispatch。Send 只发就绪任务，独立分支实际重叠且不超过上限。按事实检索，证据池统一，保留任务局部排序、精确 ID 与失败状态|
|TASK-048|SPEC-028 / SC-084|TEST-084|processor/query_process/agent/graph.py、test/query/test_agent_graph.py|test_graph_guard。非法计划和已知撤销都不派发工具。迟到结果不参与取证，Fast 只调所需工具，影子图不写历史|
|TASK-049|SPEC-029 / SC-085|TEST-085|test/query/agent_preview.py、test/query/agent_samples.py、test/query/test_agent_preview.py|test_shadow。展示路径、任务和拒绝原因。不得返回未经核验的商品结论、原始错误或模型思维过程。关闭后原服务不受影响|

TASK-050 依赖上表全部任务，按任务单核对回归、浏览器、验收单、架构与交接页。

## 判据和回退

前置为 Phase 2，379 项通过，25 对回放和两种模式页面均通过。53 个知识库改动文件聚合 SHA-256 为 28fe766eac8de4d3bbafd3c9b7167c19f59e7b86b59b5fc989437014144af216。先锁定 32 条合成中文输入的必要对象和路径，统计旧出口和新四路矩阵。受托手工标注不等于两位独立标注者。所有已标路径和缺项都须符合，非法计划、越权、重放、漏前置执行、候选事实发布为零。最多 8 个逻辑任务、每波并发 4、初始最多各一次、整轮不超过 12 次工具派发、25 秒绝对截止。限定本地向量、HyDE 和 KG，不开放 Web。用屏障和反序观测真实执行，含超时、依赖失败、状态重放、拒绝后零调用。旧 379 项含 25 对回放继续通过，0 跳过。隔离页面试单品、多对象、缺项、非法计划，显示路径和任务统计。真实效果和费用待验证。

禁用影子宿主，保留已验收固定图，不能在同一请求二次执行。非法计划只报告拒绝，任何越权、无效工具执行或提前事实发布均阻断。

## 第一次审批

2026-12-27 · Codex 按本次用户委托逐项审议，批准上述本地 v1.0。OpenSpec 严格校验 10/10，材料 4/4，编号唯一。未授权真实调用、发布、提交或切换生产。

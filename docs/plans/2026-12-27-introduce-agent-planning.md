# Phase 3 影子路由、结构化计划与动态检索 Implementation Plan

> 执行者为 Codex。按 [启动单](../reviews/phase-3-start.md)与 executing-plans 逐项执行，本次各审核节点按用户委托代办。

**目标**　简单事实缩短检索路径，多商品问题按必要条件拆分，只有通过校验且前置满足的动作才能调用底层工具。

**架构**　独立候选复用 Phase 2 的 Registry、Executor、Client 适配、EvidencePool、局部重排和服务端代次检查。宿主先解析实体和目标事实，路由只判路径。规则限定非事实直答、缺项和复杂条件，模型仅对未决意图给结构化建议。模型拟定任务和依赖，程序拼装一项事实对应的检索参数。Fast 跳过 Planner。LangGraph Send 按就绪波次派发，只返回本任务结果，稳定归并后再派下一波。相比串行执行增加了依赖校验和同步开销，避免不同分支并发扣同一份配额。总时限不重置。

**技术栈**　Python 3.12、LangGraph、Pydantic v2、FastAPI 和 pytest。

---

按[离线命令](../engineering/agent-checks.md)在独立工作树运行。文件首次出现时先检查是否存在，已有文件只改列明行为。重复执行同一选择器，退出 1 必须是实际行为缺口，缺依赖与收集错误无效。通过须退出 0 且无跳过。保留原断言与样本。每批检查差异，不提交 Git。

[提案](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/design.md) · [规格](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/specs/agent-planning/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/tasks.md)

### TASK-040 冻结入口与基线

涉及 knowledge/evaluation/data/agent_routes.json、knowledge/test/query/test_agent_routes.py。

1. 固定以下条件并写入 TEST-076 / SC-076。在手工标注集上调用现有条件边，并对照原评测集。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_baseline`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。原图仍走有答案或固定四路，标注包含全部四类、单独故障与必要条件。原题字节不变。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-041 缺项和技术失败优先

涉及 knowledge/processor/query_process/agent/__init__.py、knowledge/processor/query_process/agent/routing.py、knowledge/test/query/test_agent_routes.py。

1. 固定以下条件并写入 TEST-077 / SC-077。多对象含未确认配件、依赖失败或纯问候。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_rules`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。只追问缺项，技术失败单列，纯问候无需模型。混合商品问题不直答，确认项与目标约束保留。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-042 Fast 与结构化建议

涉及 knowledge/processor/query_process/agent/routing.py、knowledge/processor/query_process/agent/model.py、knowledge/test/query/test_agent_routes.py。

1. 固定以下条件并写入 TEST-078 / SC-078。单品查参、并用、条件复杂或意图置信不足，建议无效或试图直接回答。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_hybrid`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。单品可走 Fast，复杂查询必须走 Agentic。按需解析建议，坏输出保守分流。结构化模型消息仅含必要字段，四路矩阵逐题可复核。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-043 约束、版本及任务参数

涉及 knowledge/processor/query_process/agent/planning.py、knowledge/test/query/test_agent_plan.py。

1. 固定以下条件并写入 TEST-079 / SC-079。模型提出错误版本、未知字段、重复 ID、漏目标、工具越权或超额。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_contract`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。拒绝整批且客户端零调用，单品走预设最小计划。模型仅引用已有条件，不拼接任意调用参数。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-044 有向无环与前置失败

涉及 knowledge/processor/query_process/agent/planning.py、knowledge/test/query/test_agent_plan.py。

1. 固定以下条件并写入 TEST-080 / SC-080。存在悬空、自环、环路、菱形，或执行中局部前置失败。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_dag`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。拒绝坏图，按确定顺序调度就绪任务，依赖失败逐级阻塞，独立分支保留，重放并发补丁冲突可检测。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-045 模型与时限边界

涉及 knowledge/processor/query_process/agent/model.py、knowledge/processor/query_process/agent/planning.py、knowledge/test/query/test_agent_plan.py。

1. 固定以下条件并写入 TEST-081 / SC-081。有效动态提案与截断、重复 JSON 键、拒绝、异常并存。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_model`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。严格检查结构化结果，未通过时拒绝，记录受控原因，禁止自动重试。截止与取消先于分配。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-046 单任务授权和归属

涉及 knowledge/processor/query_process/retrieval/executor.py、knowledge/processor/query_process/agent/tools.py、knowledge/test/query/test_agent_tools.py。

1. 固定以下条件并写入 TEST-082 / SC-082。一次受控调用指定运行、子任务、轮次和渠道，随后换参、重放、撤销或超额。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_tool_grant`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。只准指定任务使用分配的渠道。保留快照和时限，重复调用不再派发，旧四路行为不变。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-047 真实并行与证据汇合

涉及 knowledge/processor/query_process/agent/graph.py、knowledge/processor/query_process/agent/tools.py、knowledge/test/query/test_agent_graph.py。

1. 固定以下条件并写入 TEST-083 / SC-083。独立任务并发、菱形汇合、交换完成次序、跨商品同号或故障。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_graph.py test_graph_dispatch`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。Send 只发就绪任务，独立分支实际重叠且不超过上限。按事实检索，证据池统一，保留任务局部排序、精确 ID 与失败状态。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-048 取消、无授权和非法计划

涉及 knowledge/processor/query_process/agent/graph.py、knowledge/test/query/test_agent_graph.py。

1. 固定以下条件并写入 TEST-084 / SC-084。收到越权计划、无效型号、取消或截止。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_graph.py test_graph_guard`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。非法计划和已知撤销都不派发工具。迟到结果不参与取证，Fast 只调所需工具，影子图不写历史。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-049 页面与关闭候选

涉及 knowledge/test/query/agent_preview.py、knowledge/test/query/agent_samples.py、knowledge/test/query/test_agent_preview.py。

1. 固定以下条件并写入 TEST-085 / SC-085。在独立模拟页进行查参、双屏并用、缺型号、无效计划，随后关闭候选。
2. 运行 `Invoke-AgentCheck knowledge/test/query/test_agent_preview.py test_shadow`，预期现状不满足新增断言，纯特征先验证通过。
3. 在所列文件只实现本条要求。展示路径、任务和拒绝原因。不得返回未经核验的商品结论、原始错误或模型思维过程。关闭后原服务不受影响。
4. 原命令应通过，整理边界并再跑关联组，记录实际差异。

### TASK-050 复核与回退

执行 `Invoke-AgentCheck`，记录全量结果并按启动判据分别验证浏览器、边界和故障。先锁定 32 条合成中文输入的必要对象和路径，统计旧出口和新四路矩阵。受托手工标注不等于两位独立标注者。所有已标路径和缺项都须符合，非法计划、越权、重放、漏前置执行、候选事实发布为零。最多 8 个逻辑任务、每波并发 4、初始最多各一次、整轮不超过 12 次工具派发、25 秒绝对截止。限定本地向量、HyDE 和 KG，不开放 Web。用屏障和反序观测真实执行，含超时、依赖失败、状态重放、拒绝后零调用。旧 379 项含 25 对回放继续通过，0 跳过。隔离页面试单品、多对象、缺项、非法计划，显示路径和任务统计。真实效果和费用待验证。禁用影子宿主，保留已验收固定图，不能在同一请求二次执行。非法计划只报告拒绝，任何越权、无效工具执行或提前事实发布均阻断。

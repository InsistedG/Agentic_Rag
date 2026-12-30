# Tasks

先检查[启动单](../../../../docs/reviews/phase-3-start.md)。每项以同号场景和验证项为准，前项完成后进入下一项。

## 1. 实体与四类路径

- [x] 1.1 TASK-040 [SC-076 / TEST-076] 冻结入口与基线。Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_baseline。原图仍走有答案或固定四路，标注包含全部四类、单独故障与必要条件。原题字节不变

- [x] 1.2 TASK-041 [SC-077 / TEST-077] 缺项和技术失败优先。Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_rules。只追问缺项，技术失败单列，纯问候无需模型。混合商品问题不直答，确认项与目标约束保留

- [x] 1.3 TASK-042 [SC-078 / TEST-078] Fast 与结构化建议。Invoke-AgentCheck knowledge/test/query/test_agent_routes.py test_route_hybrid。单品可走 Fast，复杂查询必须走 Agentic。按需解析建议，坏输出保守分流。结构化模型消息仅含必要字段，四路矩阵逐题可复核

## 2. 受限计划

- [x] 2.1 TASK-043 [SC-079 / TEST-079] 约束、版本及任务参数。Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_contract。拒绝整批且客户端零调用，单品走预设最小计划。模型仅引用已有条件，不拼接任意调用参数

- [x] 2.2 TASK-044 [SC-080 / TEST-080] 有向无环与前置失败。Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_dag。拒绝坏图，按确定顺序调度就绪任务，依赖失败逐级阻塞，独立分支保留，重放并发补丁冲突可检测

- [x] 2.3 TASK-045 [SC-081 / TEST-081] 模型与时限边界。Invoke-AgentCheck knowledge/test/query/test_agent_plan.py test_plan_model。严格检查结构化结果，未通过时拒绝，记录受控原因，禁止自动重试。截止与取消先于分配

## 3. 受控动态执行

- [x] 3.1 TASK-046 [SC-082 / TEST-082] 单任务授权和归属。Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_tool_grant。只准指定任务使用分配的渠道。保留快照和时限，重复调用不再派发，旧四路行为不变

- [x] 3.2 TASK-047 [SC-083 / TEST-083] 真实并行与证据汇合。Invoke-AgentCheck knowledge/test/query/test_agent_graph.py test_graph_dispatch。Send 只发就绪任务，独立分支实际重叠且不超过上限。按事实检索，证据池统一，保留任务局部排序、精确 ID 与失败状态

- [x] 3.3 TASK-048 [SC-084 / TEST-084] 取消、无授权和非法计划。Invoke-AgentCheck knowledge/test/query/test_agent_graph.py test_graph_guard。非法计划和已知撤销都不派发工具。迟到结果不参与取证，Fast 只调所需工具，影子图不写历史

## 4. 隔离影子体验

- [x] 4.1 TASK-049 [SC-085 / TEST-085] 页面与关闭候选。Invoke-AgentCheck knowledge/test/query/test_agent_preview.py test_shadow。展示路径、任务和拒绝原因。不得返回未经核验的商品结论、原始错误或模型思维过程。关闭后原服务不受影响

## 5. 综合验收

- [x] 5.1 TASK-050 [SC-076 / TEST-076 至 SC-085 / TEST-085] 全量回归、页面、编号、链接和 OpenSpec，记录未测项和受托决定。

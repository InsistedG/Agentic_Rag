# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-168 [SC-187 / TEST-187] 新屏幕与原片。Invoke-AgentCheck knowledge/test/query/test_replan_catalog.py test_replan_catalog。仅多轮会话的完整屏幕对生效，S5 仅 HyDE、S6 仅 KG 能返回对应手册，原目录与其他入口不变。

- [x] 1.2 TASK-169 [SC-188 / TEST-188] 真实增量执行。Invoke-AgentCheck knowledge/test/query/test_replan_execution.py test_replan_execution。D2 按 4、2、1 次工具逐轮补齐并只重规划 S6，不新增目标。禁用或缺少原片时不肯定，不写错误配置，确认新条件可提前终止。

- [x] 1.3 TASK-170 [SC-189 / TEST-189] 试填与显示。Invoke-AgentCheck knowledge/test/query/test_replan_page.py test_replan_page。以独立试填入口呈现新组合，旧草稿与按钮保持，试填无自动提交，待补仅放行完整屏幕对，核验过程只根据实际事件呈现。

- [x] 1.4 TASK-171 [SC-190 / TEST-190] 多轮交付。Invoke-AgentCheck knowledge/test/query/test_replan_delivery.py test_replan_delivery。核对工具调用、引用归属、重规划事件和可写范围，旧结果不得跨会话或在状态变化后交付。

## 2. 验收

- [x] 2.1 TASK-172 [SC-187 / TEST-187、SC-188 / TEST-188、SC-189 / TEST-189、SC-190 / TEST-190] 先观察每组失败并原样复验。回放冻结三档和记忆、基础与插件、冷启动两页并走查补查、纠错和普通问法。

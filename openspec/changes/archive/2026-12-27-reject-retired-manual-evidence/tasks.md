# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-178 [SC-195 / TEST-195] 标题标记和同片合并。Invoke-AgentCheck knowledge/test/query/test_manual_title_pool.py test_manual_title_pool。同一身份保留明确禁用标题，顺序无关。普通说明、未作废、异版本和 Web 不误伤，正文冲突仍隔离，原始命中、原文和编号不改。

- [x] 1.2 TASK-179 [SC-196 / TEST-196] 候选排序与核验。Invoke-AgentCheck knowledge/test/query/test_manual_title_grade.py test_manual_title_grade。Agent 送重排前排除无效原片，已选和落选均不得用于裁判、裁决、异议或引用。独立有效片仍能支撑结论，旧图投影和预算不变。

- [x] 1.3 TASK-180 [SC-197 / TEST-197] 模式前置异议。Invoke-AgentCheck knowledge/test/query/test_manual_mode_first.py test_manual_mode_first。同条件正负双向阻断，覆盖已选和被截断的异议。仅靠这种变体不可直接作证，错范围、限定、撤回、示例和疑问不干扰。

- [x] 1.4 TASK-181 [SC-198 / TEST-198] 会话与发布。Invoke-AgentCheck knowledge/test/query/test_manual_validity_delivery.py test_manual_validity_delivery。核实真实决策和会话。无可靠依据不作肯定或否定，不保存错误配置，不泄露无效原片。独立有效来源、单品与缺证保持预期。

## 2. 验收

- [x] 2.1 TASK-182 [SC-195 / TEST-195、SC-196 / TEST-196、SC-197 / TEST-197、SC-198 / TEST-198] 先复现同一问题下的错误结论，逐项红绿和相关旧测试，复验冻结业务与记忆、全量和插件、隔离页面同条件对照。

# manual-evidence-validity Specification

## Purpose

在候选决策链路中排除章节标题明确标记作废或错误示例的本地原片。对模式前置且型号、方向与适用条件一致的相反陈述，阻止未经解决的单侧结论进入答案和会话。

## Requirements

### Requirement: SPEC-060 手册章节有效性与模式前置反证

候选系统 MUST 在候选决策链路中排除章节标题明确标记作废或错误示例的本地原片。对模式前置且型号、方向与适用条件一致的相反陈述，阻止未经解决的单侧结论进入答案和会话。

关联 PRD-001、ADR-005、ADR-006、ADR-007、ADR-008、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-195 标题标记和同片合并

- **WHEN** 同一原片在不同渠道、任务或轮次同时出现普通标题与明确失效、作废、撤销、撤回或错误示例状态
- **THEN** 同一身份保留明确禁用标题，顺序无关。普通说明、未作废、异版本和 Web 不误伤，正文冲突仍隔离，原始命中、原文和编号不改
- **验证** TEST-195，Invoke-AgentCheck knowledge/test/query/test_manual_title_pool.py test_manual_title_pool。

#### Scenario: SC-196 候选排序与核验

- **WHEN** 无效章节占优、被截断、包含改写或另有独立有效证明
- **THEN** Agent 送重排前排除无效原片，已选和落选均不得用于裁判、裁决、异议或引用。独立有效片仍能支撑结论，旧图投影和预算不变
- **验证** TEST-196，Invoke-AgentCheck knowledge/test/query/test_manual_title_grade.py test_manual_title_grade。

#### Scenario: SC-197 模式前置异议

- **WHEN** 相反叙述把模式放在型号前，涉及不同端口、动作或双路输出
- **THEN** 同条件正负双向阻断，覆盖已选和被截断的异议。仅靠这种变体不可直接作证，错范围、限定、撤回、示例和疑问不干扰
- **验证** TEST-197，Invoke-AgentCheck knowledge/test/query/test_manual_mode_first.py test_manual_mode_first。

#### Scenario: SC-198 会话与发布

- **WHEN** 同步或流式重查已知接法，原片变为作废、同号多标题或出现模式前置反证
- **THEN** 核实真实决策和会话。无可靠依据不作肯定或否定，不保存错误配置，不泄露无效原片。独立有效来源、单品与缺证保持预期
- **验证** TEST-198，Invoke-AgentCheck knowledge/test/query/test_manual_validity_delivery.py test_manual_validity_delivery。

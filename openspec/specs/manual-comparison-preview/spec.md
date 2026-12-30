# manual-comparison-preview Specification

## Purpose

通过五题可交互的手册实测对照展示两组真实本机模型结果。严格绑定冻结报告和可见引文，标明合成范围，核对同步和事件流交付一致性，避免把回放解释成在线推理。

## Requirements

### Requirement: SPEC-094 本机手册对照回放

预览 MUST 只展示可追溯到本轮已验证模型实验的合成结果，标明离线回放、客户端边界和每个问题的引文归属。关联 PRD-001、ADR-006、ADR-007、ADR-010、ADR-012。

#### Scenario: SC-305 实验输入核对

- **WHEN** 预览读取本机冻结的两组完整非计时报告
- **THEN** 严格验证各自指纹、字段唯一性和同步与 SSE 的一致性，拒绝缺失、漂移、串题或含额外字段的伪造数据。
- **验证** TEST-305，test_manual_comparison_data。

#### Scenario: SC-306 五题逐一比较

- **WHEN** 选择任一双屏或接口比较问题
- **THEN** 同一题展示原版和表格版的实际交付、检索次数、补查轮次、停止原因和可展开的引文。编号保持字符串。无引用不得补造原片。
- **验证** TEST-306，test_manual_comparison_page。

#### Scenario: SC-307 宿主隔离

- **WHEN** 使用预览或提交异常主机、路径、方法和查询参数
- **THEN** 只允许本机固定入口和已定义的问题。禁止业务路由、脚本、外部资源、用户输入回显和持久化。
- **验证** TEST-307，test_manual_comparison_host。

#### Scenario: SC-308 浏览器阅读

- **WHEN** 使用本机浏览器选择题目、展开交付原文、返回初始问题
- **THEN** 模型与合成范围始终可见，显著区分未核实异议与真实引文冲突。页面窄屏可阅读、键盘可操作，结束后停在默认问题。
- **验证** TEST-308，test_manual_comparison_page 与受托走查记录。

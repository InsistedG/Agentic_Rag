# series-interface-clarification Specification

## Purpose

多轮咨询在比较已知设备与系列型号时，应保留已经确认的型号，追问唯一缺项。用户明确选择后才调用工具重新核验，避免跨会话继承和错误替用户选型。

## Requirements

### Requirement: SPEC-085 系列比较只追问待确认型号

系统 MUST 在启用补充的本机会话中，对 A1 与 B 系列双向的完整接口问法保留 A1，明确选择 B1 或 B2 后重新取证。非法条件与试探性回答不能触发查询。

关联 PRD-001、ADR-003、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。

#### Scenario: SC-271 系列与完整型号共用接口问法

- **WHEN** 双向型号顺序及已有接口、端口问法，混入第三型号、拆词、其他属性或相似字符
- **THEN** 只有完整句可写入 A1 和两个 B 候选。不能扩大单轮目录，不能让旧解析回填不可信条件。
- **验证** TEST-271，test_series_comparison。

#### Scenario: SC-272 追问、纠错与隔离

- **WHEN** 同步或 SSE 提交系列比较，再试探或选择、重新询问和切换会话
- **THEN** 首问零工具、零原片。有效选择后只查指定两款并核对原片，清除待选。试探与其他会话不能代选。拒绝第三款与附加属性。
- **验证** TEST-272，test_series_delivery。

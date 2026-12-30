# interface-questions Specification

## Purpose

让单轮工作台按提问顺序逐件核对受控目录商品的接口规格。单品直接取证，双品按计划查询，有附加限制或项目缺失时明确追问或报告资料不足。

## Requirements

### Requirement: SPEC-071 单品接口提问与双品差异比较

系统 MUST 仅对单轮目录内一到两个型号识别明确的接口和端口问法，保留原问、顺序和角色。单品查参走快速路径，双品比较分别查证。任何附加条件、拆分型号或歧义都不得被忽略。

关联 PRD-001、ADR-001、ADR-003、ADR-004、ADR-005、ADR-010、ADR-012。

#### Scenario: SC-235 目录与意图原问一致

- **WHEN** 后置问法、两品比较、错位、拆分及附加条件
- **THEN** 只接受完整受控表达，逐一校验原问、目标及角色，不存在的实体和额外条件保留澄清。
- **验证** TEST-235，test_interface_phrasing。

#### Scenario: SC-236 路径与成本

- **WHEN** 单品、双品和不明问题
- **THEN** 单品同义提问无需规划，双品查证两个对象，拒绝项不进检索，旧决策规则不放宽。
- **验证** TEST-236，test_interface_route。

#### Scenario: SC-237 合成终态对照

- **WHEN** 实际工作台接收 12 个固定问题
- **THEN** 同步及 SSE 达成指定路径和调用数，逐条来源属于本轮，保留未知项，单品查参及比较的引用与标准问法一致。
- **验证** TEST-237，test_interface_delivery。

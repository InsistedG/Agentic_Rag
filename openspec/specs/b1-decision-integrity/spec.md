# b1-decision-integrity Specification

## Purpose

在进入判定前绑定设备、角色与必要能力，保留可疑反向信号，限制冲突来源的使用，并区分型号试探、明确确认和撤回。

## Requirements

### Requirement: SPEC-047 双屏条件与记忆确认

候选系统 MUST 在进入判定前绑定设备、角色与必要能力，保留可疑反向信号，限制冲突来源的使用，并区分型号试探、明确确认和撤回。

关联 PRD-001、ADR-003、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。

#### Scenario: SC-138 同范围反向陈述

- **WHEN** 同条件的肯定和否定片存在逗号、大小写、端口并列顺序、并用动词或明确互斥的排版变化
- **THEN** 双向保护已选与漏选异议，不能据变体单独定论、引用、送裁判或写入。异型号、异条件、示例、问句、撤回和单口条件不干扰
- **验证** TEST-138，Invoke-AgentCheck knowledge/test/query/test_grading.py test_b1_dissent。

#### Scenario: SC-139 必要目标绑定

- **WHEN** 解析结果改写并用为单口或分别、漏字段、设备角色错位、错模式、去掉双屏关键词或非目录任务
- **THEN** 受控服务拒绝错位任务，规划、检索和写入均为零。换序的等价目标、单品和双品对照仍可用
- **验证** TEST-139，Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_b1_binding。

#### Scenario: SC-140 冲突键的判定隔离

- **WHEN** 同目标存在同键异文，还返回独立的合法支持或反对片
- **THEN** 完整保留证据池，仅受影响目标停用且不向裁判提交，严禁成功写入。其他独立反证可正常报告并标出故障
- **验证** TEST-140，Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_b1_collision。

#### Scenario: SC-141 撤回与确认的意图区分

- **WHEN** 出现纯遗忘问句、明确否定遗忘、带问号的型号补充或更正、普通确认与真实撤回
- **THEN** 纯询问或明确不要忘记时只澄清，既有配置和版本保持。疑问型号不发布、不写成确认，沿用歧义更正的失效策略。真实遗忘、重放、切题与显式确认保留原约束
- **验证** TEST-141，Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_b1_confirmation。

#### Scenario: SC-142 输入数值与设备边界

- **WHEN** 单轮或多轮输入拆分设备名或数字，含非标准数字、非法刷新率、合法单位间空格
- **THEN** 拆分数字和型号不得拼成已知配置，零取证、零确认，合法的 1080p 75 Hz 与 120 Hz 正常。待补型号和完整查询使用相同边界
- **验证** TEST-142，Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_b1_tokens。

#### Scenario: SC-143 同代次的设备版本

- **WHEN** 同会话另一页已更正或遗忘、刷新、设备过期、旧页提交或清空和清空重试
- **THEN** 新页面获取当前版本并用于查询与清空，错误版本返回 409，禁止派发和清空。原键重试仍可确认，老客户端及默认入口保持兼容
- **验证** TEST-143，Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_focus_revision。

#### Scenario: SC-144 记忆候选和交付绑定

- **WHEN** 核验结果的目标角色、结论、原片引用或单次运行身份被调换
- **THEN** 记忆资格拒绝错位或不完整回执，独立交付管理器也拒绝，保持原有正确回放。复用现有字段，不添加持久化状态
- **验证** TEST-144，Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_b1_eligibility。

#### Scenario: SC-145 写作模型的可见引用

- **WHEN** 写作模型依据实际可见次序提交同一目标的多条正确引用、漏引、重引、跨目标引用或语义否决
- **THEN** 同一目标的引用排列不改变完整性，规范化后按原顺序渲染。重复、遗漏、错配继续拒绝，独立否决后不重试
- **验证** TEST-145，Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_b1_writer。

#### Scenario: SC-146 同品接口清单

- **WHEN** 接口清单顺序、中文与阿拉伯数字不同，存在数量差异、顿号、重复端口或无效计数
- **THEN** 同义清单不冲突，数量冲突不能单侧发布，非规范变体仅阻断，错误计数不成为确认事实，原文和坐标保持
- **验证** TEST-146，Invoke-AgentCheck knowledge/test/query/test_grading.py test_b1_ports。

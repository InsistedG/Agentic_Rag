# natural-b1-replies Specification

## Purpose

在本机多轮页接住明确且单一的自然答复，让待补条件可见且便于试填，错位、不完整或带疑问的回复不得擅自确认设备。

## Requirements

### Requirement: SPEC-057 多轮页的自然答复与按需试填

候选系统 MUST 在本机多轮页接住明确且单一的自然答复，让待补条件可见且便于试填，错位、不完整或带疑问的回复不得擅自确认设备。

关联 PRD-001、ADR-003、ADR-007、ADR-008、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-181 自然补充与错位保护

- **WHEN** 多轮页待补 B 系列、扩展坞、刷新率或分辨率，用户明确选择、试探或混用条件
- **THEN** 「选 B2」「是 B2」「就 B1 吧」「刷新率是 75Hz」「75 赫兹」「分辨率为 1080p」「选 D2」重查且原有约束保留。问号只澄清，错位不标为沿用，候选目录之外、混用与拆分不生效
- **验证** TEST-181，Invoke-AgentCheck knowledge/test/query/test_spoken_fill.py test_spoken_fill。

#### Scenario: SC-182 双屏首问

- **WHEN** 完整或差一个条件的目录双屏问句含请问、能用吗、赫兹等，或夹带额外限制
- **THEN** 只在本机多轮入口接受完整匹配，保留每个设备和目标条件，不将错误型号、额外限定或非法数值规范化为有效请求
- **验证** TEST-182，Invoke-AgentCheck knowledge/test/query/test_spoken_question.py test_spoken_question。

#### Scenario: SC-183 待补试填

- **WHEN** 会话经载入、刷新、切换目标、异常、清理或锁定，用户通过提示选取单个值
- **THEN** 仅在可信待补目标下显示对应试填按钮和输入提示，清晰区分选项与示例。保护已有草稿，无自动提交、无残留、无附加存储，兼容窄屏
- **验证** TEST-183，Invoke-AgentCheck knowledge/test/query/test_fill_controls.py test_fill_controls。

#### Scenario: SC-184 交付保护

- **WHEN** 自然表达经同步与 SSE 到达本机应用，含过期、清理、错误版本或会话切换
- **THEN** 核对实际结论、引文、记忆状态与过期阻断，不扩大既有访问范围
- **验证** TEST-184，Invoke-AgentCheck knowledge/test/query/test_spoken_delivery.py test_spoken_delivery。

#### Scenario: SC-185 模式边界

- **WHEN** 分辨率与刷新率相连，刷新率内部拆开，或 Hz 被拆开
- **THEN** 单轮解析、候选服务校验、多轮补全均拒绝破碎数值与单位，保留合法间隔与完整三位刷新率
- **验证** TEST-185，Invoke-AgentCheck knowledge/test/query/test_b1_mode_boundary.py test_b1_mode_boundary。

#### Scenario: SC-186 错位提示

- **WHEN** 上轮待补型号或参数，本轮只提供另一种值
- **THEN** 不沿用旧条件，不以泛化单品例子误导，提示原待补项和重发完整问题，正常换题与问候不受影响
- **验证** TEST-186，Invoke-AgentCheck knowledge/test/query/test_fill_mismatch.py test_fill_mismatch。

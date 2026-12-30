# b1-followup Specification

## Purpose

让本机多轮页在同一会话补齐双品对照型号或双屏配置中唯一缺失的参数，确认后按完整条件重新取证，准确展示来源。

## Requirements

### Requirement: SPEC-054 双品对照与双屏参数的多轮补充

候选系统 MUST 让本机多轮页在同一会话补齐双品对照型号或双屏配置中唯一缺失的参数，确认后按完整条件重新取证，准确展示来源。

关联 PRD-001、ADR-003、ADR-008、ADR-009、ADR-010。

#### Scenario: SC-167 短期待补状态

- **WHEN** 对照候选、仅有分辨率或刷新率、无效字段、回执及跨层写入
- **THEN** 新增类型只允许显式会话澄清、无取证无引用，短期限和原有过期规则有效，旧形状保持
- **验证** TEST-167，Invoke-AgentCheck knowledge/test/query/test_pending_target.py test_pending_target。

#### Scenario: SC-168 双品对照承接

- **WHEN** A1 与 B 系列、反向提问、重复型号、错选与探问
- **THEN** 只补 B1 或 B2，确认后分别查两款并展示来源，不能借单品旧指代。重复型号澄清，不得失败或当单品
- **验证** TEST-168，Invoke-AgentCheck knowledge/test/query/test_compare_followup.py test_compare_followup。

#### Scenario: SC-169 双屏模式承接

- **WHEN** 明确 H1、D1 至 D5、S1、S2 和一个参数，再补唯一缺失的刷新率或分辨率
- **THEN** 明确补充后按原接法重新检索，不支持的 120Hz 不得沿用 75Hz，缺两项、问号、额外条件不推断
- **验证** TEST-169，Invoke-AgentCheck knowledge/test/query/test_mode_followup.py test_mode_followup。

#### Scenario: SC-170 隔离及交付

- **WHEN** 切题、过期、清空、撤销、异主体、刷新、旧版并发及延迟 SSE
- **THEN** 新待补仅预览启用。同步和 SSE 均受版本、期限和身份限制，迟到不交付，试探不续期，旧失效目标不能复活
- **验证** TEST-170，Invoke-AgentCheck knowledge/test/query/test_pending_delivery.py test_pending_delivery。

#### Scenario: SC-171 多轮体验入口

- **WHEN** 手机及桌面试填问题、刷新与完成补充、撤回
- **THEN** 用户可发现两个新问法，试填不提交不覆盖，当前设备准确标出已知与待补，收起无关动作，旧入口兼容
- **验证** TEST-171，Invoke-AgentCheck knowledge/test/query/test_followup_page.py test_followup_page。

#### Scenario: SC-172 原片编号展示

- **WHEN** 合法正负长整数、零、越界、非规范十进制以及替身图谱回填
- **THEN** 多轮页及已有决策模板按规范字符串完整展示、统计原片，不丢负号或经浮点转换，替身按原编号回填
- **验证** TEST-172，Invoke-AgentCheck knowledge/test/query/test_signed_receipt.py test_signed_receipt。

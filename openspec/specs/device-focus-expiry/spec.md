# device-focus-expiry Specification

## Purpose

让本地多轮页在设备条件到期后停止使用旧选项并重新读取当前状态。对提交前的版本冲突，在同一会话同一代次确认成功后保留手工草稿供用户核对。

## Requirements

### Requirement: SPEC-059 多轮设备到期与冲突草稿保护

候选系统 MUST 让本地多轮页在设备条件到期后停止使用旧选项并重新读取当前状态。对提交前的版本冲突，在同一会话同一代次确认成功后保留手工草稿供用户核对。

关联 PRD-001、ADR-002、ADR-008、ADR-010、ADR-011。

#### Scenario: SC-191 设备剩余时间

- **WHEN** 有效、缺失、到期、时钟改变或不可用的本机设备快照被读取
- **THEN** X-Device-TTL-Ms 以服务端实际剩余毫秒向下取整并设上限，空目标不带头。版本和正文保持原约定，旧版提交仍由服务端拦截
- **验证** TEST-191，Invoke-AgentCheck knowledge/test/query/test_focus_lifetime.py test_focus_lifetime。

#### Scenario: SC-192 页面到期处理

- **WHEN** 过期计时、恢复可见、交互或迟到回调触发核对
- **THEN** 过期不提交，移除旧试填并串行刷新，保留手写草稿。无头兼容，坏值和已耗尽的期限安全停用，无回调风暴、跨代更新或自动续问
- **验证** TEST-192，Invoke-AgentCheck knowledge/test/query/test_focus_expiry_page.py test_focus_expiry_page。

#### Scenario: SC-193 手写草稿

- **WHEN** 手写、试填、快捷提问经同步或流式提交遇到冲突或其它故障
- **THEN** 仅 POST 409 且同会话同代次刷新成功才能恢复未被覆盖的手写原文并提示核对。未编辑试填、失效、清理、换代或接单不明不恢复，始终禁止自动重发和草稿入库
- **验证** TEST-193，Invoke-AgentCheck knowledge/test/query/test_focus_draft.py test_focus_draft。

#### Scenario: SC-194 全链路核对

- **WHEN** 实际页面脚本对接隔离服务，比较到期、并发更新和清理冲突
- **THEN** 仅用合成数据，核对请求次数、旧目标失效、手动再次确认、版本与代次。首问及已有样例照常工作
- **验证** TEST-194，Invoke-AgentCheck knowledge/test/query/test_focus_roundtrip.py test_focus_roundtrip。

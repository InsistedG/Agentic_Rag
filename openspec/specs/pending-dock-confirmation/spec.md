# pending-dock-confirmation Specification

## Purpose

在隔离多轮页区分待补条件和已确认型号。用户试探单一扩展坞时只澄清，明确答复后重新查证。已确认接法受到质疑时停用该配置并给出可重新提交的完整问法。

## Requirements

### Requirement: SPEC-050 双屏咨询中的型号澄清

候选系统 MUST 在隔离多轮页区分待补条件和已确认型号。用户试探单一扩展坞时只澄清，明确答复后重新查证。已确认接法受到质疑时停用该配置并给出可重新提交的完整问法。

关联 PRD-001、ADR-003、ADR-008、ADR-010。

#### Scenario: SC-156 待补时试探型号

- **WHEN** 75 或 120 Hz 下单一型号试探、连续试探、明确补充或撤销、默认和用户层入口
- **THEN** 仅授权的待补会话保留原条件与原期限，零检索、无引用、不确认型号，明确补充后重新检索，混合或未知输入不继承
- **验证** TEST-156，Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_pending_dock。

#### Scenario: SC-157 已确认后的疑问更正

- **WHEN** 已确认接法出现疑问更正、执行时到期、清除或重放
- **THEN** 撤销旧目标并提供按原模式和待核型号重建的完整问法。不能默认为确认、自动提交或执行过期请求
- **验证** TEST-157，Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_setup_dock。

#### Scenario: SC-158 页面宿主与交付

- **WHEN** 同步或 SSE 的试探和补充、旧页面更新、跨会话、请求完成后目标失效
- **THEN** 仅多轮页面启用，刷新可见原待补目标和版本，过期或变更拦截迟到答案，确认后可检索。核验页面按钮可用性
- **验证** TEST-158，Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_preview_dock。

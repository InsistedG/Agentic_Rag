# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-129 [SC-156 / TEST-156] 待补时试探型号。Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_pending_dock。仅授权的待补会话保留原条件与原期限，零检索、无引用、不确认型号，明确补充后重新检索，混合或未知输入不继承。

- [x] 1.2 TASK-130 [SC-157 / TEST-157] 已确认后的疑问更正。Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_setup_dock。撤销旧目标并提供按原模式和待核型号重建的完整问法。不能默认为确认、自动提交或执行过期请求。

- [x] 1.3 TASK-131 [SC-158 / TEST-158] 页面宿主与交付。Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_preview_dock。仅多轮页面启用，刷新可见原待补目标和版本，过期或变更拦截迟到答案，确认后可检索。核验页面按钮可用性。

## 2. 验收

- [x] 2.1 TASK-132 [SC-156 / TEST-156、SC-157 / TEST-157、SC-158 / TEST-158] 覆盖真实路由、两种交付、跨主体、过期和撤回。保持冻结对照，在基础回归和插件组无失败、无跳过后进行页面走查，按审批表和 OpenSpec 核对并归档。

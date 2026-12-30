# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-155 [SC-176 / TEST-176] 单次传输。Invoke-AgentCheck knowledge/test/query/test_sdk_redirect.py test_sdk_redirect。四路均不自动跳转，单次预留至多一次 HTTP 请求，成功对照可用，共享连接保持原行为。

- [x] 1.2 TASK-156 [SC-177 / TEST-177] 原始回包核对。Invoke-AgentCheck knowledge/test/query/test_sdk_envelope.py test_sdk_envelope。原始回包须为唯一索引 0 的完整助手消息，不丢弃拒绝信号，失败不能进入后续检索、引文或交付，保留旧替身。

- [x] 1.3 TASK-157 [SC-178 / TEST-178] 同条件异议。Invoke-AgentCheck knowledge/test/query/test_manual_dissent.py test_manual_dissent。同条件异议只阻断原结论，不产生引用或记忆，不向模型泄漏未选片。异条件、示例和已撤回信息不干扰。

## 2. 验收

- [x] 2.1 TASK-158 [SC-176 / TEST-176、SC-177 / TEST-177、SC-178 / TEST-178] 逐组观察有效失败与修复，全量回放基础、插件、业务与记忆配对，复查两页和归档。

## 3. 验收前补审

- [x] 3.1 TASK-159 [SC-179 / TEST-179] 作用域时钟与缓存。Invoke-AgentCheck knowledge/test/query/test_sdk_tool_scope.py test_sdk_tool_scope。不延长工具超时，保留动作和总截止，逐次读取新响应，缓存与共享客户端行为原样保留。

- [x] 3.2 TASK-160 [SC-180 / TEST-180] 下游截止与作用域。Invoke-AgentCheck knowledge/test/query/test_sdk_scope_clock.py test_sdk_scope_clock。下游读取同源时钟与剩余时长，不遗留线程状态，SDK 在 HTTP 发送前复查权限。

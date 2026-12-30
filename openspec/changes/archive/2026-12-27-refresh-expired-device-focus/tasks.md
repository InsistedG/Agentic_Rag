# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-173 [SC-191 / TEST-191] 设备剩余时间。Invoke-AgentCheck knowledge/test/query/test_focus_lifetime.py test_focus_lifetime。X-Device-TTL-Ms 以服务端实际剩余毫秒向下取整并设上限，空目标不带头。版本和正文保持原约定，旧版提交仍由服务端拦截。

- [x] 1.2 TASK-174 [SC-192 / TEST-192] 页面到期处理。Invoke-AgentCheck knowledge/test/query/test_focus_expiry_page.py test_focus_expiry_page。过期不提交，移除旧试填并串行刷新，保留手写草稿。无头兼容，坏值和已耗尽的期限安全停用，无回调风暴、跨代更新或自动续问。

- [x] 1.3 TASK-175 [SC-193 / TEST-193] 手写草稿。Invoke-AgentCheck knowledge/test/query/test_focus_draft.py test_focus_draft。仅 POST 409 且同会话同代次刷新成功才能恢复未被覆盖的手写原文并提示核对。未编辑试填、失效、清理、换代或接单不明不恢复，始终禁止自动重发和草稿入库。

- [x] 1.4 TASK-176 [SC-194 / TEST-194] 全链路核对。Invoke-AgentCheck knowledge/test/query/test_focus_roundtrip.py test_focus_roundtrip。仅用合成数据，核对请求次数、旧目标失效、手动再次确认、版本与代次。首问及已有样例照常工作。

## 2. 验收

- [x] 2.1 TASK-177 [SC-191 / TEST-191、SC-192 / TEST-192、SC-193 / TEST-193、SC-194 / TEST-194] 逐项观察失败后原样复验。使用可控时钟核查到期竞争，回放基础组、插件组、冻结业务和记忆题，冷启动两页做浏览器验证。

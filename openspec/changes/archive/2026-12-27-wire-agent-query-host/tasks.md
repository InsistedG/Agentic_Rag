# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-196 [SC-209 / TEST-209] 实例调度与订阅归属。Invoke-AgentCheck knowledge/test/query/test_query_runner_scope.py test_query_runner_scope。按构造时的实例派发，不经请求改写。其他实例不能订阅或消耗原队列，旧图原调用方式兼容，失败不回落。

- [x] 1.2 TASK-197 [SC-210 / TEST-210] 可信目录解析。Invoke-AgentCheck knowledge/test/query/test_agent_catalog.py test_agent_catalog。严格按目录、原问及角色生成可校验的目标，不填入默认值。拒绝拆分、跨角色、未知型号及附加条件，澄清不带回任意输入。

- [x] 1.3 TASK-198 [SC-211 / TEST-211] 受限单轮服务。Invoke-AgentCheck knowledge/test/query/test_agent_query_service.py test_agent_query_service。按服务端登记重新授权，执行独立工具预算与截止时间，核对意图与原问，不泄漏内部状态，无历史副作用。

- [x] 1.4 TASK-199 [SC-212 / TEST-212] 真实 HTTP 与图联测。Invoke-AgentCheck knowledge/test/query/test_agent_query_host.py test_agent_query_host。经过真实 DecisionService、图、检索执行器和终态核验，断言调用、无未核正文、无额外写入、无网页调用，默认实例仍独立。

## 2. 验收

- [x] 2.1 TASK-200 [SC-209 / TEST-209、SC-210 / TEST-210、SC-211 / TEST-211、SC-212 / TEST-212] 定向失败与复验，混合应用隔离测试，指定客户端层合成替身并阻止外部请求。全量、插件和冻结配对复核，页面和独立服务无需切换。

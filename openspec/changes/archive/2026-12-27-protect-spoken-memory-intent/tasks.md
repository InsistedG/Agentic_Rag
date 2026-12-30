# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-191 [SC-205 / TEST-205] 保留意愿。Invoke-AgentCheck knowledge/test/query/test_spoken_keep.py test_spoken_keep。纯否定和询问澄清，不回显配置、不改版本与期限。真撤回仍然清空，混有新条件不得保持旧配置。

- [x] 1.2 TASK-192 [SC-206 / TEST-206] 带助词试探。Invoke-AgentCheck knowledge/test/query/test_spoken_probe.py test_spoken_probe。合法单值沿用问号规则和期限，明确补充后重新核验。已确认接法被质疑即停用，错位与混杂答复不得复用旧条件。

- [x] 1.3 TASK-193 [SC-207 / TEST-207] 更换扩展坞。Invoke-AgentCheck knowledge/test/query/test_spoken_correction.py test_spoken_correction。更正绑定同一角色，重新核验所有目标后按原条件决定可否保存。错误旧值、额外条件、未知型号和疑问不得执行更正。

- [x] 1.4 TASK-194 [SC-208 / TEST-208] 交付回归。Invoke-AgentCheck knowledge/test/query/test_spoken_intent_delivery.py test_spoken_intent_delivery。同步和 SSE 均只交付已核验终态，保护已有来源和设备期限，旧版本不能执行更正。

## 2. 验收

- [x] 2.1 TASK-195 [SC-205 / TEST-205、SC-206 / TEST-206、SC-207 / TEST-207、SC-208 / TEST-208] 逐项测试，运行干净环境基础和插件回归、冻结配对、浏览器走查和状态复位。

# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-133 [SC-159 / TEST-159] 终态与核验明细。Invoke-AgentCheck knowledge/test/query/test_decision_receipt.py test_receipt。仅核验终态展示明细，白名单投影并限制轮次，核对真实同步与 SSE 结果。缺字段、错序、异常和非事实路径无错误标注。

- [x] 1.2 TASK-134 [SC-160 / TEST-160] 可编辑示例。Invoke-AgentCheck knowledge/test/query/test_decision_examples.py test_example。三种接法可编辑，不直接派发、不改设备。保留已有草稿和既有禁用条件，初始页面和手机布局可见。

## 2. 验收

- [x] 2.1 TASK-135 [SC-159 / TEST-159、SC-160 / TEST-160] 运行两份新增用例、既有模板脚本、全量离线与独立插件组，确认冻结控制器基线。核对本机页面的同步和流式体验，在窄屏和桌面检查流程，验证脚本无错误。检查 OpenSpec、链接、编号与 Git 范围后受托归档。

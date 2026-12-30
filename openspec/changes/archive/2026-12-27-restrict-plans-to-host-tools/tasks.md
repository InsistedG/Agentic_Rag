## 1. 实施及验证

- [x] 1.1 TASK-351 [SC-328 / TEST-328] knowledge/processor/query_process/agent/tools.py 和 knowledge/services/agent_query_service.py 增加权限参数与单步检查，knowledge/test/query/test_host_action_scope.py 校验配置与预算。
- [x] 1.2 TASK-352 [SC-329 / TEST-329] knowledge/processor/query_process/agent/graph.py 校验首轮和增量，knowledge/test/query/test_host_action_graph.py 以合法兄弟、依赖和增量验证整批拒绝，保留通用三轮路径。
- [x] 1.3 TASK-353 [SC-330 / TEST-330] knowledge/test/query/bge_live_preview.py 绑定固定动作集合，knowledge/test/query/test_host_action_delivery.py 使用 SDK 内存传输检查合法与非法计划、来源和终态。
- [x] 1.4 TASK-354 [SC-328 / TEST-328, SC-329 / TEST-329, SC-330 / TEST-330] 本机真实 Lite 复测、双目录回归、干净恢复，更新 docs/STATUS.md、docs/architecture/local-agent-runtime.md、阶段记录及规格。

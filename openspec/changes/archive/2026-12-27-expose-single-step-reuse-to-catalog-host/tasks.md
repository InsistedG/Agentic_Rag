## 1. 实施及验证

- [x] 1.1 TASK-496 [SC-438 / TEST-438] knowledge/services/agent_query_service.py、knowledge/test/query/test_single_step_delivery.py。严格配置与实例隔离，保持默认行为并验证客户端无法控制开关。
- [x] 1.2 TASK-497 [SC-439 / TEST-439] knowledge/api/app.py、knowledge/services/agent_query_service.py 及同专项。旧 HTML 模板字节不变，仅显式开启的实际页面允许无重排序列。增加合法无重排进度序列，复验乱序、缺项与越界。12 题与单轮、多轮、同步、SSE、开关配对，逐条终态和进度校验，复核 S5 与 S6 的页面来源。
- [x] 1.3 TASK-498 [SC-440 / TEST-440] 同专项。受限回源、增量依赖拒绝、重新查询、撤回与迟到结果隔离。复验已有配对服务限制。
- [x] 1.4 TASK-499 [SC-438 / TEST-438, SC-439 / TEST-439, SC-440 / TEST-440] docs/STATUS.md、docs/README.md、docs/evaluations/README.md、docs/evaluations/phase-7.96-host.md、验收记录及空仓恢复。

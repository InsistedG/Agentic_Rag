## 1. PRD-001 B1 / SPEC-148

按序开发，每项先在 knowledge/test/query/test_live_agent.py 验证失败，再最小实现和复验。以下业务路径相对 knowledge/，docs 相对根目录。

- [x] 1.1 TASK-545 [SC-475 / TEST-475] services/live_agent.py，验证短路、Fast、混合与隐私拦截。
- [x] 1.2 TASK-546 [SC-476 / TEST-476] services/live_agent.py，验证模型计划与依赖波次。
- [x] 1.3 TASK-547 [SC-477 / TEST-477] processor/query_process/agent/tools.py、nodes/search_embedding*.py、nodes/query_kg.py 和 api/live_manual.py，注入本轮工具与串行编码，验工具调用和失败。
- [x] 1.4 TASK-548 [SC-478 / TEST-478] processor/query_process/agent/controller.py 与 services/live_evidence.py，接入真实手册分级，验证跨轮去重、三轮界限和无归属。
- [x] 1.5 TASK-549 [SC-479 / TEST-479] services/live_evidence.py、services/live_agent.py，核对 Claim、预算、丢弃失证项后复验及来源。
- [x] 1.6 TASK-550 [SC-480 / TEST-480] services/live_manual_service.py，接回原 Mem0 服务，核对版本、降级、写入资格。
- [x] 1.7 TASK-551 [SC-481 / TEST-481] api/live_manual.py，实现两个同源 POST 流入口，测试错误、并发、取消和身份。
- [x] 1.8 TASK-552 [SC-482 / TEST-482] front/live_manual.html、test/live_phase8_probe.py、docs/STATUS.md、docs/README.md、docs/evaluations/phase-8-live.md、docs/reviews/phase-8-end.md，浏览器、全量与真实对照。

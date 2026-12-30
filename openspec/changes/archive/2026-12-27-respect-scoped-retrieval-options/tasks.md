## 1. 实施及验证

- [x] 1.1 TASK-421 [SC-381 / TEST-381] knowledge/processor/query_process/agent/tools.py、controller.py 与 knowledge/test/query/test_scoped_fallback.py。先对照 20 组，再使补查按本轮权限与既有优先级选择。
- [x] 1.2 TASK-422 [SC-382 / TEST-382] knowledge/test/query/test_scoped_fallback.py，必要时修正 controller.py。混合缺项、预算截断、整批失败、取消与三轮重规划，保证无权限不透传。
- [x] 1.3 TASK-423 [SC-383 / TEST-383] knowledge/test/query/test_scoped_fallback_delivery.py。在既有显式候选 FastAPI 工厂下核对同步与 SSE 的轮次、来源、派发及失败隐私。
- [x] 1.4 TASK-424 [SC-381 / TEST-381, SC-382 / TEST-382, SC-383 / TEST-383] docs/evaluations/phase-7.78-scoped-fallback.md、docs/evaluations/README.md、docs/STATUS.md、规格及验收。复查配对与本机包。

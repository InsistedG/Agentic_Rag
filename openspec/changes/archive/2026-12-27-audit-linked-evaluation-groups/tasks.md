## 1. 实施及验证

- [x] 1.1 TASK-512 [SC-450 / TEST-450] knowledge/evaluation/split_audit.py、knowledge/test/query/test_linked_split.py。复用逐题检查并另算候选连通分组，覆盖链、重复、多轴和内部正常共享。
- [x] 1.2 TASK-513 [SC-451 / TEST-451] 同专项。用独立对照实现核对位置并集、换序、跨字段同名、断开和长链。
- [x] 1.3 TASK-514 [SC-452 / TEST-452] 同专项。检查16 段记忆会话整组暴露范围、历史口径、冻结语料漂移、无效输入隐私、无副作用和准入关闭。
- [x] 1.4 TASK-515 [SC-450 / TEST-450, SC-451 / TEST-451, SC-452 / TEST-452] docs/README.md、docs/STATUS.md、docs/evaluations/README.md、docs/evaluations/benchmark-design.md、docs/evaluations/phase-7.100-linked-split.md、验收与空仓恢复。

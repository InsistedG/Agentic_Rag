## 1. 实施及验证

- [x] 1.1 TASK-389 [SC-357 / TEST-357] knowledge/processor/query_process/agent/grading.py 与 knowledge/test/query/test_mode_paragraphs.py。整片安全检查、同条件原句、反证、摘要与坐标。
- [x] 1.2 TASK-390 [SC-358 / TEST-358] 同目录 controller.py、service.py、origins.py 与 knowledge/test/query/test_mode_paragraph_delivery.py。控制器与来源核查显式启用，验证直接调用、错位和冲突。
- [x] 1.3 TASK-391 [SC-359 / TEST-359] knowledge/services/agent_query_service.py 与 knowledge/test/query/test_mode_paragraph_delivery.py。服务端装配、请求隔离、两种传输、错频及分片对照。
- [x] 1.4 TASK-392 [SC-357 / TEST-357, SC-358 / TEST-358, SC-359 / TEST-359] docs/evaluations/phase-7.70-mode-paragraphs.md、docs/README.md、docs/STATUS.md、审核记录与正式规格，双目录回归和独立恢复。

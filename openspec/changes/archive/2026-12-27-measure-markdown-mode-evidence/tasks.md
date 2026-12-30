## 1. 实施及验证

- [x] 1.1 TASK-401 [SC-366 / TEST-366] knowledge/test/query 下 bge_markdown.py、bge_probe.py、bge_distractors.py、bge_milvus_store.py 与 test_bge_markdown.py。实际切片、冻结清单、编码、写入与回读。
- [x] 1.2 TASK-402 [SC-367 / TEST-367] 同目录 bge_replay.py、bge_markdown.py 与 test_bge_markdown.py。共用首轮检索与重排，分开核对基线和候选原句。
- [x] 1.3 TASK-403 [SC-368 / TEST-368] 同目录 bge_milvus_probe.py、bge_markdown.py 与 test_bge_markdown.py。独立命令、故障、模型实测与退出码。
- [x] 1.4 TASK-404 [SC-366 / TEST-366, SC-367 / TEST-367, SC-368 / TEST-368] docs/evaluations/phase-7.73-markdown.md、docs/README.md、docs/STATUS.md、验收单、规格、双侧回归和独立本机恢复复核。

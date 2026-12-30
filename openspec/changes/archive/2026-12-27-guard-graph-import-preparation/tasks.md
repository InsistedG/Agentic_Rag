## 1. 实施

- [x] 1.1 TASK-316 [SC-301 / TEST-301] 先写 knowledge/test/query/test_graph_preparation.py，再修复 knowledge/processor/import_process/nodes/knowledge_graph.py 的输入和模型输出处理，移除伪 ID 与不安全示例写入。
- [x] 1.2 TASK-317 [SC-302 / TEST-302] 先写 test_graph_entity_writer.py，再修改 nodes/writers/milvus_entity_writer.py，核对向量、来源、精确过滤与回执。复核 PyMilvus 编解码。
- [x] 1.3 TASK-318 [SC-303 / TEST-303] 先写 test_graph_neo_writer.py，再修改 nodes/writers/neo4j_graph_writer.py，核对事务范围、失败、重试与兼容。
- [x] 1.4 TASK-319 [SC-304 / TEST-304] 先写 test_graph_import_flow.py，通过真实节点核对故障顺序、并发、状态和隔离，再在 knowledge_graph.py 完成两库协调。

## 2. 验收

- [x] 2.1 TASK-320 [SC-301 / TEST-301、SC-302 / TEST-302、SC-303 / TEST-303、SC-304 / TEST-304] 运行隔离回归、实际本机权重核对、补丁重放与规格复核。更新 docs/architecture/import-architecture.md、docs/reviews/phase-7.51-end.md、docs/README.md 和 docs/STATUS.md。

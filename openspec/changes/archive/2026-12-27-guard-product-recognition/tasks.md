## 1. 不允许错误归属进入后继

- [x] 1.1 TASK-326 [SC-309 / TEST-309] 在 item_name_recognition.py 和 test_item_source.py 验证整批分块来源、上下文与回填时机。
- [x] 1.2 TASK-327 [SC-310 / TEST-310] 在同节点和 test_item_recognition.py 取消错误回退，覆盖异常、无结果、单行边界和脱敏。
- [x] 1.3 TASK-328 [SC-311 / TEST-311] 在同节点和 test_item_persistence.py 核对可选集合配置、双向量、结构和单行回执，验证 SDK 类型。
- [x] 1.4 TASK-329 [SC-312 / TEST-312] 用 test_item_import_flow.py 走真实导入图，覆盖后继阻断、正常路径及任务终态。按复审将 agent/model.py 的终态校验等价移入 tools/model_response.py，由商品节点和 knowledge_graph.py 共用。用 test_import_model_response.py 核对模型终态。

## 2. 验收

- [x] 2.1 TASK-330 [SC-309 / TEST-309, SC-310 / TEST-310, SC-311 / TEST-311, SC-312 / TEST-312] 复验模型及双目录回归，同步 docs/architecture/import-architecture.md、docs/README.md、docs/STATUS.md、启动与验收记录和正式规格。

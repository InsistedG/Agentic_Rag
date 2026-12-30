# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-124 [SC-152 / TEST-152] 实体与对齐。Invoke-AgentCheck knowledge/test/query/test_kg_entity_bounds.py test_kg_inputs。严格解析仅含 entities 的 JSON，稳定去重，拒绝损坏数据，超限抽取不编码。对齐必须是零组或单组，先核对命中字段和设备再交给图谱，混合错误有记录。

- [x] 1.2 TASK-125 [SC-153 / TEST-153] 种子和一跳。Invoke-AgentCheck knowledge/test/query/test_kg_node_bounds.py test_kg_nodes。种子只投影授权商品和合法名称，一跳必须连接当前种子且商品一致，违规行不得发起下一次请求，回执结算一次。

- [x] 1.3 TASK-126 [SC-154 / TEST-154] 原片引用与回填。Invoke-AgentCheck knowledge/test/query/test_kg_chunk_bounds.py test_kg_chunks。仅使用实际种子商品的原片引用，回填逐条核对引用归属。保留原始位次和同号异文，超过引用、回填或展开上限则整批拒绝。

## 2. 验收

- [x] 2.1 TASK-127 [SC-152 / TEST-152、SC-153 / TEST-153、SC-154 / TEST-154] 严格逐项 TDD。完整基础、恢复与插件、压测和冻结对照必须无失败或跳过。复核合成页面，审批归档前检查编号、链接、Git 范围和正式规格。

## 3. 验收前补审

- [x] 3.1 TASK-128 [SC-155 / TEST-155] 回填限额与冲突。Invoke-AgentCheck knowledge/test/query/test_kg_chunk_bounds.py test_kg_chunks_window。仅候选按总上限加一回查。超额拒绝而非截断，不能因单 ID 隐藏冲突，旧入口仍按不同 ID 数回查。

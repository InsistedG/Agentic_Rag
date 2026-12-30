# graph-evidence-bounds Specification

## Purpose

在候选图谱节点按步骤检查客户端响应、限制后继查询数量、核对设备与来源归属，保留合法结果、原位次及冲突证据。

## Requirements

### Requirement: SPEC-049 图谱检索的归属与请求上限

候选系统 MUST 在候选图谱节点按步骤检查客户端响应、限制后继查询数量、核对设备与来源归属，保留合法结果、原位次及冲突证据。

关联 PRD-001、ADR-005、ADR-006、ADR-007、ADR-009。

#### Scenario: SC-152 实体与对齐

- **WHEN** 重复键、错型、控制字符、9 或 300 个不同实体、错误返回分组或合法空命中
- **THEN** 严格解析仅含 entities 的 JSON，稳定去重，拒绝损坏数据，超限抽取不编码。对齐必须是零组或单组，先核对命中字段和设备再交给图谱，混合错误有记录
- **验证** TEST-152，Invoke-AgentCheck knowledge/test/query/test_kg_entity_bounds.py test_kg_inputs。

#### Scenario: SC-153 种子和一跳

- **WHEN** 跨商品、空字段、多余不可序列化字段、孤立关系、混合行、返回过量或空集
- **THEN** 种子只投影授权商品和合法名称，一跳必须连接当前种子且商品一致，违规行不得发起下一次请求，回执结算一次
- **验证** TEST-153，Invoke-AgentCheck knowledge/test/query/test_kg_node_bounds.py test_kg_nodes。

#### Scenario: SC-154 原片引用与回填

- **WHEN** 错误型号被同号正文掩盖、失效分数或 ID、坏行和合法行并存、超限、同号异文及版本
- **THEN** 仅使用实际种子商品的原片引用，回填逐条核对引用归属。保留原始位次和同号异文，超过引用、回填或展开上限则整批拒绝
- **验证** TEST-154，Invoke-AgentCheck knowledge/test/query/test_kg_chunk_bounds.py test_kg_chunks。

#### Scenario: SC-155 回填限额与冲突

- **WHEN** 数据库按实际 limit 截取、晚到异文、超过窗口、错误响应及旧入口
- **THEN** 仅候选按总上限加一回查。超额拒绝而非截断，不能因单 ID 隐藏冲突，旧入口仍按不同 ID 数回查
- **验证** TEST-155，Invoke-AgentCheck knowledge/test/query/test_kg_chunk_bounds.py test_kg_chunks_window。

# milvus-chunk-identity Specification

## Purpose

实际导入用 chunk_id 作为主键。向量和 HyDE 命中若明确同时给出主键和内层原片号，必须逐条无损核对。错号不得进入证据、出处与会话，保留同批有效记录和原始位次。

## Requirements

### Requirement: SPEC-081 核对 Milvus 命中主键与证据原片编号

系统 MUST 在检索适配器中对同时明确提供外层和内层 chunk_id 的命中逐条做无损核对。非法、缺失内层或两处不一致的命中不能用作证据。保留合法同批行、原始位次和既有错误分类。不得推断通用 id 与原片同义，也不得用外层主键补齐缺列。

关联 PRD-001、ADR-005、ADR-006、ADR-007、ADR-008、ADR-010、ADR-012。

#### Scenario: SC-262 真实 SDK 的双编号校验

- **WHEN** PyMilvus 返回正常、缺内层、主键冲突以及混合命中的回包，分别经向量和 HyDE 真实节点与适配器
- **THEN** 单条冲突不能得到证据，混合结果保留正确原片及原始名次。长整型精度保持，通用 id 不自动当成 chunk_id。
- **验证** TEST-262，test_milvus_hit_identity。

#### Scenario: SC-263 进入报告之前的证据归属

- **WHEN** 原片编号不一致、无损整数与文本、非法类型、混合结果，使用受控单品问题从实际宿主到核验结果与记忆
- **THEN** 错号行不得进入引用、来源或记忆。合成咨询两种交付均核对当前设备，正确原片能继续交付。
- **验证** TEST-263，test_milvus_identity_delivery。

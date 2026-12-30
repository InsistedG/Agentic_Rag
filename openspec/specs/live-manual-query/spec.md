# live-manual-query Specification

## Purpose

通过独立本机页面查询一款或两款真实商品的手册。由 DeepSeek 规划检索词与选择原文，本地 BGE 和虚拟机上的 Milvus、Neo4j 完成候选检索、重排与商品归属核对。缺少可引用资料时告知用户，默认应用与历史存储维持原有行为。

## Requirements

### Requirement: SPEC-145 真实手册只读问答

服务 MUST 使用指定 DeepSeek、已有 BGE 和 VMware 只读数据，独立于默认业务入口。关联 PRD-001 B1、ADR-004、005、006、009、010、012。

#### Scenario: SC-465 受控规划

- **WHEN** 提问指定一至两款真实目录商品
- **THEN** 只按已选目标规划，服务端固定工具与范围，拒绝缺失重复越界和非法输入
- **验证** TEST-465

#### Scenario: SC-466 真实证据交付

- **WHEN** 从 Milvus 按商品召回并由本地重排
- **THEN** 核对 Neo4j 归属，只能选择可见原文，不能使用其他商品、未知片号或未选原文补全，证据不足时明示
- **验证** TEST-466

#### Scenario: SC-467 本机发布

- **WHEN** 本机发出有效或非法请求
- **THEN** 固定模型地址、限制调用和并发、拒绝异源及错误输入，隐藏配置及异常细节，提供可操作的手册页面
- **验证** TEST-467

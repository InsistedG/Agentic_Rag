# citation-origins Specification

## Purpose

只在本机多轮页为核验过的每一条可见引用展示实际命中渠道和轮次。将模型、图谱与文档的角色分清，缺失或无法核对映射时隐藏标签，保留原来的回答。

## Requirements

### Requirement: SPEC-061 逐条查看原片的检索渠道与轮次

候选系统 MUST 只在本机多轮页为核验过的每一条可见引用展示实际命中渠道和轮次。将模型、图谱与文档的角色分清，缺失或无法核对映射时隐藏标签，保留原来的回答。

关联 PRD-001、ADR-002、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。

#### Scenario: SC-199 原片命中反查

- **WHEN** 最终核验通过的本地原片来自初次检索、补查或多个实际命中，存在同号异主、落选、篡改或错误回执
- **THEN** 仅公开本轮同一目标可证明的命中，跨轮去重，精确保留有符号十进制原片 ID，丢失映射时不猜测。未启用时无投影
- **验证** TEST-199，Invoke-AgentCheck knowledge/test/query/test_citation_origin_trace.py test_citation_origin_trace。

#### Scenario: SC-200 隔离终态交付

- **WHEN** 本机多轮宿主或默认应用执行同步和流式查询，含旧回执和失效身份
- **THEN** 宿主显式启用后仅在成功的最终结果给出窄字段。进度、失败、迟到撤回、客户端伪造、默认服务与任务收据不得包含投影，正文和调用不变
- **验证** TEST-200，Invoke-AgentCheck knowledge/test/query/test_citation_origin_delivery.py test_citation_origin_delivery。

#### Scenario: SC-201 逐条标注

- **WHEN** 核验原片顺序变化、同型号冲突、混合渠道、非法或残缺标签
- **THEN** 按型号与精确 ID 对齐每条原片，清晰展示向量、HyDE 和图谱回查，区分首次与两轮补查。异常时整组不显示，答案、原有核验摘要和引用计数不变
- **验证** TEST-201，Invoke-AgentCheck knowledge/test/query/test_citation_origin_page.py test_citation_origin_page。

#### Scenario: SC-202 页面与服务联合复验

- **WHEN** 用真实合成终态和多轮页脚本试验重查、更正、补查、冲突和资料缺失
- **THEN** D2 新屏幕对分属三轮，D4 反证仅标第一次补查，D5 两片各自核对。跨轮、同步和实时进度下不串用前次标签
- **验证** TEST-202，Invoke-AgentCheck knowledge/test/query/test_citation_origin_roundtrip.py test_citation_origin_roundtrip。

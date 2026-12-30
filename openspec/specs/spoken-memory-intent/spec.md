# spoken-memory-intent Specification

## Purpose

在会话内区分独立的保留意愿、记忆问句、型号试探和明确的同角色纠错。试探不发起检索，不续期，不将记忆当证据。更正后须从新问题重新取证。

## Requirements

### Requirement: SPEC-063 保护设备记忆与试探性补充

候选系统 MUST 在会话内区分独立的保留意愿、记忆问句、型号试探和明确的同角色纠错。试探不发起检索，不续期，不将记忆当证据。更正后须从新问题重新取证。

关联 PRD-001、ADR-003、ADR-008、ADR-010。

#### Scenario: SC-205 保留意愿

- **WHEN** 独立表明别忘了我的设备、询问是否记得或已忘，以及明确撤回、混合条件或重放
- **THEN** 纯否定和询问澄清，不回显配置、不改版本与期限。真撤回仍然清空，混有新条件不得保持旧配置
- **验证** TEST-205，Invoke-AgentCheck knowledge/test/query/test_spoken_keep.py test_spoken_keep。

#### Scenario: SC-206 带助词试探

- **WHEN** 单独的待补扩展坞、对比型号、刷新率或分辨率带吗字，或质疑已确认配置
- **THEN** 合法单值沿用问号规则和期限，明确补充后重新核验。已确认接法被质疑即停用，错位与混杂答复不得复用旧条件
- **验证** TEST-206，Invoke-AgentCheck knowledge/test/query/test_spoken_probe.py test_spoken_probe。

#### Scenario: SC-207 更换扩展坞

- **WHEN** 确认接法后明确要求换成一个目录内的扩展坞，或使用不是旧值而是新值的表达
- **THEN** 更正绑定同一角色，重新核验所有目标后按原条件决定可否保存。错误旧值、额外条件、未知型号和疑问不得执行更正
- **验证** TEST-207，Invoke-AgentCheck knowledge/test/query/test_spoken_correction.py test_spoken_correction。

#### Scenario: SC-208 交付回归

- **WHEN** 通过真实多轮 ASGI 入口连续保留、追问、试探、确认、更正、忘记或越权
- **THEN** 同步和 SSE 均只交付已核验终态，保护已有来源和设备期限，旧版本不能执行更正
- **验证** TEST-208，Invoke-AgentCheck knowledge/test/query/test_spoken_intent_delivery.py test_spoken_intent_delivery。

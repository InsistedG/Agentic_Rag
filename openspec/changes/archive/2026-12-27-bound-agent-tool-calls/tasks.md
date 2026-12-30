# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-118 [SC-147 / TEST-147] 子调用中止保护。Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_client_boundary。候选副本停止继续发起编码和混搜，超时结算后工作线程也停止后继请求。只结算一次，旧图不额外读取会话。

- [x] 1.2 TASK-119 [SC-148 / TEST-148] 图谱中止传播。Invoke-AgentCheck knowledge/test/query/test_agent_kg_limits.py test_kg_boundary。每次新客户端调用须复核，不能因循环、事务回调、重试或异常吞掉撤销而继续检索，正常路径保持。

- [x] 1.3 TASK-120 [SC-149 / TEST-149] 额度原子性。Invoke-AgentCheck knowledge/test/query/test_agent_context.py test_model_ledger。保留原有结构化计数，提供工具内和总量计数，统一限制单次窗口、累计单位和次数。失败预留不返还，所有剩余额度按合计计算。

- [x] 1.4 TASK-121 [SC-150 / TEST-150] 工具内模型治理。Invoke-AgentCheck knowledge/test/query/test_agent_model_limits.py test_tool_model。调用前按实际内容预留，拒绝未获配额的模型，坏回复禁止进入编码和查询，旧节点保持兼容。正常配对及额外模型计数可核对。

## 2. 验收

- [x] 2.1 TASK-122 [SC-147 / TEST-147、SC-148 / TEST-148、SC-149 / TEST-149、SC-150 / TEST-150] 逐项 TDD，检查默认路径、超时后的迟到线程、并发竞争、冻结三档 36 个位置、系统压测、插件与基础回归，无失败跳过。再更新两页做受托复验，核对 OpenSpec、链接、Git 范围与验收记录。

## 3. 验收前补审

- [x] 3.1 TASK-123 [SC-151 / TEST-151] 字段探测后的中止。Invoke-AgentCheck knowledge/test/query/test_agent_tools.py test_schema_boundary。在发起第二次混搜或取片前再检查，不能复用探测前的剩余额度，原有无回调调用仍兼容。

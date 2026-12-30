# Tasks

[启动单](../../../../docs/reviews/phase-7-start.md)。每项先观察行为失败，保留原断言和对照。

## 1. 功能与故障

- [x] 1.1 TASK-090 [SC-122 / TEST-122] 白名单与隔离。Invoke-AgentCheck knowledge/test/query/test_agent_telemetry.py test_telemetry_policy。仅采集受限结构化字段且故障隔离，无全局配置改动。

- [x] 1.2 TASK-091 [SC-123 / TEST-123] 跨节点追踪。Invoke-AgentCheck knowledge/test/query/test_agent_telemetry.py test_telemetry_flow。同运行父子关系可核对，开启和关闭的结论、原片和调用相同。

- [x] 1.3 TASK-092 [SC-124 / TEST-124] 独立导出。Invoke-AgentCheck knowledge/test/query/test_agent_telemetry.py test_telemetry_export。独立 Provider 只导出安全字段，无后端依赖，异常不外传。

- [x] 1.4 TASK-093 [SC-125 / TEST-125] 开发集冻结。Invoke-AgentCheck knowledge/test/query/test_agent_benchmark.py test_benchmark_freeze。去重口径透明，原始样本不变，开发集不能冒充保留集。

- [x] 1.5 TASK-094 [SC-126 / TEST-126] 逐题配对。Invoke-AgentCheck knowledge/test/query/test_agent_benchmark.py test_benchmark_pairs。逐题保留分组、动作、出处、调用、补查和延迟，失败不得剔除。

- [x] 1.6 TASK-095 [SC-127 / TEST-127] ID 评测。Invoke-AgentCheck knowledge/test/query/test_agent_id_metrics.py test_agent_id_metrics。无损字符串，固定分母和空值分列，真实 RAGAS ID 评分与语义验证分开。

- [x] 1.7 TASK-096 [SC-128 / TEST-128] 本地系统负载。Invoke-AgentCheck knowledge/test/query/test_agent_load.py test_agent_load。同一负载下统计终态、进度、正文分位、吞吐、调用和失败量。

- [x] 1.8 TASK-097 [SC-129 / TEST-129] 质量判据。Invoke-AgentCheck knowledge/test/query/test_quality_gates.py test_quality_gate。不漏失败，按硬条件拒绝，真实证据缺失时不得放量。

- [x] 1.9 TASK-098 [SC-130 / TEST-130] 综合复核。Invoke-AgentCheck knowledge/test/query/test_quality_gates.py test_quality_combined。分组复验和限制可追溯，默认入口兼容，未验证指标保持缺失。

## 2. 验收

- [x] 2.1 TASK-099 [SC-122 / TEST-122 至 SC-130 / TEST-130] 复核全量、故障矩阵、页面、链接、编号、Git 范围和严格校验。更新阶段验收、交接与导航，受托验收后同步并逐条核对。

补充 TASK-096 范围与回退见[启动单 v1.1](../../../../docs/reviews/phase-7-start.md)。检查 base.py、retrieval/executor.py、agent/tools.py 的容量边界与取消，仍按 TEST-128 执行。

## 3. 受托退回后补充检查，先于 TASK-099

- [x] 3.1 TASK-100 [SC-131 / TEST-131] 适用反证保护。Invoke-AgentCheck knowledge/test/query/test_grading.py test_grade_dissent。可疑异议不得被忽略后给出确定结论或写入，不把未经核验的片段当引文。仍按适用范围排除确实无关的材料。

- [x] 3.2 TASK-101 [SC-132 / TEST-132] 意图、条件和显示字段。Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_decision_service_constraints。不得因降级或错配条件发布单项确定答案。伪造的显示字段不能成为可见引文，已知不一致时派发为零。

- [x] 3.3 TASK-102 [SC-133 / TEST-133] 多轮页面的版本保护。Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_memory_preview_generation。页面能恢复有效目标，旧代次不得向新会话发起查询、覆盖记忆或读取新答案。默认入口及原调用者保持兼容。

- [x] 3.4 TASK-103 [SC-134 / TEST-134] 中断中的运行重连。Invoke-AgentCheck knowledge/test/query/test_recovery_preview.py test_recovery_page_running。页面提供受控恢复操作。原租约有效时不得抢占，冲突时重读快照。过期后可完成且工具和副作用不重复。

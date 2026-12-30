# Phase 7.31 · 离线组合验收完整性

[本次委托](delegation-2026-12-27.md) · [启动](phase-7.31-start.md) · [命令与环境](../engineering/agent-checks.md) · [入口](../../knowledge/test/query/agent_acceptance.py)

## SPEC-074 复验

在隔离解释器中执行 python -B -m pytest -q -p no:cacheprovider，选择 knowledge/test/query 下的对应文件。

- TASK-241，SC-244 / TEST-244。[身份测试](../../knowledge/test/query/test_collection_identity.py)最初 10 失败、7 通过。恢复 D1 参数按收集时的完整路径及“不可行”的两种表示比较，复测 17 通过，与原 SC-130 联合 28 通过。省略路径、换预期值、添加后缀和两种编码重复上报均拒绝。
- TASK-242，SC-245 / TEST-245。[执行测试](../../knowledge/test/query/test_collection_execution.py)首次 13 失败、4 通过。核对发现、选择与逐项执行三份清单后 17 通过。追加子目录、后缀式测试文件名和目录外用例后 2 失败、18 通过。修正附加项范围后，保留全部必测项的严格匹配。两组新测试与原 test_combined_checks 联合 48 通过。模拟 pytest.main 同时验证入口非零退出与汇总字段。
- TASK-243。另用真实 pytest 9.0.3 选择七组 43 项，加上 test_collection_identity_alias_duplicate。一次性插件在额外项的 pytest_runtest_protocol 返回 True，不发执行报告。pytest 显示 43 通过、2 条警告、15.25 秒，退出码为零。发现 44、选择 44、收到执行报告 43，七组计数完整，Session.summary 仍将 passed 判为 false。该探针只调用收集器和汇总，未替换正式全量运行的任何钩子。

|运行位置|基础组合|SQLite 与观测扩展|
|---|---|---|
|开发树|5124 通过，126.28 秒|426 通过，45.83 秒|
|固定基线独立重放，树 16b15f731b372fa065e80773ddb25da444899cc7|5124 通过，123.15 秒|426 通过，46.96 秒|

四次零跳过，每次两条既有依赖弃用警告，涉及 langchain-community 和 Starlette 使用的 AnyIO 别名。两组有重叠。两次 LOCAL_CHECKS 均通过，计数 2、32、1、2、3、2、1。release=false，holdout 和 semantic 均为 null。补齐工程说明中扩展命令漏列的三个文件，与实际运行对齐。

## 验收决定

2026-12-27，Codex 受托通过本机验收工具范围。原有断言、题集、业务代码与生产门槛保持不变。没有运行模型评测。未被发现且不在 43 项中的已删除用例无法由本次清单识别。组合 JSON 不含用例名，pytest 的独立诊断输出不保证脱敏。Phase 4 原独立页继续待验。

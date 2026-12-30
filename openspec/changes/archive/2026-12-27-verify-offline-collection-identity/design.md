# 离线验收的用例身份与执行完整性

## Context

SC-130 的离线汇总在缺少查询目录前缀时仍能命中全部分组，恢复测试只比对 d1 前缀，模拟错误预期值也被计入通过。现有统计只看到上报过的节点，不能发现已收集却完全没有执行记录的附加测试。

## Goals / Non-Goals

基线为 7.30 的 5087 项和扩展 426 项。仅离线检查入口及新增测试、工程文档。固定原七组 43 个关键检查，保留原有测试、pytest 范围和真实质量待验证标记。无业务、检索、模型、依赖、页面或者默认入口变化。纯验证机制不作模型评测。撤销此次入口增量可回到原判据，需人工复核实际用例。

## Decisions

按完整查询测试路径及预期参数精确确认七组关键检查，并在组合入口核对本次收集、筛除与执行的用例。任一缺漏、重复、失败或跳过均阻止本机通过。生产准入继续关闭，未评测指标继续为空。

### TASK-241 精确确认必测项

knowledge/test/query/agent_acceptance.py、knowledge/test/query/test_collection_identity.py。只接受完整仓库路径和正确参数，两种合法编码等价，重复算失败。七组数量与原输出字段保持不变。

### TASK-242 对照本次收集和运行

knowledge/test/query/agent_acceptance.py、knowledge/test/query/test_collection_execution.py、docs/engineering/agent-checks.md。生产组合检查入口要求收到本次收集清单。收集和执行逐项一致，保留对独立报告流的原有单测支持。失败有非零退出码，报告不输出样例内容。

## Risks / Trade-offs

仅认可实际 pytest --collect-only 输出和同一标签的未转义表示。禁止使用任意前缀或后缀，输出不包含传入节点名。

同时用 pytest 钩子和组合入口测试分支。只核对本次实际发现的节点，不宣称可以发现已从磁盘删除且非必测的文件。命令仍仅运行查询套件。

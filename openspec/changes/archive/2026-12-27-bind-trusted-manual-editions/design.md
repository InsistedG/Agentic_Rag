# 单轮服务的可信手册版本绑定

## Context

7.28 在未指定版本时已排除另版原片。现有 grade 支持版本映射，单轮宿主、排序和来源核验尚不能统一使用。只有带版手册的商品会缺证。PRD-001 要求 B1 核实适用版本。

## Goals / Non-Goals

基线为 7.28 的 4996 项和扩展 426 项。仅单轮 Agent 服务端 Python 装配增加可选参数，绑定的是手册发布版本，不能替代用户对设备硬件版本的确认。不开放任意版本输入，不选择最新版，不读取生产数据，不切换默认入口或默认演示目录，不改多轮记忆与持久化格式。撤销参数并重建隔离服务即返回 7.28 默认语义。

## Decisions

只允许可信单轮服务在构造时按目录型号绑定手册版本，运行内冻结。截断、评分、补查和引用反查须使用同一版本与快照。缺少所需版本不能改用其他资料。保持未配置行为，禁止客户端、规划器或手册自行切换版本。

### TASK-237 服务端配置与隔离

knowledge/services/agent_query_service.py、knowledge/processor/query_process/agent/tools.py、knowledge/test/query/test_manual_binding.py。只收 None 或原生字典。键严格匹配目录，值为 1 至 128 位 ASCII 字母数字及 _ . : - ，无空白。非法配置提前拒绝，不回显。每次运行使用与外部可变输入隔离的只读副本，旧配置仍可用。

### TASK-238 逐任务核验与来源

knowledge/processor/query_process/agent/{graph,controller,service,origins}.py、knowledge/test/query/test_manual_binding_flow.py。仅符合当前型号绑定、快照和归属的命中进入排名与评分。补查不能改变版本。可选来源反查使用相同映射，未绑定的设备仍只采信无版本资料。

### TASK-239 宿主版本对照

knowledge/test/query/test_manual_binding_delivery.py、docs/evaluations/phase-7.29-comparison.md、docs/engineering/agent-checks.md。A1 精确取回各自绑定版，默认只取无版本。缺所需版时缺证，不错引、不泄露内部标签。客户端传入其他版本不得改变结论。页面和默认入口契约不变。

## Risks / Trade-offs

使用可选关键字 manual_versions，不改 HTTP、Intent、计划或目录的公开字段。不在原有目录、任务和日志中持久化。每轮只传入服务端指定的只读版本映射。

只传入服务端冻结的映射。默认仍排除非空版本。当前版的反证和完整性冲突不被忽略，未授权版本不能用来支持、反驳或显示来源。

固定单槽 A1 查询，A1 手册三条依次为无版本、edition-1、edition-2。分别绑定两个版本、一个不存在的版本、默认无绑定、绑定版只存在于异快照共 5 组。两种模式各 5/5，保留开关与引用。补两品局部证据或并发隔离。对照 7.28 的未绑定行为，预先说明无版本选项，仅验证合成覆盖，不宣称线上提升。

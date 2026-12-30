# Phase 7.19 · 按应用实例接入单轮 Agent 查询

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-wire-agent-query-host/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-wire-agent-query-host/design.md) · [增量](../../openspec/changes/archive/2026-12-27-wire-agent-query-host/specs/agent-query-host/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-wire-agent-query-host/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。正式同步和 SSE 共用模块级 query_app。候选仅在独立演示中通过替换全局变量运行，无法安全地让多个应用选择各自的图。任务队列只按 task_id 认领，同一主体在另一个实例有可能拿走已验证的终态。

允许服务端在构造 FastAPI 查询应用时显式选择候选运行器。将受信的商品目录与资料快照、每轮工具权限、动态计划和核验后交付串起来，默认入口和客户端契约保持原样。不默认切流，不放开外部资源，不改生产部署与现有预览宿主，不从请求选择工具、计划、模型、快照或应用。候选仅单轮查询，不写入历史与记忆，不改变共用身份、历史和删除接口。

依据 ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-007、ADR-010、ADR-012。create_query_app 增加仅关键字的 query_runner。默认 None 保留运行时原图，显式实例独享队列所有者。构造 AgentQueryService 时绑定只读 B1Catalog、Registry 的配置副本、可信快照及服务端规划客户端。目录给出可查接口的型号和已知接线顺序，原问须完整匹配，未知和混合条件不检索。每轮经会话登记重新构造 ToolRun 与 DecisionService，复核入口权限、原问、时限，安全进度不含草稿，终态须经过原有规则和会话保护。候选失败不调用旧图。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-196|SPEC-064 / SC-209|TEST-209|knowledge/api/query_router.py、knowledge/utils/sse_util.py、test/query/test_query_runner_scope.py|test_query_runner_scope。按构造时的实例派发，不经请求改写。其他实例不能订阅或消耗原队列，旧图原调用方式兼容，失败不回落|
|TASK-197|SPEC-064 / SC-210|TEST-210|processor/query_process/agent/catalog.py、test/query/test_agent_catalog.py|test_agent_catalog。严格按目录、原问及角色生成可校验的目标，不填入默认值。拒绝拆分、跨角色、未知型号及附加条件，澄清不带回任意输入|
|TASK-198|SPEC-064 / SC-211|TEST-211|knowledge/services/agent_query_service.py、test/query/test_agent_query_service.py|test_agent_query_service。按服务端登记重新授权，执行独立工具预算与截止时间，核对意图与原问，不泄漏内部状态，无历史副作用|
|TASK-199|SPEC-064 / SC-212|TEST-212|knowledge/services/agent_query_service.py、docs/engineering/agent-checks.md、test/query/test_agent_query_host.py|test_agent_query_host。经过真实 DecisionService、图、检索执行器和终态核验，断言调用、无未核正文、无额外写入、无网页调用，默认实例仍独立|

TASK-200。定向失败与复验，混合应用隔离测试，指定客户端层合成替身并阻止外部请求。全量、插件和冻结配对复核，页面和独立服务无需切换。

按迁移路线在可注入的应用工厂做增量，回退时不传 query_runner。进程级客户端、会话和历史仍共享，不能作为多租户部署隔离。调用真实模型和数据库前须另行验证凭据、模型目的地、目录与快照的一致性。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 33/33。编号承接 SPEC-063、SC/TEST-208、TASK-195。新增范围另行复核。

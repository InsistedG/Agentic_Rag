# Phase 3 验收单 · 影子路由、结构化计划与动态检索

**受托本地验收通过。** 以[启动单](phase-3-start.md)及[本次委托](delegation-2026-12-27.md)为准。PRD-001，ADR-001、ADR-002、ADR-003、ADR-004、ADR-005、ADR-006、ADR-012。执行者与受托复审者为 Codex。按[计划](../plans/2026-12-27-introduce-agent-planning.md)中同任务的选择器及[离线命令](../engineering/agent-checks.md)复现。记录中的业务 RED 为退出 1，GREEN 为原样重跑退出 0。收集和环境错误不计。保留现有断言，重构以相关组和全量回归核对。

## 逐项证据

|任务|规格|场景与测试|选择器|观察、修正和回归|
|---|---|---|---|---|
|TASK-040|SPEC-026|SC-076 / TEST-076|test_route_baseline|纯特征 1 passed。原条件边基于模拟已解析输入走直出 13、检索 19，不代表模型实测。|
|TASK-041|SPEC-026|SC-077 / TEST-077|test_route_rules|原有二分条件映射的最小接口漏追问且将问候误作缺项，11 failed / 3 passed。按失败、未决对象、纯问候排序后 14 passed。|
|TASK-042|SPEC-026|SC-078 / TEST-078|test_route_hybrid|Fast 未分流、建议未送达，15 failed / 25 passed。增加明确单项规则与受限模型建议后 40 passed。32 项对角线为 5、7、8、11 和失败 1，非真实 LLM 效果。|
|TASK-043|SPEC-027|SC-079 / TEST-079|test_plan_contract|版本、超额、未覆盖目标未拒绝等 13 failed / 12 passed。增加服务端目标与参数交叉校验和 Fast 计划后 25 passed。|
|TASK-044|SPEC-027|SC-080 / TEST-080|test_plan_dag|无拓扑时漏拒绝、先派后继和别名污染，11 failed。加入 TopologicalSorter、前置状态复核和有序幂等合并后 11 passed。|
|TASK-045|SPEC-027|SC-081 / TEST-081|test_plan_model|首次 pytest 参数名过长导致 Windows 临时环境错误，缩短显示名后 11 个有效 RED。动态计划、结束原因、重复键、异常归一和前后检查后 11 passed。|
|TASK-046|SPEC-028|SC-082 / TEST-082|test_tool_grant|直接复用原执行器丢失 run、task、round 且配额独立，11 failed。限定单渠道授权、共享撤销和原子预留，真实适配器回归 11 passed。|
|TASK-047|SPEC-028|SC-083 / TEST-083|test_graph_dispatch|仅拟计划时真实派发为 0，7 failed。LangGraph Send 并行、波次归并、现有融合与重排接入后 7 passed。实测最大同时进场 1/2/4，菱形反序一致。|
|TASK-048|SPEC-028|SC-084 / TEST-084|test_graph_guard|17 failed，已知撤销仍可能先规划，重排中止后会继续下一项。入口和节点前后检查、提前出口、单次运行、规划器拒绝同目标同工具重复后 17 passed。额外触及 TASK-043 的 planning.py 以集中准入规则。|
|TASK-049|SPEC-029|SC-085 / TEST-085|test_shadow|原体验页不区分路径且写历史，11 failed。新增影子页面与虚构资料，11 passed。双模式只返回任务和路径，无增量、无历史副作用。|

## TASK-050 · 复核及退回复验

2026-12-27，Codex 按委托执行独立验收步骤，使用 [离线环境](../engineering/agent-checks.md) 的 Invoke-AgentCheck。首轮因 Windows 临时目录访问受限，pytest 收尾错误，未计为业务证据。原命令在可访问的隔离目录重跑 527 passed。真实页面发现阶段列表为空，另核对单项限定条件与同步客户端时限。按原 SPEC-026、028、029 退回 TASK-042、048、049。

|复现|RED|修改与 GREEN|
|---|---|---|
|test_shadow_progress，SC-085 / TEST-085|8 个 HTTP 终态均为空列表|agent_preview.py 只投影路径判断及已执行任务序号，原样 8 通过|
|test_route_hybrid_condition，SC-078 / TEST-078|自带并用条件仍走 fast|routing.py 读取单项目标条件，1 通过|
|test_graph_guard_deadline，SC-084 / TEST-084|外部配置 90 秒时超过 25 秒，计划与两次重排均未传截止|tools.py 收紧上限，graph.py 将模型与重排交给共用的 bounded_call，2 通过|

同一筛选条件 `Invoke-AgentCheck knowledge/test/query 'test_shadow_progress or test_graph_guard_deadline or test_route_hybrid_condition'`，11 failed → 11 passed。只在既定文件内整理，没有放宽断言。全量 538 passed，0 failed、0 skipped，18.95 秒。含此前 379 项及本阶段 159 项，既有 langchain-community 弃用警告 1 条。检索固定图对照仍含 25 对。Python 3.12.8，聚合 67 个变化的 knowledge 文件（按相对路径排序，对路径、空字节和原始字节 SHA-256 拼接再次 SHA-256）为 0866c025bb0de49f82ce7af4b15aae8ce2fa48780ea5562d9f575e9ba17594bd。文件清单按启动表去重，新增 6 个 agent 模块、1 份合成标注、7 个测试及模拟宿主文件，修改 retrieval/executor.py。不含历史既有改动的再次提交。

## 隔离对照和页面

[合成路径集](../../knowledge/evaluation/data/agent_routes.json) SHA-256 154b705eb4de45239cdcedfc55674650a0ebbbaa008b2980fa6608435f81af0e。相同已解析输入和固定建议，不接真实解析器与模型。32/32 有效。旧二分条件 13 次已有回复，19 次进入检索。新版下表每行是标签，列是实际分流。

|期望|Direct|Clarify|Fast|Agentic|Failed|
|---|---:|---:|---:|---:|---:|
|非商品|5|0|0|0|0|
|缺项|0|7|0|0|0|
|单品|0|0|8|0|0|
|复杂|0|0|0|11|0|
|故障|0|0|0|0|1|

浏览器先在 18783 复现，修正后于北京时间 02:08 在[独立影子页](http://127.0.0.1:18763/front/chat.html)重测。过期会话先提示新建。流式单品 1 次检索，双屏 4 次，展开为路径判断及 4 个检索阶段。缺少扩展坞时只追问该型号。同步非法计划零检索，继续问候正常。刷新无历史，控制台无错误。独立进程最长 24 小时。另以 TestClient 双模式复核，退出补丁后原图对象未变。

## 受托验收决定

2026-12-27，依据本次委托，Codex 技术及页面验收通过，限定本地影子路径。非用户亲测、非独立标注。原图、外部 I/O 和历史没有切换。模型质量、真实召回、费用、生产时延仍待验证。慢同步调用到期拒收，实际结束前保留工作池槽位。关闭独立宿主即可回退，禁止在同一请求内重试原图。按已核对的规格执行归档。

正式规格 [agent-planning](../../openspec/specs/agent-planning/spec.md) 同步完成。与[归档增量](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/specs/agent-planning/spec.md)逐字核对需求和场景正文。见[任务单](../../openspec/changes/archive/2026-12-27-introduce-agent-planning/tasks.md)。

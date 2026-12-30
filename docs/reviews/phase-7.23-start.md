# Phase 7.23 · 在应用工厂中接入设备核验工作台

[委托](delegation-2026-12-27.md) · [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-mount-agent-workbench/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-mount-agent-workbench/design.md) · [增量](../../openspec/changes/archive/2026-12-27-mount-agent-workbench/specs/agent-workbench/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-mount-agent-workbench/tasks.md)

2026-12-27，codex/agentic-rag 5962915 既有工作树，保留原有差异。Phase 7.19 的单轮 AgentQueryService 只在 HTTP 测试中装配。用户需要能选取目录内合法组合，走到真实的查询入口并看到结论、缺项和逐条原片，且不能将单轮内容混入旧会话历史。

ADR-001、ADR-003、ADR-005、ADR-010、ADR-011、ADR-012 已接受。由服务端显式装配单轮设备核验工作台，按可公开的受信目录提供比较及双屏表单，使用同一查询宿主、应用归属与核验后交付协议。保留默认原站，隔离体验标明合成数据。

只提供显式应用工厂、静态单轮页面和合成预览，采用本机离线环境与 Node、TestClient、内置浏览器。当前基础 4323 项、扩展插件 426 项。无依赖、检索、排序、模型或存储迁移，不切换默认应用，不放开生产。回退关闭独立实例并移除本阶段工厂和页面差异。

|任务|规格和验证|实现与验证文件|通过条件|
|---|---|---|---|
|TASK-214|SPEC-068 / SC-223 / TEST-223|knowledge/api/{app,query_router}.py、knowledge/services/agent_query_service.py、knowledge/test/query/test_workbench_app.py|默认入口和现有查询工厂兼容。单轮工厂仅注册聊天页、query 和 stream，页面在服务端只嵌入显式批准的目录及模拟标记，禁用第三方资源和缓存，不提供历史、导入、其他文件和 API 文档。|
|TASK-215|SPEC-068 / SC-224 / TEST-224|knowledge/api/agent_workbench.html、knowledge/test/query/test_workbench_form.py|按目录绑定角色，不推断额外设备与参数。提供可编辑的问题预览，明确点击才发送。只在本页内存保留会话号，不读写浏览器存储，不继承上个问题条件。|
|TASK-216|SPEC-068 / SC-225 / TEST-225|knowledge/api/agent_workbench.html、knowledge/test/query/test_workbench_delivery.py|仅展示受控进度，终态前无答案。核验后原片编号按字符串逐字展示。错误和未核验正文不可见，按钮可继续使用，旧回调不可覆盖后续结果。|
|TASK-217|SPEC-068 / SC-226 / TEST-226|knowledge/test/query/workbench_preview.py、knowledge/test/query/test_workbench_preview.py、docs/engineering/agent-checks.md|通过真实 AgentQueryService、目录解析、LangGraph 及执行器验证单品、比较、可行、否决、冲突、缺项、重新规划与中断。无旧图重投或问答存储。|

TASK-218。按[离线检查](../engineering/agent-checks.md)逐组先观察预期失败，再原样复跑并检查既有回归。独立 SQLite 与观测插件组不得跳过。按同一数据和原有门槛复核，不修改样本、断言或发布开关。

仅受信部署方可将可公开目录装配成独立同源站点。必须绑定宿主目录且无隐式开启，旧服务继续沿用原注册方式。

只提供 B1 已支持的语法。目录接法可供查询不等于设备可兼容，控件与问句需要一致。

不执行答案中的标记和链接，不自动重试。保留独立原片的文字与结论，避免由 UI 推算额外支持条件。

隔离演示仅用专属本机端口和随机签名，不接真实服务。该工作台与 Phase 4 独立页的任务、地址、模板、宿主分开验收。

## 受托启动

2026-12-27，Codex 依据本次用户委托批准上述本地范围。材料 4/4，任务 0/5，OpenSpec 严格检查 37/37。沿用现有架构与发布限制，其他阶段独立审查。

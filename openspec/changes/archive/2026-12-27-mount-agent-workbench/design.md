# 在应用工厂中接入设备核验工作台

## Context

Phase 7.19 的单轮 AgentQueryService 只在 HTTP 测试中装配。用户需要能选取目录内合法组合，走到真实的查询入口并看到结论、缺项和逐条原片，且不能将单轮内容混入旧会话历史。

## Goals / Non-Goals

只提供显式应用工厂、静态单轮页面和合成预览，采用本机离线环境与 Node、TestClient、内置浏览器。当前基础 4323 项、扩展插件 426 项。无依赖、检索、排序、模型或存储迁移，不切换默认应用，不放开生产。回退关闭独立实例并移除本阶段工厂和页面差异。

## Decisions

由服务端显式装配单轮设备核验工作台，按可公开的受信目录提供比较及双屏表单，使用同一查询宿主、应用归属与核验后交付协议。保留默认原站，隔离体验标明合成数据。

### TASK-214 单轮应用边界

knowledge/api/{app,query_router}.py、knowledge/services/agent_query_service.py、knowledge/test/query/test_workbench_app.py。默认入口和现有查询工厂兼容。单轮工厂仅注册聊天页、query 和 stream，页面在服务端只嵌入显式批准的目录及模拟标记，禁用第三方资源和缓存，不提供历史、导入、其他文件和 API 文档。

### TASK-215 表单生成完整单轮问题

knowledge/api/agent_workbench.html、knowledge/test/query/test_workbench_form.py。按目录绑定角色，不推断额外设备与参数。提供可编辑的问题预览，明确点击才发送。只在本页内存保留会话号，不读写浏览器存储，不继承上个问题条件。

### TASK-216 进度与原片交付

knowledge/api/agent_workbench.html、knowledge/test/query/test_workbench_delivery.py。仅展示受控进度，终态前无答案。核验后原片编号按字符串逐字展示。错误和未核验正文不可见，按钮可继续使用，旧回调不可覆盖后续结果。

### TASK-217 真实入口联测

knowledge/test/query/workbench_preview.py、knowledge/test/query/test_workbench_preview.py、docs/engineering/agent-checks.md。通过真实 AgentQueryService、目录解析、LangGraph 及执行器验证单品、比较、可行、否决、冲突、缺项、重新规划与中断。无旧图重投或问答存储。

## Risks / Trade-offs

仅受信部署方可将可公开目录装配成独立同源站点。必须绑定宿主目录且无隐式开启，旧服务继续沿用原注册方式。

只提供 B1 已支持的语法。目录接法可供查询不等于设备可兼容，控件与问句需要一致。

不执行答案中的标记和链接，不自动重试。保留独立原片的文字与结论，避免由 UI 推算额外支持条件。

隔离演示仅用专属本机端口和随机签名，不接真实服务。该工作台与 Phase 4 独立页的任务、地址、模板、宿主分开验收。

## 组装约定

知识库主应用模块提供 create_agent_app(*, service, public_catalog, simulated=False)。要求显式传入与 service.catalog 相同的 B1Catalog，模拟标记只接受布尔值。单轮实例将 agent_workbench.html 中唯一的 __WORKBENCH_DATA__ 占位符替换为 JSON 对象，键为 interfaces、layouts、simulated，客户端从 id 为 catalog 的 application/json 元素读取。原 app、create_query_app(query_runner=...) 及 Phase 7.19 原有契约保持。样例宿主 create_preview(patch, origin) 只接受 http://127.0.0.1:18767。

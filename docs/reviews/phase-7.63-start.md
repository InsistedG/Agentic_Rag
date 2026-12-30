# Phase 7.63 · 让用户在独立页面实际操作本机语言模型、Milvus Lite 与 BGE 的联合核验

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-serve-local-planning-workbench/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-serve-local-planning-workbench/design.md) · [增量](../../openspec/changes/archive/2026-12-27-serve-local-planning-workbench/specs/local-planning-workbench/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-serve-local-planning-workbench/tasks.md)

PRD-001 B1、ADR-004、005、009、010、012，SPEC-103，SC/TEST-334 至 337，TASK-359 至 363。

以 7.62 独立核验分支为父，限本阶段文件，空库验证后可新增 codex/agentic-rag-qwen-workbench-verified 本地分支。启动器所需本机路径只留在忽略目录，禁止提交外部模型、凭据或临时库，不推送。

只在 127.0.0.1:18771 服务冻结五题，服务端强制限定。原页面、默认入口、API、检索配置、数据归属与生产准入不变。保留旧工作台，独立 Cookie、临时目录和启动锁。使用已有本机解释器与已核对的模型、插件，服务仅在用户本机运行 8 小时。公开合成样例，不持久化查询、不出网、不读业务配置。

先预编码并安装离线钩子，再验证 Qwen、模型预热、临时库和五题受限规划。任何一项失败均不监听。冻结输入为 cases() 五条原问，页面只允许选题。原目录内其他问题也不得启用 Fast Path，不在范围的请求不进入规划或检索。所有交付仍经真实图、限定工具、受控检索、重排、证据和原发布规则。单在途，不用 SamplePlanner 兜底。浏览器展示真实和模拟边界，原始模型输出不公开。页面复用工作台交付代码，启动器检查进程和页面归属。技术验收含合成故障、真实本机进程同步和 SSE 各五题、逐题答案及引文与 7.62 对齐，另用浏览器走查。停用独立服务即回退。

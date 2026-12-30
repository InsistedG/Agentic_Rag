# Phase 7.87 · 把目录多轮服务接到隔离的进程内 HTTP 和 SSE 请求，按应用、设备版本和当前授权交付核验后的回答

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-deliver-isolated-catalog-conversations/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-deliver-isolated-catalog-conversations/design.md) · [增量](../../openspec/changes/archive/2026-12-27-deliver-isolated-catalog-conversations/specs/isolated-catalog-conversations/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-deliver-isolated-catalog-conversations/tasks.md)

PRD-001 B1，ADR-008、010、011、012，SPEC-127，SC/TEST-409 至 412，TASK-458 至 462。

以上版 7.86 为父，仅新增本机 codex/agentic-rag-session-http-verified。两侧组合验收、插件、OpenSpec、八题两种传输均须通过。无新增依赖。

只新增显式构造的本机候选 FastAPI 工厂，用 TestClient 运行合成样例。沿用工作台签名身份、实例会话、任务登记、队列与引用投影。接口仅含查询、当前设备和单次事件流。无历史、导入、默认挂载、持久化、真实用户、外部模型、页面部署或端口监听。既有 API、独立同步服务、模拟预览和所有页面不得改变默认契约。

每应用新建独享会话服务和本地授权表，固定独立 Cookie，服务端绑定任务 owner。复用已登记的工具执行与单一终态，在队列上记录本次版本和短期目标截止时间。续问必须提交前次展示的代次和设备版本。授权或版本失效、未能取得版本、记忆异常等不能在晚订阅时发布先前回答。应用内只替换本次路由使用的流函数，不改全局对象。进度仍限安全标签，引用投影同时要求服务端开关和显式请求。随应用退出关闭，不开放实际监听。复核旧应用间隔离，回退到 7.86。

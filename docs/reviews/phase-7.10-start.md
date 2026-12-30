# Phase 7.10 · 结构化模型的单次请求与剩余时限

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-bound-structured-model-dispatch/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-bound-structured-model-dispatch/design.md) · [增量](../../openspec/changes/archive/2026-12-27-bound-structured-model-dispatch/specs/structured-model-dispatch/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-bound-structured-model-dispatch/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。在本机 SDK 内存传输层复现，给规划或写作只预留一次预算，顺序返回 429、429、200 时仍观察到三次 POST，并得到成功答案。首次 503 即撤销也不能阻止 SDK 自动重试。首轮计划 Schema 未表明仅接受版本 1。

让按运行作用域注入的同步 ChatOpenAI 结构化请求使用剩余时限并禁用 SDK 隐式重试，拒绝无效调用配置，保持共享客户端不变，让初始计划约束与准入校验一致。不改默认查询或导入客户端、不引入在线连接、不配置密钥、不承诺终止已发往远端的请求，不添加真实模型或收费。不扩展至异步、第三方自定义执行器或任意服务商。

依据 ADR-003、ADR-004、ADR-005、ADR-007、ADR-009、ADR-010、ADR-012。在 ScopedModel 绑定本轮时钟与运行检查。先预留，再按剩余时限复制受支持的同步 ChatOpenAI 及其 SDK 根客户端，将 max_retries 设为 0，调用前后检查中止，原外层工作池总截止仍有效。只允许单条非流式最终回复。首轮规划明确版本、覆盖和去重，不放宽运行期验证。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-151|SPEC-055 / SC-173|TEST-173|processor/query_process/agent/model.py、processor/query_process/agent/graph.py、test/query/test_sdk_dispatch.py|test_sdk_dispatch。单次预留至多一次 SDK 请求尝试，失败无隐式重试，合法 D2 和 A1 输出与原片正确，共享客户端保持原样|
|TASK-152|SPEC-055 / SC-174|TEST-174|processor/query_process/agent/model.py、processor/query_process/agent/graph.py、test/query/test_sdk_scope.py|test_sdk_scope。每次在工作线程计算有限剩余时限，保留更短超时，过期或撤权后不继续派发，错误配置保守拒绝，旧离线替身兼容|
|TASK-153|SPEC-055 / SC-175|TEST-175|processor/query_process/agent/planning.py、test/query/test_planner_protocol.py|test_planner_protocol。初始 Schema 和指令表达版本 1 与任务界限，目标全覆盖、任务键唯一、同目标同工具禁止重复，严格拒绝布尔版号和坏图，保持原数据字段|

TASK-154。逐组 TDD，记录 SDK 实际尝试数、错误和权限边界。回放基础、插件、三档业务及记忆，明确提示词变化与未验证的模型效果。检查启动器、Git、规格和归档。

本阶段用本机已安装的 openai、langchain-openai 和 httpx 的内存传输构造实际请求。超时设置为各阶段 I/O 上限，外层执行总时限另行控制。测试只涉及合成消息，不能推及真实网络与提供商行为。回退时保留旧工具路径和全部权限检查，停用受影响的结构化模型注入。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 4 项，开始时任务 0/4，材料 4/4，严格校验 24/24。编号承接 SPEC-054、SC/TEST-172、TASK-150。新增范围另行复核。

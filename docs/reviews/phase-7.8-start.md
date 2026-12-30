# Phase 7.8 · 候选模型拒绝信号、派发与写作窗口

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-validate-candidate-model-replies/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-validate-candidate-model-replies/design.md) · [增量](../../openspec/changes/archive/2026-12-27-validate-candidate-model-replies/specs/candidate-model-replies/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-validate-candidate-model-replies/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。本机 LangChain 用内存合成 ChatCompletion 复现。正文合法且 finish_reason 为 stop，但另带拒绝信号时，D2 的规划、分级或核验仍会给出可行并取得成功记忆资格。HyDE 和图谱也会继续查。预算预留期间撤销仍会派发。A1 的七条重复支持证据在 4500 字节窗口下会挤掉写作请求，手动缩至一条则可完成。

在候选路径拒收矛盾或未完成的模型响应，预留后重新检查派发资格，为写作模型按实际消息开销保护可容纳的关键证据。不接外部服务、不改默认查询图、评分规则、总预算或模型版本，不改变 HTTP 协议和记忆归属。只验收本机合成行为。

依据 ADR-003、ADR-004、ADR-005、ADR-007、ADR-009、ADR-010。统一校验纯文本终态，识别 LangChain AIMessage、分片、拒绝、无效工具、工具请求、非完成状态及异常元数据。受控工具只兼容没有结束元数据的旧轻量替身。结构化调用在预算预留后复核，预留不退还。写作请求共享指令、Schema 和序列化，扣除非证据字节再按优先级放入原片，仍按最终消息原子预留。按 UTF-8 字节估算，不声明真实 Token。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-139|SPEC-053 / SC-163|TEST-163|processor/query_process/agent/model.py、test/query/test_model_finality.py|test_model_finality。禁止带拒绝、工具动作、错误状态或未完成的消息控制决策。预留间失权后零实际调用，保留受控失败和预算|
|TASK-140|SPEC-053 / SC-164|TEST-164|processor/query_process/base.py、processor/query_process/retrieval/adapters.py、test/query/test_tool_finality.py|test_tool_finality。坏响应不再编码或检索，预算照扣。独立旧节点不变，候选工具沿用统一检查|
|TASK-141|SPEC-053 / SC-165|TEST-165|processor/query_process/agent/model.py、processor/query_process/agent/service.py、processor/query_process/agent/answer.py、processor/query_process/agent/context.py、test/query/test_writer_window.py|test_writer_window。按实际写作请求扣除固定开销，保留可放入的必要证据。受限不得挤掉独立反证或引用卸载片段，最终预留与核验不放宽|
|TASK-142|SPEC-053 / SC-166|TEST-166|processor/query_process/agent/service.py、test/query/test_model_decisions.py|test_model_decisions。冲突回包不能凭其正文取得肯定结论和写入资格。合法 D2 和 A1 仍准确，异常文本不外泄|

TASK-143。独立运行四组选择器、基础与插件回归及冻结配对，复核实际客户端派发数、预算和合成消息路径。确认预览可用，结构检查通过。

保护旧图和所有现有断言。真实提供商、费用和流式分片聚合不在本次范围。回退时仅移除本阶段差异，禁用未达标的候选模型路径，保留默认入口。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 22/22。编号承接 SPEC-052、SC/TEST-162、TASK-138。新增范围另行复核。

## TASK-140 文件补审

同一候选 ToolRun 也可单独用于影子检索，尚未装配共享模型预算。已核对 adapt 的 guarded 参数只为这些候选节点副本开启。受托通过以副本显式标志传递同一保护，不依赖对象字典或方法是否被替换。纳入裸 ToolRun 测试。旧节点不改变。

## TASK-141 窗口边界补审

首轮 10 项 RED。扣除固定开销后，在 3969 字节单次窗口中装不下一条关键证据，却派发两次空证据写作（累计 7326 字节）。单次与累计额度独立，后者未超默认总额，但任何草稿都无法通过已知的必要条件校验。受托批准在原 TASK-141 内加入确定性写作前预检，证据不足以证明原结论时跳过写作和修正，保留正式核验，不预先调用语义模型。核对 SC-165。

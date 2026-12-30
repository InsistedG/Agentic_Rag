# Phase 5 · 对话延续、纠错与受控遗忘 启动单

2026-12-27 · 独立工作树 codex/agentic-rag，5962915 加前序未提交差异。依据[用户委托](delegation-2026-12-27.md)由 Codex 代审。

[PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)，ADR-002、ADR-008、ADR-009、ADR-010、ADR-012。

[提案](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/design.md) · [增量规格](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/specs/layered-memory/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/tasks.md) · [计划](../plans/2026-12-27-introduce-layered-memory.md)

## 审批对象 v1.0

Phase 4 内部接口首轮复验 729 项通过，真实浏览器仍受策略限制，TASK-065 保留。后续复核中的引用与追问修正独立复跑。Phase 5 不依赖旧预览、不默认启用，组合验收需复验所有关联变更。

单轮判断无法把缺失型号与下一轮补充绑定。旧摘要和语义片段缺少可核对的逐字段撤回和授权版本，直接启用用户画像有跨会话风险。为 B1 提供限域的多轮记忆。保留当前配置、补充、更正和撤回。每轮重新检索商品事实，模型假设与旧答案永远不能替代原片。

- 复用 Session.guard() 校验身份和代次。Working 关在本轮，Session 按服务端作用域隔离，User 只允许另外签发的可信主体与同意版本。匿名页面不提供 User 写入。更正按最后确认的版本更新，同序重放只生效一次。
- 受控 Provider 采用标准库 SQLite，本机默认内存，测试可用唯一临时文件验证同一工作进程重开。只保存白名单结构、时间、来源和版本，收据只保存指纹。撤回先提交失效标志，再做可重试物理删除。清空会话使用原代次撤销流程。历史工具和 Mem0 OSS 均作隔离只读对照，不自动回填、混用或迁移。
- 按获准终态写入配置。追问只允许短时保留用户明确表达的未完成目标，无商品结论。显式更正优先撤销旧值，故障不回退旧配置。隔离体验沿用本机授权回环服务，允许在新会话输入合成数据，不提供真实登录或访问真实资料。

不改变旧查询路由、正式默认图和长期画像设置。不得调用付费服务、启用外部遥测、迁移、写入真实 MongoDB 或 Milvus、提交或发布。Mem0 版本与许可单列评估，依赖限临时目录。

## 顺序和验证

|任务|规格及场景|验证|文件路径|验收条件|
|---|---|---|---|---|
|TASK-066|SPEC-034 / SC-100|TEST-100|`knowledge/evaluation/data/memory_cases.json`、`knowledge/test/query/test_memory_baseline.py`|冻结独立脚本，现有单轮服务和旧摘要读取行为留证|
|TASK-067|SPEC-034 / SC-101|TEST-101|`knowledge/processor/query_process/memory/__init__.py`、`knowledge/processor/query_process/memory/contracts.py`、`knowledge/test/query/test_memory_scope.py`|读写前核验作用域，工作值随轮结束丢弃，匿名无 User 权限|
|TASK-068|SPEC-034 / SC-102|TEST-102|`knowledge/processor/query_process/memory/contracts.py`、`knowledge/test/query/test_memory_scope.py`|只接受有来源的结构化目标与终态，拒绝任意文本、商品能力及旧失败答案|
|TASK-069|SPEC-035 / SC-103|TEST-103|`knowledge/processor/query_process/memory/provider.py`、`knowledge/processor/query_process/memory/manager.py`、`knowledge/test/query/test_memory_provider.py`|单一确认记录，重放无重复副作用，所有者和版本可核对|
|TASK-070|SPEC-035 / SC-104|TEST-104|`knowledge/processor/query_process/memory/provider.py`、`knowledge/processor/query_process/memory/manager.py`、`knowledge/test/query/test_memory_provider.py`|过期版本不可覆盖新值，只认已提交收据，同版并发仅一项生效|
|TASK-071|SPEC-035 / SC-105|TEST-105|`knowledge/processor/query_process/memory/provider.py`、`knowledge/processor/query_process/memory/manager.py`、`knowledge/test/query/test_memory_provider.py`|逻辑撤回先完成，明确物理待办，重试仅清理旧版本|
|TASK-072|SPEC-035 / SC-106|TEST-106|`knowledge/processor/query_process/memory/manager.py`、`knowledge/processor/query_process/memory/provider.py`、`knowledge/test/query/test_memory_provider.py`|到期即停用，旧权限不可读写，回退时钟不复活已过期项|
|TASK-073|SPEC-036 / SC-107|TEST-107|`knowledge/processor/query_process/memory/shadow.py`、`knowledge/test/query/test_memory_shadow.py`、`docs/evaluations/phase-5-providers.md`|请求绑定服务端作用域，返回前逐条复核，异常隔离且无写调用|
|TASK-074|SPEC-036 / SC-108|TEST-108|`knowledge/processor/query_process/memory/dialog.py`、`knowledge/test/query/memory_samples.py`、`knowledge/test/query/test_memory_dialog.py`|只继承明确相关条件，重新检索并核验，故障和歧义不能沿用旧值|
|TASK-075|SPEC-036 / SC-109|TEST-109|`knowledge/processor/query_process/memory/dialog.py`、`knowledge/test/query/test_memory_dialog.py`|失效后不发布旧结果，正常单轮可降级，重复与不合格响应不写成功记忆|
|TASK-076|SPEC-037 / SC-110|TEST-110|`knowledge/test/query/memory_preview.py`、`knowledge/test/query/memory_lab.html`、`knowledge/test/query/test_memory_preview.py`|真实会话校验下连贯多轮，界面标注合成来源，匿名无跨会话记忆|
|TASK-077|SPEC-037 / SC-111|TEST-111|`knowledge/test/query/test_memory_baseline.py`、`docs/evaluations/phase-5-comparison.md`|报告有效轮次、纠错、污染、遗忘、写入和时延，真实与替身分列|

TASK-078 检查全量回归、页面、失败探针、链接、编号、Git 范围与 OpenSpec。更新任务、状态页、验收记录和文档索引。满足验收条件才同步正式规格，核对归档后正文。

## 判据和回退

以合成脚本逐轮对照，要求本阶段约定的会话追问、补全、更正、清空、过期和拒答逐条符合期望。越权读写、撤销后复活、重复写、商品事实来自记忆均为零。复核同主异会话与异主同会话、故障恢复、关闭入口、双模式和回归。真实浏览器、真实存储和 Mem0 的准入证据单列，缺项不能以替身代替。

关闭候选宿主回到旧入口。任一候选异常只关闭该来源，未确认清理不得宣称已清空。不将隔离脚本的结果用于启用真实用户记忆。

## 第一次审批

2026-12-27，Codex 受托核对前置与边界，批准 v1.0 本地隔离范围。OpenSpec 严格校验 12/12，规划材料 4/4，启动前 0/13。编号和场景无重复。真实服务、默认接入和外部发布均未批准。

### TASK-073 至 076 · 范围复核

2026-12-27，受托批准只读影子验证与主链独立执行，二者不共享真实数据。页面模板验收与后端故障检查独立，组合验收待两者通过。仅在隔离体验宿主增加同源 GET /history/{sid}/focus，身份、会话与代次按现行 Session 校验，只回当前结构化目标及代次，不提供原始消息。刷新后不恢复问答正文。删除沿用原 clear_session 对旧 scope 的清理接口，补充 memory/provider.py 的隔离作用域清理和 memory/manager.py 授权防护，覆盖全量拒绝与物理删除失败，不更改正式服务。

### TASK-078 · 在途撤销与对照复审

2026-12-27，Codex 按委托批准修复 SC-103 至 106、109。复现了撤销存储超时后在途仍发布、同库重开读旧值、先前收据误解锁和同一 Source 重新解释。仅调整 memory/provider.py、manager.py、dialog.py、test_memory_provider.py、test_memory_dialog.py。以同作用域共享失效为准，迟到写入不得越过撤销，先到的请求键不得重新绑定别的指令。不得落盘问答、取消故障降级或放宽原断言。

SC-111 在 test_memory_baseline.py、phase-5-comparison.md 补齐 User 独立对照，沿用 45 轮冻结输入并事先独立列明授权主体、同主新会话与清空仍保留 User、未完成目标不入 User 的预期差异。按原 Session 口径与 User 策略分别报告，保留原组与授权探针。无正式入口、外部服务或旧数据变更。

SC-109、110 补充复审。将已核验但未发送的旧 SSE 结果纳入失效边界。在 memory/dialog.py 内部 Reply 提供版本，memory_preview.py 仅于交付前核对版本，test_memory_preview.py 覆盖重查、过期、清空、撤销、故障和会话独立性。保留单轮存储降级，版本仅留在宿主内。不得影响正式 SSE、暴露旧消息或把撤销伪装为正确回答。

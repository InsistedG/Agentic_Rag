# Phase 5 · 对话延续、纠错与受控遗忘 实施计划

按 [启动单](../reviews/phase-5-start.md)和 executing-plans 小步执行。

[提案](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/design.md) · [增量规格](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/specs/layered-memory/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-introduce-layered-memory/tasks.md)

**目标**　为 B1 提供限域的多轮记忆。保留当前配置、补充、更正和撤回。每轮重新检索商品事实，模型假设与旧答案永远不能替代原片。

**架构**　- 复用 Session.guard() 校验身份和代次。Working 关在本轮，Session 按服务端作用域隔离，User 只允许另外签发的可信主体与同意版本。匿名页面不提供 User 写入。更正按最后确认的版本更新，同序重放只生效一次。
- 受控 Provider 采用标准库 SQLite，本机默认内存，测试可用唯一临时文件验证同一工作进程重开。只保存白名单结构、时间、来源和版本，收据只保存指纹。撤回先提交失效标志，再做可重试物理删除。清空会话使用原代次撤销流程。历史工具和 Mem0 OSS 均作隔离只读对照，不自动回填、混用或迁移。
- 按获准终态写入配置。追问只允许短时保留用户明确表达的未完成目标，无商品结论。显式更正优先撤销旧值，故障不回退旧配置。隔离体验沿用本机授权回环服务，允许在新会话输入合成数据，不提供真实登录或访问真实资料。

**技术栈**　Python 3.12、Pydantic v2、LangGraph、FastAPI、pytest。

先按[离线检查](../engineering/agent-checks.md)准备环境。未有的文件按表创建，不提交。

### TASK-066 冻结多轮对照

`knowledge/evaluation/data/memory_cases.json`、`knowledge/test/query/test_memory_baseline.py`。

1. SC-100 / TEST-100，观察对照。双屏、指代、纠错、过期、撤回、错误和切换会话。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_baseline.py test_memory_baseline` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 冻结独立脚本，现有单轮服务和旧摘要读取行为留证。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-067 授权和工作层

`knowledge/processor/query_process/memory/__init__.py`、`knowledge/processor/query_process/memory/contracts.py`、`knowledge/test/query/test_memory_scope.py`。

1. SC-101 / TEST-101，观察对照。匿名凭证、同主异会话、跨主体、失效代次和工作区关闭。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_memory_scope` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 读写前核验作用域，工作值随轮结束丢弃，匿名无 User 权限。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-068 持久值与写入资格

`knowledge/processor/query_process/memory/contracts.py`、`knowledge/test/query/test_memory_scope.py`。

1. SC-102 / TEST-102，观察对照。缺失来源键、空值、伪造输出、模型假设、残稿和非法字段。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_memory_eligibility` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 只接受有来源的结构化目标与终态，拒绝任意文本、商品能力及旧失败答案。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-069 受控读写

`knowledge/processor/query_process/memory/provider.py`、`knowledge/processor/query_process/memory/manager.py`、`knowledge/test/query/test_memory_provider.py`。

1. SC-103 / TEST-103，观察对照。第一轮成功，重复回调、同键异值和数据库重开。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_store` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 单一确认记录，重放无重复副作用，所有者和版本可核对。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-070 更正与竞争

`knowledge/processor/query_process/memory/provider.py`、`knowledge/processor/query_process/memory/manager.py`、`knowledge/test/query/test_memory_provider.py`。

1. SC-104 / TEST-104，观察对照。重放旧版本、同时更正、提交后丢确认及确认前中断。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_correction` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 过期版本不可覆盖新值，只认已提交收据，同版并发仅一项生效。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-071 撤回与删除重试

`knowledge/processor/query_process/memory/provider.py`、`knowledge/processor/query_process/memory/manager.py`、`knowledge/test/query/test_memory_provider.py`。

1. SC-105 / TEST-105，观察对照。旧任务迟到、清理出错、同键重试前写入新值。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_forget` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 逻辑撤回先完成，明确物理待办，重试仅清理旧版本。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-072 有效期和授权撤销

`knowledge/processor/query_process/memory/manager.py`、`knowledge/processor/query_process/memory/provider.py`、`knowledge/test/query/test_memory_provider.py`。

1. SC-106 / TEST-106，观察对照。精确到期、时钟回退、用户撤销同意或会话代次失效。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_expiry` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 到期即停用，旧权限不可读写，回退时钟不复活已过期项。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-073 旧工具及 Mem0 只读对照

`knowledge/processor/query_process/memory/shadow.py`、`knowledge/test/query/test_memory_shadow.py`、`docs/evaluations/phase-5-providers.md`。

1. SC-107 / TEST-107，观察对照。旧摘要、过滤错配、缺字段、过期、异主记录及 Provider 故障。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_shadow.py test_memory_shadow` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 请求绑定服务端作用域，返回前逐条复核，异常隔离且无写调用。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-074 目标补全

`knowledge/processor/query_process/memory/dialog.py`、`knowledge/test/query/memory_samples.py`、`knowledge/test/query/test_memory_dialog.py`。

1. SC-108 / TEST-108，观察对照。新问题、单品指代、缺少扩展坞、补充型号、否认与切题。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_memory_dialog` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 只继承明确相关条件，重新检索并核验，故障和歧义不能沿用旧值。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-075 写入和失效竞争

`knowledge/processor/query_process/memory/dialog.py`、`knowledge/test/query/test_memory_dialog.py`。

1. SC-109 / TEST-109，观察对照。工具异常、存储故障、授权变化、重试或撤回与在途结果竞争。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_memory_delivery` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 失效后不发布旧结果，正常单轮可降级，重复与不合格响应不写成功记忆。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-076 隔离聊天页

`knowledge/test/query/memory_preview.py`、`knowledge/test/query/memory_lab.html`、`knowledge/test/query/test_memory_preview.py`。

1. SC-110 / TEST-110，观察对照。同步或流式提交、跨主体访问、刷新、新会话、清除和再次提问。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_memory_preview` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 真实会话校验下连贯多轮，界面标注合成来源，匿名无跨会话记忆。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-077 分组回放

`knowledge/test/query/test_memory_baseline.py`、`docs/evaluations/phase-5-comparison.md`。

1. SC-111 / TEST-111，观察对照。相同初始状态对照无记忆、Session、只读候选和受控 User。
2. 用 `Invoke-AgentCheck knowledge/test/query/test_memory_baseline.py test_memory_pairs` 锁定业务差异，缺依赖、零收集等不计 RED。
3. 报告有效轮次、纠错、污染、遗忘、写入和时延，真实与替身分列。
4. 原样复验，再做必要整理、关联回归并记录结果。纯特征与评测只记录测量结果。

### TASK-078 综合复核

运行 `Invoke-AgentCheck`。TASK-078 检查全量回归、页面、失败探针、链接、编号、Git 范围与 OpenSpec。更新任务、状态页、验收记录和文档索引。满足验收条件才同步正式规格，核对归档后正文。

以合成脚本逐轮对照，要求本阶段约定的会话追问、补全、更正、清空、过期和拒答逐条符合期望。越权读写、撤销后复活、重复写、商品事实来自记忆均为零。复核同主异会话与异主同会话、故障恢复、关闭入口、双模式和回归。真实浏览器、真实存储和 Mem0 的准入证据单列，缺项不能以替身代替。

关闭候选宿主回到旧入口。任一候选异常只关闭该来源，未确认清理不得宣称已清空。不将隔离脚本的结果用于启用真实用户记忆。

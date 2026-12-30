# Phase 2 受控检索实施计划

> **执行者为 Codex，当前仅供审批。** 先核对[启动单 v1.0](../reviews/phase-2-start.md)和[当前状态](../STATUS.md)。实施时逐项遵循仓库 TDD 与[验收分工](../engineering/acceptance.md)，未批准不执行。OpenSpec [任务单](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md)是唯一勾选清单。

**目标**　在隔离环境证明分层状态、受控工具和证据池可以接入现有四路图，保持老接口及可见证据行为。

**架构**　默认图原样保留。候选图给同一组节点和边注入运行级执行器，以增量合并独立结果，按任务排序并转回原字段。多轮和多任务只使用冻结夹具。

**技术栈**　Windows PowerShell、Python 3.12、LangGraph 1.2.2、Pydantic 2.13.3、FastAPI、pytest，复用现有依赖。详见[逐文件技术设计](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)。

---

## 先做环境与基线校验

以下命令由 Codex 在**独立工作树根目录**运行。新测试模块、测试函数、体验入口和证据文件均为拟新增项。仅在相关任务已批准并创建测试后才运行对应选择器。没有获准的 Git 提交、真实服务调用、旧库读写或依赖安装。

```powershell
git status --short --branch --untracked-files=all
git rev-parse HEAD
if ((git branch --show-current) -ne 'codex/agentic-rag') { throw '工作树不符' }
$py = 'E:\AI+Py\shopkeeper_brain - 副本\knowledge\.venv\Scripts\python.exe'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
$env:LANGCHAIN_TRACING='false'
$env:HF_HUB_OFFLINE='1'
$env:PYTHONIOENCODING='utf-8'
$env:OPENSPEC_TELEMETRY='0'
$env:DO_NOT_TRACK='1'
function Invoke-PhaseTwoCheck {
    param([string]$Target = 'knowledge/test/query', [string]$Filter = '')
    $tempPath = Join-Path $env:TEMP ('rag-phase2-' + [Guid]::NewGuid().ToString('N'))
    $selection = @()
    if ($Filter) { $selection = @('-k', $Filter) }
    & $py -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no --basetemp $tempPath $Target @selection
    Write-Output "pytest exit = $LASTEXITCODE"
}
Invoke-PhaseTwoCheck
```

首次预期为 104 passed、0 failed、0 skipped，仅有已记录的依赖弃用警告。核对分支、HEAD、未跟踪文件、[35 个文件的聚合指纹](../reviews/phase-1-end.md)、主图与题集。基点有变化时先检查差异，不能把历史 HEAD 直接当作已验收代码。核实真实调用未进入测试，网络拒绝夹具保持有效。测试命令中的唯一临时目录由程序选择，不清理其他测试运行。

## 每个行为的固定步骤

1. 取对应增量的一个 SC，按同号 TEST 在测试函数说明写入双向编号。下方的选择器指定同一任务的测试组，函数统一用 `test_<组名>_<行为>` 命名，首个 RED 可直接指定 `文件.py::函数名`。已有行为先做特征锁定，纯文档只核对事实和链接。
2. 先写最小断言并运行，本应改变的行为须因具体差异退出 1。新模块可先在旧入口捕获反例，或用仅完成导入与类型声明的最小接口暴露行为缺口。收集失败、连接失败、缺包、无用例、模拟配置错误都不算 RED。预期失败却直接通过时确认测试命中了真实分支。
3. 按[设计](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)只实现当前断言需要的部分。用相同输入和命令复跑，退出 0，原断言保留。遇到偏离已批接口或范围的问题只暂停受影响任务。
4. 仅整理本次改动，重跑该组、关联旧测和完整查询目录。每个 SC 保存失败与通过证据、整理说明、跳过数、负面副作用和限制。涉及并发要等后台任务退出并核对资源，使用可控时钟与同步屏障，避免用固定等待时间推测结果。
5. 记录至 `docs/reviews/phase-2-end.md`，同步 `docs/STATUS.md` 与活动任务。技术缺口须先复验。用户只在阶段末试用已打开的页面。

**断言示例**　以下仅展示预先约定的判据，不是已存在的函数或测试结果。数值对照使用手算常量，不能调用被测算法计算预期值。

```python
assert sorted(branches) == ["embedding", "hyde", "kg", "web"]
assert calls_after_replay == calls_before_replay
assert contributions["embedding"]["rank"] == 1
assert score == pytest.approx(1 / 61 + 0.5 / 62, rel=0, abs=1e-12)
assert len(selected_ids) == len(set(selected_ids)) <= budget
assert visible_texts == captured_document_texts
assert not unapproved_network_calls
```

## 按任务执行

下列命令引用上文 PowerShell 函数，均要求至少一个适用用例、无意外跳过、最终退出 0。各任务具体场景及预期见[任务单](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md)和对应增量。

### TASK-024 · 冻结 Phase 1 对照

- **本阶段新增**　`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/test_retrieval_equivalence.py`、`docs/evaluations/phase-2-comparison.md`、`docs/reviews/phase-2-end.md`。
- **修改**　`docs/reviews/phase-2-start.md`、`docs/STATUS.md`。
- **验证输入**　对原图使用固定响应，记录从解析到交付各层的安全摘要。将一份观察结果复制后删一行、交换两片或将生成次数加一。
- **实施与判据**　先证明旧图能独立通过。比较器须分别定位题号、来源或调用数差异。锁定题集、提示、依赖、固定参数和替身指纹，基线记录不能在候选运行时重算覆盖。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_equivalence.py test_baseline_`。

### TASK-025 · 建立候选状态边界

- **本阶段新增**　`knowledge/processor/query_process/retrieval/__init__.py`、`knowledge/processor/query_process/retrieval/contracts.py`、`knowledge/test/query/test_retrieval_state.py`。
- **修改**　`knowledge/processor/query_process/state.py`。
- **验证输入**　改变一份结果的嵌套列表，再注入未知 schema_version、布尔 ID 和来自其他 run_ref 的补丁。
- **实施与判据**　新通道单独声明，校验模型只接受明确字段。拒绝错误，原运行和默认值不受影响。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_state.py test_state_boundary_`。

### TASK-026 · 合并分支事件

- **本阶段新增**　`knowledge/processor/query_process/retrieval/merge.py`、`knowledge/test/query/test_retrieval_state.py`。
- **修改**　`knowledge/processor/query_process/state.py`。
- **验证输入**　AB 与 BA 用同一份事件，另比较 ABA、四路全排列、同键异载荷和三种分组。
- **实施与判据**　先按稳定键做不可变并集，后做结算。冲突吸收后续重放，结果独立于次序。集成时再用真实 LangGraph 屏障验证。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_state.py test_merge_`。

### TASK-027 · 校验四路声明与参数

- **本阶段新增**　`knowledge/processor/query_process/retrieval/contracts.py`、`knowledge/processor/query_process/retrieval/registry.py`、`knowledge/test/query/test_retrieval_tools.py`。
- **验证输入**　重复注册、任一路非法 K、非有限值、未获准查询及越权配置，监视客户端构造。
- **实施与判据**　在首次检索前验证整组，按固定目录生成只读调用。以 K=1、16384 和 7/13 作正常对照。禁止携带身份、历史和任意端点。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_tools.py test_registry_`。

### TASK-028 · 预留额度与验证归属

- **本阶段新增**　`knowledge/processor/query_process/retrieval/merge.py`、`knowledge/processor/query_process/retrieval/registry.py`、`knowledge/processor/query_process/retrieval/executor.py`、`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/test_retrieval_tools.py`。
- **验证输入**　同时领取同一尝试或两个竞争最后一个配额，交换请求到达次序。另模拟清空代次、回写前撤销。
- **实施与判据**　串行预留、原子领取，分别记录真实调用与尝试结算。派发失败、未知消耗和重放不增加调用。集成时复测撤销。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_tools.py test_admission_`。

### TASK-029 · 统一时限与资源回收

- **本阶段新增**　`knowledge/processor/query_process/retrieval/executor.py`、`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/test_retrieval_tools.py`。
- **修改**　`knowledge/processor/query_process/base.py`、`knowledge/processor/query_process/nodes/web_search_mcp.py`。
- **验证输入**　使用可控时钟与 Event，模拟到期、提交失败、超时后同步线程继续、连接失败且清理也失败。
- **实施与判据**　先锁定共用池行为，再接入受限派发。超时不会提前归还槽，主错误可定位，延迟任务退出后下一轮可用。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_tools.py test_lifecycle_`。

### TASK-030 · 适配现有检索节点

- **本阶段新增**　`knowledge/processor/query_process/retrieval/contracts.py`、`knowledge/processor/query_process/retrieval/adapters.py`、`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/test_retrieval_adapters.py`。
- **修改**　`knowledge/processor/query_process/nodes/query_kg.py`、`knowledge/processor/query_process/nodes/web_search_mcp.py`。
- **验证输入**　保留每个真实 process，在模型、编码、数据库和 MCP 客户端层替换响应。只在合成许可分支执行 Web 的 process，默认关闭时核对跳过与连接零次。无效数据与普通空分开。
- **实施与判据**　适配器只传最小输入，保留商品过滤、K、HyDE 和 KG 语义，能区分五类状态并报告部分异常。验证 Web 关闭与合成许可两个分支。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_adapters.py test_adapter_`。

### TASK-031 · 建立运行内证据池

- **本阶段新增**　`knowledge/processor/query_process/retrieval/contracts.py`、`knowledge/processor/query_process/retrieval/evidence.py`、`knowledge/test/query/test_evidence_pool.py`。
- **修改**　`knowledge/processor/query_process/nodes/rrf.py`。
- **验证输入**　混合 int、字符串、前导零、不同快照、同号异文、无 URL 和同 URL 异摘要。
- **实施与判据**　生成分域定位，命中独立。冲突键隔离，只有合法原片和合格网页进入候选。用原始大整数串交叉检查。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_evidence_pool.py test_identity_`。

### TASK-032 · 按子任务融合与重排

- **本阶段新增**　`knowledge/processor/query_process/retrieval/evidence.py`、`knowledge/test/query/test_evidence_pool.py`。
- **修改**　`knowledge/processor/query_process/nodes/rrf.py`、`knowledge/processor/query_process/nodes/rerank.py`。
- **验证输入**　手算向量第 1 和 KG 第 2 的贡献。构造高位重复、同分、Web 被截断、模型短列表和 NaN。
- **实施与判据**　每个任务局部加权和截断。捕获排序输入对，模型故障保留融合序。手算容差绝对值 1e-12，ID 和次序严格相同。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_evidence_pool.py test_ranking_`。

### TASK-033 · 验证全局候选覆盖

- **本阶段新增**　`knowledge/processor/query_process/retrieval/evidence.py`、`knowledge/test/query/test_evidence_pool.py`。
- **验证输入**　双屏合成任务加入偏向 A 的干扰项，依次移除限制、缩小预算、让一片同时覆盖两个条件。
- **实施与判据**　按明确标注选择，区分缺失、冲突、预算省略。没有任何真实多轮检索或额外模型调用。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_evidence_pool.py test_coverage_`。

### TASK-034 · 装配候选固定图

- **本阶段新增**　`knowledge/processor/query_process/retrieval/executor.py`、`knowledge/processor/query_process/retrieval/projection.py`、`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/test_retrieval_projection.py`。
- **修改**　`knowledge/processor/query_process/base.py`、`knowledge/processor/query_process/main_graph.py`。
- **验证输入**　观察澄清、识别失败和四路完整图。分别在 API 绑定处和评测器导入处挂载候选，关闭一个适配器作负对照。
- **实施与判据**　使用同一节点名和边，候选按运行隔离。汇合一次，缺少终结事件拒绝生成。默认图和回退调用均无候选状态。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_projection.py test_graph_`。

### TASK-035 · 核对交付与可见证据

- **本阶段新增**　`knowledge/processor/query_process/retrieval/projection.py`、`knowledge/test/query/test_retrieval_projection.py`。
- **修改**　`knowledge/processor/query_process/main_graph.py`、`knowledge/processor/query_process/nodes/rrf.py`、`knowledge/processor/query_process/nodes/rerank.py`。
- **验证输入**　小预算截断、局部故障、跨快照同号、仅剩坏引用、旧 SSE 晚到、清空重试与中断尾块。
- **实施与判据**　核对真实提示、评测行和存储替身。跨快照不明关联不得流入提示，撤销后旧流不继续，失败不写成功记录。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_projection.py test_delivery_`。

### TASK-036 · 核对脱敏观测

- **本阶段新增**　`knowledge/processor/query_process/retrieval/executor.py`、`knowledge/test/query/test_retrieval_projection.py`、`docs/evaluations/phase-2-comparison.md`。
- **验证输入**　只向诊断路径注入合成标记，切换无接收者、内存接收、异常接收，核对调用和终态。
- **实施与判据**　白名单映射受控事件。独立业务计量不依赖观测成功，任何敏感诊断泄漏都阻断。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_projection.py test_observation_`。

### TASK-037 · 执行配对回放与全量技术回归

- **本阶段新增**　`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/test_retrieval_equivalence.py`、`docs/evaluations/phase-2-comparison.md`。
- **验证输入**　用预先冻结的 25 对输入交错运行，先读取不可变基线再复跑两侧。记录实际使用的替身指纹。
- **实施与判据**　维持预先登记的分母与比较口径。结果写入本阶段独立报告。重跑原查询目录，分别记录失败、跳过和未验证。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_retrieval_equivalence.py test_paired_`，再执行 `Invoke-PhaseTwoCheck`。

### TASK-038 · 走查并交付隔离聊天页

- **本阶段新增**　`knowledge/test/query/phase2_fixtures.py`、`knowledge/test/query/phase2_preview.py`、`knowledge/test/query/test_phase2_page.py`。
- **验证输入**　在候选页试两种模式、部分确认、局部超时、正常空、全失败、截断恢复、双主体清空和刷新。
- **实施与判据**　先自动化、再浏览器。独立端口与 Cookie，沿用模拟标识和网络封锁。关闭后验证原路径，再启干净候选实例。
- 复跑 `Invoke-PhaseTwoCheck knowledge/test/query/test_phase2_page.py test_preview_`，再执行下方页面走查。

### TASK-039 · 复核材料并提交阶段验收

- **本阶段新增**　`docs/evaluations/phase-2-comparison.md`、`docs/reviews/phase-2-end.md`。
- **修改**　`docs/architecture/agent-query-graph.md`、`docs/architecture/domain-models.md`、`docs/architecture/security-and-privacy.md`、`docs/evaluations/README.md`、`docs/STATUS.md`、`openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md`。
- **验证输入**　从每条验证记录追溯 SC、SPEC、TASK 和 ADR。分开记录用户可见结果、替身证据及尚缺的真实环境证据。
- **实施与判据**　复核原题和受保护文件未变，更新文档与交接。技术通过后只请求页面反馈，未经用户确认不合并规格或归档。
- 复跑 `Invoke-PhaseTwoCheck`，再执行末节检查。

## 页面走查和最终复核

候选预览入口拟使用以下命令。先确认端口空闲，仅监听 127.0.0.1，独立测试进程最长运行 24 小时。已有实例不归本次所有时改用其他空闲端口。不得停止用户正在试用的 Phase 1 进程。

```powershell
& $py -B -m knowledge.test.query.phase2_preview --port 18762
```

用测试会话检查 /front/chat.html 的阶段和模拟提示，按[启动单](../reviews/phase-2-start.md)覆盖样例。另测多次点击、空白、换行、确认与取消清空、刷新、切换同步和 SSE、故障后重试。沿用已知刷新限制单独记录。完成后为用户打开干净实例，给出实际地址和截止时间。

使用[工具说明](../README.md)初始化缓存的 `$os`，在独立工作树按下列命令核对。命令只有在阶段实施完成后才应看到 16 项已验证勾选。严格校验要检查所有正式规格及活动变更，另外人工核对测试函数映射、未跟踪文件、相对链接和业务边界。

```powershell
$change = 'introduce-governed-retrieval'
& $os validate --all --strict --no-interactive
& $os status --change $change
& $os instructions apply --change $change --json
git diff --check HEAD
git status --short --branch --untracked-files=all
git rev-parse HEAD
```

技术检查有未通过项时，记录阻断和复验条件。技术复核通过后停在用户页面功能验收。不得把“规划材料齐全”解释为实施通过，也不得把验收解释成下一阶段启动。

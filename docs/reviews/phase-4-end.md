# Phase 4 · 证据闭环、补查与核验后发布 验收单

**进行中。** 见[启动范围](phase-4-start.md)及[本次委托](delegation-2026-12-27.md)。Codex 执行技术复核与页面代验。沿用[离线检查](../engineering/agent-checks.md)与[执行计划](../plans/2026-12-27-verify-agent-decisions.md)内同名选择器。行为 RED 为业务断言失败且退出 1，GREEN 原样重跑退出 0。环境失败不计。

|任务|规格|场景与测试|选择器|实际结果与复验|
|---|---|---|---|---|
|TASK-051|SPEC-030|SC-086 / TEST-086|test_decision_baseline|纯特征 1 passed，12/12 旧影子结果没有答案。冻结前两套输入指纹一致。|
|TASK-052|SPEC-030|SC-087 / TEST-087|test_grade_source|未识别明确正反句和接口枚举，4 failed / 19 passed。按目标、来源和完整句提取后 23 passed。|
|TASK-053|SPEC-030|SC-088 / TEST-088|test_grade_verdict|未识别冲突、反证与故障，11 个 RED。加入必要条件判据后本组 14 通过。|
|TASK-054|SPEC-030|SC-089 / TEST-089|test_grade_semantic|语义模型从未收到未决句，6 个 RED。仅对同条件改写请求确认，检查回传条件后本组 12 通过。合并运行 17 failed / 9 passed → 26 passed。|
|TASK-055|SPEC-031|SC-090 / TEST-090|test_context_budget|模型未扣额度、故障返还与末次竞争，9 个 RED。原子计量实际消息、回复和协议余量，本组 9 通过。|
|TASK-056|SPEC-031|SC-091 / TEST-091|test_context_manifest|清单为空，2 个 RED。按反证与必要目标保留原句，运行级存储和到期隔离，本组 2 通过。两组合并 11 failed → 11 passed。新增 Citation.public 在同阶段 grading.py 输出脱敏片段。|
|TASK-057|SPEC-032|SC-092 / TEST-092|test_loop_policy|原策略无法选择动作和说明停止，11 failed / 5 passed。按事实和原尝试过滤并检查上限后 16 passed。|
|TASK-058|SPEC-032|SC-093 / TEST-093|test_loop_retrieve|单轮取证丢失补查和停止原因，4 failed / 3 passed。复用 Send、原任务键和同一时间配额，未变任务保留局部排序。7 passed。|
|TASK-059|SPEC-032|SC-094 / TEST-094|test_loop_replan|无增量调用，10 failed / 3 passed。限定目标与工具、先校验再调度。复跑 13 passed。为验证真实 KG 回查，在同阶段 decision_samples.py 增加受控客户端。|
|TASK-060|SPEC-033|SC-095 / TEST-095|test_answer_draft|仅检查非空草稿不足，14 个 RED。程序核对所有必要目标、适用条件和可见原句，16 个通过。|
|TASK-061|SPEC-033|SC-096 / TEST-096|test_answer_repair|未进行独立核验或有限修正，8 个 RED。核验结果绑定可见片段，修正后全稿重验。本组 9 个通过。两组合并 22 failed / 3 passed → 25 passed。|
|TASK-062|SPEC-033|SC-097 / TEST-097|test_decision_service|影子宿主无法交付核验结论，26 failed。接入预算、取证、可见清单、核验和终态资格后 26 passed。|
|TASK-063|SPEC-033|SC-098 / TEST-098|test_decision_preview|原影子页 17 failed / 1 passed。独立模板和候选服务接入后 18 passed。真实路由的核验屏障内只观察到 progress，解除后一次 final。|
|TASK-064|SPEC-033|SC-099 / TEST-099|test_decision_pairs|配对 12/12 和单轮控制 12/12 均与各自预期一致，D04 找回反证。见[逐题结果](../evaluations/phase-4-comparison.md)。|


## TASK-065 首轮检查

705 passed、0 failed、0 skipped，20.58 秒，既有依赖弃用警告 1 条。业务和测试 83 份差异，聚合 SHA-256 `8cbc51fbd2048a013ff9a1ce6e55b879063a15759538955a463a21f06b4dfd4b`。OpenSpec 11/11，725 处本地引用无失效，SPEC 33、SC 99、TASK 65，测试说明覆盖所有业务场景。git diff --check HEAD 通过。无暂存。

本机隔离页面最初已启动，回环入口返回 HTTP 200，模板 JavaScript 语法通过。用户明确同意后，内置浏览器仍因已保存的权限或管理策略拒绝访问 18764。未改用其他路径规避，未将接口用例等同于真实页面验收。TASK-065 保留待验证，尚未归档。


### 复核第一项 · 原文上下文

SC-087 / TEST-087，test_grade_source 抽取作废说明、示例与限制条件中的孤句，9 failed / 25 passed。按整片检查受控句式与章节标签，保留原始偏移与片内冲突，test_grade_source or test_grade_semantic 复验 46 passed。未知段落保守舍弃，影响召回，真实非结构化手册需要独立覆盖评测。


### 复核第二项 · 归属、依赖与技术故障

SC-060、087、092、097。按[离线检查](../engineering/agent-checks.md)运行 `Invoke-AgentCheck knowledge/test/query 'test_identity_owner or test_decision_service_fault or test_loop_policy_blocked or test_grade_source_unselected'`。初次 9 failed / 4 passed，分别为 2 项互斥型号、2 项截断异议、1 项未满足的前置、4 项超时或唯一来源损坏。修复后同命令 13 passed。内部判定保留不可用原因，独立反证优先且故障禁写。被截断的来源只用于本地阻止单侧断言，不能贡献引用或进入语义模型。保留原等级与图边界，无额外重排。全部冻结配对仍符合预期。

**技术结论**　复跑 729 passed、0 failed、0 skipped，退出 0，21.62 秒，1 条既有弃用警告。83 份差异，聚合 SHA-256 `fb769b06cb861c99241d9cd09246a63901563dfa6fbbe02afd1842bf8c2d2d37`。严格校验 11/11，732 处本地引用有效，编号和 Git 范围复核通过。仅内部隔离候选通过技术复核。没有真实页面操作证据，最初预览进程早于本次修复，不能用它证明最新代码。TASK-065 未完成，不同步正式规格、不切换业务入口。后续独立变更不得依赖真实页面已通过。

### 复核第三项 · 分歧、可见窗口与追问

- `test_grade_semantic_dissent or test_decision_service_dissent` 21 failed / 6 passed → 27 passed。将同范围未确认的相反改写用于阻止单侧判定，禁止冒充引用。
- `test_decision_service_render_budget` 3 failed / 3 passed → 6 passed。程序渲染与模型额度分开。
- `test_context_manifest_decisive or test_answer_draft_decisive or test_decision_service_decisive` 7 failed / 10 passed → 17 passed。独立反证放得下时明示预算省略项，不虚构其来源。
- `test_decision_service_clarify` 22 failed / 2 passed → 24 passed。识别完整目录，指出待补条件和歧义候选。
- `test_grade_semantic_envelope` 8 failed / 3 passed → 11 passed。拒绝不可信上下文，保留同片可核验分歧。共增加 85 例，关联回归 255 passed。以上均按[离线检查](../engineering/agent-checks.md)使用 -k 选择器，可从查询目录重跑。

### 复核第四项 · 裁判重放

SC-089 / SC-093，test_decision_service_semantic_replay。独立对照不传入本轮裁判记录，6 条反例均失败，4 次未知变肯定、1 次肯定退化、1 次多余调用。当前实现同一运行、目标与片段引用复用含未知或异常的结果，6 项通过。第三项新增 85 例复验通过。未以改写测试构造业务通过。

### 受托页面再核

2026-12-27，1008 项组合离线检查通过。用户明确授权后，内置浏览器仍按已保存策略拒绝访问 18764。没有绕行或用别的页面充当独立页面验收。当前保留 TASK-065 和活动提案。

### 2026-12-27 独立页交付复核

按[补充复审](phase-4-start.md)执行 TEST-098。独立环境按[离线命令](../engineering/agent-checks.md)运行 knowledge/test/query/test_decision_page.py，31 失败、20 通过，追加边界后 40 失败、20 通过。修正 agent_lab.html 的进度白名单、核验状态与正文一致性、迟到事件处理后，同样 60 项通过。与 test_decision_preview、test_signed_receipt、test_decision_service、test_decision_baseline 一起 225 项通过。旧影子页使用独立模板，test_agent_preview 19 项通过。组合回归见 [Phase 7.23](phase-7.23-end.md)。

核实 18764 属于该工作树的合成 decision_preview 且没有在途连接，07:27 在原地址使用当前代码和独立解释器重启。内置浏览器再度因已保存的源站权限设置拒绝访问。TASK-065 仍为待验，未归档。另一个单轮工作台使用不同宿主、问题解析和页面，不能代替本页。

### 09:16 再核

确认工作树和预览模块且原端口无客户端连接后，已用隔离解释器在原址重启。内置浏览器仍拒绝 18764 的源站权限。保留 TASK-065，未更换地址或借用多轮页。独立的进程内预览、页面脚本与配对回归结果见 [Phase 7.40](phase-7.40-end.md)。

### 2026-12-29 19:33 UTC · 原址复核仍受限

在现行工作树用隔离解释器重启 decision_preview，原址响应 HTTP 200，页面含离线模拟标记。按本次显式授权再次通过内置浏览器访问原入口，浏览器的安全审批以已保存站点权限或管理策略拒绝。未采用替代地址、浏览器或其他方式绕开。确认进程、启动时间、监听及无在途连接后关闭本次临时实例。当前全量离线测试已通过，不能抵扣原页面验收，继续保留 TASK-065 和活动变更。

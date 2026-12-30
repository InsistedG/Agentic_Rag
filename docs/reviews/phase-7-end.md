# Phase 7 · 安全观测与候选组合评测 验收单

2026-12-27 · 按[此次委托](delegation-2026-12-27.md)受托复核，范围见[启动与补审 v1.0 至 v1.6](phase-7-start.md)。[评测汇总](../evaluations/phase-7-summary.md) · [逐题消融](../evaluations/phase-7-ablation.md) · [负载实验](../evaluations/phase-7-system.md) · [复验命令](../engineering/agent-checks.md)。

## 页面走查

测试数据仅含合成设备及手册。两个宿主均于本机 04:12:16 从独立树重新启动，只监听 127.0.0.1，预计有效至 12 月 28 日 04:12 左右。主机休眠和进程重启会影响可用性。已在内置浏览器完成以下测试并留出空白页。测试由 Codex 代办，用户未亲测。

|入口|实际操作|页面证据|
|---|---|---|
|[会话](http://127.0.0.1:18765/front/chat.html)|输入 H1 通过扩展坞同时连接 S1 和 S2，1080p 120Hz 可行吗？刷新后点补充型号 D1|待补状态和 120Hz 均保留，补 D1 后四项都注明缺少 120Hz 依据。发送仍可用|
|同页|新会话，咨询双屏接法，补 D1，更正为 D2，输入“忘记这套设备。”|75Hz 判定由否决变肯定，遗忘后当前设备变尚未选择。补充与更正按钮只在对应状态可用|
|同页|查询 A1 接口，再问它有哪些接口，确认清空后再查 A1|两轮显示两个 USB-A、一个 HDMI 及相同的长整数原片。清空完成后新代次可继续查询|
|[恢复](http://127.0.0.1:18766/front/chat.html)|D1 启动，刷新，恢复，重新读取|同任务暂停 v2 无正文，恢复 v4 显示不可行与四条原片，重读不改变版本|
|同页|D2 暂停后取消，刷新，再启动 T1|取消 v3 无正文且不能恢复。T1 核验失败，不显示底层异常，可新建任务|

浏览器验证常规恢复。租约中断和旧标签竞争用 TestClient、真实 SqliteSaver 与 Node 受控脚本验证。没有使用这些页面替代 Phase 4 独立页面的验收。

## TDD 及回归

下表选择器与[启动单](phase-7-start.md)文件对应。使用 Invoke-AgentCheck 指定文件或在 knowledge/test/query 目录按选择器筛选。新增测试最初的失败为功能差异。非业务失败的测试夹具修正单列。所有补审先于最终验收。

|任务|规格|场景与测试|选择器|证据|
|---|---|---|---|---|
|TASK-090|SPEC-042|SC-122 / TEST-122|test_telemetry_policy|原始字段和队列边界 21 failed → 21 passed。关闭不加载 SDK，异常文本不外传。|
|TASK-091|SPEC-042|SC-123 / TEST-123|test_telemetry_flow|初次引用键含独立运行号，将开关对照固定同一合成号后 10 failed → 10 passed。progressive 4 failed / 11 passed → 15 passed。第二轮重规划单列。|
|TASK-092|SPEC-042|SC-124 / TEST-124|test_telemetry_export、test_otel|内部故障 5 failed / 2 passed → 7 passed。原生插件异常泄漏 2 failed，受控导出 5 passed。属性截断和 SDK 禁用 8 failed / 3 passed → 11 passed。插件文件 16 项均通过。|
|TASK-093|SPEC-043|SC-125 / TEST-125|test_benchmark_freeze|冻结统计和标识 9 failed → 9 passed。含标签接口共 10 项。|
|TASK-094|SPEC-043|SC-126 / TEST-126|test_benchmark_pairs|24 个位置的旧对照失败 → 三档 36 个位置。20 种引用和调用扰动全部拦截。复核发现整批移除编码、重排并改写停止原因仍误验。新增 3 failed → 3 passed，详见逐题报告。|
|TASK-095|SPEC-043|SC-127 / TEST-127|test_agent_id_metrics|前导零丢失 1 failed → 22 passed，空集合口径 1 failed → 40 项基础和 1 项插件通过。异常、布尔和错形等 15 failed → 15 passed。最终基础 55 项，真实 RAGAS 单独 1 项。|
|TASK-096|SPEC-044|SC-128 / TEST-128|test_agent_load|统计 15 failed → 15 passed，负载再现真实容量故障。四路屏障 1 failed、等待与截止 8 failed，原池测试共同复验 56 passed。补测失败延迟后每次 25 passed，三次完整分位见负载报告。|
|TASK-097|SPEC-044|SC-129 / TEST-129|test_quality_gate|旧 verified 判断首次 44 failed。接上真实预期来源和计数，增补字段及扰动后 64 failed / 1 passed → 65 passed。缺行、伪造、额外字段和不可信报告关闭本地通过标记。|
|TASK-098|SPEC-044|SC-130 / TEST-130|test_quality_combined|仅看退出码不能检测遗漏，11 failed / 1 passed → 12 passed。复验真实回放和当次七组必要用例，默认入口与插件分测。|
|TASK-100|SPEC-045|SC-131 / TEST-131|test_grade_dissent|32 failed / 10 passed → 42 passed，断行、撤销范围、单品数量再测 21 failed / 44 passed → 65 passed。六文件回归 373 passed。|
|TASK-101|SPEC-045|SC-132 / TEST-132|test_decision_service_constraints、test_route_constraint、test_answer_repair_repeat|41 failed / 2 passed → 43 passed。阻止错型号、条件丢失、复合问题降级与伪造引文。语义复核失败不再重送相同草稿，保留结构修正。|
|TASK-102|SPEC-045|SC-133 / TEST-133|test_memory_preview_generation|120Hz 1 failed → 1 passed，跨代 8 failed / 3 passed → 11 passed。遗忘 4 failed / 6 passed → 10 passed，按钮初态 1 failed → 1 passed。前端操作复验，关联回归 314 passed。|
|TASK-103|SPEC-045|SC-134 / TEST-134|test_recovery_page_running|2 failed / 2 passed → 4 passed，真实插件与页面组合 41 passed。原持有者未到期时 409，页面读最新快照，到期后单次恢复，无重复检索和记忆。|

## TASK-099 范围和限制

- 基点 5962915，codex/agentic-rag 及此前未提交改动。逐文件范围在启动单。新增观测、质量判据、基准、ID 和系统计量、验收命令及相应测试，未移除文件。补审修改共享槽位的可选等待、候选可信边界、两个独立体验页和多轮宿主的会话前置条件。默认接口未强制新增请求头，原图未切换。没有改写冻结数据、导入流程、生产配置、主解释器或部署。
- 基础全量 1538 passed，0 failed，0 skipped，43.53 秒。七组必要检查 2、32、1、2、3、2、1 个位置均完整。真实插件组合 359 passed，0 failed，0 skipped，41.92 秒。两组有重复，不累加。各 1 条 langchain-community 既有弃用警告。另抽查五组各 45 轮，关闭记忆 34/45，Session、旧摘要投影和 Mem0 投影各 45/45，User 原标签 40/45、独立预期 45/45，污染均为零。
- 结论仅覆盖开发组机制。受控语法对未知表述可能保守拒绝。无关的手工输入仍可能撤销原目标。真实索引、模型、B2/B3 金标、独立保留集、语义评分、每题成本、外部后端和生产可用性待验证。Phase 4 页面仍被已保存的浏览器策略拒绝，TASK-065 未完成。
- 回退时停止隔离入口，保持不注入观测器和不启用可选插件。若出现可疑反证漏检、代次串用或未核验结果发布，立即阻断相应功能，按复现样本重审。Git 仅核对范围，不提交、推送或迁移。

## 受托决定

2026-12-27 04:16，Codex 受托通过 Phase 7 本地范围 TASK-090 至 103，包含退回修复，批准同步 agent-evaluation。归档前 OpenSpec 材料 4/4、严格检查 14/14，125 份 Markdown 中 896 处本地相对链接有效，SPEC、SC、TASK 连续，SC-010 至 134 与测试关联完整。git diff --check HEAD 通过，暂存区为空。结论不含生产准入和 Phase 4 独立体验验收。

归档后已比对 Purpose、4 条需求与 13 个场景全部一致，严格校验 14/14，126 份 Markdown 的 919 个相对链接有效，编号无缺失。

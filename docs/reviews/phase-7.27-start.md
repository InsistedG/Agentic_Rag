# Phase 7.27 · 单品接口提问与双品差异比较

2026-12-27，codex/agentic-rag，5962915 加既有工作树。分阶段执行，依据[本次委托](delegation-2026-12-27.md)与 [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)，ADR-001、ADR-003、ADR-004、ADR-005、ADR-010、ADR-012。

[提案](../../openspec/changes/archive/2026-12-27-understand-interface-comparisons/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-understand-interface-comparisons/design.md) · [增量](../../openspec/changes/archive/2026-12-27-understand-interface-comparisons/specs/interface-questions/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-understand-interface-comparisons/tasks.md)

工作台同一型号的“有哪些接口”进入 Fast，而“有什么接口”触发 Agent；“A1 的接口有哪些”“A1 和 B2 接口有什么区别”都会要求用户补充已给出的型号。决定查询路径和目录解析的问法不一致。

仅对单轮目录内一到两个型号识别明确的接口和端口问法，保留原问、顺序和角色。单品查参走快速路径，双品比较分别查证。任何附加条件、拆分型号或歧义都不得被忽略。

复用现有单轮目录、验证器、受控快速查询、计划和逐条证据输出。不改双屏、题集、模型、提示或索引。完整匹配“接口有哪些 / 有什么 / 有几个”“有什么接口”“都有哪些接口”，两品可用“各有哪些 / 分别有哪些”“接口有什么区别 / 有什么不同 / 有哪些区别 / 有何区别 / 对比”。同样允许端口、可选请问、原三种连接词、半角和全角空格以及中英文问号。仅有单品时不能接受比较谓词。保留原问直接生成两份有依据的规格，禁止从未提及某接口推断不具备。未知型号、第三型号、供电、地区或版本限制、否定、附带 USB 口计数、追加指令及控制字符继续澄清，不调用工具。复用严格接口句式检查与已解析目标比对，兼容已有非目录内部样例，不把型号内部分隔删除后再识别。

实测前固定 6 个正例和 6 个边界。正例为 A1 有什么接口？、A1 的接口有哪些？、请问 B2 的端口有几个？、A1 和 B2 接口有什么区别？、B2 与 A1 分别有哪些端口？、A1、B2 的接口对比。反例为 A1 的接口有什么限制？、A1 接口有什么区别？、A1 和 B3 接口有什么区别？、A 1 的接口有哪些？、A1 和 B2 的接口及供电有何区别？、A1 和 B2 和 C1 的接口有哪些？。12/12 路径符合才通过。合成快照等同 Phase 7.25，快速路径零规划，比较各查一次，反例零规划零检索，冻结旧题和回归全过。

|任务|规格与场景|逐文件范围|验收|
|---|---|---|---|
|TASK-229|SPEC-071 / SC-235 / TEST-235|knowledge/processor/query_process/agent/{catalog,routing}.py、knowledge/test/query/test_interface_phrasing.py|test_interface_phrasing。只接受完整受控表达，逐一校验原问、目标及角色，不存在的实体和额外条件保留澄清。|
|TASK-230|SPEC-071 / SC-236 / TEST-236|knowledge/processor/query_process/agent/routing.py、knowledge/test/query/test_interface_route.py|test_interface_route。单品同义提问无需规划，双品查证两个对象，拒绝项不进检索，旧决策规则不放宽。|
|TASK-231|SPEC-071 / SC-237 / TEST-237|knowledge/test/query/test_interface_delivery.py、docs/evaluations/phase-7.27-comparison.md|test_interface_delivery。同步及 SSE 达成指定路径和调用数，逐条来源属于本轮，保留未知项，单品查参及比较的引用与标准问法一致。|

TASK-232。按[离线命令](../engineering/agent-checks.md)执行。每组先观察有效失败再原样复验，运行基础与 Phase 7.21 扩展组，零跳过，浏览器走查，核对归档规格、链接和 Git。

基本 4727 项、扩展 426 项。非开放域语言理解。只标注现有合成目录开发样例，不计为独立保留集，不改多轮默认入口。撤回时恢复原来的完整接口句式和 Fast 判定，不影响已核验原片。

## 启动决定

2026-12-27，Codex 依据本次委托批准上述本机范围。固定 12 条路径与两种交付模式。目录内只处理接口清单及逐品对照，限制条件不删减。保留冻结输入与回退边界。OpenSpec 40/40，缺少的三个映射为本次尚未实现的场景。

## 兼容性复审

基础回归发现 SC-139 允许内部规划按设备标识绑定目标，目标元组可逆序。原问中的实体顺序仍然固定，工作台入口另有目录顺序检查。Codex 受托确认 SC-235 的新增逆序断言应同时覆盖内部接受和宿主拒绝，保留实体错位拒绝、旧用例和冻结样本不变。回退本次新增的内部目标顺序要求，继续验证名称、角色、唯一键、目标集合及数量。

## 页面范围补充复审

页面提交时的 trim 会消去首尾控制字符，导致带换行的比较问题绕过 SC-235 的追问。Codex 受托批准 TASK-229 扩展至 knowledge/api/agent_workbench.html 和 test_interface_phrasing.py 的脚本回放。保留原 SC-225 的首尾普通空格清理，限定为半角与全角空格。保留其余字符，纯空白继续在提交前拦截。原 HTTP 输入契约不变。复验真实模板、目录和页面，异常时可单独撤销提交函数的修改。

## 内部名称和问号间距复审

既有内部调用可提供已确认的中文名及含点号或加号的名称。统一的 ASCII 目录解析会让这类原来可用的精确指代失败。受托批准 SC-235 增补旧句式下内部名称的逐字匹配测试，允许中文、加号、点号和超出 64 字的精确名称，保留目录边界与对照单品拒绝。不允许拼接分隔型号、控制字符、额外条件或替换目标。受控问句与问号之间可用半角或全角空格。

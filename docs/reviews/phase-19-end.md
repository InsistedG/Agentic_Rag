# Phase 19 · 强语义基线上的精确约束与缺对象澄清验收

**2026-12-29 UTC · 工程与页面受托通过，仅限继续内部实验。** 依据[受托记录](delegation-2026-12-27.md)与[启动单](phase-19-start.md)，Codex 审核。未由用户亲测或第三方独立复核。[任务及文件](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/tasks.md) · [设计与回退](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/design.md) · [评测](../evaluations/phase-19-precision.md)

## 页面验收

[本机静态报告](http://127.0.0.1:18790/) 由本次进程提供，最长至 2026-12-31 02:38 UTC，进程或设备退出会提前中止。[离线单文件](../../knowledge/evaluation/reports/phase19/index.html) 可直接查看，不需要模型、数据库或网络。只展示合成开发材料。

| 操作 | 验收结果 |
|---|---|
| 在 Phase 17 看 N02A，再看同原文另一问 N02B | 同一 90 秒下限，90 秒符合，89 秒不足。原文与模型事实标签保持相同 |
| 筛选改对和数值，切换未解决，再显示全部 | 3、0、48 问，能从空状态恢复 |
| 选 Phase 15，筛选未解决 | 仅 K01A，显示错误限制改为证据不足，仍计错 |
| 搜索 N03B、查看规则消融 | 单槽上限不外推整机。六组消融和两份首批分别可读 |

内置浏览器按标题逐一打开 96 道题并核对对应问题、编号、类别和判读区域，控制台错误和警告均为 0。自动 DOM 检查另核对全部原句、票、配对、前后翻页、搜索以及 56 组结果与主题筛选。320、360、390、561、768、850、1051 和 1150 像素视口均无页面横向溢出。修复焦点丢失和手机上消融表横向裁切后，390 像素实看、桌面筛选焦点和所有题目复验通过。已还原浏览器尺寸和初始页。回环首页 200，字节与本地一致，禁嵌入、禁外连，其他路径含预览、原始数据与查询参数均拒绝。

## 严格 TDD 与范围

PRD-001 B1，ADR-003、005、006、007、009、010、012，SPEC-159。以下节点均在 `knowledge/test/query/test_precision_*.py`。缺少候选实现时，先在隔离 pytest 进程中接入既有程序作行为对照。未改历史程序、评测或合格门槛。

| 任务 | 场景与验证 | 对照与最终证据 |
|---|---|---|
| TASK-638 | SC-568 / TEST-568 | time.py::test_exact_duration。原界限程序 33 失败、51 通过。补充四种符号后另有两处失败，复用原符号表。88 通过 |
| TASK-639 | SC-569 / TEST-569 | scope.py::test_total_cannot_use_single_part。对照 30 失败、13 通过，混合句再发现 6 个边界。52 通过 |
| TASK-640 | SC-570 / TEST-570 | motion.py::test_unrelated_action_pair。对照 36 失败、18 通过。正反目标、旁证及相邻动作共 54 通过 |
| TASK-641 | SC-571 / TEST-571 | review.py::test_same_structured_request。原复核 41 失败、11 通过。重复片段、畸形值及额外承诺再发现 2 个问题。全角与单款标签 6 个反例失败，修复为校验槽位并保留原始值。61 通过 |
| TASK-642 | SC-572 / TEST-572 | graph.py::test_clarify_before_dispatch。旧入口 26 失败、24 通过，追加问法发现 8 个边界。修正测试对系统消息所附完整 Schema 的预期，敏感输入改测明确拒绝。真实图、替身边界 59 通过 |
| TASK-643 | SC-573 / TEST-573 | replay.py::test_source_baseline_and_alignment。旧回放与门槛 6 失败、4 通过。独立批次、错序、缺失、篡改、标签与消息漂移 66 通过 |
| TASK-644 | SC-574 / TEST-574 | matrix.py::test_independent_integer_boundaries。原程序 18 失败、4 通过。原单文件交付缺三项证据，新增联合封存。七位数字原规则先拦截，保留三个拒绝用例，另用精确等值秒数复算。50 通过 |
| TASK-645 | SC-575 / TEST-575 | delivery.py::test_every_record_and_its_source。旧报告不能分开两组已见题，浏览器复现按钮失焦，DOM 对照同样失败。闭合页面、输出防覆盖和交互 17 通过 |

## 独立故障复核

在网络阻断夹具中，取真实图和替身模型，经本期 query 路径另外执行 7 种故障。将当前运行的授权时钟置于绝对截止点，分别在启动、选证完成和复核应答后触发，三次均抛出 TimeoutError。模型替身分别接收 0、2、3 次请求，无可发布审计。选证后以 reserve_tool 占满共用 12 次额度，复核模型未派发，沿用原发布器的 verification_rejected、无引文、无成功记忆资格。该状态未额外区分预算耗尽和证据拒绝。

归属查询抛出异常时直接终止。首次在 RerankNode.process 注入无效，审查确认 AgentGraph.rank 直接调用 rank_task，改在实际调用处分别注入异常和不可用原因，得到 QueryProcessError 和 RuntimeError。没有将这两类故障写成商品结论。以上 7 项不计入自动测试数。

## 判断依据与回退

第一批 43 → 47 问、19 → 23 整对，第二批 44 → 48 问、21 → 24 整对。独立变换 2748/2748。K01A 未解决，详见[分项证据、封存与命令](../evaluations/phase-19-precision.md)。已见合成题通过只允许后续受控实验。真实 U06、U09 仍待核实，未改默认入口、历史协议、数据归属或依赖。无额外生成请求、业务写入、Git 提交、推送和发布。若要回退，停止使用内部候选并关闭本期报告，原服务无需迁移。

## 回归与受托决定

在隔离环境按[复算命令](../evaluations/phase-19-precision.md)执行两次生成入口，均返回 identical。专项 447 项通过，15.59 秒。基础 `python -B -m knowledge.test.query.agent_acceptance` 16967 项通过，399.77 秒，LOCAL_CHECKS 通过，release 为 false，holdout 和 semantic 为空。基础收集后仅在 4 个代表测试函数补写原有场景号，专项已复验。按既定分组运行可选恢复与观测 456 项通过，55.08 秒，启动器 441 项通过，8.52 秒。各组不相加。保留既有 Starlette 和 langchain-community 弃用警告。

独立工作树 codex/agentic-rag 未切分支。新增 3 个服务文件、3 个评测和页面源文件、5 个只读交付文件、8 个测试文件及启动、验收、评测、规格与归档记录。更新导航和交接。验收后停止将规则当作默认升级依据，保留下一轮独立对照。未处理原站点授权受限的历史 TASK-065。

[正式规格](../../openspec/specs/scoped-constraint-review/spec.md) 的 8 个场景与[本地日期 2026-12-30 的归档](../../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/specs/scoped-constraint-review/spec.md)一致。归档前后 OpenSpec 各 128/128，11 份相关文档首轮 811 个链接可达，645 个任务、159 个需求和 575 个场景无重复，git diff --check 通过，暂存为空。

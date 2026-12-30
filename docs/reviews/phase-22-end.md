# Phase 22 · 限定反证受托验收

**2026-12-30 UTC · 技术与页面验收通过，保持内部候选，项目按用户要求暂停。** Codex 依[本次委托](delegation-2026-12-27.md)代验，未声称用户亲测。未启动后续阶段。

[启动单](phase-22-start.md) · [任务与文件清单](../../openspec/changes/archive/2026-12-30-verify-qualified-manual-restrictions/tasks.md) · [设计与门槛](../../openspec/changes/archive/2026-12-30-verify-qualified-manual-restrictions/design.md) · [评测和复算](../evaluations/phase-22-qualified.md)

## 功能验收

[本机交互报告](http://127.0.0.1:18793/) · [离线交付](../../knowledge/evaluation/reports/phase22/index.html) · [真实问答页](http://127.0.0.1:18781/front/chat.html)。报告仅监听本机回环，进程正常运行时最长至 2027-01-01 06:00 UTC。离线报告无需服务。原问答入口仍用既有默认路径，主动提交问题将调用实际模型并产生相应费用。

| 页面操作 | 验收结果 |
|---|---|
| 合成对照切换 6 个设置页和 16 种条件 | 96 个组合均显示对应问句、证据、旧判读、新判读和同组计数。相反肯定受阻，真冲突仍保留两方 |
| 切历史 U06，分别查看两轮四种初选 | 两轮均只有正向 / 正向的假设可提出限定反证。其余为拒答。仅字段版有保存的模型票，其他两版未知 |
| 切回合成页，恢复无线设置和限定一致 | 实际试用后保留默认示例。页面未显示真实手册文本或片号 |

内置浏览器逐项检查上述全部 104 个视图。两页分别检查 320、360、390、460、600、760、768、970、971、1024 像素宽度，未见页面横向溢出或按钮裁切，临时视口已恢复，控制台无报错和警告。Node DOM 另核对每个示例和假设。预览和仓库交付文件逐字节一致。根路径 200、no-store、no-referrer 和 DENY，结果文件、协议及不匹配 Host 均 404。真实问答页与健康、商品目录分别返回 200，目录 30 款，恢复开启，检查时空闲。没有在真实页面提交问题。

## 范围、变更和逐项验收

PRD-001 B1，Accepted ADR-003、004、005、006、007、009、010、012。SPEC-162。测试文件为 `knowledge/test/query/test_qualified_<中段>.py`，SC 与 TEST 同号。

| TASK | SC / TEST | 中段与代表节点 | RED、修复和复核 |
|---|---|---|---|
| 661 | 591 | rule · test_identical_scope_and_operation | 旧规则选中 326 项有 308 项不符。保留隐私过滤，将“地址”转为拒绝样例，非敏感编号用于正例。追加条件及双重否定后再现 9 项失败。限定一致、语序、角色和隐私 447 通过 |
| 662 | 592 | source · test_full_exact_bound_line | 字面基线 103 失败、7 通过。标题和前置条件另有 11 项失败。加入快照、来源、完整行、章节与补充说明检查后 161 通过 |
| 663 | 593 | review · test_rebind_only_the_complete_qualified_claim | 原复核 20 失败、133 通过。保留原语义消息、初选反证和相反意见，重新绑定获批 ref。154 通过 |
| 664 | 594 | graph · test_real_restricted_answer_with_one_direct_quote | 原图选中 29 项有 21 失败。53 项首验后追加依赖与混合工具，4 项错误触发。要求执行图实际确认独立性，57 通过。使用实际图和发布器，外部服务为替身 |
| 665 | 595 | replay · test_fixed_matrix_has_independent_labels | 旧判读在限定原句、数值说明和相反许可 3 项失败。59 通过。另按固定矩阵和两批旧模型票复核，见评测 |
| 666 | 596 | evidence · test_hypotheses_never_masquerade_as_recovered_votes | 只核对引文摘要时选中 28 项有 22 失败。58 通过。核对原件、漏票、时序、初选假设、独占封存和损坏拒绝 |
| 667 | 597 | delivery · test_only_demonstrations_and_qualified_counts | 旧报告缺少假设说明，首轮 DOM 替身未复原隐藏状态。统一初始化页面状态后 20 通过。浏览器全量走查通过 |

新增内部 `knowledge/services/qualified_rule.py`、`qualified_review.py`，新增 `knowledge/evaluation/qualified_cases.py`、`qualified_replay.py`、`qualified_evidence.py`、`qualified_report.py`、`qualified_view.js`、`reports/phase22/` 和上述七个测试文件。另含启动、评测、验收、导航、状态与 OpenSpec。没有改动旧行为实现、既有原件、公共入口、依赖、模型配置或用户未提交的修改。

## 回归与决定

按[既有分组](phase-16-end.md)使用隔离 Python 3.12、独立临时目录、禁用 dotenv、自动加载、追踪、密钥和模型下载。插件分组使用原有 phase9、otel、sqlite 依赖与 RECOVERY_SQLITE_TEST=1。

```powershell
$tests = (Get-ChildItem knowledge/test/query/test_qualified_*.py).FullName
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @tests
python -B -m knowledge.test.query.agent_acceptance
$launchers = (Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
python -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no @launchers
```

专项 956 通过，28.35 秒。基础 19404 通过，503.17 秒。恢复及观测 456 通过，56.87 秒。启动器 441 通过，9.72 秒。四组重叠，不能累加。保留既有 Starlette 和 langchain-community 弃用提醒。LOCAL_CHECKS 通过，release 关闭，holdout 和 semantic 均为空。

前后真实来源和离线复算一致。矩阵 2304/2304，两批已见题仍为 47/48 和 48/48。未验证新商品或最新真实问答准确率，不把 U06 假设计为已改对。已见 K01A 误拒、上期 U08 排名后移和三个共用目标的截断仍保留。撤回只需停用内部候选和报告。没有新模型调用、迁移、业务数据写入、提交、推送或发布。保留历史 TASK-065 原址验收限制，不绕过站点策略。

开发工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056。已按委托通过上述 7 项。按最新用户指令在 Phase 22 归档后暂停，不安排下阶段开发。

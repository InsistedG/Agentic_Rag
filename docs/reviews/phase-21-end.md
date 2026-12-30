# Phase 21 · 原句辅助重排验收

**2026-12-30 UTC · 工程、内部候选和页面受托通过，默认入口保持不变。** 依[本次委托](delegation-2026-12-27.md)由 Codex 代为进行技术和功能验收。用户没有亲测，未设独立第三方评审。[受托启动](phase-21-start.md) · [任务与文件](../../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/tasks.md) · [批准的设计与回退](../../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/design.md) · [逐项测量、摘要和复算](../evaluations/phase-21-passages.md)

## 功能验收

[本机逐题报告](http://127.0.0.1:18792/) · [离线报告](../../knowledge/evaluation/reports/phase21/index.html) · [原问答入口](http://127.0.0.1:18781/front/chat.html)。报告仅监听本机回环，最长至 2027-01-01 06:00 UTC，进程或设备退出会提前停止。离线文件无需网络。原问答仍使用现有默认策略，主动提交真实问题将调用外部模型。验收未提交生成请求。

| 操作 | 实测结果 |
|---|---|
| 首轮 U09 第一款，在分问与整问间切换 | 分问整片原有 485/736 个正文 token，目标未进入重排保留列表。附加原句 85/85，保护后重排、归属和两个窗口都居首。整问重排第 10 → 第 1 |
| 变换组筛选补回证据，选择 U09-swap | 只有顺序颠倒与交换两款两题。后者自动定位到分问第二款，手动查看第一款仍可保持 |
| 原题切至 U08，筛选排名后移 | 重排 1 → 2，普通窗口 2 → 16，聚焦仍第 1。第一款的原文行未完整覆盖 |
| 共用题、无金标组以及空搜索 | 不重复追加评分。无金标只显示计数，无命中推断。清空筛选恢复列表 |

内置浏览器首验发现，列表标记补回的交换题仍展示第一款，且桌面保护后的表格行在首屏下方。新增 DOM 测试复现 U09-swap 错位，按选中筛选项自动定位问法和槽位，收紧小高度桌面布局。修复后逐轮点击覆盖 132 个执行位置、216 个商品视图，含 6 个补回和 12 个后移视图（含变换和重复）。复查 320、360、390、410、600、661、768、940、941、1024 像素宽度，无页面横向溢出或选中项被裁。恢复 1280 × 720，首轮 U09，完整表格在视口内。控制台无错误或警告。独立 Node DOM 测试核对 2592 个单元格。页面与交付文件逐字节相同。仅根路径 200，no-store、no-referrer、DENY 均生效。记录、协议、错误 Host 均 404。

## 范围和 TDD

PRD-001 B1，Accepted ADR-003、004、005、006、007、009、010、012。SPEC-161。测试目录为 `knowledge/test/query`，下列缩写对应 `test_passage_<缩写>.py`。SC 与 TEST 同号。未改默认路径、历史首批、公共契约、SDK、依赖和原始标注。

| TASK | SC / TEST | 代表节点 | 观察到的失败和修复验收 |
|---|---|---|---|
| 654 | 584 | lines · test_long_tail_remains_original | 旧窗口 30 失败、44 通过，技术词与控制分隔扩展另有 15 失败。补齐完整行、偏移与控制符过滤后 89 通过 |
| 655 | 585 | rank · test_promotion_is_lossless_and_scoped | 不提序基线 74 失败、7 通过。检查身份、融合类型、归属与时限。满额保护、错误分数与超时等 91 通过 |
| 656 | 586 | agent · test_keep_planner_and_rescue_real_sources | 旧路径 18 失败、21 通过。修正单槽补查替身票数。真实 LangGraph 和替身服务 44 通过，原计划、引文、权限和首次执行预算保留 |
| 657 | 587 | tokens · test_offset_and_token_budget | 以原文存在视为可见时，选中 109 个测试中 82 失败。分词边界等 139 通过。还使用本机真实分词器对照 36 个整问和 12 个分问原题槽位 |
| 658 | 588 | metrics · test_independent_gates | 第 20 期判据投影选中 70 项有 44 项失败，冻结协议也缺配置。初版 3 个测试构造有误，改成实际已命中位置和已核验归属。新增逐槽及容量边界后 216 通过 |
| 659 | 589 | run · test_one_retrieval_two_projections_per_position | 原探针选中 36 项有 21 项失败。合成前缀过短导致分问未截断，补足合成测试。183 通过。再经真实只读取证复核 |
| 660 | 590 | delivery · test_only_measurement_fields | 原报告协议和耗时字段两项失败。报告 18 通过。浏览器另查出交换题定位错误，补测试先失败再修复，已复验 |

新增业务候选为 `knowledge/services/passage_rank.py` 和 `passage_agent.py`，仅供内部调用。新增 `knowledge/evaluation/passage_tokens.py`、`passage_benchmark.py`、`passage_report.py`、`passage_view.js`、`reports/phase21/`、`knowledge/test/live_phase21_probe.py` 和上述七个测试文件。另有启动、评测、验收、导航、状态与 OpenSpec 变更。原有工作树修改保持原状。

## 真实只读和恢复

旧地址上的中间件预检超时，在 VMware Tools 核实当前地址，使用进程内映射后 MongoDB、MinIO、Milvus、Neo4j 及本地分词器就绪。首批协议锁定后只运行一次。原始位置和上期一致，前后手册快照一致，两轮无技术错误、无重建、无未执行。独立标准库复算通过。没有重新发起第 17 期问答，也没有把任何真实用户输入交给探针。

接续时本机服务与旧报告已停止监听，原虚拟机仍在运行。取证后首个恢复自检使用无金标样本验证目标归属，因无目标而中止。改用有明确目标的 U06 做单独只读冒烟，服务启动后发现漏载启动器的预览插件路径。核对本次子进程、父链、创建时间、监听、健康与空闲才重启。按原启动器补入项目的 sqlite 和 mem0 临时依赖目录，重用原设备和任务目录。确认 VM_READY 30、BGE_READY、TEST_RETRIEVAL ok、MEM0_READY、RECOVERY_READY。健康与目录、页面 HTTP 200，健康空闲、无登记故障且开启恢复。还恢复了上期报告地址。没有改写配置、主动写入用户业务数据或执行迁移。未测试实际记忆写入和收费问答。

## 分组验证

采用隔离 Python 3.12、关闭 pytest 插件自动加载、dotenv、跟踪、模型下载和生成凭据。下列为仓库根目录命令，每组使用独立临时目录。插件分组沿用[既有临时可选依赖与测试范围](phase-16-end.md)。仅 TEST-588 函数说明在全量启动后补充编号，断言和实现未改，专项分组随后复验。

```powershell
$cases = (Get-ChildItem knowledge/test/query/test_passage_*.py).FullName
python -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no @cases
python -B -m knowledge.test.query.agent_acceptance
$launchers = (Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
python -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no @launchers
```

基础 18448 项通过，590.73 秒，LOCAL_CHECKS 通过，release 关闭，holdout 与 semantic 为空。恢复与观测 456 项通过，55.22 秒。启动器 441 项通过，11.52 秒。专项 780 项通过，34.36 秒。各组有重叠，不相加。保留原有 Starlette 和 langchain-community 弃用警告。第 18 至 21 期分别 34、22、66、72 项协议依赖均复核通过。

## 验收决定与回退

受托通过本阶段。每轮整问、分问均达到双款原题 12/12、变换 24/24 的聚焦覆盖，U09 及两个变换均完整。两种问法的原题 MRR 均有提升，每种都新增 4 个完整短语，含 U09 第一款。附加耗时 P95 为 206.159、213.759 毫秒。完整行仍有一处缺口，U08 后移，且共用路径还有被截断的目标。因此仅允许下一次独立内部验证。未验证真实动态规划、语义复核、最终答案、生产发布或跨商品泛化。回退停用内部候选和报告即可，不改动原业务数据。下一步独立复审核对 U06 的限定语与否定效力，保持技术与业务结论分离。历史 TASK-065 原址待验仍保留。

工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056。未提交、推送或发布。

# 项目交接

**2026-12-30 UTC · [Phase 23 已受托验收交付](reviews/phase-23-end.md) · [逐题报告](../knowledge/evaluation/reports/phase23/index.html) · [详细结果](evaluations/phase-23-blind.md) · [SPEC-163](../openspec/specs/unseen-manual-selection/spec.md) · [归档](../openspec/changes/archive/2026-12-31-evaluate-agent-versions-on-unseen-manuals/tasks.md)**

100 题、三版两轮共 600 个位置已全部执行，9 个技术失败计入分母。A 默认版 145/200，B 强对照 174/200，C 新候选 173/200。B 首轮有两次规划拒绝，C 有一次错误肯定。均未达替换门槛，默认不变，不作生产发布。原批与续测不能重跑。12 份新手册仅在隔离评测中使用，测试索引和图节点已清理，原 30 款目录及独立问答已恢复。共 1,749 次有用量回执的请求，按既有口径估算 0.224707 美元。

[盲测报告](http://127.0.0.1:18794/) · [原问答页](http://127.0.0.1:18781/front/chat.html)。本机离线包位于开发工作树的 knowledge/temp_data/delivery/Shopkeeper-Brain-Phase23.zip。基础 20120、恢复和观测 456、启动器 441、最终专项 718 通过，分组重叠不累加。累计 676/677，历史 [TASK-065 原址页面](reviews/phase-4-end.md)仍待验。本阶段未切换默认入口，未启动 Phase 24。验收后用户授权将本工作树提交并推送至 [GitHub 项目分支](https://github.com/InsistedG/Agentic_Rag/tree/codex/agentic-rag)。以下为历史记录。

**2026-12-30 UTC · [Phase 23 受托启动](reviews/phase-23-start.md) · [分项任务](../openspec/changes/archive/2026-12-31-evaluate-agent-versions-on-unseen-manuals/tasks.md)**　用户选择 B，授权搜索厂商 PDF，在 VMware 建立专用临时 Milvus 集合和隔离 Neo4j 测试数据，验完只清理本批。三版两轮 100 个新问题，独立记录费用、失败和实际证据，禁止切换默认。

**2026-12-30 UTC · [Phase 22 受托通过并暂停](reviews/phase-22-end.md) · [限定反证](../knowledge/evaluation/reports/phase22/index.html) · [评测](evaluations/phase-22-qualified.md) · [SPEC-162](../openspec/specs/qualified-manual-restrictions/spec.md) · [归档](../openspec/changes/archive/2026-12-30-verify-qualified-manual-restrictions/tasks.md)**

用户要求做完当前阶段后停止。Phase 22 已完成 7/7 项，未启动 Phase 23。历史累计 666/667 项，唯一未勾选项为 [Phase 4 TASK-065 原址页面验收](reviews/phase-4-end.md)，受浏览器站点权限限制。任务计数不能作为生产就绪比例。独立开发工作树 codex/agentic-rag 未提交、未推送，默认服务未切换。

| 当前进度 | 已经核实 | 仍有限制 |
|---|---|---|
| [智能手册问答](http://127.0.0.1:18781/front/chat.html) | [真实 Agent](reviews/phase-8-end.md) 连接 DeepSeek、本机 BGE 和 VMware，目录 30 款。检查时 Mem0 和 [SQLite 恢复](reviews/phase-9-end.md)可用 | 实际提交问题会调用收费模型。MongoDB 恢复仅有隔离实验，未验收生产高可用 |
| [历史真实问答](reviews/phase-17-end.md) | 同目录新问题首轮，默认 14/20，Phase 13 对照 17/20，Phase 16 候选 7/20 | 第二轮有 6 个技术故障、8 个未执行。与[此前 20 题两轮](reviews/phase-13-end.md)分开统计，不是当前候选准确率 |
| [本地重排](evaluations/phase-21-passages.md) | 132 个位置均完成。双款分问原题聚焦窗口 11/12 → 12/12，变换 22/24 → 24/24 | 完整行 11/12。U08 一款排名后移。未评测真实最终答复 |
| [限定复核](evaluations/phase-22-qualified.md) | 合成 1872/2304 → 2304/2304。两批历史评分保持 47/48、48/48。U06 原件可回查 | 4 种初选假设只有 1 种能给出限定反证，真实初选未知。K01A 仍误拒 |
| 技术验收 | 基础 19404、恢复与观测 456、启动器 441、专项 956 分组通过，不累加 | release 关闭，最新候选缺独立新商品、真实语义、时延和成本验证 |

**2026-12-30 UTC · [Phase 22 受托启动](reviews/phase-22-start.md) · [分项任务](../openspec/changes/archive/2026-12-30-verify-qualified-manual-restrictions/tasks.md)**　优先解决已选中原句中带“通常”等限定的修改限制。保留原语义请求、限定词与来源。不改主入口，不新增外部模型请求。

**2026-12-30 UTC · [Phase 21 受托通过，限内部验证](reviews/phase-21-end.md) · [逐题补证](../knowledge/evaluation/reports/phase21/index.html) · [实测](evaluations/phase-21-passages.md) · [SPEC-161](../openspec/specs/grounded-passage-reranking/spec.md) · [归档](../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/tasks.md)**　真实只读 132/132，无故障、无生成。整问和分问的双款原题聚焦覆盖均为 12/12，完整行覆盖 11/12，U08 有后移。附加保护 P95 分别 206 和 214 毫秒。默认问答已恢复。基础 18448、插件 456、启动器 441、专项 780 通过。659/660，历史 TASK-065 仍待验。下一步核对限定语与反证，先做独立复审。

**2026-12-29 UTC · [Phase 21 受托启动](reviews/phase-21-start.md) · [任务](../openspec/changes/archive/2026-12-30-protect-reranking-with-grounded-passages/tasks.md)**　完整原句辅助长片重排。保留原始检索计划和全部已归属候选。复用真实只读路径，冻结前先验证来源、预算、原始分词边界与故障，禁止新的生成请求或切换默认。

**2026-12-29 UTC · [Phase 20 工程与页面受托通过，分问不采用](reviews/phase-20-end.md) · [逐题对照](../knowledge/evaluation/reports/phase20/index.html) · [实测](evaluations/phase-20-individual.md) · [SPEC-160](../openspec/specs/individual-manual-retrieval/spec.md) · [归档](../openspec/changes/archive/2026-12-30-measure-individual-manual-retrieval/tasks.md)**　本地 BGE 与 VMware 只读，132/132，0 个故障、0 次生成。原题按款可见 12 → 11，变换 24 → 22。U09 在重排丢失，保留原默认。专项 701、基础 17668、插件 456、启动器 441 通过。652/653，历史 TASK-065 待验。下一步核实长片尾部证据。

**2026-12-29 UTC · [Phase 20 受托启动](reviews/phase-20-start.md) · [任务](../openspec/changes/archive/2026-12-30-measure-individual-manual-retrieval/tasks.md)**　双款分问与整问逐层对照，先冻结再用本地 BGE 和 VMware 只读取证。计划 132 个位置，禁止新增生成请求，暂不改变默认服务。

**2026-12-29 UTC · [Phase 19 受托通过](reviews/phase-19-end.md) · [同票报告](../knowledge/evaluation/reports/phase19/index.html) · [评测](evaluations/phase-19-precision.md) · [SPEC-159](../openspec/specs/scoped-constraint-review/spec.md) · [归档](../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/tasks.md)**　两组已见题答对 43 → 47 和 44 → 48，K01A 仍错。2748 组变换通过，0 次新增模型请求，默认问答未变。基础 16967、插件 456、启动器 441 通过。已验 644/645，历史 TASK-065 仍待验。下一步单独核实双款检索与选证。

**2026-12-29 UTC · [Phase 19 受托启动](reviews/phase-19-start.md) · [任务](../openspec/changes/archive/2026-12-30-preserve-scoped-review-with-constraint-checks/tasks.md)**　以 Phase 13 为对照，精确判定时长，核对局部与整体、必要条件和方向，缺比较对象时主动澄清。仅内部实验，不改默认，不新增模型请求。

**2026-12-29 UTC · [Phase 18 受托通过](reviews/phase-18-end.md) · [取证复验](evaluations/phase-18-recovery.md) · [SPEC-158](../openspec/specs/local-bge-recovery/spec.md) · [归档](../openspec/changes/archive/2026-12-30-isolate-local-bge-recovery/tasks.md)**　本地 BGE 显式隔离已验证。127 个正常位置、1 个预期失败、6 个恢复后位置全部符合预期，1 次重建 28.17 秒。未复现驱动故障。生成请求 0，原入口已恢复，不切换默认。已登记完成 636/637，历史 TASK-065 仍受浏览器原址权限限制。

**2026-12-29 UTC · [Phase 7.104 内部补验通过](reviews/phase-7.104-end.md) · [接口清单对照](evaluations/phase-7.104-port-conflicts.md) · [SPEC-144](../openspec/specs/port-conflict-coverage/spec.md) · [归档](../openspec/changes/archive/2026-12-30-protect-port-count-conflicts/tasks.md)**　临界预算按实际字符编码计量，512 组中能核验冲突的从 224 组增加到 512 组。Phase 4 TASK-065 仍待验。

独立工作树 codex/agentic-rag 的历史补验以 [Phase 17](reviews/phase-17-end.md) 为当时的业务基线。保留首批真实问答的 6 个故障和 8 个未执行位置，单独验证恢复。

**2026-12-29 UTC · [Phase 17 工程与页面受托通过，候选不采用](reviews/phase-17-end.md) · [逐题对照](../knowledge/evaluation/reports/phase17/index.html) · [首批实测](evaluations/phase-17-live.md) · [SPEC-157](../openspec/specs/fresh-manual-trial/spec.md) · [归档](../openspec/changes/archive/2026-12-30-validate-field-review-on-fresh-evidence/tasks.md)**

同目录 20 问三版两轮，首轮默认 14、Phase 13 为 17、Phase 16 为 7。第二轮连续取证异常，两次冷却后停派。共 106 个业务判断、6 次故障、8 个未执行，不能作整体比较。合成新题候选 28/48，较强对照 44/48。收录 460 次模型回执、134 条候选和 91 条发布引文回查。专项 330、基础 16265、插件 456、启动器 441 分组通过。625/630，另复核原 TASK-065、528 至 531。默认与生产不变。下一步独立定位取证中断与误拒。

**2026-12-29 UTC · [Phase 17 受托启动](reviews/phase-17-start.md) · [任务](../openspec/changes/archive/2026-12-30-validate-field-review-on-fresh-evidence/tasks.md)**　新样例下对照同票复核与同目录真实问答，先封存再派发，默认不变。

**2026-12-29 UTC · [Phase 16 工程和页面受托通过，待新题检验](reviews/phase-16-end.md) · [开发回放](evaluations/phase-16-replay.md) · [诊断页](../knowledge/evaluation/reports/phase16/index.html) · [SPEC-156](../openspec/specs/manual-answer-fields/spec.md) · [归档](../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/tasks.md)**

复用 Phase 15 已见合成 48 问的原模型标签。43/48 → 47/48，整对 19/24 → 23/24，错误肯定 1 → 0，误拒 4 → 1。剩余录音时限原模型与换算相反，保留拒答。本轮新增外部调用 0。专项 1410、基础 15936、插件 456、启动器 441 分组通过。累计 617/622，原 TASK-065、528 至 531 保留。默认与生产不变。下一步受托独立审批新样例检验。

**2026-12-29 UTC · [Phase 16 启动记录](reviews/phase-16-start.md) · [任务](../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/tasks.md)**　在相同模型判断下核验原句是否足以回答所问属性，处理精确边界和动作分支。仅开发回放，不重发付费位置，不切换默认。

**2026-12-29 UTC · [Phase 15 工程与页面受托通过，候选未采用](reviews/phase-15-end.md) · [启动](reviews/phase-15-start.md) · [实测](evaluations/phase-15-live.md) · [交互报告](../knowledge/evaluation/reports/phase15/index.html) · [SPEC-155](../openspec/specs/manual-clause-review/spec.md) · [归档](../openspec/changes/archive/2026-12-29-reduce-manual-overrefusal/tasks.md)**

仅比较固定合成原句的复核。Phase 13、14、15 各 43/48、32/48、43/48，整对 19、9、19。三版均无技术失败。候选误拒 4、错误肯定 1、同价成本为 Phase 14 的 133.58%。147 次回执完整，估算 0.006515916 美元。K20B 误采没有盘符的安装前提，另有单位、问法和动作分句误拒。保留原件，不重发。默认与生产状态不变。专项 796、基础 14526、插件 456、启动器 441 分组通过。累计 610/615，后续按委托独立审核。

**2026-12-29 UTC · [Phase 14 工程与页面受托通过，候选未采用](reviews/phase-14-end.md) · [启动与复审](reviews/phase-14-start.md) · [实测](evaluations/phase-14-live.md) · [单文件实验室](../knowledge/evaluation/reports/phase14/index.html) · [SPEC-154](../openspec/specs/manual-constraint-decisions/spec.md) · [归档](../openspec/changes/archive/2026-12-29-reason-over-manual-constraints/tasks.md)**

默认、Phase 13、Phase 14 在同目录 20 题两轮各 24/40、30/40、20/40。候选限制每轮 1/6，未出现错误肯定，20 次核验拒绝。条件 8/16 对。425 次调用全部有回执，估算 0.045454044 美元，原文回查 116/116。原件全部封存，不补题或改签。缺证通过数通过独立 by_kind 获取。核验时发现过度拒绝，优先复查明确禁止、建议类事实、量词及带编号参数的范围。缺独立新商品与语义校准，保留默认，生产关闭。专项 561、基础 13730、插件 456、启动器 441 各组通过，累计 601/606，原 TASK-065 和 528 至 531 保留。用户已续授受托验收、修复和逐阶段推进，各阶段独立记录。

**2026-12-29 · [Phase 13 工程和页面受托验收通过，真实评测完成，保留默认 Agent](reviews/phase-13-end.md) · [启动与复审](reviews/phase-13-start.md) · [逐题报告](../knowledge/evaluation/reports/phase13/index.html) · [实测与费用](evaluations/phase-13-live.md) · [SPEC-153](../openspec/specs/live-inference-reliability/spec.md) · [归档](../openspec/changes/archive/2026-12-29-harden-live-inference/tasks.md)**

独立树 codex/agentic-rag，基点 596291512。独立手册模型请求具备 14 秒全程上限、关流、逐笔用量与单实例熔断。首次 402 已保留，额度恢复后完成原先未执行的五批实测。三版各测 20 题两轮，默认、Phase 12、Phase 13 分别通过 26/40、34/40、36/40。问答 365 次调用均有回执，原片回查 111/111 一致。全部评测 557 次，552 次已知估价合计 0.055460880 美元，5 次费用未知。浏览器另做一次真实问答，3 次模型调用，长期记忆未开启。

两轮均漏判 R02 型号范围和 R03 测量时限，后者相对 Phase 12 退步。条件对照 10/12 对，C02 和 C07 退步。校准 C06+ 超时，参考支持数仅供诊断。保留默认策略和生产关闭状态。封存原件仅供离线复算，不重跑或调参。后续建议单独核验量词、数值边界和反问中的目标动作，另备独立标注的新商品外验。未启动下一阶段。专项 297、启动器 441、基础 13169、插件 456 分组通过，累计 591/596，既有 TASK-065、528 至 531 保留。

**2026-12-29 · [Phase 12 工程和页面受托验收通过，保留默认 Agent](reviews/phase-12-end.md) · [逐题报告](../knowledge/evaluation/reports/phase12/index.html) · [实测与费用](evaluations/phase-12-live.md) · [SPEC-152](../openspec/specs/live-constraint-verification/spec.md) · [归档](../openspec/changes/archive/2026-12-29-verify-live-constraints/tasks.md)**

独立树 codex/agentic-rag，基点 596291512。新增内部语义复核，在原核验位置区分事实依据和能力限制。旧题 10 道，默认、Phase 11、Phase 12 分别通过 5、6、9 题，裁判校准 18/18。首批新题 108 次模型派发无计量，仅 12 个本地澄清成功。单独复验记录 26/120 个位置后保护停派，未执行 94 个，未跑复验裁判。Q02、Q03 有改善，Q07 否定问法仍漏判。首批与复验封存，不合并、不补题。无法验证总体效果和性能，候选未采用，发布关闭。专项 303 项、启动器 441 项、基础 12,872 项、插件 456 项分组通过。累计 580/585，保留历史 TASK-065、528 至 531。优先核实模型完整响应稳定性，再用独立标注和新题处理否定问法及例外。未启动下一阶段。

**2026-12-29 · [Phase 11 工程受托验收通过，保留原 Agent](reviews/phase-11-end.md) · [双轮报告](../knowledge/evaluation/reports/phase11/index.html) · [实测和费用](evaluations/phase-11-live.md) · [SPEC-151](../openspec/specs/live-decision-quality/spec.md) · [归档](../openspec/changes/archive/2026-12-29-tune-live-decisions/tasks.md)**

独立树 codex/agentic-rag，基点 596291512。新留出 14 款 20 题，两轮交换顺序，现有与候选严格通过各 34/40。候选模型调用减少 15.94%，终态 P95 降低 16.91%，估算费用降低 8.06%。两轮均改善 N02，但 N12 明确限制被归为普通事实，裁判校准 11/12。拒绝切换，生产发布关闭。专项 152 项、基础 12,568 项、插件 456 项分组通过。累计 570/575 项，历史 TASK-065、528 至 531 未决。优先区分证据是否支持陈述与陈述是否否定用户要求，补充限制条件和正负控，另建新留出集。未启动下一阶段。

**2026-12-28 · [Phase 10 评测工程受托验收通过](reviews/phase-10-end.md) · [逐题报告](../knowledge/evaluation/reports/phase10/index.html) · [实测与费用](evaluations/phase-10-live.md) · [SPEC-150](../openspec/specs/live-agent-evaluation/spec.md) · [归档](../openspec/changes/archive/2026-12-28-measure-live-agent/tasks.md)**

独立树 codex/agentic-rag，基点 596291512。新留出组 20 题，原文 17/20、现有 Agent 17/20、紧凑输入候选 18/20，90 条引文均复核。候选输入降低 10.20%，估算费用降低 9.05%，终态 P95 增加 3.88%。H04 退步，原文 H07 有一次未定位的执行失败。拒绝切换默认。四题 RAGAS 忠实度主评两版均为 0.125，补归属的事后诊断均为 1.000，不能替换主评。35 项专项、12,416 项基础、456 项插件分组通过。登记 562/567，历史 TASK-065、528 至 531 未代签。后续应定位 H04/H08 的复核与覆盖问题，单独复现原文故障，校准裁判后使用新的独立题集。未启动下一阶段或开放生产。

**2026-12-28 · [Phase 9 本机单实例受托验收通过](reviews/phase-9-end.md) · [SPEC-149](../openspec/specs/live-run-recovery/spec.md) · [归档](../openspec/changes/archive/2026-12-28-recover-live-agent/tasks.md) · [实测与回退](evaluations/phase-9-recovery.md)**

开发树 codex/agentic-rag，基点 596291512。[智能手册问答](http://127.0.0.1:18781/front/chat.html)增加可选的 SQLite 恢复查询，原标签接续，30 分钟有效，支持规划后暂停、显式继续和取消。真实跨服务重启及两组偏好隔离通过。固定开发题最终 3/3，引用回查 8/8。基础组 12381、插件组 456（含专项 30），首次建库锁冲突修正后带偏好场景另复验 32/32。OpenSpec 严格校验 118/118，共登记 556/561 项，历史 TASK-065、528 至 531 未代签。VMware MongoDB 单机，独立临时副本集插件仍有 10 项风险。未启用生产恢复，未切换主入口。下一阶段待独立立项，保留集、语义、性能和成本门槛仍待验证。

**2026-12-28 · [Phase 8 已受托验收并归档](reviews/phase-8-end.md) · [SPEC-148](../openspec/specs/live-agent-query/spec.md) · [本机智能问答](http://127.0.0.1:18781/front/chat.html) · [实测和限制](evaluations/phase-8-live.md)**

独立工作树 codex/agentic-rag。已修正对比度和型号澄清、全角隐私识别、原文显示模式筛选、智能流记忆资格及断线提交边界。专项 72、关联 206、基础 12381、插件 426 分组通过。旧服务首轮 0/3，重启后恢复，根因未确认。修复版两轮固定题均 3/3，各回查 9/9。范围为本机手册页，未切换原应用，无独立保留集质量结论。共登记 547/552 项，历史 TASK-065、TASK-528 至 531 仍独立待验。归档后 OpenSpec 严格检查 117/117。未启动 Phase 9，未开放生产准入。

**2026-12-28 · [Phase 8 技术验收通过，待页面功能验收](reviews/phase-8-end.md) · [智能手册问答](http://127.0.0.1:18781/front/chat.html) · [真实对照与限制](evaluations/phase-8-live.md)**

独立工作树 codex/agentic-rag。已按[启动范围](reviews/phase-8-start.md)在真实手册页统一普通和授权偏好查询，使用规则与模型路由、按商品规划、受控多路取证、补查、复核与 SSE。页面默认智能查询，保留原文对照。最终三题 3/3，原文回查 9/9，未做保留集效果验收。专项 55、关联 189、基础 12364、插件 426 分组通过，OpenSpec 严格检查 117/117。共登记 547/552 项。历史 TASK-065 和 TASK-528 至 531 仍单独待验。未归档本阶段，默认主应用及生产准入不变。

**2026-12-28 · [Phase 7.107 长期购物偏好受托验收](reviews/phase-7.107-end.md) · [本机手册页](http://127.0.0.1:18781/front/chat.html) · [操作、模型调用与复验](evaluations/phase-7.107-profile.md)**

独立工作树 codex/agentic-rag。浏览器授权后支持六类偏好的提取、Mem0 语义检索、规划、纠错、遗忘和停用。已用真实 DeepSeek、本地 BGE、VMware 完成浏览器走查和服务重启复验，体验页保持未开启。专项 134、基础 12309、插件 426 分组通过。已登记 539/544 项。Phase 4 TASK-065 与 Phase 7.104 TASK-528 至 531 仍单独待验。未切换默认查询或开放生产准入。账户身份、跨设备同步和环境升级保留为后续独立范围。

**2026-12-28 · [Phase 7.106 Mem0 长期商品偏好受托验收](reviews/phase-7.106-end.md) · [真实手册页](http://127.0.0.1:18781/front/chat.html) · [重启、存储与实测](evaluations/phase-7.106-memory.md)**

独立工作树 codex/agentic-rag。用户指定最新 Mem0，已在本机独立问答页接入 OSS 2.2.1。只记主动保存的一款或两款商品，限同一浏览器 30 天。真实页面已重启复验并清掉测试选择。基础 12241、插件 426 分组通过。已登记任务 534/539。未改变默认入口、登录用户记忆或生产准入。仍待单独验收的为 Phase 4 TASK-065 和 Phase 7.104 TASK-528 至 531。后续如需账户级长期记忆，须先明确可信身份来源和授权范围。

**2026-12-28 · [Phase 7.105 真实商品手册问答受托验收](reviews/phase-7.105-end.md) · [打开本机页面](http://127.0.0.1:18781/front/chat.html) · [重启与实测说明](evaluations/phase-7.105-live.md)**

本次用户指定 DeepSeek Flash、本地 BGE 与 VMware，只读目录可查 30 款。独立工作树 codex/agentic-rag，未切换默认查询。基础 12212、插件 426 分组通过。已有任务 530/535，Phase 4 的 TASK-065 与 Phase 7.104 的 TASK-528 至 531 仍待单独验收。生产准入关闭。

**2026-12-27 · [Phase 7.104 受托启动](reviews/phase-7.104-start.md) · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.103 手册上下文多轮回归受托验收](reviews/phase-7.103-end.md) · 已登记任务 526/527 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.102 指定模式说明与折行受托验收](reviews/phase-7.102-end.md) · 已登记任务 522/523 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.101 手册首句全称异议受托验收](reviews/phase-7.101-end.md) · 已登记任务 518/519 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.100 评测整组复核受托验收](reviews/phase-7.100-end.md) · 已登记任务 514/515 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.99 双屏会话实验室受托验收](reviews/phase-7.99-end.md) · 已登记任务 510/511 · 生产准入关闭 · Phase 4 独立页待验**

当前可试[双屏会话实验室](http://127.0.0.1:18780/front/chat.html)。D1 换频、D6 异议，比较 D7 和 D8 的当前设备。12 月 28 日约 04:42 到期，可按[说明](engineering/agent-checks.md#双屏会话实验室)重新启动。[体验记录](evaluations/phase-7.99-b1-lab.md)。

**2026-12-27 · [Phase 7.98 全称显示条款受托验收](reviews/phase-7.98-end.md) · 已登记任务 506/507 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.97 设备写入资格受托验收](reviews/phase-7.97-end.md) · 已登记任务 502/503 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.96 目录单步补查受托验收](reviews/phase-7.96-end.md) · 已登记任务 498/499 · 生产准入关闭 · Phase 4 独立页待验**

当前可试[单步补查工作台](http://127.0.0.1:18779/front/chat.html)。选择 H1 / D2 / S5 / S6，1080p、75 Hz，核对两次定向补查和 S6 的图谱原片。12 月 28 日约 03:56 到期。[实测和限制](evaluations/phase-7.96-host.md)。

**2026-12-27 · [Phase 7.95 双屏手册异议修复受托验收](reviews/phase-7.95-end.md) · 已登记任务 494/495 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.94 单步增量计划受托验收](reviews/phase-7.94-end.md) · 已登记任务 490/491 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.93 评测分区交叉检查受托验收](reviews/phase-7.93-end.md) · 已登记任务 486/487 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.92 目录会话提交上限受托验收](reviews/phase-7.92-end.md) · 已登记任务 482/483 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.91 双屏扩展坞对比页受托验收](reviews/phase-7.91-end.md) · 已登记任务 478/479 · 生产准入关闭 · Phase 4 独立页待验**

当前可试[双屏扩展坞对比页](http://127.0.0.1:18778/front/chat.html)。用 D1 与 D2 对照 75 Hz 和 60 Hz，再试 D3 与 D5 的缺证和冲突。合成资料、模拟规划与检索。[启动与复验](engineering/agent-checks.md#双屏扩展坞对比)。

**2026-12-27 · [Phase 7.90 同条件双扩展坞独立取证受托验收](reviews/phase-7.90-end.md) · 已登记任务 474/475 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.89 双屏目录会话预览受托验收](reviews/phase-7.89-end.md) · 已登记任务 470/471 · 生产准入关闭 · Phase 4 独立页待验**

当前可试[双屏核验页](http://127.0.0.1:18777/front/chat.html)。D1 在 75 Hz 为否，改为 60 Hz 为是。D3 缺证，D5 存在冲突。合成资料与模拟检索。[启动方式](engineering/agent-checks.md#双屏目录会话)。

**2026-12-27 · [Phase 7.88 目录会话到期清理受托验收](reviews/phase-7.88-end.md) · 已登记任务 465/466 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.87 目录会话隔离交付受托验收](reviews/phase-7.87-end.md) · 已登记任务 461/462 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.86 按目录多轮取证受托验收](reviews/phase-7.86-end.md) · 已登记任务 456/457 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.85 双频手册会话启动器受托验收](reviews/phase-7.85-end.md) · 已登记任务 451/452 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.84 临时向量库删除设置实验受托验收](reviews/phase-7.84-end.md) · 已登记任务 447/448 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.83 Mem0 删除残留实验受托验收](reviews/phase-7.83-end.md) · 已登记任务 443/444 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.82 当前会话影子对照受托验收](reviews/phase-7.82-end.md) · 已登记任务 439/440 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.81 双频手册会话核验受托验收](reviews/phase-7.81-end.md) · 已登记任务 435/436 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.80 会话显示条件更正受托验收](reviews/phase-7.80-end.md) · 已登记任务 431/432 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.79 上下文预算与引用覆盖受托验收](reviews/phase-7.79-end.md) · 已登记任务 427/428 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.78 受限补查工具选择受托验收](reviews/phase-7.78-end.md) · 已登记任务 423/424 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.77 手写双屏问题与条件追问受托验收](reviews/phase-7.77-end.md) · 已登记任务 419/420 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.76 手册原文页启动器受托验收](reviews/phase-7.76-end.md) · 已登记任务 414/415 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.75 整片手册和引文核验页受托验收](reviews/phase-7.75-end.md) · 已登记任务 411/412 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.74 手册完整交付受托验收](reviews/phase-7.74-end.md) · 已登记任务 407/408 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.73 真实切片首轮配对受托验收](reviews/phase-7.73-end.md) · 已登记任务 403/404 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.72 双频工作台启动器受托验收](reviews/phase-7.72-end.md) · 已登记任务 399/400 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.71 手册标题与原句核对受托验收](reviews/phase-7.71-end.md) · 已登记任务 395/396 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.70 同片多种模式受托验收](reviews/phase-7.70-end.md) · 已登记任务 391/392 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.69 双频工作台受托验收](reviews/phase-7.69-end.md) · 已登记任务 387/388 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.68 完整候选链受托验收](reviews/phase-7.68-end.md) · 已登记任务 383/384 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.67 按条件保护反证受托验收](reviews/phase-7.67-end.md) · 已登记任务 379/380 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.66 同型号干扰实验验收，质量未通过](reviews/phase-7.66-end.md) · 已登记任务 375/376 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.65 手写问题受托验收](reviews/phase-7.65-end.md) · 已登记任务 371/372 · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.64 刷新率对照受托验收](reviews/phase-7.64-end.md) · 已登记任务 367/368 · 生产准入关闭 · Phase 4 独立页待验**

### 交接快照

|范围|已经核对|仍有边界|
|---|---|---|
|[七个主阶段](roadmap/README.md)|1、2、3、5、6、7 已分别按本地范围验收。4 已完成 14/15。|Phase 4 原址 TASK-065 受内置浏览器的权限策略限制，不能用别的页面抵扣。|
|用户入口|[会话切换双频手册](http://127.0.0.1:18776/front/chat.html)可试填更正，并与[仅有 75Hz 的会话](http://127.0.0.1:18775/front/chat.html)对照。[手写双频问题](http://127.0.0.1:18774/front/guide.html)可逐项补充条件，模拟检索。[手册原文](http://127.0.0.1:18773/front/chat.html)可展开查看整片和高亮引文。[双频核验](http://127.0.0.1:18772/front/chat.html)可选 60 或 75 Hz，固定规划。[手写问题](http://127.0.0.1:18771/front/ask.html)先识别并确认。与[五题工作台](http://127.0.0.1:18771/front/chat.html)支持本机 Qwen、Milvus Lite 和 BGE。另有[记忆](http://127.0.0.1:18765/front/chat.html)和[恢复](http://127.0.0.1:18766/front/chat.html)的隔离演示。|候选功能分开验证。[默认应用](../knowledge/api/app.py)中原有查询入口仍装配原四路图，未切换线上流量。|
|规划与证据|[真实规划实验](evaluations/phase-7.62-planner.md)测试模型首次生成、授权、DAG 和交付。[双频对照](evaluations/phase-7.64-modes.md)核对按条件重新取证。[真实 Markdown 切片](evaluations/phase-7.73-markdown.md)在本机 BGE 和 Milvus Lite 上完成八题首轮引文对照与[完整交付](evaluations/phase-7.74-markdown-delivery.md)。|五题参与过提示调整，首轮只允许向量，HyDE 文本为合成。双频对照用固定规划。真实业务保留集、动态选工具收益和生产成本待验。|
|上下文覆盖|[有限窗口配对](evaluations/phase-7.79-context.md)中，按真实引用字节选择可同时放下的两项目标，636 字节下从 102/128 到 128/128。|合成资料、模拟写作。字节计量不等同于推理 token。|
|补查选择|[20 组离线对照](evaluations/phase-7.78-scoped-fallback.md)中，D3 和 D4 仅获图谱授权时可以合法补查，结果分别为资料不足和否决。|固定规划和替身客户端。无权查任何新渠道时仍阻止全批。|
|记忆与恢复|[当前会话的只读对照](evaluations/phase-7.82-current-shadow.md)复核同代更正与遗忘。[多轮更正与遗忘](reviews/phase-5-end.md)及[SQLite 恢复](reviews/phase-6-end.md)通过合成验证。|[Mem0 删除实测](evaluations/phase-7.83-mem0-history.md)发现内存历史重开后为空，但向量库文件仍含更正后的合成标记，真实写入关闭。[单机 MongoDB](reviews/phase-7.20-end.md)检查点 22 项中 10 项未满足。|

本次本机核验分支为 `codex/agentic-rag-context-sessions-verified`，上版 `codex/agentic-rag-manual-notices-verified`。两个受托验收范围见各阶段记录，未推送。已登记任务数不表示产品完成率。

### 最近可用的本机入口

本机 [18773 手册原文](http://127.0.0.1:18773/front/chat.html) 于 15:49:52 开始监听，预计运行至 23:49 左右。已走查八种组合。到期后双击 [start-manual-preview.cmd](../start-manual-preview.cmd)。使用 35 片合成手册与真实 CPU BGE、Milvus Lite，固定规划和模拟 HyDE。[启动与限制](engineering/agent-checks.md#在页面展开手册原文)。

本机 [18772 双频核验](http://127.0.0.1:18772/front/chat.html) 于 14:40 通过预检，预计运行至 22:40。固定规划与模拟 HyDE，真实 CPU 重排和 Milvus Lite 混合检索。限九个合成场景。到期后双击 [start-display-preview.cmd](../start-display-preview.cmd)。[只读检查](engineering/agent-checks.md#在页面切换双屏刷新率)。

**2026-12-27 · [Phase 7.63 联合工作台受托验收](reviews/phase-7.63-end.md) · [打开五题页面](http://127.0.0.1:18771/front/chat.html) · 生产准入关闭 · Phase 4 独立页待验**

本机 18771 于 13:56 重启就绪，预计运行至 21:56，之后可双击 [start-qwen-preview.cmd](../start-qwen-preview.cmd) 启动。Qwen 真实规划，Milvus Lite 实查，BGE 预编码及实时重排，手册与 HyDE 文本合成。含手写页的独立版本为 7.65，原始选题页可对照 `codex/agentic-rag-qwen-workbench-verified` 对应的 7.63 版本，详见[运行说明](engineering/agent-checks.md#在浏览器核对本机规划检索和重排)。

**2026-12-27 · [Phase 7.62 本机生成规划受托验收](reviews/phase-7.62-end.md) · [五题结果与限制](evaluations/phase-7.62-planner.md) · 生产准入关闭 · Phase 4 独立页待验**

**2026-12-27 · [Phase 7.61 工具权限受托验收](reviews/phase-7.61-end.md) · 生产准入关闭 · Phase 4 独立页待验**

| 恢复项 | 当前记录 |
|---|---|
| 当前工作树 | `codex/agentic-rag` 跟踪 `github/main`，文档工作基点 `596291512d501ca633f84f9c3893fff30e5e7056`，独立历史。开发树保留相对基线的全部差异。本机 `codex/agentic-rag-qwen-verified` 对应 7.62，`codex/agentic-rag-tool-scope-verified` 对应 7.61，`codex/agentic-rag-lite-verified` 对应 7.60，`codex/agentic-rag-display-verified` 保存 7.58，`codex/agentic-rag-bge-verified` 保存 7.57，`codex/agentic-rag-graph-verified` 保存 7.53，`codex/agentic-rag-manual-verified` 保存 7.49，`codex/agentic-rag-verified` 保存 7.43，均未推送 |
| 原始工作树 | `codex/long-term-memory`，复核 HEAD 为 `164227147b1a699fbebc99634b2a53a404e837b9`，已有暂存、未提交和未跟踪文件，本轮未修改 |
| GitHub 基线 | [InsistedG/Agentic_Rag](https://github.com/InsistedG/Agentic_Rag) 的 `main` 独立起始，使用当前检出的分支与 HEAD 核实版本。禁止推送或合并含旧配置的历史 |
| 复核补充 | 用户要求后续业务开发采用 [统一编号](engineering/identifiers.md) 并纳入 Git 版本管理。Phase 1 证据见[验收单](reviews/phase-1-end.md)，Phase 2 批准范围见[启动单](reviews/phase-2-start.md) |
| 工程规范 | 用户批准独立完成八项工程规范建设，范围见 [阶段记录](reviews/phase-0.5.md) |
| 生效规格 | [阶段治理](../openspec/specs/phase-governance/spec.md) · [评测](../openspec/specs/evaluation-baseline/spec.md) · [检索](../openspec/specs/retrieval-baseline/spec.md) · [会话](../openspec/specs/session-isolation/spec.md) · [交付](../openspec/specs/query-delivery/spec.md) |
| Phase 0.5 归档 | [提案](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/proposal.md) · [增量规格](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/specs/phase-governance/spec.md) · [设计](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/design.md) · [任务](../openspec/changes/archive/2026-12-18-establish-engineering-workflow/tasks.md) |
| 验收与授权 | 2026-12-26 批准 [Phase 1 v1.1](reviews/phase-1-start.md) 的 15 项任务与两项边界，四项退回问题已复验。2026-12-27 用户在页面交付后确认通过，见[验收单第八、九节](reviews/phase-1-end.md)。其后用户明确选择 B，完整批准 Phase 2 本地实施与隔离验证 |
| 设计入口 | [PRD-001](prd/PRD-001-agentic-rag-product-assistant.md) · [架构导读](architecture/README.md) · [评测设计](evaluations/README.md) · [路线图](roadmap/agentic-rag-roadmap.md) · [模块迁移](roadmap/module-migration-plan.md) |
| Phase 1 归档 | `establish-reliable-rag-baseline` · [提案](../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/proposal.md) · [增量](../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/specs/) · [设计](../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/design.md) · [任务](../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/tasks.md) |
| 验收分工 | 依据[本次用户委托](reviews/delegation-2026-12-27.md)，本次连续工作由 Codex 代审和验收，按阶段单独立项。见[执行规范](engineering/acceptance.md) |
| Phase 1 验证与范围 | [验收单](reviews/phase-1-end.md) · [隔离基线和逐题对照](evaluations/phase-1-baseline.md) · 104 项离线测试通过，含新增 20 项页面相关用例，1 条已有弃用警告。两侧各回放 25 题。此前获准检查 VMware 中间件，探针当时显示主要服务已运行。真实检索、数据库集成与模型质量仍待验证 |
| Phase 1 技术验收 | 原脚本 11 种组合通过。归档前重跑 104 passed、0 failed、0 skipped，1 条已有弃用警告。35 个文件指纹与交付一致。Phase 1 归档后 5 份正式规格通过严格校验，新增的 10 条需求与 30 个场景全部比对一致 |
| Phase 2 归档 | `introduce-governed-retrieval` · [提案](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/proposal.md) · [增量](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/) · [设计](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md) · [任务](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md) |
| Phase 3 归档 | [启动](reviews/phase-3-start.md) · [验收](reviews/phase-3-end.md) · [规格](../openspec/specs/agent-planning/spec.md) · [任务](../openspec/changes/archive/2026-12-27-introduce-agent-planning/tasks.md)。538 项离线回归通过，32 条合成路径与页面复验通过，未切换默认图。 |
| Phase 4 复核 | [配对结果](evaluations/phase-4-comparison.md) · 14/15，真实浏览器仍受策略限制，保留活动变更 |
| Phase 7.61 归档 | [启动](reviews/phase-7.61-start.md) · [验收](reviews/phase-7.61-end.md) · [任务](../openspec/changes/archive/2026-12-27-restrict-plans-to-host-tools/tasks.md) · [规格](../openspec/specs/host-tool-permissions/spec.md)。已在本机 BGE 和 Lite 绑定整批预检及单步复核。 |
| Phase 7.60 归档 | [启动](reviews/phase-7.60-start.md) · [验收](reviews/phase-7.60-end.md) · [任务](../openspec/changes/archive/2026-12-27-verify-bge-milvus-lite/tasks.md) · [规格](../openspec/specs/bge-milvus-lite/spec.md)。独占 Milvus Lite 和真实 BGE 双传输五题通过，VMware 部署仍待验证。 |
| Phase 7.59 归档 | [启动](reviews/phase-7.59-start.md) · [验收](reviews/phase-7.59-end.md) · [任务](../openspec/changes/archive/2026-12-27-bound-agent-hybrid-results/tasks.md) · [规格](../openspec/specs/agent-hybrid-batches/spec.md)。受控检索拒绝超限和多组回包。 |
| Phase 7.58 归档 | [启动](reviews/phase-7.58-start.md) · [验收与本机恢复](reviews/phase-7.58-end.md) · [任务](../openspec/changes/archive/2026-12-27-accept-explicit-display-rate/tasks.md) · [规格](../openspec/specs/explicit-display-rate/spec.md)。单轮和多轮均支持 1080p@75Hz。真实重排服务仅覆盖合成手册的 1080p 75Hz。 |
| Phase 7.57 恢复版本 | [启动](reviews/phase-7.57-start.md) · [本机 Git 与空库复验](reviews/phase-7.57-end.md)。7.54、7.55、7.56 和交接文档分四笔保存，测试环境与权重不入包。 |
| Phase 7.56 归档 | [启动](reviews/phase-7.56-start.md) · [验收](reviews/phase-7.56-end.md) · [规格](../openspec/specs/live-bge-launcher/spec.md) · [任务](../openspec/changes/archive/2026-12-27-launch-live-bge-workbench/tasks.md)。双击 [start-bge-preview.cmd](../start-bge-preview.cmd)。两次冷启动、重复启动与重用、三个浏览器场景通过。 |
| Phase 7.55 归档 | [启动](reviews/phase-7.55-start.md) · [验收](reviews/phase-7.55-end.md) · [规格](../openspec/specs/live-bge-workbench/spec.md) · [任务](../openspec/changes/archive/2026-12-27-serve-live-bge-workbench/tasks.md)。[本机 BGE](http://127.0.0.1:18770/front/chat.html)用真实重排和合成手册，已核对 26 次接口和 10 次浏览器请求。 |
| Phase 7.54 归档 | [启动](reviews/phase-7.54-start.md) · [验收](reviews/phase-7.54-end.md) · [规格](../openspec/specs/product-import-identity/spec.md) · [任务](../openspec/changes/archive/2026-12-27-guard-product-recognition/tasks.md)。识别失败不再使用文件名。两目录各 8028 项基础与 426 项插件通过，三份本机 BGE 商品请求逐字节一致。 |
| Phase 7.53 归档 | [启动](reviews/phase-7.53-start.md) · [验收](reviews/phase-7.53-end.md) · [完整恢复包说明](reviews/phase-7.53-end.md#离线恢复)。阶段 7.50 至 7.52 和本次交接分别纳入本机 Git。恢复树 1686 项专项通过，开发与原始分支不变。 |
| Phase 7.52 归档 | [启动](reviews/phase-7.52-start.md) · [验收](reviews/phase-7.52-end.md) · [规格](../openspec/specs/manual-comparison-preview/spec.md) · [任务](../openspec/changes/archive/2026-12-27-show-bge-manual-comparison/tasks.md) · [对照页](http://127.0.0.1:18769/front/compare.html)。五题已在浏览器逐题展开核对，两套目录各 7767 项基础、426 项插件通过。 |
| Phase 7.51 归档 | [启动](reviews/phase-7.51-start.md) · [验收](reviews/phase-7.51-end.md) · [规格](../openspec/specs/graph-import-preparation/spec.md) · [任务](../openspec/changes/archive/2026-12-27-guard-graph-import-preparation/tasks.md) · [核对流程](architecture/import-architecture.md)。两套目录各 7655 项基础、426 项插件通过。准备失败不清旧图，写入中断仍须逐库核对。 |
| Phase 7.50 归档 | [启动](reviews/phase-7.50-start.md) · [验收](reviews/phase-7.50-end.md) · [规格](../openspec/specs/table-agent-delivery/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-table-agent-delivery/tasks.md) · [评测](evaluations/phase-7.50-delivery.md)。真实 BGE 加合成规划，各通道五题、23 次工具、14 条引文。两套目录各 7246 项基础、426 项插件通过。 |
| Phase 7.49 归档 | [启动](reviews/phase-7.49-start.md) · [验收](reviews/phase-7.49-end.md) · [恢复步骤](reviews/phase-7.49-end.md#离线提取)。从 7.43 后逐阶段重建本机版本。恢复树 1068 项专项通过，原分支不变。 |
| Phase 7.48 归档 | [启动](reviews/phase-7.48-start.md) · [验收](reviews/phase-7.48-end.md) · [规格](../openspec/specs/manual-table-evidence/spec.md) · [任务](../openspec/changes/archive/2026-12-27-preserve-manual-table-evidence/tasks.md) · [评测](evaluations/phase-7.48-tables.md)。单行表格保留数值、单位与所属标题。D1、D2 的反向说明阻断单侧答案。两套目录各 7149 项基础、426 项插件通过。 |
| Phase 7.47 归档 | [启动](reviews/phase-7.47-start.md) · [验收](reviews/phase-7.47-end.md) · [规格](../openspec/specs/import-task-status/spec.md) · [任务](../openspec/changes/archive/2026-12-27-stabilize-import-task-status/tasks.md) · [合成演示](http://127.0.0.1:18768/front/import.html)。成功、失败、状态中断三卡并发实测通过。两套目录各 6850 基础、426 插件通过。 |
| Phase 7.46 归档 | [启动](reviews/phase-7.46-start.md) · [验收](reviews/phase-7.46-end.md) · [规格](../openspec/specs/import-chunk-receipts/spec.md) · [任务](../openspec/changes/archive/2026-12-27-guard-import-chunk-receipts/tasks.md)。回执异常停止图谱后继，需核对实际入库。真实 SDK、内存传输，未验证独立空库。两套目录各 6778 基础、426 插件通过。 |
| Phase 7.45 归档 | [启动](reviews/phase-7.45-start.md) · [验收](reviews/phase-7.45-end.md) · [规格](../openspec/specs/explicit-display-ports/spec.md) · [任务](../openspec/changes/archive/2026-12-27-bind-explicit-display-ports/tasks.md)。单轮、多轮均可先写 HDMI 屏再写 VGA 屏，两端须明确标注。双页实测通过，两套目录各 6572 项基础、426 项扩展通过。 |
| Phase 7.44 归档 | [启动](reviews/phase-7.44-start.md) · [验收](reviews/phase-7.44-end.md) · [规格](../openspec/specs/bge-answer-delivery/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-bge-answer-delivery/tasks.md) · [交付实验](evaluations/phase-7.44-delivery.md)。真实 BGE、合成规划、进程内同步及 SSE 各 5/5。两套目录各通过 6430 项基础、426 项插件。 |
| Phase 7.43 版本 | [受托范围](reviews/phase-7.43-start.md) · [验收与恢复](reviews/phase-7.43-end.md)。本地分支 `codex/agentic-rag-verified` 含 7.41 累计版、7.42 模型实测和 7.43 文档。当前分支与原目录保持，无远端变更。 |
| Phase 7.42 归档 | [启动](reviews/phase-7.42-start.md) · [验收](reviews/phase-7.42-end.md) · [规格](../openspec/specs/local-bge-validation/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-offline-bge-pipeline/tasks.md) · [实测报告](evaluations/phase-7.42-bge.md)。合成手册 45 片，5/5 判定相符。两套目录各 6294 项基础和 426 项扩展通过。 |
| Phase 7.41 归档 | [启动](reviews/phase-7.41-start.md) · [验收](reviews/phase-7.41-end.md) · [规格](../openspec/specs/manual-objection-wording/spec.md) · [任务](../openspec/changes/archive/2026-12-27-resolve-comparisons-and-manual-objections/tasks.md) · [系列澄清](../openspec/specs/series-interface-clarification/spec.md)。两种交付各 10/10、18/18、7/7。两套目录各 6176 项基础和 426 项扩展通过。 |
| Phase 7.40 归档 | [启动](reviews/phase-7.40-start.md) · [验收](reviews/phase-7.40-end.md) · [规格](../openspec/specs/manual-hertz-dissent/spec.md) · [任务](../openspec/changes/archive/2026-12-27-recognize-hertz-in-manual-dissent/tasks.md) · 两种交付各 8/8，开发及重放各 5907 项基础、426 项扩展通过。 |
| Phase 7.39 归档 | [启动](reviews/phase-7.39-start.md) · [验收](reviews/phase-7.39-end.md) · [规格](../openspec/specs/agent-chat-usage/spec.md) · [任务](../openspec/changes/archive/2026-12-27-measure-agent-chat-usage/tasks.md) · 完整 5/5，少一份为 4/5 且合计未知。两套目录各 5829 项基础和 426 项扩展通过。 |
| Phase 7.38 归档 | [启动](reviews/phase-7.38-start.md) · [验收](reviews/phase-7.38-end.md) · [规格](../openspec/specs/milvus-chunk-identity/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-milvus-chunk-identity/tasks.md) · 两种交付各 8/8。SDK 解码合成包，两套目录各 5785 项基础和 426 项扩展通过。 |
| Phase 7.37 归档 | [启动](reviews/phase-7.37-start.md) · [验收](reviews/phase-7.37-end.md) · [规格](../openspec/specs/agent-completion-ceilings/spec.md) · [任务](../openspec/changes/archive/2026-12-27-bound-agent-completion-requests/tasks.md) · 真实 SDK 与内存传输复核生成限制、并发和截断。两套目录各 5715 项基础和 426 项扩展通过。 |
| Phase 7.36 归档 | [启动](reviews/phase-7.36-start.md) · [验收](reviews/phase-7.36-end.md) · [规格](../openspec/specs/session-question-parsing/spec.md) · [任务](../openspec/changes/archive/2026-12-27-align-session-question-parsing/tasks.md) · 两种交付各从 1/12 到 12/12，浏览器抽查通过，两套目录各 5659 项基础和 426 项扩展通过。 |
| Phase 7.35 归档 | [启动](reviews/phase-7.35-start.md) · [验收](reviews/phase-7.35-end.md) · [规格](../openspec/specs/ragas-result-alignment/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-ragas-result-alignment/tasks.md) · SDK 原始两题正常，四类注入均拒绝排名。两套目录各 5548 项基础、426 项扩展通过。 |
| Phase 7.34 归档 | [启动](reviews/phase-7.34-start.md) · [验收](reviews/phase-7.34-end.md) · [规格](../openspec/specs/spoken-display-questions/spec.md) · [任务](../openspec/changes/archive/2026-12-27-recognize-spoken-display-questions/tasks.md) · 同步与 SSE 各 12/12，浏览器提交 24 次。两套目录基础 5515 项和扩展 426 项通过。 |
| Phase 7.33 归档 | [启动](reviews/phase-7.33-start.md) · [验收](reviews/phase-7.33-end.md) · [规格](../openspec/specs/semantic-trial-integrity/spec.md) · [任务](../openspec/changes/archive/2026-12-27-protect-semantic-trial-ranking/tasks.md) · 基础 5409 项、扩展 426 项，复核缺测排名、同秒并发保存和金标输入。 |
| Phase 7.32 归档 | [启动](reviews/phase-7.32-start.md) · [验收](reviews/phase-7.32-end.md) · [规格](../openspec/specs/manual-sentence-boundaries/spec.md) · [任务](../openspec/changes/archive/2026-12-27-guard-punctuated-manual-claims/tasks.md) · 同步和 SSE 各从 1/6 改善至 6/6，基础 5237 项和扩展 426 项两套复验通过。 |
| Phase 7.31 归档 | [启动](reviews/phase-7.31-start.md) · [验收](reviews/phase-7.31-end.md) · [规格](../openspec/specs/offline-collection-integrity/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-offline-collection-identity/tasks.md) · 两套目录分别通过基础 5124 项和扩展 426 项。真实 pytest 漏跑注入被拒绝。 |
| Phase 7.30 复验 | [核验范围](reviews/phase-7.30-start.md) · [验收](reviews/phase-7.30-end.md) · [源码调用图](architecture/local-agent-runtime.md)。三个体验入口、八张图与 Git 补丁复核，本阶段仅更新文档。 |
| Phase 7.29 归档 | [启动](reviews/phase-7.29-start.md) · [验收](reviews/phase-7.29-end.md) · [规格](../openspec/specs/trusted-manual-editions/spec.md) · [任务](../openspec/changes/archive/2026-12-27-bind-trusted-manual-editions/tasks.md) · 基础 5087 项、扩展 426 项，双模式版本对照与三实例隔离通过。 |
| Phase 7.28 归档 | [启动](reviews/phase-7.28-start.md) · [验收](reviews/phase-7.28-end.md) · [规格](../openspec/specs/manual-scope-selection/spec.md) · [任务](../openspec/changes/archive/2026-12-27-preserve-manual-scope-before-ranking/tasks.md) · 基础 4996 项、扩展 426 项，五组对照和两项边界、独立重放通过。 |
| Phase 7.27 归档 | [启动](reviews/phase-7.27-start.md) · [验收](reviews/phase-7.27-end.md) · [规格](../openspec/specs/interface-questions/spec.md) · [任务](../openspec/changes/archive/2026-12-27-understand-interface-comparisons/tasks.md) · 基础 4846 项、扩展 426 项，12 题两种交付及独立重放通过。 |
| Phase 7.26 复验 | [核验范围](reviews/phase-7.26-start.md) · [验收](reviews/phase-7.26-end.md)。独立 Git 基线重放，基础 4727 项、插件 426 项，仅本地恢复。 |
| Phase 7.25 归档 | [启动](reviews/phase-7.25-start.md) · [验收](reviews/phase-7.25-end.md) · [规格](../openspec/specs/workbench-citations/spec.md) · [任务](../openspec/changes/archive/2026-12-27-trace-workbench-evidence/tasks.md) · 基础 4727 项、插件 426 项，来源开关 32 次对照，内置浏览器桌面复验。 |
| Phase 7.24 归档 | [启动](reviews/phase-7.24-start.md) · [验收](reviews/phase-7.24-end.md) · [规格](../openspec/specs/workbench-lifecycle/spec.md) · [任务](../openspec/changes/archive/2026-12-27-isolate-workbench-sessions/tasks.md) · 基础 4611 项、插件 426 项。[单独启动](../start-workbench-preview.cmd)，工作台会话 30 分钟到期。 |
| Phase 7.23 归档 | [启动](reviews/phase-7.23-start.md) · [验收](reviews/phase-7.23-end.md) · [规格](../openspec/specs/agent-workbench/spec.md) · [任务](../openspec/changes/archive/2026-12-27-mount-agent-workbench/tasks.md) · [单轮工作台](http://127.0.0.1:18767/front/chat.html) 22 次浏览器操作，基础 4523 项、插件 426 项。 |
| Phase 7.22 归档 | [启动](reviews/phase-7.22-start.md) · [验收](reviews/phase-7.22-end.md) · [规格](../openspec/specs/chat-delivery/spec.md) · [任务](../openspec/changes/archive/2026-12-27-stabilize-chat-delivery/tasks.md) · 基础 4323 项，插件 426 项。历史加载、清空确认、同步和流式终态及时间显示通过复验。 |
| Phase 7.21 归档 | [启动](reviews/phase-7.21-start.md) · [验收](reviews/phase-7.21-end.md) · [规格](../openspec/specs/task-access/spec.md) · [任务](../openspec/changes/archive/2026-12-27-protect-task-access/tasks.md) · 基础 4208 项，插件 426 项。查询归属、断连重试、过期与补偿已复验。 |
| Phase 7.20 归档 | [启动](reviews/phase-7.20-start.md) · [验收](reviews/phase-7.20-end.md) · [规格](../openspec/specs/local-mongo-probe/spec.md) · [任务](../openspec/changes/archive/2026-12-27-measure-local-mongo-checkpoints/tasks.md) · 真实单节点 MongoDB 22 项实测，10 项未满足，保持 SQLite。基础 4133 项、插件 366 项 |
| Phase 7.19 归档 | [启动](reviews/phase-7.19-start.md) · [验收](reviews/phase-7.19-end.md) · [规格](../openspec/specs/agent-query-host/spec.md) · [任务](../openspec/changes/archive/2026-12-27-wire-agent-query-host/tasks.md) · 基础 4065 项，插件 366 项。显式装配单轮宿主和独立 SSE 订阅，默认入口不变 |
| Phase 7.18 归档 | [启动](reviews/phase-7.18-start.md) · [验收](reviews/phase-7.18-end.md) · [规格](../openspec/specs/spoken-memory-intent/spec.md) · [任务](../openspec/changes/archive/2026-12-27-protect-spoken-memory-intent/tasks.md) · 基础 3846 项，插件 366 项。口语保留、试探、纠正与撤回复验通过 |
| Phase 7.17 归档 | [启动](reviews/phase-7.17-start.md) · [验收](reviews/phase-7.17-end.md) · [规格](../openspec/specs/clean-agent-environment/spec.md) · [任务](../openspec/changes/archive/2026-12-27-verify-clean-agent-environment/tasks.md) · 新环境 3704 项，插件 366 项。修复 CP936 解码和 PyArrow 导入，保留原环境 |
| Phase 7.16 归档 | [启动](reviews/phase-7.16-start.md) · [验收](reviews/phase-7.16-end.md) · [规格](../openspec/specs/citation-origins/spec.md) · [任务](../openspec/changes/archive/2026-12-27-show-verified-citation-origins/tasks.md) · 5/5，基础 3674 项、插件 366 项通过，组间有重叠。 |
| Phase 7.15 归档 | [启动](reviews/phase-7.15-start.md) · [验收](reviews/phase-7.15-end.md) · [规格](../openspec/specs/manual-evidence-validity/spec.md) · [任务](../openspec/changes/archive/2026-12-27-reject-retired-manual-evidence/tasks.md) · 5/5，基础 3600 项、插件 366 项通过，组间有重叠。 |
| Phase 7.14 归档 | [启动](reviews/phase-7.14-start.md) · [验收](reviews/phase-7.14-end.md) · [规格](../openspec/specs/device-focus-expiry/spec.md) · [任务](../openspec/changes/archive/2026-12-27-refresh-expired-device-focus/tasks.md) · 5/5，基础 3458 项、插件 366 项通过，组间有重叠。 |
| Phase 7.13 归档 | [启动](reviews/phase-7.13-start.md) · [验收](reviews/phase-7.13-end.md) · [规格](../openspec/specs/b1-replanning-preview/spec.md) · [任务](../openspec/changes/archive/2026-12-27-demonstrate-incremental-replanning/tasks.md) · 5/5，基础 3359 项、插件 366 项通过，组间有重叠。 |
| Phase 7.12 归档 | [启动](reviews/phase-7.12-start.md) · [验收](reviews/phase-7.12-end.md) · [规格](../openspec/specs/natural-b1-replies/spec.md) · [任务](../openspec/changes/archive/2026-12-27-accept-natural-b1-replies/tasks.md) · 7/7，基础 3263 项、插件 366 项通过，组间有重叠。 |
| Phase 7.11 归档 | [启动](reviews/phase-7.11-start.md) · [验收](reviews/phase-7.11-end.md) · [规格](../openspec/specs/original-decision-inputs/spec.md) · [任务](../openspec/changes/archive/2026-12-27-check-original-decision-inputs/tasks.md) · 6/6，基础 3103 项、插件 366 项通过，两组有重叠。 |
| Phase 7.10 归档 | [启动](reviews/phase-7.10-start.md) · [验收](reviews/phase-7.10-end.md) · [规格](../openspec/specs/structured-model-dispatch/spec.md) · [任务](../openspec/changes/archive/2026-12-27-bound-structured-model-dispatch/tasks.md) · 4/4，基础 2913 项、插件 366 项通过，组间有重叠。 |
| Phase 7.9 归档 | [启动](reviews/phase-7.9-start.md) · [验收](reviews/phase-7.9-end.md) · [规格](../openspec/specs/b1-followup/spec.md) · [任务](../openspec/changes/archive/2026-12-27-continue-b1-questions/tasks.md) · 7/7，基础 2842 项、插件 366 项通过，组间有重叠。 |
| Phase 7.8 归档 | [启动](reviews/phase-7.8-start.md) · [验收](reviews/phase-7.8-end.md) · [规格](../openspec/specs/candidate-model-replies/spec.md) · [任务](../openspec/changes/archive/2026-12-27-validate-candidate-model-replies/tasks.md) · 5/5，基础 2635 项、插件 366 项通过，组间有重叠。 |
| Phase 7.7 归档 | [启动](reviews/phase-7.7-start.md) · [验收](reviews/phase-7.7-end.md) · [规格](../openspec/specs/offline-dependencies/spec.md) · [任务](../openspec/changes/archive/2026-12-27-isolate-offline-dependencies/tasks.md) · 3/3，基础与禁模型各 2527 项、插件 366 项通过，组间有重叠。旧环境全局 pip check 有 4 处冲突。 |
| Phase 7.6 归档 | [启动](reviews/phase-7.6-start.md) · [验收](reviews/phase-7.6-end.md) · [规格](../openspec/specs/decision-receipts/spec.md) · [任务](../openspec/changes/archive/2026-12-27-show-decision-progress/tasks.md) · 3/3，基础 2514 项、插件 366 项通过，两组有重叠。 |
| Phase 7.5 归档 | [启动](reviews/phase-7.5-start.md) · [验收](reviews/phase-7.5-end.md) · [规格](../openspec/specs/pending-dock-confirmation/spec.md) · [任务](../openspec/changes/archive/2026-12-27-clarify-pending-docks/tasks.md) · 4/4，基础 2491 项、插件 366 项通过，两组有重叠。 |
| Phase 7.4 归档 | [启动](reviews/phase-7.4-start.md) · [验收](reviews/phase-7.4-end.md) · [规格](../openspec/specs/graph-evidence-bounds/spec.md) · [任务](../openspec/changes/archive/2026-12-27-validate-graph-evidence/tasks.md) · 5/5，基础 2428 项、插件 366 项通过，两组有重叠。 |
| Phase 7.3 归档 | [启动](reviews/phase-7.3-start.md) · [验收](reviews/phase-7.3-end.md) · [规格](../openspec/specs/agent-tool-limits/spec.md) · [任务](../openspec/changes/archive/2026-12-27-bound-agent-tool-calls/tasks.md) · 6/6，基础 2139 项、插件 366 项通过，两组重叠。 |
| Phase 7.2 归档 | [启动与补审](reviews/phase-7.2-start.md) · [验收结果](reviews/phase-7.2-end.md) · [规格](../openspec/specs/b1-decision-integrity/spec.md) · [任务](../openspec/changes/archive/2026-12-27-protect-b1-decisions/tasks.md) · 10/10，基础 1932 项、插件 366 项通过，两组有重叠。 |
| Phase 7.1 归档 | [Windows 双击启动](../start-agent-preview.cmd) · [启动审批](reviews/phase-7.1-start.md) · [验收和使用方法](reviews/phase-7.1-end.md) · [SPEC-046](../openspec/specs/local-previews/spec.md) · [任务](../openspec/changes/archive/2026-12-27-reopen-local-previews/tasks.md) · 4/4，基础 1625 项通过，插件及解释器记录仅保存在本机。 |
| Phase 7 归档 | [组合结果](evaluations/phase-7-summary.md) · [负载](evaluations/phase-7-system.md) · [规格](../openspec/specs/agent-evaluation/spec.md) · [启动](reviews/phase-7-start.md) · [任务](../openspec/changes/archive/2026-12-27-evaluate-agent-candidates/tasks.md) · [验收](reviews/phase-7-end.md) · 14/14，基础 1538 项、插件 359 项有重叠 |
| Phase 6 归档 | [SPEC-038 至 041](../openspec/specs/run-recovery/spec.md) · [任务恢复体验](http://127.0.0.1:18766/front/chat.html) · [启动单](reviews/phase-6-start.md) · [任务](../openspec/changes/archive/2026-12-27-recover-verified-runs/tasks.md) · [复验](reviews/phase-6-end.md) · 基础 1178 项，插件组 183 项有重叠，本机页面预计有效至 12 月 28 日 07:07，任务有效 1 小时。 |
| Phase 5 归档 | [SPEC-034 至 037](../openspec/specs/layered-memory/spec.md) · [多轮体验](http://127.0.0.1:18765/front/chat.html) · [启动单](reviews/phase-5-start.md) · [活动任务](../openspec/changes/archive/2026-12-27-introduce-layered-memory/tasks.md) · [逐项验证](reviews/phase-5-end.md) · 1044 项回归，页面代验通过。仅限合成数据，预计有效至 12 月 28 日 07:07。 |

## 当前可用的本地入口

2026-12-27 12:04 更新多轮、模拟单轮与本机 BGE 三个预览。原测试进程已结束，实际访问以启动器 --check 为准。多轮和模拟单轮有效期约一天，本机 BGE 至 20:04 左右。失效时双击对应启动器。早前时间作为历史记录保留。

2026-12-27 11:54 复验第六个入口 [本机 BGE 工作台](http://127.0.0.1:18770/front/chat.html)，预计运行至 19:54 左右。可用 [start-bge-preview.cmd](../start-bge-preview.cmd) 重新启动。入口使用合成资料、真实预编码与实时重排，详见[复核记录](reviews/phase-7.56-end.md)。

2026-12-27 复核五个本机入口。恢复、多轮和工作台、导入、手册对照预计分别运行至 12 月 28 日 07:07、10:00、10:17 和 11:07。服务可能提前结束，重启步骤见[导航](README.md)。对照页读取冻结的 BGE 实测，咨询页保持合成客户端。续作前先核对本机分支和开发目录差异。

下一次业务评测优先准备经独立标注的手册快照、目标与原片映射，分别检验真实索引召回、误肯定和延迟。重排在本次小样本未显示增益，不能据此调参或切换默认图。

先看[当前调用图和三分钟复验](architecture/local-agent-runtime.md)。[单轮设备核验](http://127.0.0.1:18767/front/chat.html)可查两品接口和双屏接法，查看每条原片的补查轮次。双击 [start-workbench-preview.cmd](../start-workbench-preview.cmd) 可重新启动。多轮和恢复请用 [start-agent-preview.cmd](../start-agent-preview.cmd)。手册版本仅由服务端装配，默认预览沿用无绑定样例。

## 2026-12-27 07:17 · 多轮与恢复交付记录

当前可试[多轮](http://127.0.0.1:18765/front/chat.html)和[恢复](http://127.0.0.1:18766/front/chat.html)。多轮和恢复均于 07:07 由启动器冷启动，两页均已浏览器复验并留空白。多轮页点击「A1 对比 B 系列」，发送后可点选 B2 或回复「选 B2」。也可试「双屏补刷新率」，发送后补「75 赫兹吗？」试探，再发「75 赫兹」确认。回复「别忘了这套设备」保留配置，然后「不是 D2，是 D1」查看新结论。点「跨渠道补查」再发送，展开核验过程可见两轮补查和四条原片，逐条标明首轮向量检索、HyDE 补查和图谱回查，回复「更正为 D4」可对照一轮否决。待补条件约五分钟到期，已过期的试填按钮自动撤下，保留手写草稿。只用合成设备。Phase 7 修复短时容量拒绝、反证漏检、目标错位、语义重送、旧页面跨代和三位刷新率。旧记录中的端口、时间和批准语态保留作历史。

正式规格仅说明本地受托范围。Phase 4 的 TASK-065 仍被内置浏览器已保存策略阻断，待独立页面复核。主入口不切图、Mem0 不开真实写入、Langfuse 不初始化、模型与产品保留集质量待验。复验证据见[工程命令](engineering/agent-checks.md)。

## 2026-12-27 Phase 2 技术验收与交接（受托验收前的历史）

当前进度 16/16，技术验收结束，等待用户页面功能验收。见[阶段证据](reviews/phase-2-end.md)和[隔离对照](evaluations/phase-2-comparison.md)。

- [聊天体验页](http://127.0.0.1:18762/front/chat.html)在独立回环进程，内存与客户端均为模拟，已留空白会话。北京时间 2026-12-27 01:30 启动，预计有效至 2026-12-28 01:30 左右。进程退出后由 Codex 核实端口并重新准备。未操作 Phase 1 的 18761 页面。
- 自动化 379 项通过（原有 104、新增 275），0 失败、0 跳过，1 条已有依赖警告。36 对场景与测试编号已核对。真实浏览器走查和默认路径回退通过。两侧各完成 25/25 题，业务投影和调用逐题一致。候选在正常同步和流式样例中各增加 21 次授权读取，状态和构图开销见配对报告。
- 采用既有固定四路，每次一个 root、单轮。阶段默认图未切换。禁止将离线结果外推为模型效果或上线结论。历史时间显示偏差、刷新后资料不足与中断提示不恢复仍列为限制。
- 启动后变动 33 个文件，均在审批表内，未暂存、未提交、未推送。原始工作树、正式规格和历史归档保持原状。提案、设计和执行计划保留启动时语态，实际进展以本页、启动单决定、验收单和任务单为准。
- 用户确认通过后才同步四项增量、归档和复核。退回时按原条件复现与修正。不得自行启动 Phase 3。

## 2026-12-27 Phase 1 归档与 Phase 2 提审（历史）

- Phase 1 已通过，归档后逐条比对需求与场景。保留两项体验问题，历史时间格式兼容、刷新后资料不足及中断提示恢复见[第七节](reviews/phase-1-end.md)。均未借归档修改。
- Phase 2 申请以[分层状态](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-state/spec.md)、[工具准入与执行](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-tools/spec.md)、[运行内证据池](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/evidence-pool/spec.md)和[兼容投影](../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-projection/spec.md)为范围。仅在隔离环境启用候选，默认路径不切换。路由、Planner 和闭环保留给后续阶段。
- 已核对 OpenSpec 2.4.1 严格校验 6/6，规划材料 4/4，增量 12 项 ADDED，SPEC-014 至 SPEC-025、SC-040 至 SC-075、TEST-040 至 TEST-075、TASK-024 至 TASK-039。进度为 **0/16**，测试尚未实施。职责按[页面与技术验收分工](engineering/acceptance.md)执行。

- 提审复核覆盖 74 份工程 Markdown 的 571 处本地链接，未发现失效链接或指向旧活动路径的引用。核对 36 组新场景与验证编号、4 项 ADR 反向关联、16 项任务依赖与审批矩阵、33 个拟涉及文件、15 个测试选择器及 3 个 PowerShell 代码块的语法。测试选择器指向待创建的用例，尚未运行。
- 本轮仅改动文档和 OpenSpec，复核时相对 HEAD 共 34 个修改、65 个未跟踪文件，含此前工作，暂存区为空。35 个业务及测试文件的指纹与 Phase 1 交付时一致，`git diff --check HEAD` 通过。保留独立工作树，未提交或推送。

## 2026-12-26 页面交付

- [本机验收页](http://127.0.0.1:18761/front/chat.html)仅监听回环地址，已在独立浏览器页面打开。初次启动为北京时间 2026-12-26 23:29，进程最多运行 24 小时。下次恢复时由 Codex 按[验收单第七节](reviews/phase-1-end.md)复核归属、启动和走查，无需用户运行命令。
- 模拟商品、召回及生成，内存记录，使用真实聊天模板、查询图和接口。本次没有修改原业务源码或测试。浏览器发现刷新后历史时间显示偏差，资料不足及中断提示不恢复，已在验收单中单列。
- 2026-12-27 用户确认页面功能验收通过。技术检查由 Codex 记录，下一阶段仍需单独批准。

## 2026-12-26 退回修正与技术复验

- 清空校验通过后先撤销原代次的 SSE 队列，重试仍保留新流。生成路径检查异常结束原因。摘要读取失败时暂停更新，增量保留原水位校验。评测在入图前统一检查两路 K。
- 5 个实现文件和 3 个测试文件有变动。新增 15 个 pytest 用例，原 69 个均继续通过。原验收脚本未改，复验无失败。基线及修复版均完成 25/25 题，合成网页从每题两份变成一份，本地片仍为一份。
- 原 4 项修正、回归与重交共 6 项重新完成。OpenSpec 严格校验 2/2，规划材料 4/4，任务勾选 15/15。391 处本地链接、30 组场景及测试函数、6 个补充测试函数、Git 范围和文件指纹已复核。业务及测试 33 个文件的最新指纹见验收单第六节。
- 仍受单进程、流式增量提前可见及真实环境未验证等限制。未同步正式规格、归档、提交或推送。

## 2026-12-26 首次受托技术验收（修正前）

- 全量离线回归 69 passed，原图与候选各回放 25/25 题。验收单中的补充脚本经提取重跑，退出 1，复现相同 4 组失败。此次仅更新验收单、任务勾选和本页。33 个源码及测试文件的聚合指纹与首次交付一致。
- **TASK-018 / SC-033**　清空操作已落库但确认超时，同键重试成功后旧 SSE 仍发出正文和终态。复验须阻断旧流，保留新代次数据及新流。
- **TASK-020 / SC-036**　模型明确报告长度截断，同步与流式均写成成功。复验须返回失败，成功助手消息与记忆写入均为零。
- **TASK-017 / SC-032**　重放时读取摘要超时，同一批消息触发两次摘要生成和写入。复验须保证同一水位只写一次。
- **TASK-012 / SC-016**　任一路 K 非法，评测入口仍先调用另一分支。复验须在图执行前拒绝，两路检索和模型调用均为零。
- **TASK-022、TASK-023**　以上四项修正后重新进行全量测试、同条件回放与补充检查，复核编号、链接、OpenSpec 和 Git 范围，再提交验收。保留首次交付记录。
- 本次结构复核通过。OpenSpec 2.4.1 严格校验 2/2，规划材料 4/4，任务勾选 9/15。389 处本地链接、30 组场景与测试函数映射、Python 语法、未跟踪文本空白和 `git diff --check HEAD` 均已核对。正式规格、历史归档和暂存区保持原状。

## 2026-12-26 首次交付核验（技术验收前）

- 通过 `git worktree list` 定位 `codex/agentic-rag` 对应的独立工作树。恢复时核对分支和实际差异，勿在原始副本继续实施。
- [启动批准](reviews/phase-1-start.md)列出两个边界。清空重试始终绑定原代次。SSE 和共享查询状态只认该轮任务与有效归属。[客户端约定及限制](architecture/security-and-privacy.md)给出迁移要求。
- [验证记录](reviews/phase-1-end.md)与[归档任务](../openspec/changes/archive/2026-12-27-establish-reliable-rag-baseline/tasks.md)对应 4 组增量、10 项需求、30 个场景、15 项任务。正式规格和历史归档保持原状。代码及测试 33 个文件的指纹见验收单第三节。
- 首次交付时 OpenSpec 2.4.1 严格校验 2/2，规划 4/4，实施勾选 15/15。核对 381 处本地链接及全部场景到测试函数的映射。Python 语法、未跟踪文本空白、git diff --check HEAD 和受保护范围检查通过。相对 HEAD 共修改 32 个文件、未跟踪 48 个，包含既有架构文档。暂存区为空。工具结果只作核对，当时用户的验收决定仍待填写。

## 2026-12-18 规划阶段历史记录

2026-12-18 以本轮变更的 38 个新增文件和 7 个修改文件为范围，核对 332 处本地相对链接、ADR 反向关联、需求与场景唯一性、任务和验证编号对应关系。30 个场景均可追到启动单与任务。Mermaid 11.14.0 解析 7 张图通过，未做跨客户端布局验收。`git diff --check HEAD` 及新增文件空白检查通过。业务源码、题集、正式规格、历史归档与暂存区保持不变。

当时 OpenSpec 的 `status` 只表示四类规划材料齐备，`instructions apply` 的进度为 0/15。不得据此执行变更。现在以本页上方的授权与验收记录为准。归档时已复核 ADR、PRD、路线图与阶段记录指向的路径。

## 换会话时

1. 核对 [根指令](../AGENTS.md)、最新用户指令与上表中的阶段审批记录。无法确认批准时保留待审批状态。
2. 执行 `git status --short --branch` 和 `git rev-parse HEAD`。核对相关文件的实际差异，包括暂存区与未跟踪文件。历史 HEAD 仅标识基点。
3. 按 [工具说明](README.md) 查看活动变更和任务进度，找到最后一次验证证据。若任务打勾但证据缺失，先核实。若出现新冲突，保留用户工作并说明影响。
4. 交接时更新日期、阶段、分支、授权依据、变更链接、最后验证、待决项和允许的下一步。归档后将活动链接替换成实际归档路径。历史结论留在阶段记录，不依赖对话记忆。

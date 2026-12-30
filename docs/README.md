# Shopkeeper Brain 工程导航

**[Phase 23 · 新商品盲测与选型](../knowledge/evaluation/reports/phase23/index.html)**　600 个位置全部执行。B 严格通过 174/200，C 为 173/200，A 为 145/200。B 首轮技术失败超限，C 新增一个方向误判，默认不变。[完整评测](evaluations/phase-23-blind.md) · [受托验收](reviews/phase-23-end.md) · [SPEC-163](../openspec/specs/unseen-manual-selection/spec.md)。

**[Phase 22 · 限定反证核验](../knowledge/evaluation/reports/phase22/index.html)**　96 个合成示例和 8 个历史假设。2,304 组固定对照均符合预期，未验证真实问答提升。已按用户要求暂停。[评测](evaluations/phase-22-qualified.md) · [受托验收](reviews/phase-22-end.md) · [规格](../openspec/specs/qualified-manual-restrictions/spec.md)。

**[Phase 21 · 重排能读到长片尾部吗？](../knowledge/evaluation/reports/phase21/index.html)**　整问和分问均补齐 4 处短语，分问聚焦覆盖恢复到 12/12。完整目标行仍为 11/12，U08 排名后移。拟继续内部验证。[测量口径](evaluations/phase-21-passages.md) · [验收](reviews/phase-21-end.md) · [规格](../openspec/specs/grounded-passage-reranking/spec.md)。

**[Phase 20 · 证据在哪一步消失？](../knowledge/evaluation/reports/phase20/index.html)**　真实检索全部完成。分问虽让部分目标提前，但 U09 在重排后遗失，两个变换也复现。保留原默认。[分项评测](evaluations/phase-20-individual.md) · [受托验收](reviews/phase-20-end.md) · [规格](../openspec/specs/individual-manual-retrieval/spec.md)。

**[Phase 19 · 同一份证据，为什么改判？](../knowledge/evaluation/reports/phase19/index.html)**　两批已见合成题各改对 4 问，无新增损失。一题因明确模型票与时长边界相反而未解决。默认问答保留。[评测与消融](evaluations/phase-19-precision.md) · [受托验收](reviews/phase-19-end.md) · [规格](../openspec/specs/scoped-constraint-review/spec.md)。

**[Phase 18 · 取证恢复](evaluations/phase-18-recovery.md)**　真实本地嵌入与重排、VMware 只读取证。127/127 正常，单列一次模拟退出，28.17 秒恢复，之后 6/6。保留原默认。[受托验收](reviews/phase-18-end.md) · [规格](../openspec/specs/local-bge-recovery/spec.md)。

**[接口清单的最小冲突证据](evaluations/phase-7.104-port-conflicts.md)**　同为肯定句仍可能描述不同数量。按临界字节复验 512 组。

**[Phase 17 · 新原句与同目录新事实](../knowledge/evaluation/reports/phase17/index.html)**　真实问答第一轮 14、17、7 问通过，第二轮出现 6 个故障、8 个未执行。合成原句 44、27、28 问通过，保留默认。[评测](evaluations/phase-17-live.md) · [受托验收](reviews/phase-17-end.md)。

**[Phase 16 · 证据能回答问题吗？](../knowledge/evaluation/reports/phase16/index.html)**　用已见合成题的相同模型判断复核，43/48 → 47/48，零新增调用。可对照原文、改票或切换初选反证。默认不变。[回放记录](evaluations/phase-16-replay.md) · [受托验收](reviews/phase-16-end.md) · [现行规格](../openspec/specs/manual-answer-fields/spec.md)。

**[Phase 15 · 手册复核对照](../knowledge/evaluation/reports/phase15/index.html)**　固定原句，真实模型。对照 43/48、32/48、43/48。工程验收通过，候选未采用。[实测](evaluations/phase-15-live.md) · [受托验收](reviews/phase-15-end.md) · [正式规格](../openspec/specs/manual-clause-review/spec.md)。

**[Phase 14 · 约束推理实验室](../knowledge/evaluation/reports/phase14/index.html)**　可调时限、型号与问法，另有实际对照和引文。过度拒答导致候选未采用。[实测](evaluations/phase-14-live.md) · [受托验收](reviews/phase-14-end.md) · [正式规格](../openspec/specs/manual-constraint-decisions/spec.md)。

**[Phase 13 · 模型服务与决策质量](../knowledge/evaluation/reports/phase13/index.html)**　额度恢复后完成三版双轮 120/120 个问答位置。默认、Phase 12、Phase 13 每轮各通过 13、17、18 题。候选限制题 4/6，条件对照 10/12 对，校准有一条超时，保留默认 Agent。[实测和费用](evaluations/phase-13-live.md) · [受托验收](reviews/phase-13-end.md) · [正式规格](../openspec/specs/live-inference-reliability/spec.md)。

**[Phase 12 · 语义决策与反证推理](../knowledge/evaluation/reports/phase12/index.html)**　对照三版的原片、方向、限制和核验轨迹，区分首批故障、独立复验与旧题诊断。新题证据不完整，默认 Agent 保持不变。[效果与费用](evaluations/phase-12-live.md) · [受托验收](reviews/phase-12-end.md) · [正式规格](../openspec/specs/live-constraint-verification/spec.md)。

**[Phase 11 · 决策质量与推理效率](../knowledge/evaluation/reports/phase11/index.html)**　双轮逐题追踪，按改善、退步、两版均未通过和限制条件筛选。候选节省调用，限制题退步，维持现有默认。[方法与成本](evaluations/phase-11-live.md) · [受托验收](reviews/phase-11-end.md) · [正式规格](../openspec/specs/live-decision-quality/spec.md)。

**[Phase 10 · 真实效果评测](../knowledge/evaluation/reports/phase10/index.html)**　按题型、改善、退步和故障筛选 20 道留出题。现有 Agent 保持默认。[方法、结果与成本](evaluations/phase-10-live.md) · [受托验收](reviews/phase-10-end.md) · [正式规格](../openspec/specs/live-agent-evaluation/spec.md)。

**[Phase 9 · 可恢复查询](http://127.0.0.1:18781/front/chat.html)**　同一标签刷新接续、规划后暂停、取消和偏好写入保护。[正式规格](../openspec/specs/live-run-recovery/spec.md) · [受托验收](reviews/phase-9-end.md) · [运行说明与 MongoDB 结论](evaluations/phase-9-recovery.md)。

**[Phase 8 · 智能手册问答](http://127.0.0.1:18781/front/chat.html)**　按需规划、分商品验证、补查与实时进度。同页可切回原文查询。[受托验收与页面样例](reviews/phase-8-end.md) · [正式规格](../openspec/specs/live-agent-query/spec.md) · [真实效果对照、成本与限制](evaluations/phase-8-live.md)。

**[真实商品手册问答](http://127.0.0.1:18781/front/chat.html)**　可在同一浏览器开启[长期记忆](evaluations/phase-7.107-profile.md)，从明确陈述提取偏好，用于后续手册查询。常用商品仍可独立保存。[保存、遗忘与重启](evaluations/phase-7.106-memory.md) · [DeepSeek、本地 BGE 与 VMware 实测](evaluations/phase-7.105-live.md) · [本机启动器](../start-deepseek-preview.ps1)。

**[双屏手册多轮回归](evaluations/phase-7.103-context-sessions.md)**　35 个合成片段、八种设备与频率组合、11 轮页面脚本。含三个历史版本的对照。

**[指定模式手册说明与折行](evaluations/phase-7.102-manual-notices.md)**　处理提示、示例、版本限制与问句。36 次固定查询和 48 轮页面脚本复核。

**[手册标题与全称异议](evaluations/phase-7.101-manual-scope.md)**　保留真实反向说明，排除示例。8 组会话的总引用数相同，逐轮对照找到四处判断差异。

**[评测题整组复核](evaluations/phase-7.100-linked-split.md)**　45 轮记忆脚本中有 17 轮与其他开发输入直接重合，按会话关联需整组复核 43 轮。

**[双屏会话实验室](http://127.0.0.1:18780/front/chat.html)**　试 D1 换频、D6 异议与 D7、D8 续问差异。合成资料，真实候选图。[启动说明](engineering/agent-checks.md#双屏会话实验室) · [逐项验证](evaluations/phase-7.99-b1-lab.md)。

**[所有显示模式下的反向说明](evaluations/phase-7.98-all-modes.md)**　同一型号存在明确全称异议时，仅保留能够独立核实的原片，待核项不再沿用单侧判断。

**[辅助工具故障与设备记忆](evaluations/phase-7.97-write-health.md)**　另一条可靠证据可供本轮展示。超时、异常或跳过时，不保存当前设备，也不暂存成功交付。

**[单步补查工作台](http://127.0.0.1:18779/front/chat.html)**　选 H1 / D2 / S5 / S6，1080p、75 Hz。查看两次补查与四条原片。合成资料，模拟模型。临时页至 12 月 28 日约 03:56。[接入和实测](evaluations/phase-7.96-host.md)。

**[双屏反证与刷新率](evaluations/phase-7.95-at-dissent.md)**　同条件手册用 1080p@75Hz 表示反向说明时，保留其它独立原片，不再根据单侧证据保存设备。

**[单步补查与规划开销](evaluations/phase-7.94-single-step.md)**　12 组合成双屏题中，每题模型调用由 5 次降为 4 次，取证、答案和引文不变。候选开关默认关闭。

**[评测数据切分检查](evaluations/phase-7.93-split-audit.md)**　16 组记忆脚本中有 15 组至少一轮与其它开发输入相同。保留原题与既有报告，另行核对题面和分组风险。

**[双屏扩展坞对比](http://127.0.0.1:18778/front/chat.html)**　先对照 D1 和 D2 的 75 Hz，再切换到 60 Hz。选 D3 和 D5 的 75 Hz 可看缺证与同片冲突。合成手册，模拟规划、检索和重排。[运行方式](engineering/agent-checks.md#双屏扩展坞对比) · [24 组实测](evaluations/phase-7.91-paired-preview.md)。

**[双屏目录会话](http://127.0.0.1:18777/front/chat.html)**　选 D1 核验，再改为 60 Hz。选 D5 的 75 Hz 检查同片冲突。独立候选图和进程内记忆，模拟规划、检索和重排。[运行方式](engineering/agent-checks.md#双屏目录会话) · [浏览器和接口实测](evaluations/phase-7.89-session-preview.md)。

**[目录会话次数上限](evaluations/phase-7.92-turn-budget.md)**　新启动的多轮目录实例最多受理 128 次提交。超限保留输入，确认完整条件后手动重新开始。

**[同条件两套接法的独立核验](evaluations/phase-7.90-display-comparison.md)**　24 个有序组合、48 项独立结果。两侧共享一次总预算，按接法保留原文与反证。仅同步候选服务，未更改页面。

**[在同一会话切换双频手册](http://127.0.0.1:18776/front/chat.html)**　双击 [start-session-preview.cmd](../start-session-preview.cmd) 启动或复用本页。服务到期后重启会清空上次会话。[复用实测](evaluations/phase-7.85-session-launcher.md)。点「D1 双频对照」再发送。看到 75Hz 不可行后，试填「刷新率改成 60 Hz」并发送。对比同一片手册的不同原句。合成资料和模拟检索。[启动与使用](engineering/agent-checks.md#在同一会话切换双频手册) · [实测](evaluations/phase-7.81-session-manual.md)。

**[会话到期与回收](evaluations/phase-7.88-session-expiry.md)**　设备展示期限受当前授权限制。到期后再次访问，确认目标、回执和版本头从专属内存库回收。

**[目录会话的 HTTP 与 SSE](evaluations/phase-7.87-session-http.md)**　独立应用在进程内复验了版本冲突、延后订阅、撤回和八道双频题。仍未接管默认页面。

**[目录驱动的多轮候选](evaluations/phase-7.86-catalog-session.md)**　显式同步调用复用单轮商品目录、规划器和证据核验。八题逐项比对，并用 PC-1 与 HUB 检查不同反证。该服务尚未接入页面。

**[删除设置对照](evaluations/phase-7.84-vector-deletion.md)**　仅对本次临时集合开启 SQLite 删除设置后，删除及重开未检出合成标记。原实例仍能读取三条历史，真实写入关闭。

**[Mem0 删除实测](evaluations/phase-7.83-mem0-history.md)**　内存历史重开后为空，两组本机持久化向量库仍能直接读到更正后的合成标记。真实写入继续关闭。

**[影子记忆与当前设备](evaluations/phase-7.82-current-shadow.md)**　对照期间发生更正、遗忘或失效时，复核本地快照，区分历史比较和当前状态。

**[会话中改刷新率或分辨率](http://127.0.0.1:18775/front/chat.html)**　先发「H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？」再发「刷新率改成 60 Hz」。本机模拟资料只收录 75 Hz。第二轮会按 60 Hz 重新查四个条件并列出缺项。[启动和用法](engineering/agent-checks.md#更正确认过的双屏参数)。

**[手写接法，补充缺项](http://127.0.0.1:18774/front/guide.html)**　点“待补条件”再点“识别条件”。选 D3、75 Hz，确认后查看缺少哪条依据。切到 60 Hz 再核验。此页使用真实候选图和 35 片合成手册，向量、检索和重排为模拟。[启动和限制](engineering/agent-checks.md#手写双屏条件与追问)。

**[展开双屏手册原文](http://127.0.0.1:18773/front/chat.html)**　到期后双击 [start-manual-preview.cmd](../start-manual-preview.cmd)。试选 D5 和 75 Hz，核验后分别展开两条 D5 引用，观察同一片手册中高亮的支持句和否定句。再切换到 60 Hz。限 35 片合成资料与八个规范问题，固定规划和模拟 HyDE，本机 BGE 与 Milvus Lite。[操作与启动](engineering/agent-checks.md#在页面展开手册原文)。

**[双屏刷新率核验](http://127.0.0.1:18772/front/chat.html)**　服务到期后双击 [start-display-preview.cmd](../start-display-preview.cmd)。保持 D1，先核验 75 Hz，再核验 60 Hz。或选 D3、D5 查看缺失依据和相互矛盾的手册原片。固定规划、模拟 HyDE，使用本机 BGE 和 Milvus Lite 检索 135 片合成手册。[启动与使用](engineering/agent-checks.md#在页面切换双屏刷新率) · [评测口径](evaluations/phase-7.68-scoped-delivery.md)。

**[手写设备问题](http://127.0.0.1:18771/front/ask.html)**　试试「H1 经 D2 同时接 S1 和 S2，1080p@75Hz 能用吗？」或「A1 与 B2 的端口有什么不同？」。先识别，再核对条件并确认。限五个合成场景的常见表达。需要启动时双击 [start-qwen-preview.cmd](../start-qwen-preview.cmd) 再点上面的手写链接。[实测](evaluations/phase-7.65-questions.md) · [验收命令](engineering/agent-checks.md#在本机手写设备条件)

**[手册双频原句完整交付](evaluations/phase-7.74-markdown-delivery.md)**　真实候选图、CPU BGE 和 Milvus Lite。D5 的两条相反引文指向同一片手册，核对同步、SSE 和同会话切换。

**[真实切片与本机检索对照](evaluations/phase-7.73-markdown.md)**　同一检索结果分别核对开启和关闭同片取证的表现。八道双频合成题，逐条检查 32 处必要引文。只测首轮。

**[Markdown 手册与双屏核验](evaluations/phase-7.71-display-manual.md)**　从真实分块器生成标题和正文，按同一型号、同一原片核对引文。仅处理严格匹配的一级手册标题，默认关闭。

**[同一原片里的多种刷新率](evaluations/phase-7.70-mode-paragraphs.md)**　核对完整手册陈述，合片与分片按当前条件取证。服务器显式启用，默认与本机预览未变。

**[干扰手册上的完整查询](evaluations/phase-7.68-scoped-delivery.md)**　经由真实候选路由、补查与答案核验，分别检查同步、SSE、同一会话切换刷新率。独立本机命令，使用固定规划。

**[按显示条件保护反证](evaluations/phase-7.67-display-scope.md)**　同一干扰库中，候选图启用显式筛选后九题结论均符合预期，保留 34 条必需原片。此处只测首轮，未改变默认查询。

**[同型号干扰实验](evaluations/phase-7.66-distractors.md)**　每份手册从 5 片扩大到 15 片后，原方案全部召回所需证据，重排漏掉两个反证，九题结论从 9/9 降到 7/9。仅在独立命令启用。

**[在本机体验 Qwen 规划](http://127.0.0.1:18771/front/chat.html)**　选择 D1、D2、D3、D5 或接口对比，再点“开始核验”。使用真实本机规划、Milvus Lite 和 BGE 重排，限五道合成题。HyDE 文本仍为模拟。需要重新启动时双击 [start-qwen-preview.cmd](../start-qwen-preview.cmd)。[运行条件](engineering/agent-checks.md#在浏览器核对本机规划检索和重排) · [验收结果](reviews/phase-7.63-end.md)

**按常见写法试一次**　把「H1 通过 D2 同时连接 S1 和 S2，1080p@75Hz 可行吗？」填进[设备核验](http://127.0.0.1:18770/front/chat.html)。也可在[多轮页](http://127.0.0.1:18765/front/chat.html)先用「扩展坞」代替 D2，随后回复「D1」，再发「更正为 D2」。

双击 [start-bge-preview.cmd](../start-bge-preview.cmd) 启动本机重排，首次等待模型预热。只需检查当前服务时，可在项目根目录运行 `./start-bge-preview.cmd --check`。

**[本机 BGE 工作台](http://127.0.0.1:18770/front/chat.html)**　选 D1、D2、D3、D5 分别查看不可行、可行、资料不足和冲突。仅支持 1080p 75Hz。合成手册，BGE-M3 启动时预编码，每次提交实时检索与重排。规划和 HyDE 仍用模拟结果。[实测与限制](reviews/phase-7.55-end.md)。

**切换刷新率**　[同一接法在 75Hz 和 60Hz 的原片](evaluations/phase-7.64-modes.md)可通过[独立命令](engineering/agent-checks.md#同一接法变更刷新率)复验。7.64 实验只用合成题与固定规划。需要在页面切换时请使用[双频工作台](http://127.0.0.1:18772/front/chat.html)，它使用扩展手册。

**本机生成规划**　[Qwen 五题报告](evaluations/phase-7.62-planner.md)保留原消息 0/5、首版提示 4/5 和第二版 5/5。可用[独立命令](engineering/agent-checks.md#本机-qwen-规划实验)连同真实 Milvus Lite、BGE 与两种传输复验。

**本机向量库**　[Milvus Lite 实测命令](engineering/agent-checks.md#用合成手册核对本机-milvus-lite)从合成手册写入到混合检索和引文核对。使用独占临时实例。18770 用内存检索，18771 与 18772 各自创建独立临时向量库。

**商品识别**　[商品归属与写入确认](architecture/import-architecture.md#商品识别和归属)。识别异常或写入未确认时，先核对资料和商品集合，停止同名资料重传。

**手册对照**　[打开本机实测回放](http://127.0.0.1:18769/front/compare.html)，选择 D1、D2、D3、D5 或 A1 与 B2，直接展开原手册与表格版的回答。使用合成数据，模型结果已冻结。[验收与重启](reviews/phase-7.52-end.md)。

**图谱导入**　[更新前的来源、向量与目标检查](architecture/import-architecture.md#图谱更新的失败处理) · [409 项专项和本机模型核对](reviews/phase-7.51-end.md)。同商品仍按整批更新。失败后请先核查已写入的切片、实体与图状态。

从 [当前状态](STATUS.md) 开始。先看用户批准了什么、上一次停在哪里，再按问题找到对应记录。

**导入异常**　[本机导入演示](http://127.0.0.1:18768/front/import.html)可同时点击三个样例，查看完成、失败和状态中断。仅使用合成数据，刷新清空，重启方式见[验收记录](reviews/phase-7.47-end.md)。实际遇到写入未确认，请先按[导入链路与核对步骤](architecture/import-architecture.md)检查入库情况。直接重试可能产生重复切片。

**本机实测**　[从 BGE 到工作台同步和 SSE 交付](evaluations/phase-7.44-delivery.md)、[手册表格与双屏异议](evaluations/phase-7.48-tables.md)和[补查后怎样交付](evaluations/phase-7.50-delivery.md)使用独立命令。浏览器预览保留合成检索和模型。

**双屏接法**　在单轮或多轮咨询页输入「H1 通过 D2 同时连接 S6（HDMI）和 S5（VGA），1080p 75Hz 可行吗？」。查看 S5、S6 各自的原片和两轮补查。在多轮页把 D2 换成「扩展坞」可先体验追问。

**当前源码路径**　查看[本机运行架构与调用图](architecture/local-agent-runtime.md)，了解各入口实际启用的能力和限制。继续本轮工作时先核对独立工作树 `codex/agentic-rag`，仅检出基线 `5962915` 无法启动本机候选。已验证版本在本机分支 `codex/agentic-rag-display-verified`，见[完整包恢复](reviews/phase-7.58-end.md)与[模型实测](evaluations/phase-7.42-bge.md)。

**本机体验**　打开[单轮设备核验](http://127.0.0.1:18767/front/chat.html)、[多轮咨询](http://127.0.0.1:18765/front/chat.html)或[任务恢复](http://127.0.0.1:18766/front/chat.html)。单轮页失效时双击 [start-workbench-preview.cmd](../start-workbench-preview.cmd)，其余两页失效时双击 [start-agent-preview.cmd](../start-agent-preview.cmd)。仅使用合成信息，见[使用说明和验收边界](reviews/phase-7.1-end.md)。

两个咨询页都可输入「A1 和 B2 接口有什么区别？」并核对两份原片。单轮页每次提交完整问题。多轮页还可先问「A1 和 B 系列有哪些接口？」，再答「B1」。也可以问「A1 与 B 系列接口有什么区别？」。回复「B2？」时仍会等待确认，回复「B2」后查证两款。双屏可试「请问，H1 经 D2 同时接 S5 与 S6，1080p 75 赫兹能用吗？」。目录和追问范围见[单轮对照](evaluations/phase-7.34-comparison.md)与[多轮对照](evaluations/phase-7.36-comparison.md)。

**本地复现**　先看[解释器、测试依赖和组合验收](engineering/agent-checks.md)。OpenSpec 统一用本页的 `$os` 表示可执行命令，在 PowerShell 中用 `& $os` 调用。不要把 .cmd 交给 node 解释。

**2.0 审阅入口**　[产品场景](prd/PRD-001-agentic-rag-product-assistant.md) → [系统与查询架构](architecture/README.md) → [12 项决策](adr/README.md) → [评测指标](evaluations/evaluation-metrics.md) → [分阶段路线](roadmap/agentic-rag-roadmap.md) → [Phase 1 验收与归档](reviews/phase-1-end.md) → [Phase 2 验收与归档](reviews/phase-2-end.md)。

| 要回答的问题 | 权威来源 | 何时更新 |
|---|---|---|
| 现在允许做什么 | 用户指令和 [阶段记录](reviews/)，[交接页](STATUS.md) 提供索引 | 批准、暂停、退回、验收或交接时 |
| 为什么要做、哪些不做 | [PRD 与需求入口](prd/README.md) | 业务目标变化时 |
| 先做什么 | [路线图](roadmap/README.md) | 阶段依赖或范围获批变化时 |
| 哪些架构决定已经生效 | [ADR 索引](adr/README.md) | 用户决定接受、拒绝或替代时 |
| 目标与当前实现有何差异 | [架构视图](architecture/README.md)、[迁移清单](roadmap/module-migration-plan.md) | 模块边界、读写和执行路径发生变化时 |
| 当前契约和本次差异 | [正式规格](../openspec/specs/) 与 [活动变更](../openspec/changes/) | 先写增量，验收后合并并 [归档](../openspec/changes/archive/) |
| 代码现在如何运行 | [源码入口](../AGENTS.md) 和实际工作树 | 入口或依赖变化时 |
| 如何从需求追到验证证据 | [统一编号规则](engineering/identifiers.md) | 立项、拆分任务、补充测试与归档时 |
| 页面由谁打开，技术测试由谁执行 | [页面功能验收与技术验收](engineering/acceptance.md) | 启动时定范围，交付前由 Codex 核验并打开页面 |
| 如何证明交付合格 | [TDD](engineering/tdd.md)、[评测](evaluations/README.md)、[验收记录](reviews/) | 每个可验证行为和阶段结束时 |

## 一次变更怎么走

1. **提案**。查看正式规格与活动变更。先读相关源码，复用已有能力名。记录为何变更、影响和非目标。涉及长期架构取舍时提交 [ADR](adr/template.md)。
2. **审议**。增量规格描述行为及场景，设计说明实现取舍，任务给出小步验证。一个阶段可包含多个独立 Change。用 [启动单](reviews/start-template.md) 一次提交所有相关材料，注明版本或差异范围。
3. **实施**。用户明确批准后按任务验证。既有行为第一次纳入规格时先核实源码和真实期望。无正式规格的新能力用 `ADDED`。修改已有需求用 `MODIFIED` 并保留完整有效场景。纯整理或修复已有明确契约时按影响保留测试和记录，无需编造增量。
4. **验收**。Codex 逐条核对场景、任务和证据，完成技术检查与浏览器走查，提交 [验收单](reviews/end-template.md)。用户只通过已打开的页面试用和确认业务功能。验收前保留活动变更。验收后检查合并结果、正式规格、归档链接和状态页，再等待新授权。

## OpenSpec 操作

使用 [官方 CLI](https://github.com/Fission-AI/OpenSpec) 和 [项目配置](../openspec/config.yaml)。版本 2.4.1 需要 Node.js ≥ 22.20.0。仓库只使用 CLI，不依赖全局安装、斜杠命令或编辑器插件。已经初始化的副本不重复运行 init。

在仓库根目录使用 PowerShell。新环境没有工具缓存时，联网准备一次。已有缓存可跳过此步。

```powershell
$env:OPENSPEC_TELEMETRY = '0'
$env:DO_NOT_TRACK = '1'
npm.cmd exec --yes --ignore-scripts --registry=https://registry.npmjs.org --package=@fission-ai/openspec@2.4.1 -- openspec --version
```

本机可用下列方式从 npm 11 工具缓存离线调用，缓存标识由 npm 返回。若本地已有同版本的独立 CLI，可直接将 `$os` 指向可执行文件。

```powershell
$env:OPENSPEC_TELEMETRY = '0'
$env:DO_NOT_TRACK = '1'
$match = npm.cmd cache npx ls | Select-String '^([a-f0-9]+): @fission-ai/openspec@2\.4\.1$' | Select-Object -First 1
if (-not $match) { throw '请先准备 OpenSpec 2.4.1' }
$cacheId = $match.Matches[0].Groups[1].Value
$os = Join-Path (npm.cmd config get cache) "_npx\$cacheId\node_modules\.bin\openspec.cmd"
& $os --version
& $os list
& $os list --specs
& $os validate --all --strict --no-interactive
```

针对 [交接页](STATUS.md) 指定的活动变更，将其名称赋给 `$change` 后只读检查。

```powershell
& $os status --change $change
& $os show $change --json --deltas-only
& $os instructions apply --change $change --json
```

`status` 反映规划材料是否齐全，`instructions apply` 的 progress 反映任务勾选，`validate` 检查规格结构。三者都不验证业务效果或用户授权。创建新变更时使用 `& $os new change $change`，仅在用户正式验收后执行 `& $os archive $change`。归档前后对比需求与场景，复查归档结果并重新严格校验，发现差异时先保留证据再处理。

## 历史资料

[Phase 0 审计](SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) 保留当时的观察和建议。[旧记忆设计](plans/2026-06-15-long-term-memory-design.md) 与 [旧实施方案](plans/2026-06-15-long-term-memory-implementation.md) 供溯源。引用历史材料时标明日期，执行前复核源码、风险和当前授权。

[Phase 3 · 影子路由、结构化计划与动态检索](reviews/phase-3-end.md) 已受托验收本地范围，见[正式规格](../openspec/specs/agent-planning/spec.md)。


[Phase 4 · 决策与核验](reviews/phase-4-end.md) 已完成隔离技术复核，真实浏览器待验。

### 2026-12-27 · 隔离候选验收范围

[Phase 4](reviews/phase-4-end.md) 内部技术复核，独立页面仍待验。[Phase 5](reviews/phase-5-end.md) 的 ADR-002、008、009、010、012 对应 [SPEC-034 至 037](../openspec/specs/layered-memory/spec.md)，SC-100 至 111。仅批准合成多轮体验，Mem0 真实写入保持关闭。[Phase 6](reviews/phase-6-end.md) 已受托验收 ADR-002、008、010、011、012 的本地交付恢复候选，见 [SPEC-038 至 041](../openspec/specs/run-recovery/spec.md)，SC-112 至 121。

[Phase 7 本地验收](reviews/phase-7-end.md) · [SPEC-042 至 045](../openspec/specs/agent-evaluation/spec.md) · [组合评测](evaluations/phase-7-summary.md) · [本机启动与复用](../openspec/specs/local-previews/spec.md)。

[Phase 7.2 双屏条件与记忆确认](reviews/phase-7.2-end.md) · [SPEC-047](../openspec/specs/b1-decision-integrity/spec.md)。包含反证和引用对齐、设备版本、记忆与恢复资格、真实端口冷启动及页面复验。

[Phase 7.3 候选工具中止与模型总预算](reviews/phase-7.3-end.md) · [SPEC-048](../openspec/specs/agent-tool-limits/spec.md)。覆盖撤销和超时、工具与规划共享额度，以及客户端字段探测。

[Phase 7.4 图谱检索的归属与请求上限](reviews/phase-7.4-end.md) · [SPEC-049](../openspec/specs/graph-evidence-bounds/spec.md)。覆盖实体数量、种子和关系归属、原片回填及跨版本冲突。

[Phase 7.5 双屏咨询中的型号澄清](reviews/phase-7.5-end.md) · [SPEC-050](../openspec/specs/pending-dock-confirmation/spec.md)。待补时保留原条件，明确答复后重查。已确认接法被质疑时提供完整核对问句。

[Phase 7.6 在多轮页查看补查与核验过程](reviews/phase-7.6-end.md) · [SPEC-051](../openspec/specs/decision-receipts/spec.md)。在多轮页试填 D4、D3 或 D5 再发送，点击答案下的核验过程查看本轮补查与原片条数。

[Phase 7.7 离线环境复现与模型按需加载](reviews/phase-7.7-end.md) · [SPEC-052](../openspec/specs/offline-dependencies/spec.md)。提供查询回归与合成预览的独立依赖清单，检查已有解释器与插件。尚未验证全新安装。

[Phase 7.8 候选模型拒绝信号、派发与写作窗口](reviews/phase-7.8-end.md) · [SPEC-053](../openspec/specs/candidate-model-replies/spec.md)。合成 SDK 终态、调用前撤销和写作前证据窗口均已复查。

[Phase 7.9 双品对照与双屏参数的多轮补充](reviews/phase-7.9-end.md) · [SPEC-054](../openspec/specs/b1-followup/spec.md)。多轮页可试填「A1 对比 B 系列」后补 B2，或「双屏补刷新率」后补 75 Hz。横屏和原片边界已验证。

[Phase 7.10 结构化模型的单次请求与剩余时限](reviews/phase-7.10-end.md) · [SPEC-055](../openspec/specs/structured-model-dispatch/spec.md)。结构化调用按本轮时限复制同步客户端并禁用 SDK 重试。HTTP 重定向和原始候选条数另审。

[Phase 7.11 候选链路原始响应与同条件反证核查](reviews/phase-7.11-end.md) · [SPEC-056](../openspec/specs/original-decision-inputs/spec.md)。禁用候选自动跳转与共享回复缓存，核对原始助手消息，防止带提示语的反证漏判。

[Phase 7.12 多轮页的自然答复与按需试填](reviews/phase-7.12-end.md) · [SPEC-057](../openspec/specs/natural-b1-replies/spec.md)。页面按待补项提供试填，支持「选 B2」「刷新率是 75 赫兹」等独立答复。

[Phase 7.13 多轮页的跨渠道取证与二次补查](reviews/phase-7.13-end.md) · [SPEC-058](../openspec/specs/b1-replanning-preview/spec.md)。多轮页可试「跨渠道补查」，查齐四份资料后可更正扩展坞再核对。

[Phase 7.14 多轮设备到期与冲突草稿保护](reviews/phase-7.14-end.md) · [SPEC-059](../openspec/specs/device-focus-expiry/spec.md)。过期的待补选项自动撤下。仅经服务端确认的同代次提交冲突可恢复手写草稿。

[Phase 7.15 手册章节有效性与模式前置反证](reviews/phase-7.15-end.md) · [SPEC-060](../openspec/specs/manual-evidence-validity/spec.md)。同号原片合并保留已作废的标题，模式前置的同范围反证可阻断单侧判断。

[Phase 7.16 逐条查看原片的检索渠道与轮次](reviews/phase-7.16-end.md) · [SPEC-061](../openspec/specs/citation-origins/spec.md)。多轮页仅为最终可见原片展示检索渠道和轮次，失配时隐藏来源。

[Phase 7.17 干净环境安装与恢复插件归属](reviews/phase-7.17-end.md) · [SPEC-062](../openspec/specs/clean-agent-environment/spec.md)。在 Windows Python 3.12.8 全新环境复装并实跑评分子进程，恢复插件核实来源。

[Phase 7.18 保护设备记忆与试探性补充](reviews/phase-7.18-end.md) · [SPEC-063](../openspec/specs/spoken-memory-intent/spec.md)。受信会话内可试「别忘了这套设备」「是 B2 吗？」「不是 D2，是 D1」。

[Phase 7.19 按应用实例接入单轮 Agent 查询](reviews/phase-7.19-end.md) · [SPEC-064](../openspec/specs/agent-query-host/spec.md)。查询应用可由服务端逐实例装配受控单轮 Agent。见[装配与边界](engineering/agent-checks.md)。

[Phase 7.20 独立 MongoDB 副本集检查点实测](reviews/phase-7.20-end.md) · [SPEC-065](../openspec/specs/local-mongo-probe/spec.md)。[实测细节](evaluations/phase-6-recovery.md)。原生 MongoDBSaver 不满足事务与归属要求。

[Phase 7.21 任务交付的归属和有效期](reviews/phase-7.21-end.md) · [SPEC-066](../openspec/specs/task-access/spec.md)。基础 4208 项，插件 426 项。查询归属、断连重试、过期与补偿已复验。

[Phase 7.22 主聊天页的历史、清空和终态](reviews/phase-7.22-end.md) · [SPEC-067](../openspec/specs/chat-delivery/spec.md)。基础 4323 项，插件 426 项。历史加载、清空确认、同步和流式终态及时间显示通过复验。

[Phase 7.23 显式单轮页面](reviews/phase-7.23-end.md) · [Phase 7.24 会话隔离与独立启动](reviews/phase-7.24-end.md)。双击 [start-workbench-preview.cmd](../start-workbench-preview.cmd) 可单独启动[设备核验](http://127.0.0.1:18767/front/chat.html)。

[Phase 7.25 单轮原片来源与失败恢复](reviews/phase-7.25-end.md) · [SPEC-070](../openspec/specs/workbench-citations/spec.md)。在单轮工作台选择 H1 / D2 / S5 / S6，可核对首轮及两轮补查的实际来源。

### Phase 7.26 至 7.37 的交接与验收索引

| 接手问题 | 受托验收记录 |
|---|---|
| 如何复现本机候选和核对测试范围 | [7.26 基线恢复](reviews/phase-7.26-end.md) · [7.30 运行架构与交付](reviews/phase-7.30-end.md) · [7.31 发现、选择与执行清单](reviews/phase-7.31-end.md) |
| 如何解析接口、双屏及多轮追问 | [7.27 接口比较](reviews/phase-7.27-end.md) · [7.34 双屏问法](reviews/phase-7.34-end.md) · [7.36 多轮目录](reviews/phase-7.36-end.md) |
| 哪些原片能用来作证 | [7.28 快照与归属](reviews/phase-7.28-end.md) · [7.29 手册版本](reviews/phase-7.29-end.md) · [7.32 作废声明与问后异议](reviews/phase-7.32-end.md) |
| 如何核对评测与模型请求 | [7.33 金标与调参排名](reviews/phase-7.33-end.md) · [7.35 裁判回显](reviews/phase-7.35-end.md) · [7.37 生成上限](reviews/phase-7.37-end.md) |

[Phase 7.38 原片编号验收](reviews/phase-7.38-end.md)和[八项对照](evaluations/phase-7.38-comparison.md)记录了 PyMilvus 合成回包、同步与 SSE 的检验结果。后续阶段以[项目交接](STATUS.md)为准。

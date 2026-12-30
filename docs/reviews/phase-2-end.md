# Phase 2 验收单 · 受控检索与证据池

**2026-12-27 · 16/16 项已完成 · 本地技术验收和受托页面验收通过。** 依据 [B 方案 v1.0](phase-2-start.md)，所有场景关联 PRD-001。任务与 ADR、SPEC 见[启动矩阵](phase-2-start.md)，[执行计划](../plans/2026-12-27-governed-retrieval.md)给出环境、选择器与逐文件范围。Codex 执行，独立工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056 及已验收的本地改动。

## 给用户的页面

[打开独立聊天页](http://127.0.0.1:18762/front/chat.html) · 仅本机可用。已在应用内浏览器打开，交付时没有测试消息。北京时间 2026-12-27 01:30 启动，预计 2026-12-28 01:30 左右自动退出，关机或进程退出会提前结束。到期后由 Codex 复核端口并重新准备。模型、商品、检索结果及存储均为模拟，仅在进程内保存对话，请勿输入真实资料。

点样例会填入问题，还需点一次「发送」。右上角可切换流式与同步。

| 操作 | 应看到的结果 |
|---|---|
| 多型号追问 → 补充 B2 | 只追问 B 的具体型号。补充后 A1 的 USB-A、HDMI 和 B2 的 USB-C、DP 各说明一次 |
| 单路超时 → 资料不足 | 首次仍可看到 A1 的接口，随后说明 C1 资料不足 |
| 全部失败 → 模拟中断 → 单品查询 | 前两次明确未完成，下一问正常恢复 |
| 刷新，尝试取消及确认清空 | 正常问答可恢复，取消保留，确认后当前测试会话重置 |

**已知体验限制**　刷新不重建资料不足、失败或中断提示，历史时间可能有偏差。中断前的流式增量可能短暂可见。模拟模型只适合样例中的虚构型号与故障脚本。

## Codex 技术验收

**批准范围内的本地技术验收通过。** 用户仅承担页面功能验收。完整 TDD 时间线见下方，逐项验证见「逐场景验收」，[本轮配对报告](../evaluations/phase-2-comparison.md)列有 25 题和额外授权读取。

| 维度 | 核对结果 |
|---|---|
| 自动化 | Python 3.12.8，pytest 9.0.3，LangGraph 1.2.2，Pydantic 2.13.3，FastAPI 0.136.1。9 个原模块 104 项，7 个新模块 275 项。交付页开启后完整复跑 379 passed in 17.83s，0 failed，0 skipped，1 条既有弃用警告，退出 0 |
| 确定性、权限和故障 | 24 种次序、分组、幂等重放、最后额度竞争、超时释放、会话撤销及短暂无法复核均已覆盖。在所列用例中，未见越权、额外真实调用、超额、错误成功、重复成功写入或敏感诊断泄漏 |
| 路径兼容 | 普通请求及旧体验页仍走原图。候选按次创建、单次运行，固定四路。两侧各完成 25/25，25 对业务结果逐项一致，检索和模型调用次数不增加 |
| 本地开销 | 原图与候选构图加执行中位数分别 23.993 和 38.515 毫秒，状态中位数 6154 和 11217 字节。另测正常 HTTP 同步及 SSE，各多 21 次授权控制表读取，业务读写和模型次数持平。测量包含按次构图与内存追踪 |
| 真实浏览器 | 使用同一聊天模板、真实 FastAPI、LangGraph、同步与 SSE。已复验样例、清空、刷新和故障恢复。仅使用隔离进程，未操作原用户会话 |
| 未验证 | 未连接真实 VMware 数据服务、模型、真实 MCP 或追踪后端。三项真实 RAGAS 各 0/25，真实召回、兼容性正确率、生产延迟、费用与上线资格待验证。未安装新依赖 |

## TDD 和复核记录

以下记录实际观测，pytest 命令为执行计划中的 Invoke-PhaseTwoCheck，工作目录为独立工作树根目录。测试文件相对 knowledge/test/query。行为断言失败退出 1，成功退出 0。环境、收集及夹具错误单列。

### TASK-024 · 冻结 Phase 1 对照

SC-067、SC-071、SC-072 与同号 TEST。原 104 项回归通过，test_retrieval_equivalence.py 的 test_baseline_clients 和 test_baseline_clarification 通过，含 25/25 和 5 类比较器负例。仅锁定特征，无需制造 RED。详见[对照记录](../evaluations/phase-2-comparison.md)。

### TASK-025 · 建立候选状态边界

SC-040 至 SC-042 对应 TEST-040 至 TEST-042。test_retrieval_state.py -k test_state_boundary_ 在最小数据接口上 26 failed、1 passed，复现空运行键、未知版本、额外字段与归属错配未拒绝。增加独立候选类型、严格模型和接收校验后 27 passed。默认图不增加运行通道。

### TASK-026 · 合并分支事件

SC-043 至 SC-045 对应 TEST-043 至 TEST-045。test_retrieval_state.py -k test_merge_ 先 4 failed、1 passed，普通字典覆盖导致序列化顺序不定和三类冲突丢失。采用规范载荷并集，冲突拒绝计量，5 passed。验证 24 个排列、左右分组、同一事件重放及新尝试。独立整组回归 138 passed in 12.10s，1 条既有警告。无需额外重构，真实图汇合在 TASK-034 复核。

### TASK-027 · 校验四路声明与参数

SC-046 至 SC-048 对应 TEST-046 至 TEST-048。test_retrieval_tools.py -k test_registry_ 初始目录允许重复项、配置引用可变、无统一校验，22 failed。校验固定声明、有效 K 和数值、限制试验覆盖并复核公开查询原文与改写后 22 passed。无客户端构造，真正两层 K 与 MCP 参数在适配器测试复核。

### TASK-028 · 预留额度与验证归属

SC-049 至 SC-051 对应同号 TEST。test_retrieval_tools.py -k test_admission_ 先 6 failed，复现代次无效、重复领取、异参未拒、额度超发。运行预留按固定优先级且单次原子领取，0/1/3/4 额度、正反顺序与屏障竞争全部通过，6 passed。与状态合跑 60 passed。已启动故障及跨图提交检查继续见 TASK-029、034、035。

### TASK-029 · 统一时限与资源回收

SC-052 至 SC-054 对应同号 TEST。test_retrieval_tools.py -k test_lifecycle_ 先锁原池 1 passed。直调版本 18 failed、1 passed，工作线程无期限，迟到未拒，MCP 将 1 秒余量传为 3 秒，清理错误遮盖主异常。抽取 bounded_call，共用原有 12 槽，增加启动与截止检查、主异常和清理记录。原样复跑 19 passed，含两种机制 10 种时序，槽位饱和、提交失败、延迟回收，派发前后取消，5 种协议与清理组合。与旧检索及新工具组共 65 passed。取消不等于强制终止已运行的同步线程。

### TASK-030 · 适配现有检索节点

SC-047、048、054 至 057 对应同号 TEST。test_retrieval_adapters.py 三次按行为推进。过滤与向量 23 failed → 23 passed，验证中文、空格、引号、反斜杠、控制字符、10/10 与 7/13 的两个 SDK 层及编码原文。-k 'test_adapter_kg or test_adapter_web' 10 failed、6 passed → 16 passed。精确许可只发查询和 count=5，核对清理、失效、缺片及位次。-k 'test_adapter_matrix or test_adapter_bad_vectors' 22 failed → 21 passed、1 failed，复现 KG 实体对齐将 TimeoutError 折叠成一般错误。候选保留原超时后 22 passed。四路状态与非法结果、空、局部坏行均覆盖。合跑适配、工具、旧检索 126 passed。节点均使用真实 process，模型、MCP、数据客户端为替身。

### TASK-031 · 建立运行内证据池

SC-058 至 SC-060 对应同号 TEST。test_evidence_pool.py -k test_identity_ 4 failed → 4 passed。对原题 35 个 ID、32 个唯一值及 INT64 边界逐个 JSON 精确比对，验证快照与版本隔离、运行内未知域、缺失计数、URL 与标题正文身份、异文指纹、重放和冲突。冲突键剔除，命中仍可核实，未猜测资料版本。结合状态与适配器回归 97 passed。复用原 RRF 网页规范化函数即可，无需在此步修改默认节点。

### TASK-032 · 按子任务融合与重排

SC-061 至 SC-063 对应同号 TEST。test_evidence_pool.py -k test_ranking_ 初测 10 failed、1 passed，断崖等号和原数量上限已有。任务局部 Weighted RRF 后 6 failed、5 passed，手算 1/61 + 0.5/62 和独立 Web 权重误差不超过 1e-12，跨任务分表。同组 Inf 导致排序颠倒，缺失分未标记降级。复用原重排、合并与截断，整组校验后 11 passed。核实空、单项、并列、无模型、短列表、异常、NaN/Inf 及实际模型输入，和旧检索共 33 passed。

### TASK-033 · 验证全局候选覆盖

SC-064 至 SC-066 对应同号 TEST。test_evidence_pool.py -k test_coverage_ 7 failed → 7 passed。已标注 A1/A2/A3、B1、D0/D1 的容量 0/1/2/3 选择分别为空、D1、D1+A1、D1+A1+B1。复合标注同片只占一位，冲突双侧与缺失/预算分列。两次并发的同号运行互不污染。全组回归 268 passed in 12.42s，1 条已有弃用警告。离线样本不检验自动发现反证。

### TASK-034 · 装配候选固定图

SC-040、042 至 045、049 至 051、054、057、066、067、072 对应同号 TEST。test_retrieval_projection.py -k test_graph_ 先 7 failed、2 passed，未装配时无执行器或适配器记录。接入独立运行和旧节点入口后 9 passed，包含受控 Web、双引用还原、两图 8 路同步屏障及额度。再以 test_graph_tamper、reuse、repeat 注入十二类坏补丁和取消、重放，6 failed、8 passed，发现分支可覆写历史、任务号、答案等。现逐项核对账本与整份分支补丁后才允许合并并在 join 复验，14 passed，图组共 23 passed。识别失败及澄清仍直出。此步先锁定图拓扑与池，消费端在下一步校验。

### TASK-035 · 核对交付与可见证据

SC-047、049、054、056、057、060、061、063、068、069 对应同号 TEST。test_retrieval_projection.py -k test_delivery_ 第一组 7 failed、1 passed。实测旧列表丢位、同号冲突仍可回答、无来源关系进入提示。切换至池内融合与受限重排，排除冲突原片和无逐条依据的图关系，8 passed，相关回归 114 passed。预算 1、首片差一字、恰好一片和 12000 分别可见 0/0/1/2 片，评测与实参一致。第二组真实 FastAPI 同步、SSE、清空和写入检查 2 failed、13 passed，发现终结任务仍可重用，取消在生成返回前到达时仍可写入成功。修正后 15 passed，相关回归 124 passed。补测断连与换代后丢确认，交付组 25 passed。三个撤销时点、二主体及同键重试兼容。生成中断前已发出的增量不能收回，终态失败且残稿不入成功历史。

### TASK-036 · 核对脱敏观测

SC-044、051、070 对应同号 TEST。test_retrieval_projection.py -k test_observation_ 2 failed → 2 passed，原来无事件，改为结算后每个唯一回执一次白名单事件。关闭、接受、返回拒绝和抛异常的回答、可见片段、调用、计量一致，拒绝或异常各记 4 次。模拟变更接收字段不改账本。日志、标准输出、SSE 非业务事件与评测诊断未命中合成问题、凭证、正文和任务号。含相关用例 97 passed，浏览器检查见 TASK-038。业务响应、隔离评测行的 user_input 与测试内捕获的模型实参允许包含相应合成文本，未将它们作为诊断导出。

### TASK-037 · 执行配对回放与全量技术回归

SC-043、058、066、068、069、071、072 对应同号 TEST。test_retrieval_equivalence.py -k test_paired_ -s 实际运行两侧各 25/25。首次发现旧向量列表 ID 类型差异，test_paired_legacy_ids 单独复现，修正旧字段投影后两项通过。完整 25 对一致，负对照全部有效。同步与流式的 test_paired_authorization_io 两项通过，控制表读数、逐题状态、时间、体积、峰值与局限见[对照记录](../evaluations/phase-2-comparison.md)。全组 322 passed in 15.84s，0 失败、0 跳过，1 条既有警告。

### 交付前补充复验 · 沿用原场景和判据

为避免仅凭单工具的正常路径判定通过，追加了下列检查。选择器均可在查询测试目录用 `-k` 执行。全部使用合成输入，未执行真实业务操作。

| 范围 | 失败证据和处理 | 原条件复验 |
|---|---|---|
| SC-046 至 SC-049、SC-052、SC-054 至 SC-056、SC-060 | `invalid_effective_config or item_sequence or error_envelope or duplicate_rows or wrong_item or final_check_expires` 初次 17 failed。修正字符串被拆成许可项或商品、KG 非法数量及非有限阈值、复核时过期、MCP 明确错误、同批回查异文及非目标商品进入候选 | 17 passed，关联工具、适配、投影和旧检索 193 passed |
| SC-049、SC-054、SC-069 | `worker_scope_loss or guard_read_failure` 初次 6 failed。检索工作线程只有一次授权读取失败时，同步仍成功且流式发出正文。检查期间取消也可能启动操作。记录整轮授权失效并在准入后与实际启动前重查取消 | 6 passed，失败轮无成功写入或正文，下一轮正常 |
| SC-043、SC-058、SC-060、SC-068 | `same_position` 初次 3 failed。一个位次中另有合法快照或版本时，旧 KG 列表错误保留 3 项。改按完整证据键回投，稳定排序同位次命中 | 3 passed，旧列表仅 1 项，冲突不进提示 |
| SC-054、SC-056、SC-070 | `warning_receipt` 初次 3 failed。原先仅工具对象留有清理警告，单独清理失败仅报通用错误。改为内部回执保留异常计数，清理故障独立编码，不覆盖主因。晚于结算的诊断不追改结果 | 3 passed，模拟连接、调用、仅清理失败分别保留 expired、tool_error、cleanup_failed，同时有回查缺失计数 |
| SC-041、SC-047、SC-056、SC-057 | `kg_zero_threshold or kg_alignment_score or kg_entity_shape` 初次 9 failed。实体字符串被拆分、空结构被当正常空、坏分数可能进入序列化，显式零阈值被覆盖。候选校验实体结构、命中分数并保留有效阈值 | 9 passed，损坏输入不能启动下游种子查询 |
| SC-041、SC-043、SC-044、SC-046 至 SC-049、SC-055、SC-067 | `all_orders or boundary_limits or registry_required_fields or graph_client_authority` 首次 5 passed、2 failed。新测试误认同步响应会返回 task_id。改在实际图入口检查服务端生成的任务号，另断言同步响应不含内部任务号。此处为测试假设错误，未变更接口 | 7 passed，确认 24 种顺序、两层 K 极值、28 个缺字段检查和 HTTP 额外字段无授权作用 |

整理本阶段导入、移除未使用的局部赋值并注明结算时点后，7 个新增测试模块共 275 passed in 15.23s。单独复验 9 个既有模块，104 passed in 11.83s。合跑 379 passed in 17.86s。三次均 0 failed、0 skipped，仅 1 条已有 langchain-community 弃用警告。

### TASK-038 · 走查并交付隔离聊天页

SC-069、SC-073 至 SC-075，对应同号 TEST。test_phase2_page.py -k test_preview_ 起初 10 failed、1 passed，原体验入口无法验证候选分支、会话与独立回退。增加模拟客户端、内存存储、进程边界和故障样本后 11 passed。实测发现同步失败会显示 query_failed，流式气泡因模板空白撑高。test_preview_readability 初次 1 failed，在隔离响应中修正后页面组 12 passed。原 chat.html 未改。

- 首轮在 18763 实测空白不发送、双击不重复、追问补充、大小写和重复提及、Shift+Enter 换行、单路超时、空资料、全失败、生成中断和下一问恢复。取消清空保留原 12 个消息区块，确认后只剩欢迎语。18764 上复测 8 次流式、7 次同步，失败均显示中文，单品气泡高度从约 195 降至 87 像素，双型号约 109 像素。
- 最终代码在 18765 各发 7 次。流式和同步均只追问 B，补充后 A1 与 B2 各一份。单路超时仍给出 A1 接口，C1 提示资料不足。全部失败、模拟中断均显示未完成，随后单品正常。刷新恢复 6 条含 A1 的正常答复和 2 条追问，资料不足和错误提示不恢复，浏览器未见控制台错误。时间显示只观察同一分钟，不判定历史偏差已修复。
- 三张临时走查页均关闭。复核临时端口均已退出，18761 原实例保留。原样执行 test_preview_restore 和两种 test_paired_authorization_io，3 passed in 9.63s。两个引用均恢复，控制表读取为同步 6 / 27 / 6、SSE 7 / 28 / 7，未重放或迁移。
- 北京时间 2026-12-27 01:30 启动 18762 独立进程，GET 页面 200，仅监听 127.0.0.1。在应用内浏览器新标签确认模拟说明、7 个样例、空输入和单条欢迎语，控制台无警告或错误。已保留该页，未从中发出测试对话。服务运行 86400 秒，预计至北京时间 2026-12-28 01:30 左右，关机或进程停止会提前结束。

### TASK-039 · 复核材料并提交阶段验收

SC-070 至 SC-075 对应 TEST-070 至 TEST-075。本任务复核材料及全部场景，没有新增业务行为。交付页开启后再次执行 Invoke-PhaseTwoCheck，379 passed in 17.83s，0 失败、0 跳过。逐题报告、原题和提示指纹、24 个实际交付文件及 53 个本地业务和测试文件的聚合指纹一致。复核前后均未暂存或提交。

独立核对 36 组 SC / TEST、90 个实际测试函数、15 个测试组、12 条增量需求、4 项 ADR 反向索引及 33 个批准文件。一次检查将上方故障复验行重复计入验收行，改为仅读取逐场景表中的编号列，再对每个函数的说明和测试编号逐项核验。76 份 Markdown 的本地链接均有效，未见遗留旧活动路径。OpenSpec 2.4.1 严格校验 6/6，规划材料 4/4，12 项 ADDED。git diff --check HEAD 通过，未跟踪文件另查尾空白和结尾换行。结构检查与用户验收分列。

## 逐场景验收

本表均关联 [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md)。依据[启动矩阵](phase-2-start.md)和活动变更中的[状态](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-state/spec.md)、[工具](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-tools/spec.md)、[证据](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/evidence-pool/spec.md)、[兼容](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/specs/retrieval-projection/spec.md)增量逐条核对。通过限本阶段批准的离线条件。具体函数在下列模块，可在[执行计划](../plans/2026-12-27-governed-retrieval.md)的环境下使用 `Invoke-PhaseTwoCheck knowledge/test/query <完整函数名>` 重放对应测试。参数化函数会运行全部分支。

| 测试模块 | 组名前缀 | 测试函数数 |
|---|---|---:|
| [test_retrieval_equivalence.py](../../knowledge/test/query/test_retrieval_equivalence.py) | `test_baseline_`、`test_paired_` | 5 |
| [test_retrieval_state.py](../../knowledge/test/query/test_retrieval_state.py) | `test_state_boundary_`、`test_merge_` | 6 |
| [test_retrieval_tools.py](../../knowledge/test/query/test_retrieval_tools.py) | `test_registry_`、`test_admission_`、`test_lifecycle_` | 18 |
| [test_retrieval_adapters.py](../../knowledge/test/query/test_retrieval_adapters.py) | `test_adapter_` | 17 |
| [test_evidence_pool.py](../../knowledge/test/query/test_evidence_pool.py) | `test_identity_`、`test_ranking_`、`test_coverage_` | 13 |
| [test_retrieval_projection.py](../../knowledge/test/query/test_retrieval_projection.py) | `test_graph_`、`test_delivery_`、`test_observation_` | 24 |
| [test_phase2_page.py](../../knowledge/test/query/test_phase2_page.py) | `test_preview_` | 7 |

| 场景与同号测试 | 需求、决策和任务 | 验证目标 | 实测与限制 | 可复验证据 | 结论 |
|---|---|---|---|---|---|
| SC-040 / TEST-040 | SPEC-014<br>ADR-002<br>TASK-025 | 新运行与旧字段 | 并发两次实际图调用得到独立 run_ref 和无交集的来源键。修改一侧嵌套结果，另一侧不变。两主体隔离与清空后换代另见 SC-069。 | `test_state_boundary_new_runs`<br>`test_graph_topology`<br>`test_graph_parallel` | 通过 |
| SC-041 / TEST-041 | SPEC-014<br>ADR-002<br>TASK-025 | 合法往返与未知版本 | 模型和证据 JSON 往返保持字段、贡献和精确 ID。未知版本、非有限值、非法运行对象及越界字段均被拒收。 | `test_state_boundary_wire`<br>`test_adapter_kg_alignment_score`<br>`test_identity_precision`<br>`test_identity_all_orders` | 通过 |
| SC-042 / TEST-042 | SPEC-014<br>ADR-002<br>TASK-025、TASK-034 | 写入权限与跨域补丁 | 十二类分支篡改均阻断，含答案、历史、任务号、异路字段和伪回执。重排和事实生成均未启动。 | `test_state_boundary_patch`<br>`test_graph_authority`<br>`test_graph_tamper` | 通过 |
| SC-043 / TEST-043 | SPEC-015<br>ADR-002、ADR-012<br>TASK-026、TASK-034、TASK-037 | 乱序与分组 | 事件并集与证据池各跑完 24 种顺序，结合、分组、重放及真实两图并发屏障均一致。 | `test_paired_replay`<br>`test_merge_permutations`<br>`test_adapter_kg_same_position_order`<br>`test_identity_all_orders`<br>`test_graph_topology`<br>`test_graph_parallel` | 通过 |
| SC-044 / TEST-044 | SPEC-015<br>ADR-002、ADR-012<br>TASK-026、TASK-036 | 重复事件与不同尝试 | ABA 与 AB 的用量一致。同渠道新尝试单列，完整回执重放后仍 3 次实际启动、1 次重排和 1 次生成。 | `test_merge_replay`<br>`test_identity_all_orders`<br>`test_graph_repeat_result`<br>`test_observation_outcomes` | 通过 |
| SC-045 / TEST-045 | SPEC-015<br>ADR-002、ADR-012<br>TASK-026 | 同键异值 | 同键正文、状态或用量不同均形成吸收冲突，正反顺序相同，拒绝正常结算与生成。 | `test_merge_conflict`<br>`test_graph_tamper` | 通过 |
| SC-046 / TEST-046 | SPEC-016<br>ADR-005<br>TASK-027 | 工具声明与拒绝路径 | 仅允许四个只读声明。逐项删除 28 个必填字段以及未知、重复或修改目标均被拒绝。 | `test_registry_closed`<br>`test_registry_invalid_effective_config`<br>`test_registry_item_sequence`<br>`test_registry_required_fields`<br>`test_graph_client_authority` | 通过 |
| SC-047 / TEST-047 | SPEC-016<br>ADR-005<br>TASK-027 | 整组参数先验 | 兼容 10/10，显式 7/13、1/16384、16384/1 均核对请求与返回上限。0、16385、非整数及无效生效配置在调用前被拒。 | `test_registry_invalid_k`<br>`test_registry_parameters`<br>`test_registry_isolation`<br>`test_registry_invalid_effective_config`<br>`test_adapter_vectors`<br>`test_adapter_kg_zero_threshold`<br>`test_adapter_boundary_limits`<br>`test_delivery_budget_and_evaluation` | 通过 |
| SC-048 / TEST-048 | SPEC-016<br>ADR-005<br>TASK-027、TASK-030 | 最小外发与来源信任 | 默认和不匹配路径不创建 MCP，许可样例只发 query 和 count=5。伪指令没有引入新调用。 | `test_registry_web`<br>`test_registry_invalid_effective_config`<br>`test_adapter_web_blocked`<br>`test_adapter_web`<br>`test_graph_client_authority` | 通过 |
| SC-049 / TEST-049 | SPEC-017<br>ADR-002、ADR-005<br>TASK-028、TASK-034 | 过期会话与隔离评测 | 派发前清空未启动检索。在途或提交前撤销无新成功写入。一次权限读取失败也使当前轮中止，下一次新请求成功。 | `test_paired_authorization_io`<br>`test_admission_scope`<br>`test_lifecycle_final_check_expires`<br>`test_admission_worker_scope_loss`<br>`test_graph_authority`<br>`test_graph_reuse_and_cancel`<br>`test_delivery_stale_task`<br>`test_delivery_revoke`<br>`test_delivery_ack_lost`<br>`test_delivery_guard_read_failure`<br>`test_graph_client_authority` | 通过 |
| SC-050 / TEST-050 | SPEC-017<br>ADR-002、ADR-005<br>TASK-028 | 最后一个额度 | 四路并发按固定顺序预留，默认 Web 关闭时 0/1/3/4 个名额分别启动 0/1/3/3 路。显式许可时上限 4 可用满。 | `test_admission_last_slot`<br>`test_graph_grants` | 通过 |
| SC-051 / TEST-051 | SPEC-017<br>ADR-002、ADR-005<br>TASK-028、TASK-036 | 重入和失败计量 | 同一授权并发领取只有一次可用。已启动故障和超时仍计量，未知 Token 及成本保持空值。 | `test_admission_reentry`<br>`test_graph_grants`<br>`test_graph_reuse_and_cancel`<br>`test_observation_outcomes` | 通过 |
| SC-052 / TEST-052 | SPEC-018<br>ADR-005<br>TASK-029 | 更早的截止时间 | 本地与 MCP 分别取更早的截止，恰好到期、复核时到期均拒收，未启动则零调用。 | `test_lifecycle_deadlines`<br>`test_lifecycle_protocol`<br>`test_lifecycle_final_check_expires` | 通过 |
| SC-053 / TEST-053 | SPEC-018<br>ADR-005<br>TASK-029 | 资源饱和与恢复 | 共享进程 12 槽。单槽屏障下饱和拒绝，晚归前不释放，提交失败可恢复，不重复返还。 | `test_lifecycle_baseline_pool`<br>`test_lifecycle_slots` | 通过 |
| SC-054 / TEST-054 | SPEC-018<br>ADR-005<br>TASK-029 | 取消和协议清理 | 预先取消、检查中取消为零派发。在途取消无成功发布。连接、调用、正常返回均只清理一次，主失败与清理警告可分辨。 | `test_lifecycle_cancel`<br>`test_lifecycle_protocol`<br>`test_admission_worker_scope_loss`<br>`test_adapter_web_cleanup`<br>`test_adapter_web_error_envelope`<br>`test_graph_reuse_and_cancel`<br>`test_delivery_generation_cancel`<br>`test_delivery_disconnect_and_retry`<br>`test_delivery_warning_receipt` | 通过 |
| SC-055 / TEST-055 | SPEC-019<br>ADR-005、ADR-006<br>TASK-030 | 向量与 HyDE 保真 | 型号包含内部空格、中文标点时约束保留。引号、反斜杠、控制字符被拒。校验实际编码和假设次数，跨商品原片不入池。 | `test_registry_item_sequence`<br>`test_adapter_filter_rejects`<br>`test_adapter_vectors`<br>`test_adapter_bad_vectors`<br>`test_adapter_wrong_item`<br>`test_adapter_boundary_limits` | 通过 |
| SC-056 / TEST-056 | SPEC-019<br>ADR-005、ADR-006<br>TASK-030 | 图谱回查与网页结构 | 含 3 个非法引用、1 个缺片的 KG 组保留 3 个原位。坏对齐分、损坏实体、异常网页和空页分开，清理及缺片计数可回查。 | `test_adapter_kg_backfill`<br>`test_adapter_web`<br>`test_adapter_web_protocol`<br>`test_adapter_web_error_envelope`<br>`test_adapter_kg_duplicate_rows`<br>`test_adapter_wrong_item`<br>`test_adapter_kg_entity_shape`<br>`test_adapter_kg_alignment_score`<br>`test_adapter_kg_zero_threshold`<br>`test_delivery_kg_provenance`<br>`test_delivery_warning_receipt` | 通过 |
| SC-057 / TEST-057 | SPEC-019<br>ADR-005、ADR-006<br>TASK-030、TASK-035 | 状态到结果的判定 | 四种工具各跑 5 种状态。全正常空返回资料不足，全跳过或只有损坏来源为失败，局部可用仍可作答。 | `test_adapter_web_protocol`<br>`test_adapter_web_cleanup`<br>`test_adapter_matrix`<br>`test_adapter_bad_vectors`<br>`test_adapter_kg_entity_shape`<br>`test_adapter_kg_alignment_score`<br>`test_graph_grants`<br>`test_delivery_conflicts`<br>`test_delivery_http` | 通过 |
| SC-058 / TEST-058 | SPEC-020<br>ADR-002、ADR-006<br>TASK-031 | 同片异型与快照 | 35 个大整数、32 个不同值与有符号 INT64 边界均精确保留。41 和 0041 同片，跨快照隔离，缺快照单列。 | `test_paired_legacy_ids`<br>`test_identity_snapshots`<br>`test_identity_precision`<br>`test_delivery_same_position_conflict` | 通过 |
| SC-059 / TEST-059 | SPEC-020<br>ADR-002、ADR-006<br>TASK-031 | 网页和本地分域 | 相同 URL 下两条摘要共用身份并保留两个指纹。无地址按标题和正文区分，同文本地片独立。 | `test_identity_web` | 通过 |
| SC-060 / TEST-060 | SPEC-020<br>ADR-002、ADR-006<br>TASK-031 | 冲突与排除项 | 同键异文从旧列表、融合、重排及提示中排除。仅冲突时失败，同位次合法分版保留，反序结果一致。 | `test_adapter_kg_duplicate_rows`<br>`test_adapter_kg_same_position_order`<br>`test_identity_conflict`<br>`test_delivery_conflicts`<br>`test_delivery_same_position_conflict` | 通过 |
| SC-061 / TEST-061 | SPEC-021<br>ADR-006<br>TASK-032 | 跨轮重复与最佳位次 | 同路多轮取原位最优票，1/61 + 0.5/62 与手算绝对误差 ≤ 1e-12。Web 独立加权，空位不压紧。 | `test_ranking_repeated`<br>`test_delivery_rank_projection` | 通过 |
| SC-062 / TEST-062 | SPEC-021<br>ADR-006<br>TASK-032 | 跨任务复用与同分 | 同片两任务仅一份原文，A 表为 1、2、3、4，B 表为 4、1。同分按渠道、原位和稳定键处理。 | `test_ranking_tasks` | 通过 |
| SC-063 / TEST-063 | SPEC-021<br>ADR-006<br>TASK-032 | 消费端与重排降级 | 只对融合保留的任务文本重排。模型缺失、异常、短列表、NaN、Inf 按原序有界返回，断崖等号可截断。 | `test_ranking_rerank`<br>`test_ranking_boundary`<br>`test_delivery_rank_projection` | 通过 |
| SC-064 / TEST-064 | SPEC-022<br>ADR-006<br>TASK-033 | 双屏与扩展坞互斥 | 已标注双屏和扩展坞在 3 个名额下保留 D1、A1、B1。改变任务到达顺序结果一致。 | `test_coverage_screens` | 通过 |
| SC-065 / TEST-065 | SPEC-022<br>ADR-006<br>TASK-033 | 预算不足与证据缺失 | 0 至 3 档不超额。单名额优先保留 D1，复合标注只占一位。缺失、预算省略、冲突分别记录。 | `test_coverage_screens`<br>`test_coverage_missing`<br>`test_coverage_conflict` | 通过 |
| SC-066 / TEST-066 | SPEC-022<br>ADR-006<br>TASK-033、TASK-037 | 运行间隔离与单任务兼容 | 并发使用同号证据得到独立正文，单任务保持重排顺序，配对组没有额外模型或工具调用。 | `test_paired_replay`<br>`test_coverage_isolation`<br>`test_graph_parallel` | 通过 |
| SC-067 / TEST-067 | SPEC-023<br>ADR-002、ADR-005、ADR-006<br>TASK-024、TASK-034 | 默认路径与澄清出口 | 默认和候选沿用相同两条边。追问、解析故障直接输出。伪装的 HTTP 字段未改变图、任务授权、K 或 Web。 | `test_baseline_clients`<br>`test_baseline_clarification`<br>`test_graph_topology`<br>`test_graph_direct`<br>`test_graph_authority`<br>`test_graph_client_authority` | 通过 |
| SC-068 / TEST-068 | SPEC-023<br>ADR-002、ADR-005、ADR-006<br>TASK-035、TASK-037 | 字段和实际可见清单 | 一字符、首片差一字、恰好首片、12000 字符分别入模 0、0、1、2 片。提示、评测与可见清单一致，无法逐条关联的关系另计省略。 | `test_paired_replay`<br>`test_paired_legacy_ids`<br>`test_delivery_rank_projection`<br>`test_delivery_budget_and_evaluation`<br>`test_delivery_conflicts`<br>`test_delivery_kg_provenance`<br>`test_delivery_same_position_conflict` | 通过 |
| SC-069 / TEST-069 | SPEC-023<br>ADR-002、ADR-005、ADR-006<br>TASK-035、TASK-038 | 交付与写入兼容 | 同步与 SSE 正常、追问、空、失败和中断均有对应动作。正常流 final 一次，撤销断流，失败无成功写入，同键清空重试不影响新代次。 | `test_paired_authorization_io`<br>`test_delivery_http`<br>`test_delivery_stale_task`<br>`test_delivery_generation_cancel`<br>`test_delivery_revoke`<br>`test_delivery_disconnect_and_retry`<br>`test_delivery_ack_lost`<br>`test_delivery_guard_read_failure`<br>`test_preview_pair`<br>`test_preview_recovery`<br>`test_preview_owners` | 通过 |
| SC-070 / TEST-070 | SPEC-024<br>ADR-012<br>TASK-036、TASK-039 | 观测关闭或故障 | 接收者关闭、成功、拒绝或异常均不改变业务与用量。模拟敏感标记未进入观测、受控日志、SSE 诊断及评测诊断，浏览器控制台无报错。 | `test_observation_outcomes`<br>`test_observation_privacy`<br>`test_delivery_warning_receipt` | 通过 |
| SC-071 / TEST-071 | SPEC-024<br>ADR-012<br>TASK-024、TASK-037、TASK-039 | 同条件成对回放 | 两侧各 25/25，共同有效 25 对。除约定字段外旧输出摘要一致，漏行、改字段及多调用均能检出。 | `test_baseline_clients`<br>`test_paired_replay`<br>`test_paired_legacy_ids`<br>`test_paired_authorization_io` | 通过 |
| SC-072 / TEST-072 | SPEC-024<br>ADR-012<br>TASK-024、TASK-034、TASK-037、TASK-039 | 验证覆盖真实性 | 实际节点、执行器和适配器分别计数。缺失一次回执或绕过分支均阻断。许可组使用模拟 MCP，正常组无连接。 | `test_baseline_clients`<br>`test_paired_replay`<br>`test_paired_authorization_io`<br>`test_graph_topology`<br>`test_graph_tamper` | 通过 |
| SC-073 / TEST-073 | SPEC-025<br>ADR-005、ADR-006、ADR-012<br>TASK-038、TASK-039 | 多型号追问与重复来源 | 两种模式先只追问 B，补充后 A1 与 B2 各出现一次。大小写、重复型号及换行均复验。 | `test_preview_boundary`<br>`test_preview_pair` | 通过 |
| SC-074 / TEST-074 | SPEC-025<br>ADR-005、ADR-006、ADR-012<br>TASK-038、TASK-039 | 局部故障和恢复 | HyDE 超时保留 A1，C1 无资料，全故障及中断显示未完成。下一问恢复，取消与确认清空有效。刷新局限另列。 | `test_preview_recovery`<br>`test_preview_owners`<br>`test_preview_readability` | 通过 |
| SC-075 / TEST-075 | SPEC-025<br>ADR-005、ADR-006、ADR-012<br>TASK-038、TASK-039 | 关闭候选与交付边界 | 临时进程退出，双引用还原且原图无候选状态。独立回环页 HTTP 200，打开时无测试对话，期限与边界已交代。 | `test_preview_boundary`<br>`test_preview_owners`<br>`test_preview_restore`<br>`test_preview_origin` | 通过 |

## 实际文件和批准范围

[阶段启动 B v1.0](phase-2-start.md)批准的[设计表](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/design.md)与[任务表](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md)为范围基准。以下按启动时工作树计算，共修改 14 个、新增 19 个、删除 0 个。业务代码为 7 改 8 增，测试和页面 9 增，文档与任务 7 改 2 增。任务列用于追溯计划责任，后续边界修复的触点另见补充复验。

| 文件 | 操作 | 任务 |
|---|---|---|
| [knowledge/processor/query_process/state.py](../../knowledge/processor/query_process/state.py) | 修改 | TASK-025、TASK-026 |
| [knowledge/processor/query_process/base.py](../../knowledge/processor/query_process/base.py) | 修改 | TASK-029、TASK-034 |
| [knowledge/processor/query_process/main_graph.py](../../knowledge/processor/query_process/main_graph.py) | 修改 | TASK-034、TASK-035 |
| [knowledge/processor/query_process/nodes/query_kg.py](../../knowledge/processor/query_process/nodes/query_kg.py) | 修改 | TASK-030 |
| [knowledge/processor/query_process/nodes/web_search_mcp.py](../../knowledge/processor/query_process/nodes/web_search_mcp.py) | 修改 | TASK-029、TASK-030 |
| [knowledge/processor/query_process/nodes/rrf.py](../../knowledge/processor/query_process/nodes/rrf.py) | 修改 | TASK-031、TASK-032、TASK-035 |
| [knowledge/processor/query_process/nodes/rerank.py](../../knowledge/processor/query_process/nodes/rerank.py) | 修改 | TASK-032、TASK-035 |
| [knowledge/processor/query_process/retrieval/__init__.py](../../knowledge/processor/query_process/retrieval/__init__.py) | 新增 | TASK-025 |
| [knowledge/processor/query_process/retrieval/contracts.py](../../knowledge/processor/query_process/retrieval/contracts.py) | 新增 | TASK-025、TASK-027、TASK-030、TASK-031 |
| [knowledge/processor/query_process/retrieval/merge.py](../../knowledge/processor/query_process/retrieval/merge.py) | 新增 | TASK-026、TASK-028 |
| [knowledge/processor/query_process/retrieval/registry.py](../../knowledge/processor/query_process/retrieval/registry.py) | 新增 | TASK-027、TASK-028 |
| [knowledge/processor/query_process/retrieval/executor.py](../../knowledge/processor/query_process/retrieval/executor.py) | 新增 | TASK-028、TASK-029、TASK-034、TASK-036 |
| [knowledge/processor/query_process/retrieval/adapters.py](../../knowledge/processor/query_process/retrieval/adapters.py) | 新增 | TASK-030 |
| [knowledge/processor/query_process/retrieval/evidence.py](../../knowledge/processor/query_process/retrieval/evidence.py) | 新增 | TASK-031、TASK-032、TASK-033 |
| [knowledge/processor/query_process/retrieval/projection.py](../../knowledge/processor/query_process/retrieval/projection.py) | 新增 | TASK-034、TASK-035 |
| [knowledge/test/query/phase2_fixtures.py](../../knowledge/test/query/phase2_fixtures.py) | 新增 | TASK-024、TASK-028、TASK-029、TASK-030、TASK-034、TASK-037、TASK-038 |
| [knowledge/test/query/test_retrieval_equivalence.py](../../knowledge/test/query/test_retrieval_equivalence.py) | 新增 | TASK-024、TASK-037 |
| [knowledge/test/query/test_retrieval_state.py](../../knowledge/test/query/test_retrieval_state.py) | 新增 | TASK-025、TASK-026 |
| [knowledge/test/query/test_retrieval_tools.py](../../knowledge/test/query/test_retrieval_tools.py) | 新增 | TASK-027、TASK-028、TASK-029 |
| [knowledge/test/query/test_retrieval_adapters.py](../../knowledge/test/query/test_retrieval_adapters.py) | 新增 | TASK-030 |
| [knowledge/test/query/test_evidence_pool.py](../../knowledge/test/query/test_evidence_pool.py) | 新增 | TASK-031、TASK-032、TASK-033 |
| [knowledge/test/query/test_retrieval_projection.py](../../knowledge/test/query/test_retrieval_projection.py) | 新增 | TASK-034、TASK-035、TASK-036 |
| [knowledge/test/query/phase2_preview.py](../../knowledge/test/query/phase2_preview.py) | 新增 | TASK-038 |
| [knowledge/test/query/test_phase2_page.py](../../knowledge/test/query/test_phase2_page.py) | 新增 | TASK-038 |
| [docs/evaluations/phase-2-comparison.md](../../docs/evaluations/phase-2-comparison.md) | 新增 | TASK-024、TASK-036、TASK-037、TASK-039 |
| [docs/reviews/phase-2-end.md](../../docs/reviews/phase-2-end.md) | 新增 | TASK-024、TASK-039 |
| [docs/reviews/phase-2-start.md](../../docs/reviews/phase-2-start.md) | 修改 | TASK-024 |
| [docs/architecture/agent-query-graph.md](../../docs/architecture/agent-query-graph.md) | 修改 | TASK-039 |
| [docs/architecture/domain-models.md](../../docs/architecture/domain-models.md) | 修改 | TASK-039 |
| [docs/architecture/security-and-privacy.md](../../docs/architecture/security-and-privacy.md) | 修改 | TASK-039 |
| [docs/evaluations/README.md](../../docs/evaluations/README.md) | 修改 | TASK-039 |
| [docs/STATUS.md](../../docs/STATUS.md) | 修改 | TASK-024、TASK-039 |
| [openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md) | 修改 | TASK-039 |

- 相对 HEAD 整棵独立工作树为 35 个修改、84 个未跟踪文件，包含之前的文档和 Phase 1。启动时为 34 个修改、65 个未跟踪，主图在本次首次相对 HEAD 变动。新增 19 个文件和变动的 14 个文件与上表逐一核对。暂存区为空。未改原工作树、旧测试、正式规格、历史归档、导入、提示、原始题集、公共 API、原聊天模板和依赖。
- 交付版主图 SHA-256 为 `988b78b7b7a50f1daf1d2ee3a6be602c71edc1a20e3ad377d6b75c40310d5a8a`。按仓库相对路径排序，逐项拼接 UTF-8 路径、一个零字节及文件 SHA-256 原始 32 字节，再整体计算 SHA-256。上表前 24 个业务及测试文件为 `7303b609aca341a68ad3fcaf9d41984bd3e03b16e51596eeedad16153e832895`，相对 HEAD 全部 53 个已修改和未跟踪的 knowledge 文件为 `28fe766eac8de4d3bbafd3c9b7167c19f59e7b86b59b5fc989437014144af216`。逐文件读取工作树字节，含实际行尾。
- 实施中按失败证据回到原任务修正。TASK-037 恢复向量旧字段整数类型。页面走查后在既定文件内补强权限、时限、同号异文和图谱诊断。Reducer 传尝试与结果摘要，正文由单次投影对象持有至汇合。这个实现保留原分支字段，减少事件中的正文复制。用户可见变化只在隔离模板响应中。没有改变公共契约、依赖、授权边界或验收标准。

## 限制、复审和回退

- 审查与技术复核由 Codex 在独立工作树完成，未做独立第三方审计。临时服务、会话互斥、信号量与取消标记为进程内机制。已启动的同步客户端可以在外层超时后继续运行，完成前仍占用槽位。故障回执只冻结结算时已知的警告。实际生产压力、持久化、跨进程取消和恢复均未验证。
- 并行四路只执行 root 单轮。人工标注的双屏反证可被优先保留，没有验证模型自动发现限制的能力。候选保守省略当前无法逐条绑定原片的图关系。旧向量列表仍可能持有原生大整数，证据、可见清单及跨语言交接必须使用精确字符串。完整事实核验、动态 DAG、ReAct 和 Mem0 不属于本次交付。
- 接入真实服务前需复审授权读取成本、状态体积、真实快照、逐条关系出处及第三方外发许可。若要减少授权读取，须先证明不同撤销时序下仍能阻止旧轮发布。当前未放宽检查。
- 回退时先停止接受新的候选请求，退出受控宿主。原路由引用与原图引用应同时恢复。以 test_preview_restore 和 test_paired_authorization_io 核实旧图正常、无额外调用，不为在途请求自动重跑，不清库、不迁移、不重置工作树。默认服务无需切换。


## 第二次审批

**2026-12-27 · Codex 根据[本次用户委托](delegation-2026-12-27.md)代验通过 Phase 2 v1.0。** 未声称用户亲测。同日 01:48 在临时回环端口 18782 独立复查。流式与同步均只追问 B 系列，补 B2 后各型号显示一次。全部失败后恢复单品查询。流式另测单路超时、C1 资料不足、模拟中断、刷新和取消或确认清空。浏览器错误与警告均为 0。原交付页未写入测试消息。复现刷新时仅剩失败请求和无资料请求的用户提问，未将失败写为成功。该限制在启动单明确排除，转后续候选的终态恢复验证。

复查 53 个业务与测试文件，聚合指纹与上文一致。按原执行计划重跑，首次临时目录受限导致退出 1，不能算 RED。使用新的独立临时目录与允许的权限原样复跑，379 passed in 17.95s，0 failed，0 skipped，1 条原有弃用警告。25 对客户端层回放仍全部通过。严格校验 6/6。无真实环境、上线或对外发布结论。

[归档](../../openspec/changes/archive/2026-12-27-introduce-governed-retrieval/tasks.md)由 OpenSpec 2.4.1 合并，4 项增量与正式正文逐行一致，12 个需求、36 个场景。归档后 9/9 严格校验通过，保留 CLI 对超过十项增量的非阻断建议。

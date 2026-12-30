# Phase 13 · 模型服务可靠性与真实决策质量闭环

2026-12-29。用户明确进入本阶段。按[受托双节点](delegation-2026-12-27.md)和后续真实集成授权代办，签署人 Codex，区别于用户亲测。仅独立工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056。初始含分支行 1556 行，保留原有未提交内容。

[Phase 12 验收](phase-12-end.md) · [提案](../../openspec/changes/archive/2026-12-29-harden-live-inference/proposal.md) · [增量](../../openspec/changes/archive/2026-12-29-harden-live-inference/specs/live-inference-reliability/spec.md) · [预登记设计、门槛与回退](../../openspec/changes/archive/2026-12-29-harden-live-inference/design.md) · [逐文件任务与验证](../../openspec/changes/archive/2026-12-29-harden-live-inference/tasks.md)

## 受托启动 · v1

同意在 PRD-001 B1、ADR-003 至 012、SPEC-148 至 153 内完成 TASK-586 至 595，按 SC/TEST-516 至 525 逐项验证。先以替身复现心跳超时、服务降级和条件误判，再按设计上限做受控条件实验、同目录新事实三版配对和本地页面受托验收。页面可查传输失败位置、限制识别和逐项来源。基线参照上一阶段基础 12,872 项、插件 456 项及未完的复验。之前所有结果保持原状。

本次只动独立手册客户端和内部候选。仅用合成问题、获准手册、DeepSeek Flash、本地 BGE 和 VMware 只读查询，不读取真实对话。禁止修改公开契约、数据归属、默认判断策略、模型、历史评测、生产、提交或推送。单纯延长超时和自动重试不能解决缺失计量，反问也不能靠反转关键词校正。无新商品，已将同目录诊断与独立商品外验分开。工程通过不等于可切换。保留历史 TASK-065、528 至 531。

启动核对通过。OpenSpec 全部严格校验 122/122，SPEC、场景、任务编号唯一，595 个任务含本次 10 项及历史 5 项待办。只读目录 660 片、616 个唯一归属键。

## 受托技术复审 · v1.1

首次推理 09:29 UTC 返回 402，官方余额可用字段为假。按委托继续无模型验证，增加 SC/TEST-526、TASK-596。批准单独只读取证，保留全部实测门槛。无账号充值、凭据切换、自动试扣或补跑旧题。禁止把本次 402 外推为上阶段所有异常的原因。候选与基线共用真实模型边界。独立无模型分支仅用于诊断，不向问答用户发布结论。

## 09:33 UTC · 业务候选与取证方法冻结

下列路径以 knowledge/ 为根，SHA-256 统一 LF。此后不按新题或裁判调整业务逻辑。已揭晓开发诊断限 Q01、02、03、07、08、09 和 Q07 的正问变体，保留 240 次上限。新事实排除这组商品。任何真实模型批次均须先通过新的负载预检。

| 代码 | SHA-256 |
|---|---|
| api/live_manual.py | `ffc1fdd9cf748b3e21df459c20f6ea54e4cf6c842002f24e92f1c5a159bf41eb` |
| processor/query_process/agent/model.py | `e56d253ef5e0e6f28e1f6be399bb4582470d054764fa8e85c4c95a0867415f37` |
| services/live_transport.py | `21b8d080caae59570f2fcb44dc8a8b191f0b1a21cb9f9e299a1d7fb69f5a28e4` |
| services/live_agent.py | `8fa6a3016612deadf91288f8aa667a8c061554c5547e04248c0e5e4f0c403766` |
| services/live_manual_service.py | `0c89241d35c9a2aaec7d8b4576a86cf6468a2b4cff43875c621293eb412ebec1` |
| services/live_evidence.py | `39db684bc5e1899d55b9b5d9a3c3b1a49199a6c17338d6999284cfc7026901d4` |
| services/live_decisions.py | `5655e12dacf45768bbaf377776d3b97515aadc6538aed316dff9e2153e68e986` |
| services/live_constraints.py | `ba13da2f9be68ee596ea666aa0b9e6d81ad18774c2a7a61d3d1d9597e6239bec` |
| services/live_scope.py | `d10a8b19ce67afcc505be1382119d170922016907d626a3cac16b56ca331ad14` |
| test/live_phase13_retrieval.py | `5a0c3789054f6cc0f9b23756ecda2fcee785e325add90020275738a4b1f6b810` |

## 新题与只读取证冻结

原题历史位置 177 个，另排除 70 个历史金标或发布片号与 5 款本阶段开发商品。16 款，20 题，18 个唯一商品片号，14 道有证含 4 道双商品、6 道限制，4 道缺证，2 道澄清。题集 37207b6afc5c8f25ce0c1a1ade5fe1ca54e899a4b4dbb3213d4fd7e0f154d339。清单和唯一归属分别为 171988d1d810791c1b32f295aa3637dbace793e23e7f8e3576d4bac0713081f6、85323e8b07b5fee5566be451dc628b0a36ee09214f988a063da81613ef644d65。inference_cases 4a668b358565be57d13c3e43a8bd74d14d7dbe76332c5eeebdce836207e8355b。取证代码在上次冻结的 inspect_case 之后只追加故障位置、落盘与只读 CLI，完整 SHA-256 3feb55325d4ee09d3a04e6877f0844e891a7cbf8c5df3838a3b9a0965969e63b。开发问法 D07 只比较两版复核，另外六题各三版，共 20 个位置。候选与金标不再变更。

## 09:51 UTC · 时钟精度复审

真实 TCP 回环验证通过了断开和单发，但 Windows 的 monotonic 刻度使约 1 至 3 毫秒的回包记为零。按 SC-516、517 修正传输阶段计时，只换用单调高分辨率的 perf_counter。策略与业务预算不变，未查看任何新题模型输出。既有健康、只读取证和业务指纹保持原始来源。新的代码指纹在首次真实业务批次前另行固定。

## 10:08 UTC · 派发和结算复审 v1.2

初版协议 SHA-256 为 `8ee801770b33e637161671474d2fc9d64db18e2d8fbadcd578a4f84aaca427be`。目前正式问答、受控实验、校准、裁判与开发诊断均未派发。检查发现清单先写完成再校验尾部快照，且独立摘要仅在生成报告时核验，可能错认完整批次。按 TASK-591、594、595 受托复审，在派发入口和离线报告共用独立指纹，补齐现场复核、停派、账本和未完成批次的校验。新增 knowledge/evaluation/inference_pins.py 存不含业务数据的独立摘要。任何后验失败保留原始行，禁止按完成计分或重跑。仅影响评测器、报告和对应测试，不改变问法、候选、模型、价目、上限和比较门槛。初次拒绝和只读实测原件保持不变。

## 实际推理前的最终冻结

2026-12-29 UTC。v1.2 只复审测量、归档和报告链路。第二次冻结的[协议清单](../../knowledge/evaluation/reports/phase13/protocol.json)共 33 项，SHA-256 为 `3ca27c6a5c008370531e5da2331a17a4cb5f0f9c6265a293e772898e6ca4d8c8`。其中传输文件改用高精度时钟后为 `d550a21c665edc7bc248d0e687001c02af41347dd4bda5d1a0f0d387a11e5f80`。独立控制集 `4b050e8c43ab02fa737b762b5097b3436bb56ad9c0742122e2215861bdbe73b3`。核对时，首次 402、回环、只读取证仍用各自的原始文件和[独立登记值](../../knowledge/evaluation/inference_pins.py)。本次迭代没有模型生成的业务答案、对照标签或语义判定可供调优。

新增验证发现尾部复读异常仍写成功、嵌套结算、清单删项、重复预检放行、错误费用时段和故障行误判。在 SC-521、524、525 内修正。独立指纹和账本核验在裁判读取及报告生成时共用。保持 20 题、12 对、业务候选和原始门槛。已有健康拒绝不再发起付费重试。仅当可用状态恢复时允许为未开始的批次做新预检。

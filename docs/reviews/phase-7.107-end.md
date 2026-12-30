# Phase 7.107 · 长期购物偏好验收

2026-12-28 · [启动范围](phase-7.107-start.md) · [受托验收](delegation-2026-12-27.md) · [本机页面](http://127.0.0.1:18781/front/chat.html) · [使用、实测与限制](../evaluations/phase-7.107-profile.md)

用户明确启动长期记忆建设。Codex 按委托执行技术验收和浏览器走查，未记作用户亲测。面向 PRD-001 B1、ADR-008、009、010、012。工作树 codex/agentic-rag，基点 596291512d501ca633f84f9c3893fff30e5e7056。未提交、推送、迁移或修改默认查询。仍为本机单进程，退出后按 [7.106 启动说明](../evaluations/phase-7.106-memory.md)重启，可加 `-NoMemory` 关闭记忆。

## 逐项复查

[专项测试](../../knowledge/test/query/test_profile_long_term.py)由[离线环境](../engineering/agent-checks.md)运行。表内 RED 只记录业务失败，夹具参数与模拟 DOM 初始缺失的错误均先修正再重测。

| 任务与验证 | 文件与缺陷复现 | 通过证据 |
|---|---|---|
| TASK-540 · SC-471 / TEST-471 | 新增 [profile_facts.py](../../knowledge/processor/query_process/memory/profile_facts.py) 和专项。空实现无法提取四项和规范化接口，2 项失败。后续口语及隐私样本 10 项失败 | test_personal_statements、test_unsafe_statements、test_spoken_updates_and_privacy。可更正预算与接口，跳过拒绝、敏感、第三方、假设与同句冲突 |
| TASK-541 · SC-472 / TEST-472 | 新增 [profile_memory.py](../../knowledge/processor/query_process/memory/profile_memory.py)、[profile_probe.py](../../knowledge/test/memory/profile_probe.py)，修改 [device_memory.py](../../knowledge/processor/query_process/memory/device_memory.py)、[mem0_devices.py](../../knowledge/processor/query_process/memory/mem0_devices.py)。最初授权、时效、竞争等 12 项失败 | test_profile_lifecycle、test_profile_expiry_and_cleanup、test_partial_write_and_version_race。按上阶段模型环境设置插件路径，运行 `python -B -m knowledge.test.memory.profile_probe --synthetic`。真实 SDK、固定四维向量，三次重开场景通过，未检测到联网或残留测试标记。文件检测不证明介质擦除 |
| TASK-542 · SC-473 / TEST-473 | 修改 [live_manual_service.py](../../knowledge/services/live_manual_service.py) 和记忆模块。初始召回 2 项、SDK 过滤 5 项、问答融合 6 项失败 | test_recall_is_ranked_and_current、test_semantic_sdk_boundary、test_dialog_to_plan、test_extraction_failure_preserves_answer、test_no_evidence_no_auto_write。真实浏览器同问分别引用 HDMI 和 VGA，独立核对四个原片。当前提问优先，产品证据不由记忆生成 |
| TASK-543 · SC-474 / TEST-474 | 修改 [live_manual.py](../../knowledge/api/live_manual.py)、[live_manual.html](../../knowledge/front/live_manual.html)。新接口初始 404，接入后页面缺控件。另发现单次跳过持续选中、存储故障后管理页返回 503 | test_profile_http_isolation、test_real_profile_route、test_browser_skip_is_one_turn、test_profile_revoke_on_read_outage。脚本与接口通过。浏览器复验自动写入、重启、跳过、纠错、手动维护、来源、撤回和停用。测试空间已清空 |
| TASK-544 · SC-471 至 474 | 新增本页和评测记录，更新工程导航、评测导航、上阶段说明及交接状态 | 见下方回归结果与归档核对 |

## 真实故障修正

首轮实际问题“我偏好 HDMI，怎么连接计算机？”经浏览器与独立 HTTP 均返回 503，偏好维持为空。定位到 60 条可见候选中模型选择四条，超过原服务每款三条上限。test_one_product_matches_reference_limit 实际得到单款和双款格式上限 [6, 6]。补齐单款提示和 Schema 后为 [3, 6]，保留逐款限制，原样 HTTP 及浏览器均成功且自动保存。未添加重试，未放宽引用标准。

## 回归与决定

- `python -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_profile_long_term.py knowledge/test/query/test_live_manual.py knowledge/test/query/test_mem0_device_preferences.py` 134 通过。
- `python -B -m knowledge.test.query.agent_acceptance` 初轮 12308 通过。引用上限修正后完整重跑，12309 通过，293.96 秒，LOCAL_CHECKS 七组均通过。恢复与观测插件单独运行 426 通过，49.71 秒。两组保留已有的 langchain-community 和 AnyIO 弃用警告，覆盖范围有交集，不相加。
- 真实 SDK、真实 BGE、两组独立浏览器凭据与手册服务使用不同探测，详见实测说明。首要场景通过，未观测到跨主体记录、旧版复活、未同意写入、捏造原片。用户画像只覆盖受控类别。未开放账户跨设备同步，未验证大规模并发、物理擦除或独立语义效果。原运行环境四项依赖冲突未改动。
- OpenSpec 规划材料 4/4、归档前严格校验 116/116，新增编号唯一。按委托通过本机范围，批准同步 [SPEC-147](../../openspec/specs/shopping-profile/spec.md) 和[归档任务](../../openspec/changes/archive/2026-12-28-learn-shopping-preferences/tasks.md)。生产准入保持关闭，release=false，holdout 和 semantic 为空。
- 归档后 OpenSpec 严格校验 116/116。正式与归档的需求正文及四个场景一致，36 处关联本地链接可达，九个业务和测试文件检查通过。git diff --check 通过，暂存区为空。最终页面 HTTP 200，商品目录 30 款。

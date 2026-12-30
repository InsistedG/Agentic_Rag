# Phase 7.16 · 逐条查看原片的检索渠道与轮次

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-show-verified-citation-origins/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-show-verified-citation-origins/design.md) · [增量](../../openspec/changes/archive/2026-12-27-show-verified-citation-origins/specs/citation-origins/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-show-verified-citation-origins/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。多轮页可显示总补查次数，无法回答某条引用在何时由哪个检索器找到。相同输入两次运行，内部引用元组顺序会变化，正文固定按反证和目标顺序组织，按位置拼接会标错。

只在本机多轮页为核验过的每一条可见引用展示实际命中渠道和轮次。将模型、图谱与文档的角色分清，缺失或无法核对映射时隐藏标签，保留原来的回答。不展示内部推理、运行号、授权、检索问句、图关系、假设文档、隐藏证据、标题或评分。默认 API、记忆、任务存储、正文、工具预算、提示词和恢复入口均保持原样。

依据 ADR-002、ADR-005、ADR-006、ADR-007、ADR-009、ADR-010、ADR-012。由多轮宿主显式启用。候选服务在核验后从最终引用反查当前运行的有效命中，逐条比对计划、轮次、成功回执、选片、快照、商品、原文位置、摘要和原片标识。仅投影 item、chunk_id 字符串及去重排序的 hits（channel 与从 1 开始的 round）。不按完成事件反推。宿主显式配置的终态投影仅在成功时附加 citation_origins，不改持久化结果。页面以型号与精确原片编号匹配，严格校验整组、禁用动态 HTML，异常时隐藏。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-183|SPEC-061 / SC-199|TEST-199|processor/query_process/agent/origins.py、processor/query_process/agent/service.py、test/query/test_citation_origin_trace.py|test_citation_origin_trace。仅公开本轮同一目标可证明的命中，跨轮去重，精确保留有符号十进制原片 ID，丢失映射时不猜测。未启用时无投影|
|TASK-184|SPEC-061 / SC-200|TEST-200|knowledge/api/query_router.py、test/query/memory_samples.py、test/query/memory_preview.py、test/query/test_citation_origin_delivery.py|test_citation_origin_delivery。宿主显式启用后仅在成功的最终结果给出窄字段。进度、失败、迟到撤回、客户端伪造、默认服务与任务收据不得包含投影，正文和调用不变|
|TASK-185|SPEC-061 / SC-201|TEST-201|test/query/memory_lab.html、test/query/test_citation_origin_page.py|test_citation_origin_page。按型号与精确 ID 对齐每条原片，清晰展示向量、HyDE 和图谱回查，区分首次与两轮补查。异常时整组不显示，答案、原有核验摘要和引用计数不变|
|TASK-186|SPEC-061 / SC-202|TEST-202|test/query/memory_lab.html、test/query/memory_preview.py、test/query/test_citation_origin_roundtrip.py|test_citation_origin_roundtrip。D2 新屏幕对分属三轮，D4 反证仅标第一次补查，D5 两片各自核对。跨轮、同步和实时进度下不串用前次标签|

TASK-187。分别检查有效失败、原样复测及相关旧测试，基础和插件回归、冻结配对，冷启动并在真实浏览器检查跨渠道补查及重复型号。

标签说明命中来源，不能证明来源权威性。图谱只用于找回可引用原文。回退时关闭预览宿主的终态投影和来源收集，旧客户端继续按原正文显示。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 30/30。编号承接 SPEC-060、SC/TEST-198、TASK-182。新增范围另行复核。

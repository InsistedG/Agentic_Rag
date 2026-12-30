# Phase 7.59 · 混合检索回包验收

2026-12-27，Codex 依据[本期启动单](phase-7.59-start.md)与[委托](delegation-2026-12-27.md)受托验收。原问题是两个向量节点都在结构检查前直接提取第一组。单品 A1 即使只准取一条，也可能把第二条中的事实写进答案并确认当前设备。

## 实施与验证

仅改 [execute_hybrid_search](../../knowledge/tools/milvus_utils.py)。受控节点每次提供独立的 manual_fields 集合。请求返回后立即验证列表、组数与实际 K，再由原适配器逐行核查。仍接受 SDK 的列表子类，保留空列表和空组。未传 manual_fields 的旧图与图谱对齐不变。复审未发现需要再拆分的共用逻辑。

|任务与场景|先失败|修复后|
|---|---|---|
|TASK-344，SC-323 / TEST-323|36 失败、22 通过。None 等被当成空，额外组被忽略，过滤前超限未报错。|58 通过。向量及 HyDE，含真实 PyMilvus 的合成解码、非法结构、恰好填满、超限、不同 K 和兼容路径。|
|TASK-345，SC-324 / TEST-324|10 失败、2 通过。非法容器、多组及两种越界位置均在同步与 SSE 得到事实答案。|12 通过。失败时无答案、来源及焦点，指代需澄清，正常重查可以继续确认设备。|

在[隔离环境](../engineering/agent-checks.md)从根目录运行，两个新文件与五个关联文件共 333 项通过，1 条既有弃用警告。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_agent_hybrid_batches.py knowledge/test/query/test_hybrid_batch_delivery.py knowledge/test/query/test_milvus_hit_identity.py knowledge/test/query/test_milvus_identity_delivery.py knowledge/test/query/test_manual_scope_delivery.py knowledge/test/query/test_kg_entity_bounds.py knowledge/test/query/test_retrieval_adapters.py
```

## TASK-346 · 验收范围

验前重放树 f3c4af4553316b100d85d97d433c84ba53a22d63。开发与重放各完成基础 8644 项（183.35、181.15 秒）、插件 426 项（48.10、46.48 秒），两组有重叠。均为两条既有弃用警告，LOCAL_CHECKS.passed=true，release=false，holdout 与 semantic 仍为空。两边 OpenSpec 严格检查 68/68。

本地契约通过。合成客户端注入和真实 SDK 解码没有访问业务库。未修改页面或替换已运行的旧预览。上线前需要核对目标服务返回类型及现存索引，异常来源应停用。必要时按启动单回退。Phase 4 原址浏览器待验。

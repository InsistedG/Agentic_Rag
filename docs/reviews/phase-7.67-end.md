# Phase 7.67 · 显示条件筛选与反证保护

2026-12-27，Codex 按[委托](delegation-2026-12-27.md)办理[本地启动范围](phase-7.67-start.md)验收。PRD-001 B1、ADR-005、006、007、012 和 SPEC-107。[逐题对照](../evaluations/phase-7.67-display-scope.md) · [实机命令](../engineering/agent-checks.md#按目标排除明确异模式的原片)。

## 实施与验证

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_display_scope.py knowledge/test/query/test_scoped_distractors.py knowledge/test/query/test_bge_distractors.py
```

|任务|结果|
|---|---|
|TASK-377 · SC-348 / TEST-348|缺少适用性判断，首项失败。复用[原句判定](../../knowledge/processor/query_process/agent/grading.py)，[条件测试](../../knowledge/test/query/test_display_scope.py)50 项通过。只对标准双屏属性和规范单句生效。|
|TASK-378 · SC-349 / TEST-349|[候选图](../../knowledge/processor/query_process/agent/graph.py)单槽对照原行为两项通过、开关四项失败。先核对快照与版本，再按命中判断。与原范围测试合计 105 通过。全空、跨任务同片、补查、同号异文与原位均验证。|
|TASK-379 · SC-350 / TEST-350|[配对测试](../../knowledge/test/query/test_scoped_distractors.py)起初缺少显式入口，4 失败。[回放](../../knowledge/test/query/bge_replay.py)与[审计](../../knowledge/test/query/bge_distractors.py)接通后 4 通过，再测[命令](../../knowledge/test/query/bge_milvus_probe.py)与全组执行 3 失败、8 通过，最终 11 通过。与本阶段条件测试和原对照合计 126 通过。错序、改目标、漏片和绕过评分均阻断。|

## TASK-380 · 受托结论

两套隔离目录实测均通过首轮质量要求，限定在原九题和两组冻结语料。保留 7.66 失败对照。上期版本 `c01045880483c42ca123634a34a3494c266eeb86` 空仓恢复专项 1972 通过。开关默认关闭，不改变旧图和用户页面。不加载新模型，不读写业务库。回退只需停止使用显式开关，或恢复 7.66 对照版。

[组合验收](../engineering/agent-checks.md#组合验收)开发与重放各 9425 通过（249.83、247.74 秒），插件各 426 通过（53.93、52.36 秒），组间重叠，每组两条既有警告。验前树 `81e6ae37ca0407ef79abc659c1c2c60d78d69d5e`，7 个实现及测试文件与独立重放一致。OpenSpec 双侧 76/76。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。已同版复现未启用时的两题漏证，准予归档独立开关及本地实验，不推送。生产准入、Phase 4 原址、完整服务的扩展语料验收另计。

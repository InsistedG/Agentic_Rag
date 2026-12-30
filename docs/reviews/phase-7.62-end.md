# Phase 7.62 · 受限生成规划的本机对照

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)完成[启动范围](phase-7.62-start.md)的技术复核和受托验收。通过的是本机隔离实验。没有更改默认入口、网页或模型依赖。用户未亲自操作。

## 结论与限制

[五题对照与逐题用量](../evaluations/phase-7.62-planner.md)保留 0/5、4/5、5/5 三次结果。首版明确权限后仍有一题多输出引号，未准入。保留该反例，统一提示补充结束规则后，重新从头跑原始组和受限组，各题只取第一份生成结果。通过后又在真实交付中独立生成十次。同步和 SSE 每种传输各 19 次混合检索、95 条命中、18 条引文，D3 定向补查一次，D5 正反两条原片均保留。联合记录没有逐条导出依赖边，报告已明确证据边界。

设备、目标、手册和 HyDE 文本都是合成的。实际生成使用本机 GPU，BGE 编码及重排使用 CPU，数据库为独占 Milvus Lite。只验证受限任务，保留集、真实业务效果和生产环境待验。默认网页[本机 BGE](http://127.0.0.1:18770/front/chat.html)沿用模拟规划和内存检索，本阶段无新增浏览器交互。Phase 4 独立页仍待验。回退时停用新增实验命令即可。

## 实施与验证

按[离线环境](../engineering/agent-checks.md)执行以下专项。覆盖 PRD-001 B1、ADR-004、005、009、010、012 与 SPEC-102。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_qwen_planner.py knowledge/test/query/test_qwen_probe.py knowledge/test/query/test_qwen_delivery.py
```

|任务|失败、修复和复验|
|---|---|
|TASK-355 · SC-331 / TEST-331|[加载器](../../knowledge/test/query/qwen_planner.py)在空接口时 16 个加载或计费反例失败。加载和预算修复后余 34 个生成测试失败，补齐后 50 通过。实际多引号回放保留为第 51 例。限制 8 文件指纹、模板、设备、冻结消息、上下文、单序列、截止和唯一结束标记。|
|TASK-356 · SC-332 / TEST-332|[对照命令](../../knowledge/test/query/qwen_probe.py)首先 20 项失败。再分别构造联合失败、命令隔离、漏算提示、复用旧回执及浮点数伪计数。现有结构、DAG、权限和预算核验全部保留。37 通过。|
|TASK-357 · SC-333 / TEST-333|[工作台](../../knowledge/test/query/bge_live_preview.py)和[联合探针](../../knowledge/test/query/bge_milvus_probe.py)此前不接受显式规划器。分组先复现 TypeError，增加仅限关键字的注入，旧调用省略时保留合成规划，显式假值拒绝。非法计划不回退，41 通过。|
|TASK-358|专项合计 129 通过。更新导航、命令、评测、规格、审查与交接。没有修改或移除既有用例、题集、评测门槛或默认服务。|

## 回归与本地留存

验前重放树 `c0484f5f6a5d04a69036078f6930a1fb9d901076` 包含 1013 文件、333 个场景。按[组合验收](../engineering/agent-checks.md#组合验收)在开发与重放目录分别运行，基础各 8927 通过（203.37、201.97 秒），插件各 426 通过（47.57、46.16 秒）。两套有重叠，各有两条既有弃用警告。OpenSpec 各 71/71。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。受托通过后同步规格并归档。独立本机版本按 7.61 核验提交为父，在空仓核对全树和任务编号。保留开发分支和原暂存区，不推送。

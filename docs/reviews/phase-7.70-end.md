# Phase 7.70 · 同一原片内多种显示条件

2026-12-27，Codex 根据[委托](delegation-2026-12-27.md)和[启动单](phase-7.70-start.md)复核。PRD-001 B1、ADR-006、007、010、012、SPEC-110。[案例、结果和重现命令](../evaluations/phase-7.70-mode-paragraphs.md)。

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_mode_paragraphs.py knowledge/test/query/test_mode_paragraph_delivery.py
```

|关联项|证据|
|---|---|
|TASK-389 · SC-357 / TEST-357|[评分测试](../../knowledge/test/query/test_mode_paragraphs.py)先复现原评分合片缺证，加入新参数时首项因缺少支持失败。接入[评分与异议处理](../../knowledge/processor/query_process/agent/grading.py)后连同原评分、单句过滤测试 465 通过。|
|TASK-390 · SC-358 / TEST-358|[决策与来源测试](../../knowledge/test/query/test_mode_paragraph_delivery.py)先因缺少决策服务选项失败。[控制器](../../knowledge/processor/query_process/agent/controller.py)、[决策服务](../../knowledge/processor/query_process/agent/service.py)和[来源回查](../../knowledge/processor/query_process/agent/origins.py)同用已校验的显式选项，15 通过。|
|TASK-391 · SC-359 / TEST-359|[服务](../../knowledge/services/agent_query_service.py)缺参数导致首项失败。装配后两项来源断言失败，查明测试用的是带历史的普通路由，该路由按设计不投影工作台来源。切回真实 create_agent_app 和显式 show_origins，保留每个来源断言。整份交付文件 50 通过。|

## TASK-392 · 受托结论

开发与重放的额外 1296 组均通过。上版 `d72a2993403e487de61f80b2571e89106decf0b1` 空仓恢复专项 2511 通过。验前树 `21562b95ee7db45a39066f03edbd5dcd04c96899`，7 个文件与重放一致。

[组合验收](../engineering/agent-checks.md#组合验收)开发与重放各 9664 通过（208.41、206.66 秒），插件各 426 通过（47.86、45.99 秒），均有两条既有警告，测试有重叠。OpenSpec 各 79/79，LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。开关、合成对照和确定性规则通过。原网页和线上入口不变，回退移除服务器选项，不推送。

独立观察到导入分块器会在原句前保留 Markdown 标题，因此本次无标题原句通过不能外推至带标题的导入资料。另在 14:50 核实 Phase 4 原端口仍由本机 decision_preview 提供，浏览器按已保存的权限设置拒绝原址。未规避，TASK-065 保留待验。

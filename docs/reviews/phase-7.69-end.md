# Phase 7.69 · 双频工作台

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)按[启动单](phase-7.69-start.md)复核。PRD-001 B1、ADR-003、006、007、010、012，SPEC-109。[试用](http://127.0.0.1:18772/front/chat.html) · [启动和核对](../engineering/agent-checks.md#在页面切换双屏刷新率)。

## 技术验收

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_scoped_page.py knowledge/test/query/test_scoped_preview.py
```

|关联项|结果|
|---|---|
|TASK-385 · SC-354 / TEST-354|[实际页面脚本](../../knowledge/test/query/test_scoped_page.py)先因模块缺失失败。首次实现 7 通过、2 失败。D3 在三个引用段之外还有一条未找到依据的说明。改为分别严格断言总段数、引用数和缺失项原文。新页 9 通过，连同原五题页 28 通过。切题、重复提交、晚到终态均核对。|
|TASK-386 · SC-355 / TEST-355|[宿主](../../knowledge/test/query/bge_live_preview.py)原先没有独立入口。实现后[测试](../../knowledge/test/query/test_scoped_preview.py)13 通过。九题同步与 SSE、交替频率、82 次检索、错误来源、越界条件、非本机 Host、独立 Cookie、禁止历史与旧命令无页面均验证。|
|TASK-387 · SC-356 / TEST-356|预热测试先因缺少[独立命令](../../knowledge/test/query/scoped_preview.py)失败，接入后本阶段 53 通过。覆盖环境隔离、锁、临时目录释放、预热失败、短批和中断。14:38:57 启动，14:40 观察到本机回环监听。使用同一真实索引通过[21 次提交预检](../evaluations/phase-7.68-scoped-delivery.md)，网页使用独立会话且关闭检索日志积累。|

## 浏览器核对

内置浏览器实测九种场景，切换时清空旧引文。D1 依次用实时、同步、实时核验 75、60、75 Hz，否定原片尾号 32、支持原片尾号 31、否定原片尾号 32 依次出现。D3 在 75 Hz 明示缺证，展开进度有一次定向补查及复核。D5 在 75 Hz 同时列出尾号 62 和 65，提示资料冲突。D2 在 75 Hz 及四种扩展坞在 60 Hz 均为可行，各自展示四条当前条件的依据。接口对比隐藏频率选择并显示 A1、B2 各一条记录。页面已复位为 D1、75 Hz、待核验，留给用户试用。无用户亲测记录。

## TASK-388 · 受托结论

[组合验收](../engineering/agent-checks.md#组合验收)开发与重放各 9524 通过（232.77、231.18 秒），插件各 426 通过（45.90、44.29 秒），各有两条既有警告，两组测试有重叠。OpenSpec 各 78/78。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。验前树 `873a3e6d1eae8f2a3673a305bca6b03d61eb1af6`，5 个实现及测试文件与重放一致。上版 `1653b73b006c0826173d73ce61cd1d54858f8c05` 空仓恢复专项 2458 通过。

仅本机预览通过。固定规划、模拟 HyDE 和合成手册，不代表开放查询或生产质量。保留 18771 与原命令，不推送。停止独立服务或回退到 7.68 即可撤销本页。Phase 4 原址仍待验。

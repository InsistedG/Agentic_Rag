# Phase 7.85 · 双频手册会话启动器

2026-12-27，Codex 按[本次委托](delegation-2026-12-27.md)受托验收[启动范围](phase-7.85-start.md)。PRD-001 B1，ADR-008、010、012，SPEC-125。用户未亲自验收。

## 证据

|任务|结果|
|---|---|
|TASK-449 · SC-402 / TEST-402|[启动测试](../../knowledge/test/query/test_session_manual_launcher.py)先发现正确宿主也被拒绝，9 失败、7 通过。抽出[轻量页面转换](../../knowledge/test/query/session_manual_page.py)，补齐[归属检查](../../knowledge/test/query/preview_owner.py)，保持宿主页面原有 44353 字节。连同原归属和多轮页测试 63 通过。|
|TASK-450 · SC-403 / TEST-403|[双击命令](../../start-session-preview.cmd)、独立解释器和启动选项原先缺失。28 失败、23 通过。接入[启动器](../../knowledge/test/query/preview_launcher.py)后与旧命令测试合计 141 通过，覆盖启动、等待、拒绝、进程退出和独立锁。|
|TASK-451 · SC-404 / TEST-404|贯通真实检查函数与启动选项，连同原多轮、页面、归属及命令测试 262 通过，一条 Starlette 弃用警告。[实机连续复用和异工作树拒绝](../evaluations/phase-7.85-session-launcher.md)均符合预期。保留进程 61464 和原会话。|

本机已给当前工作树单独登记本次隔离解释器，不覆盖通用配置。原四个模型入口分别就绪。未中断服务，冷启动派生与系统浏览器调用使用替身，页面沿用[7.81 走查](phase-7.81-end.md)。进程结束后无法恢复原会话。应用接口和生产开关未变。

## TASK-452 · 技术结论

上版 `ca2dc6d8` 空仓恢复专项 4558 项通过。本次验前树 `1b0d0d1b30fc6b0b31b7ca4eff212a191f52537a`，1277 个文件，五份 Python 与 CMD 在两侧哈希一致。[组合验收](../engineering/agent-checks.md#组合验收)开发和独立重放各 10605 通过（230.20 秒、228.27 秒），插件各 426 通过（45.31 秒、43.82 秒）。分组有重叠，每组两条警告。两侧 OpenSpec 各 94/94。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。

本地启动入口受托验收通过。可直接回退至 7.84 使用原手工命令，独立解释器配置不影响其它页。生产准入关闭，Phase 4 原址待验，未推送。

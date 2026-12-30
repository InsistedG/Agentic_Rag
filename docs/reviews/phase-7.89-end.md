# Phase 7.89 · 目录会话双屏预览

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)办理[启动范围](phase-7.89-start.md)验收。PRD-001 B1，ADR-008、010、011、012，SPEC-129。浏览器由 Codex 代验，用户未亲测。

## 技术和功能证据

|任务|结果|
|---|---|
|TASK-467 · SC-416 / TEST-416|[应用专项](../../knowledge/test/query/test_catalog_session_preview.py)先因工厂缺失 4 失败、10 项无法装配。新增[回环宿主](../../knowledge/test/query/catalog_session_preview.py)后 13 通过。未确认型号不能在测试中构造成已知扩展坞，改用原始待补问题，14 通过。八道题逐条核对手册原句和长片号。|
|TASK-468 · SC-417 / TEST-417|[页面测试](../../knowledge/test/query/test_catalog_session_page.py)先 10 失败，完成[布局和原句展示](../../knowledge/test/query/catalog_session_lab.html)后 10 通过。实页逐项核验四种结论，六档浏览器宽度检查无横向溢出。|
|TASK-469 · SC-418 / TEST-418|先 15 失败、10 通过，加入 SSE 和回读后 25 通过。追加故障和交互组先 5 失败、2 通过，修复遗忘指令变体、沿用已确认的扩展坞和时钟回拨。页面与宿主合计 46 通过。开发、重放各 32 次额外提交均逐字段通过。|
|TASK-470 · SC-419 / TEST-419|[启动器专项](../../knowledge/test/query/test_catalog_session_launcher.py)先 16 失败、13 通过。补充[独立开关](../../knowledge/test/query/preview_launcher.py)和[进程核验](../../knowledge/test/query/preview_owner.py)后含原入口回归 164 通过。18:15 实际启动 18777，复用前后监听 PID 同为 63964，创建时间相同。18776 检查仍通过。|

[页面记录与复验](../evaluations/phase-7.89-session-preview.md)。入口仅限本机八小时，预计次日 02:15 左右停止。可用[启动命令](../engineering/agent-checks.md#双屏目录会话)重启。首次预填只写入输入框，不发送。

## TASK-471 · 结论

上版 `3f8aab7f` 空仓恢复专项 4961 通过。验前树 `7de4ae6b78c53ed1275023afa27323febe9ed63f`，1323 个文件，七个代码与测试文件两侧逐字节相同。开发和独立重放各通过基础组合 10820 项（234.71、232.51 秒），插件各 426 项（44.69、43.40 秒），各组两条弃用警告。两侧 OpenSpec 均为 98/98。分组有重叠，分别报告。两侧 LOCAL_CHECKS 通过，release=false，holdout 与 semantic 为 null。

受托通过本地合成体验。规划、检索和重排是替身，未测真实保留集及语义质量。新页面不恢复上次会话。回退可停用目录预览开关并沿用 7.88，旧服务及默认站不受影响。Phase 4 原址仍待验，生产准入关闭，未推送。

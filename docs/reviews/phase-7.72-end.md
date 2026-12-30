# Phase 7.72 · 双频工作台启动与复用

2026-12-27，Codex 根据[本次委托](delegation-2026-12-27.md)办理[启动范围](phase-7.72-start.md)验收。PRD-001 B1、ADR-010、012、SPEC-112。[启动说明](../engineering/agent-checks.md#在页面切换双屏刷新率) · [新增测试](../../knowledge/test/query/test_display_launcher.py)。

|关联项|核对结果|
|---|---|
|TASK-397 · SC-363 / TEST-363|隔离解释器先暴露页面相对导入失败，随后缺少配置函数。修复后含原页面 25 项通过。九题页 SHA-256 为 `f6e2cee9c2658d80bf599832e8b5719868743027c081a6231d367af36d51e36a`，启动不要求 Qwen 路径。|
|TASK-398 · SC-364 / TEST-364|本机归属用例最初返回 blocked。补齐 18772 的进程、参数、工作树、页面和二次检查后 34 项通过。覆盖响应体变更、身份变化及陌生进程。|
|TASK-399 · SC-365 / TEST-365|先观察到缺少命令文件和 CLI 拒绝新选项。增加 [CMD](../../start-display-preview.cmd) 和互斥选项，含既有工作台与启动器 365 项通过，一条既有警告。新增 63 项已计入组合回归。|

实机运行 `start-display-preview.cmd --check` 和 `start-display-preview.cmd --no-open`，前、中、后监听 PID 均为 42112，启动时间不变。旧 BGE 和 Qwen 启动器只读检查也成功。未中断已有工作台。首次派生、自动打开默认浏览器、锁竞争与超时使用替身。实际服务预热与页面交互证据见 [7.69](phase-7.69-end.md)，本次未重新走冷启动。

## TASK-400 · 受托结论

上版 `04cbaec3aa1eb68e1aefe2d3ba50bcffc5cc26cf` 空仓恢复专项 3192 通过。验前树 `d324e832fc6db22da7e3623e2607aa0ec6a2672f`，五份 Python 文件及 CMD 与独立重放一致。

[组合验收](../engineering/agent-checks.md#组合验收)开发和重放各 9809 通过（227.72 和 226.56 秒），插件各 426 通过（49.69 和 48.16 秒），组间重叠，均有两条既有警告。OpenSpec 各 81/81，LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。

本机启动与复用范围通过。保留 7.71 可回退版本，不推送，未更换默认查询入口。Phase 4 原址仍待验。

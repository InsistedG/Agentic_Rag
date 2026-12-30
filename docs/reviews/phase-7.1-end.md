# Phase 7.1 · 本机启动与复用验收

[启动审核](phase-7.1-start.md) · [委托](delegation-2026-12-27.md) · [页面行为](phase-7-end.md)

## 使用方式

在 Windows 独立工作树根目录双击 [start-agent-preview.cmd](../../start-agent-preview.cmd)。启动器仅在服务归属与页面内容核对通过后将两个固定地址交给默认浏览器。初次模型依赖导入可能需要十几秒。页面只展示合成数据，勿输入真实信息。

- [多轮](http://127.0.0.1:18765/front/chat.html)从“咨询双屏接法”开始，依次补 D1、更正为 D2。换单品时先选 A1。旧会话失效时使用“新会话”。
- [恢复](http://127.0.0.1:18766/front/chat.html)选 D1 启动，保持交付前暂停，刷新再恢复。另开 D2 取消。进程退出后浏览器身份撤销，旧记录不能接续时移除本页关联。
- 宿主最多运行 24 小时，复用不会重置期限。恢复页的单次任务有效期为 1 小时。关闭浏览器不会立即停止服务。不会同时修改用户登录项、系统服务或外部环境。
- 此机已准备好 Python 启动器、Python 3.12.8 解释器、psutil 7.2.2 与隔离插件。依赖本机已有环境及独立树位置。迁移机器须在 knowledge/.venv 安装原项目测试依赖和 psutil，或由管理员在 knowledge/temp_data/preview/python.txt 设置受信本机解释器绝对路径。在同目录 sqlite 子目录预置[固定插件](../../knowledge/test/recovery/requirements.txt)。本机只从先前通过检查的临时插件复制 40 个文件，逐个比较字节，共 509560 字节。解释器记录及插件均被 Git 忽略，启动器不会安装依赖。
- 双击前只应使用可信本地工作树。端口、CWD、当前 PID、创建时间、启动参数、所属解释器与模板检查用于防止误开，不能鉴别有意仿冒的本机程序，也不能证明相同模板背后的 Python 源码未曾更新。发现不一致时拒绝打开，不自动终止进程或变更端口。

## 受托审核与结果

|任务|规格|场景与测试|选择器|证据|
|---|---|---|---|---|
|TASK-104|SPEC-046|SC-135 / TEST-135|test_preview_owner|首次相对导入错误不计行为失败。空闲及白名单 5 failed → 5 passed，其余 18 failed / 25 passed → 1 个 PID 变更失败 → 43 passed。覆盖 venv 两级进程、地址冲突、错误模板、代理、重定向与超时。|
|TASK-105|SPEC-046|SC-136 / TEST-136|test_preview_launcher|15 failed → 15 passed。固定端口、子进程环境、启动等待、提前退出、插件缺失、服务复用。另测插件版本不符、内存建表和检测失败。|
|TASK-106|SPEC-046|SC-137 / TEST-137|test_preview_command|扩展插件及命令后 21 failed / 19 passed，空锁实现竞争 1 failed，完成后 40 passed。慢探测和解释器循环增测 2 failed / 2 passed。仅依赖单调时钟时，模拟无等待循环产生高开销，已停止该次测试并恢复轮次与时间双上限。该次结果不计通过。完整文件 44 passed。|

按[离线检查](../engineering/agent-checks.md)运行两个测试文件，使用测试名过滤或收集完整查询目录。以下命令在本机也从其他目录使用绝对路径运行。

```powershell
& .\start-agent-preview.cmd --check
& .\start-agent-preview.cmd --no-open
```

前者仅核对运行中的两页，后者可启动但不打开浏览器。均退出 0，监听进程与前次浏览器验收一致。实际跨进程持锁再调用，第二个入口退出 1，未启动新服务。已验证真实内存 SqliteSaver 初始化，使用启动器白名单环境创建两个独立解释器，以 TestClient 冷启动真实宿主并运行 test_memory_preview_api_chain 两项、test_recovery_stream_reconnect 与 test_recovery_page_running_takeover 五项，均通过。未为冷启动测试关闭当前服务或在其他端口开新服务。双击拉起系统默认浏览器使用替身验证，真实页面已在内置浏览器验收。无新公共 API 或业务图修改。

回退可直接停用脚本，使用原隔离宿主。恢复插件缺失时，多轮仍可运行。生产准入及 Phase 4 待验状态不变。

## TASK-107 受托决定

2026-12-27，Codex 依据本次委托复核 TASK-104 至 107，批准本机交付维护范围，允许同步 local-previews 和归档。基础回归 1625 passed、0 failed、0 skipped，43.26 秒，1 条已有依赖弃用警告，LOCAL_CHECKS 通过，release 为 false。补注场景编号后单独复跑归属测试 43 项通过。归档前 OpenSpec 严格校验 15/15，132 份 Markdown 的 935 处相对链接无断链，128 组业务场景与测试对应。复验 --check 的两个已开页面均可用。git diff --check HEAD 通过，暂存为空，本机缓存被忽略。未提交、未推送。

本结论不含实际关闭服务再占用两个端口的冷启动，也不含双击启动默认浏览器的现场操作。独立进程的宿主冷启动和现场热复用分开计，未改动既有页面和用户会话。

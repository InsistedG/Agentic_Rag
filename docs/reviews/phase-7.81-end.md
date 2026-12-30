# Phase 7.81 · 同一会话中按双频手册重新查证

2026-12-27，Codex 依据[本次委托](delegation-2026-12-27.md)执行[启动单](phase-7.81-start.md)。PRD-001 B1、ADR-006、008、010、012，SPEC-121。使用合成分块及检索替身，未切换默认入口。以下浏览器操作由 Codex 代验。

## 证据与偏差

|任务|结果|
|---|---|
|TASK-433 · SC-390 / TEST-390|[配对及目录测试](../../knowledge/test/query/test_manual_memory.py)最初尝试用无标签 D9 构造测试目标，改为直接发送 D9 问句，未把收集错误计作 RED。在旧宿主使用新端口，D1 的 60Hz 同步和 SSE 都返回 unknown，要求 yes 的两例有效失败。接入[独立手册目录](../../knowledge/test/query/manual_memory_preview.py)后两侧双频配对通过。新增故障里，带前导零的片号可与另一编号转为同一整数，先复现再以 decimal_id 校验规范形式。|
|TASK-434 · SC-391 / TEST-391|[多轮交付](../../knowledge/test/query/test_manual_memory_delivery.py)先在 D1 二次取证时复现旧目录缺证。新宿主复用原 [MemoryHost](../../knowledge/test/query/memory_preview.py)，从服务端显式选择[按模式取证](../../knowledge/test/query/memory_samples.py)。首轮两份文件共 60 过、2 失败。原测试把未登录和异主体混淆，按真实协议精确拆为 401 和 404，两例通过。传入伪造目录开关无效，切题、过期、忘记和再更正均拦截旧流。|
|TASK-435 · SC-392 / TEST-392|[页面测试](../../knowledge/test/query/test_manual_memory_page.py)四项先失败。新模板分支仅在独立页面启用。旧 Node 投影中缺少 document，三项回归失败，修正确认页面标识的判断后，含旧页面在内五份文件 50 通过。三个新增测试文件合计 76 通过，既有 Starlette 警告一条。|

[双频手册页](http://127.0.0.1:18776/front/chat.html)实际提交五次。D1 试填不提交，已有草稿不覆盖。75Hz 首问否决，改为 60Hz 支持，刷新页面仍为 D1 和 60Hz。关闭实时进度，改回 75Hz 再次否决。手写 D5 和 60Hz 可行，升至 75Hz 出现两处相反的 D5 引文，原片号相同，页面显示五处引文和四片原文，当前设备回到尚未选择。最后新建会话并恢复实时进度。

## TASK-436 · 验收结论

上版核验点 `1c397245` 从空仓恢复后专项 4143 通过。验前树 `d978c263b8a81463fb6a09c3cb8fc5b0346e5f25`，1233 个文件，七份源码、模板和测试文件两侧指纹一致。[额外对照](../evaluations/phase-7.81-session-manual.md)两侧各 128 次提交，双频宿主各有 224 处引文、216 条逐次去重的来源，原宿主和新宿主的汇总指纹在重放时一致。

[组合验收](../engineering/agent-checks.md#组合验收)开发、独立重放各 10372 项通过（229.29、226.96 秒），插件各 426 项通过（45.77、44.57 秒）。每组两条既有弃用警告。测试组有重叠。两侧 OpenSpec 90/90，LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。

通过受托本机验收。固定规划和检索替身仅验证会话承接及证据交付。未接入生产数据、真实模型或外部记忆。原会话宿主仍可独立运行。回退至 7.80 或停用新宿主即可。Phase 4 原址仍待验，未推送。

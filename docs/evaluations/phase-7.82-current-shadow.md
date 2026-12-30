# Phase 7.82 · 固定快照与当前会话的影子对照

2026-12-27，合成旧摘要、Mem0 形状替身及本地进程内 SQLite。未连接外部服务或写入真实记忆。

## 什么时候使用哪一种

[LegacyShadow 和 Mem0Shadow](../../knowledge/processor/query_process/memory/shadow.py) 在两种入口都只向第三方读取一次。仅返回状态，结果不进入对话。

- `observe(access, expected)` 检查观察结果能否匹配调用者给定的历史快照。[早期实验](phase-5-providers.md)及旧基准保留此语义。
- `observe_current(access, manager)` 从受控 MemoryManager 读取会话，释放锁后向外部对照，返回前再读一次。两次读取都检查本地快照形状和有效期。即使目标值没变，只要版本、来源、设备或期限变化，就拒绝旧的匹配或空集。无权限或会话更换代次时拒绝访问。外部故障不重试。
- 这里的“当前”截至最后一次本地读取，无法锁定未来修改。普通 MemoryManager.read 仍会推进已过期项目的失效水位。外部只读不意味着本地禁止过期处理。外部读取超时仍由注入的客户端负责。

## 固定对照

对两个提供者分别测以下七组。外部读取开始后保留原响应，执行表中变动再返回。同代写入经过本地版本条件检查。开发和独立重放各 28 次，结果一致。

|本地变动|指定历史快照|当前会话|
|---|---|---|
|无变化|match|match|
|遗忘|match|rejected|
|更正为另一设备|match|rejected|
|相同设备使用新来源重写|match|rejected|
|空会话中新增设备|empty|rejected|
|精确到期|rejected|rejected|
|更换代次|denied|denied|

若把历史快照结果当成当前状态，会有六次过时匹配和两次过时空集。当前会话接口在这八种变化中全部拒绝。

## 并发和真实对话处理

每个目录另做 256 次跨线程观察。两个合成提供者分别运行 16 轮，每轮八种条件。在读取回调内用事件通知主线程，主线程改变本地状态后才允许提供者返回。稳定 32 次 match，遗忘、更正、同值覆盖、从空新增、到期合计 160 次 rejected，代次变化 32 次 denied，读取异常 32 次 unavailable。每次只调用外部读取一次。

[实际对话对照](../../knowledge/test/query/test_current_shadow_dialog.py)在观察间隙运行受控 Dialog。新接法、缺证变更、切题和遗忘使先前匹配失效。原条件复查和保留设备意愿不会误撤销，观察本身没有引入商品检索或改变有效快照。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_current_shadow.py knowledge/test/query/test_current_shadow_dialog.py knowledge/test/query/test_memory_shadow.py knowledge/test/query/test_memory_baseline.py knowledge/test/query/test_memory_provider.py
```

解释器和环境变量参见[离线验收](../engineering/agent-checks.md)。历史残留、跨进程一致性和真实服务可用性不在本次验证范围，真实 Mem0 写入继续关闭。

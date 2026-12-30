# Phase 5 · 对话延续、纠错与受控遗忘 验收单

**2026-12-27 · Codex 受托通过隔离候选，保留真实接入限制。** 见[启动范围](phase-5-start.md)、[计划](../plans/2026-12-27-introduce-layered-memory.md)和[受托说明](delegation-2026-12-27.md)。依照[离线检查](../engineering/agent-checks.md)运行表内选择器。RED 指出现指定业务失败且退出 1，GREEN 指原样重跑退出 0，无跳过。

|任务|规格|场景与测试|选择器|验证和限制|
|---|---|---|---|---|
|TASK-066|SPEC-034|SC-100 / TEST-100|test_memory_baseline|纯特征 1 passed，16 组 45 轮，旧服务无跨轮补全，旧摘要仅按 session 读。冻结文件 SHA-256 0f4c3da14efa27b9c91725dfeb9db39941fefd8803d521e8aeb2035ca5af14c0。|
|TASK-067|SPEC-034|SC-101 / TEST-101|test_memory_scope|未校验主体、用户层及退出清理，9 failed。加前后 guard、同意版本和单次作用域后 9 passed。|
|TASK-068|SPEC-034|SC-102 / TEST-102|test_memory_eligibility|不合法字段、来源、终态或歧义目标可入库，17 failed / 4 passed。限制设备结构并核对显式输入与已核验引用后 21 passed。|
|TASK-069|SPEC-035|SC-103 / TEST-103|test_memory_store|存储空实现和错误放行，8 failed。使用短事务、作用域、来源收据与白名单检查后 8 passed，数据库重开验证通过。|
|TASK-070|SPEC-035|SC-104 / TEST-104|test_memory_correction|旧事件覆盖新值、两个写者都成功，2 failed / 2 passed。写事务增加版本条件，4 passed。含提交后丢响应、写收据失败与跨连接竞争。|
|TASK-071|SPEC-035|SC-105 / TEST-105|test_memory_forget|撤销无效，4 failed。先推进有效版本，再按旧版本上限补偿，原键重试也不触碰新记录，4 passed。|
|TASK-072|SPEC-035|SC-106 / TEST-106|test_memory_expiry|到期后可读和迟到回写，4 failed / 1 passed。读、写事务均在边界检查到期并推进版本，5 passed，覆盖回拨与撤销授权。|
|TASK-073|SPEC-036|SC-107 / TEST-107|test_memory_shadow|独立核对授权异常 6 failed → 6 passed，返回结构与批次 78 failed / 6 passed → 84 passed，伪造 guard 和时钟回拨 4 failed / 84 passed → 88 passed。另有独立临时环境的真实 OSS 验证。|
|TASK-074|SPEC-036|SC-108 / TEST-108|test_memory_dialog|旧单轮入口 11 failed / 8 passed。显式模式及目标补全、更正前失效、指代重新检索，19 passed。含新增证据缺失、模式改变和到期。|
|TASK-075|SPEC-036|SC-109 / TEST-109|test_memory_delivery|在途撤回、故障与重放 12 failed / 1 passed → 13 passed。补测超时重复执行、身份、更换授权、坏来源和单品误指代，5 failed / 13 passed → 18 passed。|
|TASK-076|SPEC-037|SC-110 / TEST-110|test_memory_preview|旧单轮接口 5 failed，接入会话控制、目标查询和清理补偿后 5 passed。模板 3 项通过。同源引用策略和窄屏定位分别补充 1 次 RED。组合 9 passed，脚本语法通过。|
|TASK-077|SPEC-037|SC-111 / TEST-111|test_memory_pairs|合成脚本 4 组各 45 轮，另 5 项用户层探针，2 passed。见[配对](../evaluations/phase-5-comparison.md)和[真实 SDK 评估](../evaluations/phase-5-providers.md)。|

## TASK-078 · 独立复审与修复

- SC-103～106 与 SC-109。使用同一测试入口在 knowledge/test/query 选择下列用例。expiry_cleanup_failure or expiry_rollback 起初 3 failed，先提交失效水位再按版本清理，3 passed。suspension 起初 5 failed，共享同库作用域失效标记，5 passed。delivery_version or replay_all_paths or store_dialog_replay 起初 17 failed / 2 passed，按原来源键占位，保存已确认版本，19 passed。store_offline_replay or correction_parallel_replay 起初 1 failed / 1 passed，补记断库指纹后 2 passed。
- SC-110。test_memory_preview_delayed_stream 4 failed / 3 passed，已核验入队后在发送前发生遗忘、更换型号、到期、读取超时，均曾泄露旧结果。现在只在独立宿主交付前复验，不匹配时返回唯一失败终态。7 passed，含其他会话、重查和清空对照。test_memory_preview.py 共 16 passed。
- SC-111。原始 4 组未覆盖 User 同题配对，先按独立规则锁定差异，test_memory_pairs 为 1 failed / 1 passed，补齐后 2 passed。5 组共 225 轮，User 按 Session 预期 40/45，按 User 策略 45/45。未完成目标 3 轮不继承，同主新会话和清空会话各仍允许读取经单独授权的用户目标。另 5 项授权探针。没有改变原题或 Session 规则。

## 验收决定

1. 依[离线检查](../engineering/agent-checks.md)运行 `Invoke-AgentCheck knowledge/test/query 'not test_recovery'`，隔离在研 Phase 6，1044 passed / 42 deselected，0 failed、0 skipped，26.79 秒，退出 0，既有 langchain-community 警告 1 条。记忆相关子集 225 passed。OpenSpec 严格校验 13/13。链接、编号及测试选择器复核，Phase 5 的 12 组均匹配。独立工作树未提交、未发布。
2. 03:39 重新启动 18765 最新宿主，内置浏览器先看到旧身份失效，手动新建、缺坞追问、D1 否决、改 D2 可行，507 像素宽时结论与首条证据在可见区。刷新保留 D2，同步重查可行，遗忘后要求补充。新建后流式询问 A1 与指代，确认清空后再问指代需要重新说明。最终留空白新会话。入口仅本机合成资料。
3. 仅批准独立模拟链路。断库期间的标记只保证同进程同文件隔离。断库且进程退出、真实用户授权、真实数据库、生产流量与外部效果均未验证。Mem0 删除后历史仍残留，不准接入真实记忆。默认服务和既有长期画像不切换。回退时关闭隔离宿主。独立 Phase 4 页面仍受安全策略限制，不能随本阶段签收。

依据[受托授权](delegation-2026-12-27.md)，TASK-066 至 078 通过，批准同步 layered-memory 并归档。本次为 Codex 代验。

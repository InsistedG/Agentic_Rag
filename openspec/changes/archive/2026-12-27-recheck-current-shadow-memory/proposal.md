## Why

区分比对历史快照和比对当前会话。合成复现中，旧摘要及 Mem0 读取途中成功撤回同代设备后，原 observe 仍按入参快照报告 match，两次本地目标均已为空。

## What Changes

保留 observe(access, expected) 的固定快照比较。新增由服务端 MemoryManager 提供当前快照的显式只读比较路径，并用于独立的会话评测。只报告状态。禁止影响问答、跨用户读取或真实提供者写入。原有影子基准、历史资料、模型和页面均不改。

## Impact

PRD-001 B1，ADR-008、012，SPEC-122，SC/TEST-393 至 395，TASK-437 至 440。

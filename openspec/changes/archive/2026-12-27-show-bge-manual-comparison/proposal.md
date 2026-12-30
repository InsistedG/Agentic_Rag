# 手册对照回放

## Why

PRD-001 B1 中的资料缺口、明确冲突和未核实提醒会导致不同的判断。已有实测命令需要本机权重，使用者难以快速核对两版答案。

## What Changes

- 提供只读、可复核指纹的两组实验快照和独立浏览器入口。
- 在同一页核对五个问题的差异、原句和停止原因。说明合成资料与真实模型各自的作用。

## Capabilities

### New Capabilities

- `manual-comparison-preview`，SPEC-094。

### Modified Capabilities

无。

## Impact

只使用 knowledge/test/query 和文档。不访问业务或模型，不上传资料，不替代聊天和恢复页。
